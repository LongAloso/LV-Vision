"""Find out why a camera cannot be opened. OpenCV only says that it failed."""

import re
import subprocess


WRONG_CREDENTIALS = "wrong_credentials"
WRONG_PATH = "wrong_path"
UNREACHABLE = "unreachable"
UNKNOWN = "unknown"

PROBE_SECONDS = 6
_SIGNS = (
    (WRONG_CREDENTIALS, r"\b40[13] ?(Unauthorized|Forbidden)"),
    (WRONG_PATH, r"\b404 ?Not Found"),
    (UNREACHABLE, r"Connection refused|No route to host|timed out|Network is unreachable"
                  r"|Failed to resolve|Host is unreachable"),
)


def camera_problem(url: str) -> str | None:
    """Try once and return the reason, or None when the camera answers with video.

    The reason is safe to show; FFmpeg's own text is not, because it repeats the password.
    """
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-timeout", str(PROBE_SECONDS * 1_000_000),
             # The camera's first answer names the codec; without these FFmpeg watches video for 3 s.
             "-analyzeduration", "1", "-probesize", "32",
             "-select_streams", "v", "-show_entries", "stream=codec_name", "-of", "csv=p=0", url],
            capture_output=True, timeout=PROBE_SECONDS * 2, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return UNREACHABLE
    except OSError:
        return UNKNOWN
    if result.returncode == 0 and result.stdout.strip():
        return None
    message = result.stderr.decode(errors="replace").replace(url, "")
    return next((reason for reason, sign in _SIGNS if re.search(sign, message)), UNKNOWN)
