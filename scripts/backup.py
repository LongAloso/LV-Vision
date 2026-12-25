"""Sao lưu và khôi phục PostgreSQL (camera, vùng, cảnh báo) và SQL Server (tài khoản).

    python scripts/backup.py backup             # tạo backups/<ngày-giờ>/ và thử khôi phục nó vào cơ sở dữ liệu tạm
    python scripts/backup.py check <thư mục>    # chỉ thử khôi phục vào cơ sở dữ liệu tạm
    python scripts/backup.py restore <thư mục>  # GHI ĐÈ dữ liệu đang dùng, có hỏi lại

Bản sao KHÔNG có: ảnh và clip minh chứng, file model AI (.onnx), ảnh của bộ ảnh huấn luyện (chỉ có nhãn;
muốn giữ ảnh thì bấm Tải về trên trang bộ ảnh), file .env. Phải tự cất CAMERA_RTSP_KEY trong .env ở nơi khác:
mất khóa này thì địa chỉ camera trong bản sao không đọc lại được.
Mật khẩu cơ sở dữ liệu được đọc bên trong container, không đi qua lệnh này.
"""

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "backups"
CONTAINER = os.getenv("LV_CONTAINER_PATTERN", "lv-{}-dev")
POSTGRES, SQLSERVER = CONTAINER.format("postgres"), CONTAINER.format("sqlserver")
USERS_OF_DATA = [CONTAINER.format(name) for name in
                 ("detection-pose", "alert", "notification", "report", "camera", "model", "identity")]
SQL_DATABASE = "LVVision"
SQL_FILE = "/var/opt/mssql/data/lv-backup.bak"
CONFIRM = "KHOI PHUC"

Counts = dict[str, int]


class Problem(Exception):
    pass


def run(*command: str, stdin=None, stdout=subprocess.PIPE) -> str:
    done = subprocess.run(command, stdin=stdin or subprocess.DEVNULL, stdout=stdout, stderr=subprocess.PIPE)
    if done.returncode:
        detail = (done.stderr or b"").decode("utf-8", "replace") + (done.stdout or b"").decode("utf-8", "replace")
        raise Problem(f"Lệnh trong {next((part for part in command if part in (POSTGRES, SQLSERVER)), command[0])} bị lỗi: {detail.strip()[-600:]}")
    return (done.stdout or b"").decode("utf-8", "replace").strip()


def in_postgres(script: str, *arguments: str, **streams) -> str:
    return run("docker", "exec", *(["-i"] if streams.get("stdin") else []), POSTGRES, "sh", "-c",
               'export PGUSER="$POSTGRES_USER" LIVE="$POSTGRES_DB"; ' + script, "_", *arguments, **streams)


def postgres_query(sql: str, database: str = '"$LIVE"') -> list[str]:
    return in_postgres(f'psql -X -v ON_ERROR_STOP=1 -d {database} -Atc "$1"', sql).splitlines()


def sqlserver_query(sql: str) -> list[str]:
    return run("docker", "exec", SQLSERVER, "bash", "-c",
               '/opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b -h -1 -W -s "|" -Q "$1"',
               "_", "SET NOCOUNT ON; " + sql).splitlines()


def postgres_counts(database: str = '"$LIVE"') -> Counts:
    tables = postgres_query("SELECT quote_ident(schemaname) || '.' || quote_ident(tablename) FROM pg_tables "
                            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1", database)
    return {table: int(postgres_query(f"SELECT count(*) FROM {table}", database)[0]) for table in tables}


def sqlserver_counts(database: str = SQL_DATABASE) -> Counts:
    rows = sqlserver_query(f"SELECT s.name + '.' + t.name, SUM(p.rows) FROM [{database}].sys.tables t "
                           f"JOIN [{database}].sys.schemas s ON s.schema_id = t.schema_id "
                           f"JOIN [{database}].sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1) "
                           "GROUP BY s.name, t.name ORDER BY 1")
    return {name: int(count) for name, count in (row.rsplit("|", 1) for row in rows if "|" in row)}


def load_postgres(file: Path, database: str) -> None:
    """`database` is always a new one: the live database is only ever swapped by name."""
    in_postgres('dropdb --if-exists "$1" && createdb -T template0 "$1"', database)
    with file.open("rb") as dump:
        in_postgres('pg_restore --exit-on-error --no-owner -d "$1"', database, stdin=dump)


def send_to_sqlserver(file: Path) -> None:
    with file.open("rb") as dump:
        run("docker", "exec", "-i", SQLSERVER, "bash", "-c", 'cat > "$1"', "_", SQL_FILE, stdin=dump)


def forget_sqlserver_file() -> None:
    run("docker", "exec", SQLSERVER, "rm", "-f", SQL_FILE)


def load_sqlserver(database: str) -> None:
    files = [row.split("|")[:3] for row in sqlserver_query(f"RESTORE FILELISTONLY FROM DISK = N'{SQL_FILE}'") if "|" in row]
    moves = ", ".join(f"MOVE N'{name}' TO N'/var/opt/mssql/data/{database}.{'ldf' if kind == 'L' else f'{index}.mdf'}'"
                      for index, (name, _, kind) in enumerate(files))
    sqlserver_query(f"RESTORE DATABASE [{database}] FROM DISK = N'{SQL_FILE}' WITH CHECKSUM, {moves}")


def drop_temporary_sqlserver(database: str) -> None:
    sqlserver_query(f"IF DB_ID(N'{database}') IS NOT NULL DROP DATABASE [{database}]")
    # A restore that failed halfway leaves its files behind, and they block the next one.
    run("docker", "exec", SQLSERVER, "bash", "-c", 'rm -f /var/opt/mssql/data/"$1".*', "_", database)


def try_out(folder: Path) -> dict[str, Counts]:
    """Restore into temporary databases, count the rows, and take them away again."""
    name = "lv_restore_check"
    try:
        load_postgres(folder / "postgres.dump", name)
        found = {"postgres": postgres_counts(name)}
        send_to_sqlserver(folder / "sqlserver.bak")
        drop_temporary_sqlserver(name)
        load_sqlserver(name)
        found["sqlserver"] = sqlserver_counts(name)
        return found
    finally:
        in_postgres('dropdb --if-exists "$1"', name)
        drop_temporary_sqlserver(name)
        forget_sqlserver_file()


def live_counts() -> dict[str, Counts]:
    return {"postgres": postgres_counts(), "sqlserver": sqlserver_counts()}


def differences(found: dict[str, Counts], before: dict[str, Counts], after: dict[str, Counts]) -> list[str]:
    """The system keeps working during a backup, so a count may lie anywhere between before and after."""
    problems = []
    for database in before:
        for table in sorted(before[database].keys() | after[database].keys() | found[database].keys()):
            limits = [side[database].get(table, 0) for side in (before, after)]
            count = found[database].get(table)
            if count is None or not min(limits) <= count <= max(limits):
                problems.append(f"{database} {table}: bản sao có {count}, bản gốc có {limits[0]}")
    return problems


def backup() -> Path:
    folder = FOLDER / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    folder.mkdir(parents=True)
    before = live_counts()
    with (folder / "postgres.dump").open("wb") as file:
        in_postgres('pg_dump -Fc -d "$LIVE"', stdout=file)
    try:
        sqlserver_query(f"BACKUP DATABASE [{SQL_DATABASE}] TO DISK = N'{SQL_FILE}' WITH COPY_ONLY, INIT, CHECKSUM")
        with (folder / "sqlserver.bak").open("wb") as file:
            run("docker", "exec", SQLSERVER, "cat", SQL_FILE, stdout=file)
    finally:
        forget_sqlserver_file()
    after = live_counts()
    found = try_out(folder)
    problems = differences(found, before, after)
    if problems:
        raise Problem("Bản sao không khớp dữ liệu gốc, đừng dùng:\n  " + "\n  ".join(problems))
    (folder / "info.json").write_text(json.dumps(
        {"createdAt": datetime.now().astimezone().isoformat(timespec="seconds"), "rows": found}, indent=2), encoding="utf-8")
    return folder


def read_info(folder: Path) -> dict:
    missing = [name for name in ("info.json", "postgres.dump", "sqlserver.bak") if not (folder / name).is_file()]
    if missing:
        raise Problem(f"{folder} thiếu {', '.join(missing)}: đây không phải bản sao đầy đủ")
    return json.loads((folder / "info.json").read_text(encoding="utf-8"))


def check(folder: Path) -> dict:
    info = read_info(folder)
    problems = differences(try_out(folder), info["rows"], info["rows"])
    if problems:
        raise Problem("Bản sao bị hỏng:\n  " + "\n  ".join(problems))
    return info


def summary(rows: dict[str, Counts]) -> str:
    named = {"camera.cameras": "camera", "camera.scenarios": "vùng", "alert.alerts": "cảnh báo"}
    parts = [f"{rows['postgres'].get(table, 0)} {name}" for table, name in named.items()]
    return ", ".join([*parts, f"{sum(rows['sqlserver'].values())} dòng dữ liệu tài khoản"])


def restore(folder: Path) -> None:
    info = check(folder)
    print(f"Bản sao lúc {info['createdAt']}: {summary(info['rows'])}.\nĐang dùng: {summary(live_counts())}.")
    print("Khôi phục sẽ THAY TOÀN BỘ dữ liệu đang dùng bằng bản sao này. Trước đó lệnh tự sao lưu dữ liệu hiện tại.")
    if input(f"Gõ {CONFIRM} để tiếp tục: ").strip() != CONFIRM:
        raise Problem("Đã dừng, không thay đổi gì.")
    print("Đã sao lưu dữ liệu hiện tại vào", backup())
    running = run("docker", "ps", "--format", "{{.Names}}").splitlines()
    stopped = [name for name in USERS_OF_DATA if name in running]
    try:
        if stopped:
            run("docker", "stop", *stopped)
        load_postgres(folder / "postgres.dump", "lv_restoring")
        in_postgres('dropdb --force "$LIVE" && psql -X -v ON_ERROR_STOP=1 -d postgres '
                    '-c "ALTER DATABASE lv_restoring RENAME TO \\"$LIVE\\""')
        send_to_sqlserver(folder / "sqlserver.bak")
        sqlserver_query(f"ALTER DATABASE [{SQL_DATABASE}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                        f"RESTORE DATABASE [{SQL_DATABASE}] FROM DISK = N'{SQL_FILE}' WITH REPLACE, CHECKSUM; "
                        f"ALTER DATABASE [{SQL_DATABASE}] SET MULTI_USER")
        problems = differences(live_counts(), info["rows"], info["rows"])
        if problems:
            raise Problem("Đã khôi phục nhưng số dòng không khớp:\n  " + "\n  ".join(problems))
    finally:
        forget_sqlserver_file()
        if stopped:
            run("docker", "start", *reversed(stopped))


def main(arguments: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        match arguments:
            case ["backup"]:
                folder = backup()
                print(f"Đã sao lưu vào {folder}\n{summary(read_info(folder)['rows'])}. Đã thử khôi phục vào chỗ tạm, số dòng khớp.")
                print("Nhớ cất CAMERA_RTSP_KEY (trong file .env) ở nơi khác: thiếu nó thì không đọc lại được địa chỉ camera.")
            case ["check", folder]:
                print("Bản sao dùng được:", summary(check(Path(folder))["rows"]))
            case ["restore", folder]:
                restore(Path(folder))
                print("Đã khôi phục xong. Các dịch vụ đang khởi động lại, chờ khoảng một phút rồi mở web.")
            case _:
                print(__doc__)
                return 2
    except (Problem, FileNotFoundError, EOFError) as problem:
        print("CHƯA XONG:", "cần có người gõ xác nhận, chưa thay đổi gì." if isinstance(problem, EOFError) else problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
