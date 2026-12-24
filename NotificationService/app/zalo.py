"""The Zalo Bot API (https://bot.zaloplatforms.com/docs/). Everything here goes out to Zalo; nothing comes in by itself.

The secret of the bot is part of the web address, so addresses must never reach a log or an error message.
"""

import logging
import re

import httpx

for _name in ("httpx", "httpcore"):  # both write down the full address of every request
    logging.getLogger(_name).setLevel(logging.CRITICAL)

TEXT_LIMIT = 2000
NO_ANSWER = "Không kết nối được Zalo."
# Codes: https://bot.zaloplatforms.com/docs/error-code/. The second value: trying again cannot help.
PROBLEMS = {400: ("Zalo không hiểu tin này.", True), 401: ("Mã bí mật của bot sai hoặc đã được đổi.", False),
            410: ("Zalo không còn nhận ra người này. Hãy xóa rồi ghép lại.", True),
            422: ("Zalo không cho bot nhắn người này. Hãy nhờ họ nhắn một tin bất kỳ cho bot.", False),
            423: ("Zalo từ chối nội dung tin.", True), 424: ("Zalo không nhận ảnh này.", True),
            429: ("Bot đã hết số tin của tháng này.", False)}
AWAY = {403, 500, 502, 503, 504}  # 403 is "Internal server error" in their list


class ZaloError(Exception):
    def __init__(self, message: str, *, permanent: bool = False, away: bool = False, code: int | None = None):
        super().__init__(message)
        self.permanent, self.away, self.code = permanent, away, code


class ZaloBot:
    def __init__(self, token: str, base: str = "https://bot-api.zaloplatforms.com"):
        token = token.strip()
        self.problem = None if re.fullmatch(r"[\w:.-]+", token) else "Mã bí mật của bot không đúng dạng." if token else "Chưa có bot."
        self._address = f"{base.rstrip('/')}/bot{token}/"

    @property
    def ready(self) -> bool:
        return self.problem is None

    def _call(self, method: str, data: dict, files: dict | None = None, timeout: float = 10) -> dict:
        if not self.ready:
            raise ZaloError(self.problem, away=True)
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(self._address + method, **({"data": data, "files": files} if files else {"json": data}))
            status = response.status_code
        except Exception:  # its text or traceback may hold the address
            status = None
        if status is None:
            raise ZaloError(NO_ANSWER, away=True)
        try:
            body = response.json()
        except ValueError:
            body = {}
        if isinstance(body, dict) and body.get("ok"):
            return body.get("result")
        code = body.get("error_code") if isinstance(body, dict) else None
        code = int(code) if str(code or "").isdigit() else status
        if code in AWAY:
            raise ZaloError(f"{NO_ANSWER} Mã {code}.", away=True, code=code)
        message, permanent = PROBLEMS.get(code, (f"Zalo báo lỗi {code}.", False))
        raise ZaloError(message, permanent=permanent, code=code)

    def name(self) -> str:
        found = self._call("getMe", {}) or {}  # display_name is what people see in Zalo, though the documents leave it out
        return str(found.get("display_name") or found.get("account_name") or "Bot Zalo")

    def send_text(self, chat_id: str, text: str) -> None:
        self._call("sendMessage", {"chat_id": chat_id, "text": text[:TEXT_LIMIT]})

    def send_photo(self, chat_id: str, picture: bytes) -> None:
        self._call("sendPhoto", {"chat_id": chat_id}, {"photo": ("canh-bao.jpg", picture, "image/jpeg")}, timeout=20)

    def updates(self, seconds: int) -> list[dict]:
        """What people wrote to the bot. Zalo hands over one event at a time; a list is accepted as well."""
        try:
            result = self._call("getUpdates", {"timeout": str(seconds)}, timeout=seconds + 5)
        except ZaloError as error:
            if error.code == 408:  # nobody wrote anything
                return []
            raise
        return result if isinstance(result, list) else [result] if result else []
