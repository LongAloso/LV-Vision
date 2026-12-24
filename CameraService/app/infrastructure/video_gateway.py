"""Optional: let one program (MediaMTX) hold the only connection to a camera and pass its video on.

Off unless VIDEO_GATEWAY_URL is set, and then only for the cameras named in VIDEO_GATEWAY_CAMERAS.
"""

import logging
from urllib.parse import quote

import httpx

from app.core.config import settings

LOG = logging.getLogger(__name__)


class VideoGateway:
    def __init__(self, api_url: str, rtsp_url: str, admin_password: str, view_password: str, cameras: str,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.rtsp_url, self.view_password = rtsp_url.rstrip("/"), view_password
        self.cameras = {name.strip() for name in cameras.split(",") if name.strip()} if api_url else set()
        self.http = httpx.Client(base_url=f"{api_url.rstrip('/')}/v3/config/paths/", timeout=2,
                                 auth=("admin", admin_password), transport=transport)

    def addresses(self, camera_id: str, direct_url: str) -> dict[str, str]:
        """Where to watch the camera. Called every few seconds, so a restarted gateway is set up again.

        `probeUrl` is the camera itself: only it can say that the password is wrong, and asking first
        keeps the gateway from repeating a wrong password until the camera locks itself.
        """
        if not self.cameras & {camera_id, "all"}:
            return {"rtspUrl": direct_url}
        try:
            self._set_up(camera_id, direct_url)
        except httpx.HTTPError as error:
            LOG.warning("Video gateway cannot serve camera %s (%s); using the camera directly",
                        camera_id, type(error).__name__)
            return {"rtspUrl": direct_url}
        return {"rtspUrl": self.rtsp_url.replace("://", f"://viewer:{quote(self.view_password, safe='')}@", 1)
                + f"/{camera_id}", "probeUrl": direct_url}

    def _set_up(self, camera_id: str, source: str) -> None:
        # On demand: a camera nobody watches is not connected to at all.
        wanted = {"source": source, "sourceOnDemand": True}
        known = self.http.get(f"get/{camera_id}")
        if known.status_code == 404:
            self.http.post(f"add/{camera_id}", json=wanted).raise_for_status()
            return
        current = known.raise_for_status().json()
        if any(current.get(key) != value for key, value in wanted.items()):
            self.http.patch(f"patch/{camera_id}", json=wanted).raise_for_status()

    def forget(self, camera_id: str) -> None:
        if not self.cameras & {camera_id, "all"}:
            return
        try:
            response = self.http.delete(f"delete/{camera_id}")
            if response.status_code != 404:
                response.raise_for_status()
        except httpx.HTTPError as error:
            LOG.warning("Video gateway still knows deleted camera %s (%s)", camera_id, type(error).__name__)


gateway = VideoGateway(settings.video_gateway_url, settings.video_gateway_rtsp_url, settings.video_gateway_admin_password,
                       settings.video_gateway_view_password, settings.video_gateway_cameras)
