"""Turn a picture from outside into a plain JPEG. Started as its own process by app.pictures:

    python -m app.picture SOURCE TARGET SMALL_TARGET
    python -m app.picture many FOLDER FIRST COUNT      (one line of answer per picture: FOLDER/<n>.raw, .large and .small)
"""

import json
import shutil
import sys

from PIL import Image, ImageOps

MEMORY_BYTES = 2 * 1024 ** 3
CPU_SECONDS = 30
MAX_PIXELS = 50_000_000
MAX_SIDE, SMALL_SIDE, MIN_SIDE = 1920, 320, 32
PART_OF_PICTURE = {b"\0", *(bytes([mark]) for mark in range(0xD0, 0xD8))}


def is_plain(content: bytes) -> bool:
    """A JPEG with nothing in it but the picture, such as those written here. Others may tell where they were taken."""
    at = 2
    while content[:2] == b"\xff\xd8" and at + 4 <= len(content) and content[at] == 0xFF:
        marker, size = content[at + 1], int.from_bytes(content[at + 2:at + 4], "big")
        if marker == 0xDA:
            # The picture itself. In it 0xFF is followed by 0 or by a restart mark, until the end of the file.
            at = content.find(b"\xff", at + 2 + size)
            while at >= 0 and content[at + 1:at + 2] in PART_OF_PICTURE:
                at = content.find(b"\xff", at + 2)
            return at >= 0 and content[at:] == b"\xff\xd9"
        if marker not in (0xDB, 0xC0, 0xC4, 0xDD) and not (marker == 0xE0 and size == 16 and content[at + 4:at + 9] == b"JFIF\0"):
            return False
        at += 2 + size
    return False


def convert(source: str, target: str, small: str) -> dict:
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                return {"refused": "Ảnh quá lớn. Hãy dùng ảnh dưới 50 triệu điểm."}
            if min(opened.size) < MIN_SIDE:
                return {"refused": "Ảnh quá nhỏ. Mỗi cạnh phải từ 32 điểm."}
            original = opened.size
            # As people see it: phones store the turn beside the picture.
            seen = ImageOps.exif_transpose(opened).convert("RGB")
    except Exception:
        return {"refused": "Không đọc được ảnh. Hãy dùng ảnh JPG, PNG hoặc WebP."}
    seen.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    # Onto an empty picture: where it was taken, comments and the like stay behind.
    plain = Image.new("RGB", seen.size)
    plain.paste(seen)
    with open(source, "rb") as file:
        as_it_is = max(plain.size) == max(original) and is_plain(file.read())
    if as_it_is:  # writing it again would only make it worse, and no longer the same picture
        shutil.copyfile(source, target)
    else:
        plain.save(target, "JPEG", quality=92)
    width, height = plain.size
    plain.thumbnail((SMALL_SIDE, SMALL_SIDE))
    plain.save(small, "JPEG", quality=80)
    return {"width": width, "height": height}


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        seconds = CPU_SECONDS + (2 * int(sys.argv[4]) if sys.argv[1] == "many" else 0)
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    if sys.argv[1] == "many":
        for number in range(int(sys.argv[3]), int(sys.argv[3]) + int(sys.argv[4])):
            print(json.dumps(convert(*(f"{sys.argv[2]}/{number}.{kind}" for kind in ("raw", "large", "small")))), flush=True)
    else:
        print(json.dumps(convert(*sys.argv[1:4])))
