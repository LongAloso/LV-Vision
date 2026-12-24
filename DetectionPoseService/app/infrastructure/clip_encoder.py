"""Write JPEG frames as an H.264 MP4, the format every current browser can play."""

import subprocess
from pathlib import Path


def encode_clip(frames: list[bytes], fps: float, destination: Path) -> None:
    """Raise if FFmpeg fails; never leave a partial file at `destination`."""
    partial = destination.with_suffix(".part")
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", f"{fps:.3f}", "-i", "-",
             # yuv420p needs even sizes; JPEG's full colour range becomes the video one.
             "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2:out_range=tv,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-threads", "2",
             "-movflags", "+faststart", "-f", "mp4", str(partial)],
            input=b"".join(frames), capture_output=True, timeout=60)
        if result.returncode:
            raise RuntimeError(f"FFmpeg failed: {result.stderr.decode(errors='replace')[-500:]}")
        partial.replace(destination)
    finally:
        partial.unlink(missing_ok=True)
