"""A real training on the graphics card, through web and gateway: python scripts/test_stack.py verify training

Paused once and cut off once in the middle of a round. Takes a few minutes; without an NVIDIA card it says so and does nothing.
"""

import io
import json
import os
import random
import subprocess
import time

from PIL import Image, ImageDraw

from verify_datasets import ABOUT, RELEASES, SETS
from verify_models import MODELS, WEB, request, send, sign_in

TRAININGS = "/modelservice/trainings"
WORKER = "lv-training-test"
COMPOSE = ["docker", "compose", "-f", "docker-compose.dev.yml", "-f", "docker-compose.test.yml", "--profile", "train"]
PICTURES, ROUNDS = {"LEARN": 192, "CHECK": 24, "EXAM": 24}, 8


def shot(chance: random.Random) -> tuple[bytes, list]:
    """Black phones and white books on a coloured wall: easy enough to be learned in a minute."""
    image = Image.new("RGB", (416, 416), tuple(chance.randrange(70, 190) for _ in range(3)))
    draw, labels = ImageDraw.Draw(image), []
    for kind in (0, 1):
        for _ in range(chance.randrange(0, 3)):
            wide, high = ((40, 80) if kind == 0 else (100, 70))
            x, y = chance.randrange(0, 416 - wide), chance.randrange(0, 416 - high)
            draw.rectangle((x, y, x + wide, y + high), fill=(10, 10, 10) if kind == 0 else (250, 250, 250))
            labels.append([kind, (x + wide / 2) / 416, (y + high / 2) / 416, wide / 416, high / 416])
    file = io.BytesIO()
    image.save(file, "JPEG")
    return file.getvalue(), labels


def bring(dataset: str, token: str) -> None:
    chance, shots = random.Random(1), []
    for part, count in PICTURES.items():
        shots += [(*shot(chance), part) for _ in range(count)]
    for start in range(0, len(shots), 40):
        group = shots[start:start + 40]
        about = json.dumps([{"size": len(content), "source": f"Nơi {part}", "part": part, "sure": True, "labels": labels} for content, labels, part in group])
        status, answer = send(f"{SETS}/{dataset}/import", "group", about.encode() + b"\n" + b"".join(item[0] for item in group), token)
        assert (status, answer["added"]) == (200, len(group)), (status, answer)


def until(token: str, true, seconds: int = 240) -> dict:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        listed = request("GET", TRAININGS, token=token)[1]
        item = listed["items"][0]
        if true(item, listed["worker"]):
            return item
        assert item["state"] != "FAILED", item
        time.sleep(.5)
    raise AssertionError(item)


def verify() -> None:
    assert os.environ.get("COMPOSE_PROJECT_NAME") == "lv-test", "only through scripts/test_stack.py"
    if subprocess.run(["docker", "run", "--rm", "--pull", "never", "--gpus", "all", "--entrypoint", "nvidia-smi", "lv-vision-training-worker"],
                      capture_output=True).returncode:
        print("Training SKIPPED: this computer has no NVIDIA card, or the image lv-vision-training-worker is not built")
        return
    admin, moderator = sign_in("admin", "Admin@123"), sign_in("mod", "Mod@123")
    assert request("GET", TRAININGS)[0] == 401 and request("GET", TRAININGS, token=moderator)[0] == 403
    # What the training computer uses cannot be reached from outside, not even with the key.
    for path in ("/modelservice/internal/trainings/turn", "/modelservice/../internal/trainings/turn", "/internal/trainings/turn"):
        status, answer = request("POST", path, {"step": "IDLE"}, admin)
        assert status in (400, 404, 405) and "do" not in str(answer)[:20], (path, status, answer)
    dataset = request("POST", SETS, ABOUT, admin)[1]["id"]
    model = None
    try:
        bring(dataset, admin)
        status, release = request("POST", f"{SETS}/{dataset}/releases", token=admin)
        assert status == 201 and [release["parts"][part]["pictures"] for part in PICTURES] == list(PICTURES.values()), (status, release)
        order = {"releaseId": release["id"], "purpose": f"Thử {dataset}", "size": 416, "rounds": ROUNDS}
        assert request("POST", TRAININGS, order, moderator)[0] == 403
        status, item = request("POST", TRAININGS, order, admin)
        assert status == 201 and item["state"] == "WAITING", (status, item)
        mine = f"{TRAININGS}/{item['id']}"
        assert request("POST", TRAININGS, order, admin)[0] == 409
        subprocess.run([*COMPOSE, "up", "-d", "--no-deps", "--no-build", "training-worker"], check=True, capture_output=True)

        until(admin, lambda now, _: now["step"] == "LEARNING" and now["share"] > 0)
        assert request("POST", f"{mine}/pause", token=admin)[1]["pausing"]
        paused = until(admin, lambda now, _: now["state"] == "PAUSED")
        assert len(paused["rounds"]) >= 1, paused
        request("POST", f"{mine}/resume", token=admin)
        before = until(admin, lambda now, _: len(now["rounds"]) >= 4 and now["share"] > .2)
        subprocess.run(["docker", "kill", WORKER], check=True, capture_output=True)
        subprocess.run(["docker", "start", WORKER], check=True, capture_output=True)
        after = until(admin, lambda now, _: len(now["rounds"]) > len(before["rounds"]))
        kept = len(before["rounds"])
        assert after["rounds"][:kept] == before["rounds"], (before, after)
        # The library's own way of saving makes this 0.
        best = max(item["score"] for item in before["rounds"])
        assert after["rounds"][kept]["score"] > best / 2 > 0, after["rounds"]

        done = until(admin, lambda now, _: now["state"] == "DONE")
        assert done["problem"] is None and done["exam"]["foundPercent"] > 50 and done["exam"]["rightPercent"] > 50, done
        assert [source["name"] for source in done["exam"]["sources"]] == ["Nơi EXAM"], done["exam"]
        model = next(entry for entry in request("GET", MODELS, token=admin)[1]["items"] if entry["id"] == done["modelId"])
        assert (model["state"], model["classes"], model["width"]) == ("WAITING", ABOUT["classes"], 416), model
        time.sleep(7)
        left = subprocess.run(["docker", "exec", WORKER, "ls", "/data/training"], capture_output=True, text=True, check=True).stdout
        assert not left.strip(), left  # no copy of the pictures stays behind
        print(f"Training PASS: rounds {[item['score'] for item in done['rounds']]}, found {done['exam']['foundPercent']}%, "
              f"right {done['exam']['rightPercent']}% from {done['exam']['confidence']}")
    finally:
        now = request("GET", TRAININGS, token=admin)[1]["items"]
        if now and now[0]["state"] in ("WAITING", "RUNNING", "PAUSED", "EXAMINING"):
            request("POST", f"{TRAININGS}/{now[0]['id']}/stop", token=admin)
        subprocess.run([*COMPOSE, "rm", "-sf", "training-worker"], capture_output=True)
        assert request("DELETE", f"{SETS}/{dataset}", token=admin)[0] == 204
        if model:
            request("DELETE", f"{MODELS}/{model['id']}", token=admin)


if __name__ == "__main__":
    verify()
