"""Receiving one file with a few texts, and naming the person who sent it."""

from fastapi import HTTPException, Request

FORM_ROOM = 1024 ** 2  # for the texts sent along with a file


def name_of(user: dict) -> str:
    return str(user.get("fullName") or user.get("userName") or user["userId"])[:160]


async def read_form(request: Request, limit: int, too_large: str):
    """Called after the permission check: a declared file parameter would be received before it."""
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "Yêu cầu không cho biết dung lượng.")
    if int(length) > limit + FORM_ROOM:
        raise HTTPException(413, too_large)
    form = await request.form(max_files=1, max_fields=10)
    file = form.get("file")
    if file is None or isinstance(file, str):
        await form.close()
        raise HTTPException(422, "Chưa chọn file.")
    return form, file
