"""The bell is available to users who may read alerts."""

import hmac
import os

import httpx
import jwt
from fastapi import Depends, Header, HTTPException


READ, MANAGE = {"Alert.Read", "Alert.Manage"}, {"Alert.Manage"}


def bearer(authorization: str | None = Header(None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Thiếu Bearer token")
    return authorization[7:]


async def authorize(token: str, needed: set[str] = READ) -> dict:
    try:
        claims = jwt.decode(token, os.environ["JWT_KEY"], algorithms=["HS256"],
                            issuer=os.environ["JWT_ISSUER"], audience=os.environ["JWT_AUDIENCE"],
                            options={"require": ["uid", "exp", "nbf"]}, leeway=60)
    except (jwt.PyJWTError, KeyError) as exc:
        raise HTTPException(401, "JWT không hợp lệ") from exc
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(os.environ["IDENTITY_URL"].rstrip("/") + "/api/auth/me",
                                        headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        raise HTTPException(503, "IdentityService chưa sẵn sàng") from exc
    if response.status_code != 200:
        raise HTTPException(401, "Phiên đăng nhập không còn hợp lệ")
    user = response.json()
    if user.get("userId") != claims["uid"] or not user.get("isActive", False):
        raise HTTPException(401, "Người dùng không còn hoạt động")
    if not set(user.get("permissions", [])) & needed:
        raise HTTPException(403, f"Thiếu quyền {min(needed, key=len)}")
    return user


async def current_user(token: str = Depends(bearer)) -> dict:
    return await authorize(token)


def internal_key(x_internal_key: str | None = Header(None)) -> None:
    expected = os.getenv("INTERNAL_API_KEY", "")
    if not expected or not x_internal_key or not hmac.compare_digest(expected.encode(), x_internal_key.encode()):
        raise HTTPException(401, "Khóa nội bộ không hợp lệ")


async def manage_user(token: str = Depends(bearer)) -> dict:
    """Phones receive what the cameras see, so reading alerts is not enough to add one."""
    return await authorize(token, MANAGE)
