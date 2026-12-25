"""From adding pictures to examining a model, through web and gateway: python scripts/test_stack.py verify datasets"""

import io
import json
import time
import urllib.request
import zipfile

from PIL import Image

from small_models import yolo
from verify_models import DETAILS, MODELS, WEB, request, send, sign_in

SETS, PICTURES, RELEASES, JOBS = (f"/modelservice/{name}" for name in ("datasets", "pictures", "releases", "jobs"))
ABOUT = {"name": "Bộ ảnh thử", "classes": ["Điện thoại", "Sách"], "origin": "Ảnh giả", "license": "Không có"}
PHONE = [220, 270, 420, 370]  # where the model below says a phone is, on a picture of 640 x 640


def photo(shade: int) -> bytes:
    file = io.BytesIO()
    Image.new("RGB", (640, 640), (shade * 13 % 256, shade, 90)).save(file, "PNG")
    return file.getvalue()


def wait(dataset: str, token: str, find) -> dict:
    for _ in range(60):
        job = find(request("GET", f"{SETS}/{dataset}", token=token)[1])
        if job["state"] != "RUNNING":
            return job
        time.sleep(1)
    raise AssertionError(job)


def verify() -> None:
    admin, moderator = sign_in("admin", "Admin@123"), sign_in("mod", "Mod@123")
    for method, path in (("GET", SETS), ("POST", SETS), ("GET", f"{JOBS}/running")):
        assert request(method, path, ABOUT if method == "POST" else None)[0] == 401
        assert request(method, path, ABOUT if method == "POST" else None, moderator)[0] == 403
    status, dataset = request("POST", SETS, ABOUT, admin)
    assert status == 201, (status, dataset)
    mine, model = f"{SETS}/{dataset['id']}", None
    try:
        shades = iter(range(1, 60))
        sources = ["Phòng khách"] * 6 + ["Bếp"] * 3 + ["Sân"] * 2
        for source in sources:
            status, answer = send(f"{mine}/pictures", "a.png", photo(next(shades)), admin, source=source)
            assert status == 201 and not answer["duplicate"], (status, answer)
        assert send(f"{mine}/pictures", "a.png", photo(1), admin, source="Bếp")[1] == {"duplicate": True}
        assert send(f"{mine}/pictures", "a.png", b"no picture", admin, source="Bếp")[0] == 422
        assert send(f"{mine}/pictures", "a.png", photo(50), moderator, source="Bếp")[0] == 403

        status, model = send(MODELS, "a.onnx", yolo([[32, 32, 20, 10, .9, .1]], marker=dataset["id"]), admin, **{**DETAILS, "purpose": dataset["id"]})
        assert status == 201, (status, model)
        order = {"modelId": model["id"], "mapping": {"phone": 0}, "confidence": .25}
        assert request("POST", f"{mine}/label", order, admin)[0] == 202
        job = wait(dataset["id"], admin, lambda now: now["labelling"])
        assert (job["state"], job["done"]) == ("DONE", len(sources)), job

        shots = request("GET", f"{mine}/pictures", token=admin)[1]["items"]
        assert [shot["boxes"][0]["box"] for shot in shots] == [PHONE] * len(sources), shots
        status, small = request("GET", f"{PICTURES}/{shots[0]['id']}/file?small=true", token=admin)
        assert status == 200 and small[:2] == b"\xff\xd8", (status, small)
        assert request("GET", f"{PICTURES}/{shots[0]['id']}/file", token=moderator)[0] == 403
        for shot in shots:
            review = {"revision": shot["revision"], "state": "APPROVED", "boxes": shot["boxes"]}
            assert request("POST", f"{PICTURES}/{shot['id']}", review, admin)[0] == 200
        assert request("POST", f"{PICTURES}/{shots[0]['id']}", review, admin)[0] == 409  # an old revision

        status, release = request("POST", f"{mine}/releases", token=admin)
        assert status == 201 and [release["parts"][part]["pictures"] for part in ("LEARN", "CHECK", "EXAM")] == [6, 3, 2], (status, release)
        path = request("POST", f"{RELEASES}/{release['id']}/download", token=admin)[1]["path"]
        with urllib.request.urlopen(WEB + path, timeout=60) as answer:
            archive = zipfile.ZipFile(io.BytesIO(answer.read()))
        assert archive.testzip() is None and len(archive.namelist()) == 3 + 2 * len(sources), archive.namelist()
        assert json.loads(archive.read("about.json"))["release"] == 1
        assert request("GET", path)[0] == 404  # an address works once

        assert request("POST", f"{RELEASES}/{release['id']}/exams", order, admin)[0] == 202
        exam = wait(dataset["id"], admin, lambda now: now["exams"][0])
        assert exam["state"] == "DONE" and (exam["result"]["foundPercent"], exam["result"]["rightPercent"]) == (100, 100), exam
        shown = next(item for item in request("GET", MODELS, token=admin)[1]["items"] if item["id"] == model["id"])
        assert shown["exam"]["foundPercent"] == 100 and shown["foundPercent"] is None, shown
        print("Datasets PASS: rights, add, duplicates, AI boxes, review, release, download, exam")
    finally:
        assert request("DELETE", mine, token=admin)[0] == 204
        if model:
            request("DELETE", f"{MODELS}/{model['id']}", token=admin)


if __name__ == "__main__":
    verify()
