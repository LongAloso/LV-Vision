"""Turn per-frame judgements into episodes: one person, one zone, one report.

Each frame a rule says True (breaking it), False or None (cannot tell). None never counts for
or against, so a person briefly hidden behind a trolley stays in the same episode.
"""

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import uuid4

from app.domain.tracker import Box, iou


SAME_PLACE_IOU = 0.3
MIN_CLEAR_FRAMES = 5
MIN_CLEAR_SHARE = 0.3
MIN_WATCHED_SHARE = 0.8
RETRY_SECONDS = 5.0


@dataclass(frozen=True)
class Observation:
    track_id: int | None
    bbox: Box
    active: bool | None


@dataclass(frozen=True)
class EpisodeReport:
    episode_id: str
    track_id: int
    dwell_seconds: float
    repeat: int  # 0 for the first report, then 1, 2... for reminders


@dataclass
class _Episode:
    track_id: int
    bbox: Box
    started_at: float
    seen_at: float
    id: str = field(default_factory=lambda: f"ep-{uuid4().hex[:12]}")
    # (time, what the rule said)
    recent: deque[tuple[float, bool | None]] = field(default_factory=deque)
    inactive_since: float | None = None
    reports: int = 0
    next_report_at: float = 0.0


class Episodes:
    """Episodes of one zone. `now` is the time the frame was read, in seconds."""

    def __init__(self, confirm_seconds: float = 10, active_share: float = 0.7,
                 repeat_seconds: float = 600, end_seconds: float = 5,
                 rejoin_seconds: float = 30) -> None:
        self.confirm_seconds = confirm_seconds
        self.active_share = active_share
        self.repeat_seconds = repeat_seconds
        self.end_seconds = end_seconds
        self.rejoin_seconds = rejoin_seconds
        self._episodes: dict[int, _Episode] = {}

    def __len__(self) -> int:
        return len(self._episodes)

    def update(self, observations: Sequence[Observation], now: float) -> list[EpisodeReport]:
        """Return reports to send now. Each must be answered by mark_reported or mark_failed."""
        self._episodes = {key: episode for key, episode in self._episodes.items()
                          if now - episode.seen_at <= self.rejoin_seconds}
        visible = {item.track_id for item in observations}
        due: list[EpisodeReport] = []
        for item in observations:
            if item.track_id is None:
                continue
            episode = self._episodes.get(item.track_id)
            if episode is None:
                if not item.active:
                    continue
                episode = self._rejoin(item, visible) or _Episode(item.track_id, item.bbox, now, now)
                self._episodes[item.track_id] = episode
            episode.bbox, episode.seen_at = item.bbox, now
            self._remember(episode, item.active, now)
            if self._ended(episode, item.active, now):
                del self._episodes[item.track_id]
            elif item.active and now >= episode.next_report_at and (episode.reports or self._confirmed(episode, now)):
                due.append(EpisodeReport(episode.id, item.track_id, now - episode.started_at, episode.reports))
        return due

    def mark_reported(self, episode_id: str, now: float) -> None:
        for episode in self._episodes.values():
            if episode.id == episode_id:
                episode.reports += 1
                episode.next_report_at = now + self.repeat_seconds

    def mark_failed(self, episode_id: str, now: float) -> None:
        for episode in self._episodes.values():
            if episode.id == episode_id:
                episode.next_report_at = now + RETRY_SECONDS

    def _rejoin(self, item: Observation, visible: set[int | None]) -> _Episode | None:
        """The tracker lost someone and gave them a new number in the same place."""
        lost = [episode for episode in self._episodes.values() if episode.track_id not in visible]
        best = max(lost, key=lambda episode: iou(episode.bbox, item.bbox), default=None)
        if best is None or iou(best.bbox, item.bbox) < SAME_PLACE_IOU:
            return None
        del self._episodes[best.track_id]
        best.track_id = item.track_id
        return best

    def _remember(self, episode: _Episode, active: bool | None, now: float) -> None:
        episode.recent.append((now, active))
        while now - episode.recent[0][0] > self.confirm_seconds:
            episode.recent.popleft()

    def _ended(self, episode: _Episode, active: bool | None, now: float) -> bool:
        if active:
            episode.inactive_since = None
        elif active is False:
            if episode.inactive_since is None:
                episode.inactive_since = now
            return now - episode.inactive_since >= self.end_seconds
        return False

    def _confirmed(self, episode: _Episode, now: float) -> bool:
        # Tolerate float rounding of frame times such as 1010.0 - 1000.0.
        if now - episode.started_at < self.confirm_seconds - 1e-6:
            return False
        if now - episode.recent[0][0] < MIN_WATCHED_SHARE * self.confirm_seconds:
            return False  # just came back; the time away is not evidence
        clear = [active for _, active in episode.recent if active is not None]
        return (len(clear) >= max(MIN_CLEAR_FRAMES, MIN_CLEAR_SHARE * len(episode.recent))
                and sum(clear) >= self.active_share * len(clear))
