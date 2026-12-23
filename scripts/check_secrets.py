"""Block commits that contain credentials.

Usage:
  python scripts/check_secrets.py --staged   # lines added in the staged diff (pre-commit hook)
  python scripts/check_secrets.py --all      # every file git would publish (tracked + untracked, not ignored)

Values that are clearly placeholders (CHANGE_ME, development-only, ${VAR}, ...) are allowed.
A line can be allowed explicitly by adding the comment marker  secret-scan:allow
"""

import argparse
import ipaddress
import re
import subprocess
import sys

PLACEHOLDER = re.compile(
    r"(?i)change_?me|development-only|dev-only|example|\btest[-_]|your_|placeholder|\$\{|<[a-z_-]+>|\*{3}|xxx")
RULES = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("password in connection string", re.compile(r"(?i)\b(?:password|pwd)=([^;\"'\s]{4,})")),
    ("credential assignment", re.compile(
        r"(?i)[\"']?[\w.-]*(?:password|passwd|pwd|secret|key|token)"
        r"[\"']?\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']")),
]
PUBLIC_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SKIP_FILE = re.compile(r"(?i)\.(png|jpe?g|gif|ico|svg|woff2?|ttf|eot|pt|onnx|mp4|pptx|docx|xlsx|pdf)$|package-lock\.json$")
ALLOW = "secret-scan:allow"
# Documented Development seed passwords (DataSeederHostedService); users must change them on first login.
DEV_DEFAULTS = {"Admin@123", "Mod@123"}
# Lowercase names without digits (Redis keys, storage keys) and code paths (camera.id) are not secrets.
NOT_A_SECRET = re.compile(r"^(?:[a-z]+(?:[-_:.][a-z]+)*|[A-Za-z_$][\w$]*(?:\.[\w$]+)+)$")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def findings_in_line(line: str) -> list[str]:
    if ALLOW in line:
        return []
    found = []
    for name, pattern in RULES:
        for match in pattern.finditer(line):
            value = match.group(1) if match.groups() else match.group(0)
            if PLACEHOLDER.search(value) or value in DEV_DEFAULTS or NOT_A_SECRET.match(value):
                continue
            if match.start() > 0 and line[match.start() - 1] in ":@":
                continue  # Vue binding such as :key="camera.id"
            found.append(name)
    for ip_match in PUBLIC_IP.finditer(line):
        raw = ip_match.group(0)
        if line[:ip_match.start()].rstrip().endswith(("==", ">=", "<=", "~=", "v")):
            continue  # a version number such as opencv-python==4.11.0.86
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if address.is_global:
            found.append(f"public IP {raw}")
    return found


def staged_lines():
    current = None
    for line in git("diff", "--cached", "-U0", "--no-color").splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and current and not SKIP_FILE.search(current):
            yield current, line[1:]


def all_lines():
    for path in git("ls-files", "-co", "--exclude-standard").splitlines():
        if SKIP_FILE.search(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for number, line in enumerate(handle, 1):
                    yield f"{path}:{number}", line
        except (FileNotFoundError, IsADirectoryError):
            continue


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--all", action="store_true")
    args = parser.parse_args()
    problems = [(where, kind) for where, line in (staged_lines() if args.staged else all_lines())
                for kind in findings_in_line(line)]
    for where, kind in problems:
        # Print the location and the kind only, never the secret itself.
        print(f"{where}: {kind}")
    if problems:
        print(f"\n{len(problems)} possible secret(s). Move them to .env / appsettings.Development.json, "
              f"or mark a false positive with '{ALLOW}'.", file=sys.stderr)
        return 1
    print("No secrets found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
