import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.episode import Observation, SittingEpisodes  # noqa: E402


BOX = [100, 100, 60, 120]
FPS = 5


def seen(posture="SITTING", in_zone=True, track_id=1, bbox=None) -> Observation:
    return Observation(track_id=track_id, bbox=bbox or BOX, posture=posture, in_zone=in_zone)


def play(episodes: SittingEpisodes, start: float, seconds: float, observe) -> list:
    """Feed frames at 5 fps, confirming every report as delivered."""
    reports = []
    for index in range(round(seconds * FPS)):
        now = start + index / FPS
        observed = observe(index)
        for report in episodes.update(observed if isinstance(observed, list) else [observed], now):
            episodes.mark_reported(report.episode_id, now)
            reports.append((round(now - start, 1), report))
    return reports


class EpisodeTests(unittest.TestCase):
    def test_nine_minutes_sitting_is_one_report(self):
        reports = play(SittingEpisodes(), 1000, 9 * 60, lambda _: seen())
        self.assertEqual([10.0], [when for when, _ in reports])
        self.assertAlmostEqual(10.0, reports[0][1].dwell_seconds, places=3)
        self.assertEqual(0, reports[0][1].repeat)

    def test_twenty_one_minutes_sitting_is_three_reports_of_one_episode(self):
        reports = play(SittingEpisodes(), 0, 21 * 60, lambda _: seen())
        self.assertEqual([10.0, 610.0, 1210.0], [when for when, _ in reports])
        self.assertEqual([0, 1, 2], [report.repeat for _, report in reports])
        self.assertEqual(1, len({report.episode_id for _, report in reports}))

    def test_single_wrong_frame_reports_nothing(self):
        reports = play(SittingEpisodes(), 0, 60, lambda i: seen("SITTING" if i == 50 else "OTHER"))
        self.assertEqual([], reports)

    def test_one_sitting_frame_then_unknown_reports_nothing(self):
        reports = play(SittingEpisodes(), 0, 60, lambda i: seen("SITTING" if i in (0, 299) else "UNKNOWN"))
        self.assertEqual([], reports)

    def test_short_sit_reports_nothing(self):
        reports = play(SittingEpisodes(), 0, 30, lambda i: seen("SITTING" if i < 8 * FPS else "OTHER"))
        self.assertEqual([], reports)

    def test_flickering_posture_still_reports_once(self):
        # One frame in five is misread as not sitting.
        reports = play(SittingEpisodes(), 0, 300, lambda i: seen("OTHER" if i % 5 == 2 else "SITTING"))
        self.assertEqual(1, len(reports))

    def test_mostly_not_sitting_reports_nothing(self):
        reports = play(SittingEpisodes(), 0, 120, lambda i: seen("SITTING" if i % 2 else "OTHER"))
        self.assertEqual([], reports)

    def test_sitting_outside_zone_reports_nothing(self):
        self.assertEqual([], play(SittingEpisodes(), 0, 60, lambda _: seen(in_zone=False)))

    def test_standing_up_then_sitting_again_is_a_new_episode(self):
        episodes = SittingEpisodes()
        first = play(episodes, 0, 20, lambda _: seen())
        play(episodes, 20, 6, lambda _: seen("OTHER"))
        second = play(episodes, 26, 20, lambda _: seen())
        self.assertEqual((1, 1), (len(first), len(second)))
        self.assertNotEqual(first[0][1].episode_id, second[0][1].episode_id)

    def test_hidden_joints_do_not_end_the_episode(self):
        episodes = SittingEpisodes()
        self.assertEqual(1, len(play(episodes, 0, 20, lambda _: seen())))
        self.assertEqual([], play(episodes, 20, 60, lambda _: seen("UNKNOWN")))
        self.assertEqual([], play(episodes, 80, 20, lambda _: seen()))

    def test_new_track_id_in_the_same_place_continues_the_episode(self):
        episodes = SittingEpisodes()
        self.assertEqual(1, len(play(episodes, 0, 20, lambda _: seen(track_id=1))))
        play(episodes, 20, 10, lambda _: [])
        moved = [106, 98, 60, 120]
        self.assertEqual([], play(episodes, 30, 60, lambda _: seen(track_id=7, bbox=moved)))

    def test_time_away_does_not_count_as_sitting(self):
        episodes = SittingEpisodes()
        play(episodes, 0, 1, lambda _: seen(track_id=1))
        play(episodes, 1, 24, lambda _: [])
        self.assertEqual([], play(episodes, 25, 7, lambda _: seen(track_id=2)))

    def test_new_person_elsewhere_or_much_later_is_a_new_episode(self):
        for gap, box in ((10, [600, 100, 60, 120]), (40, BOX)):
            with self.subTest(gap=gap):
                episodes = SittingEpisodes()
                play(episodes, 0, 20, lambda _: seen(track_id=1))
                play(episodes, 20, gap, lambda _: [])
                self.assertEqual(1, len(play(episodes, 20 + gap, 20, lambda _: seen(track_id=7, bbox=box))))

    def test_neighbour_does_not_take_over_a_visible_persons_episode(self):
        episodes = SittingEpisodes()
        self.assertEqual(1, len(play(episodes, 0, 20, lambda _: seen(track_id=1))))
        both = [seen(track_id=1), seen(track_id=2, bbox=[120, 100, 60, 120])]
        reports = play(episodes, 20, 60, lambda _: both)
        self.assertEqual([2], [report.track_id for _, report in reports])

    def test_undelivered_report_is_retried_not_lost(self):
        episodes = SittingEpisodes()
        attempts = []
        for index in range(30 * FPS):
            now = index / FPS
            for report in episodes.update([seen()], now):
                attempts.append(now)
                if len(attempts) < 3:
                    episodes.mark_failed(report.episode_id, now)
                else:
                    episodes.mark_reported(report.episode_id, now)
        self.assertEqual([10.0, 15.0, 20.0], attempts)

    def test_untracked_person_is_ignored(self):
        self.assertEqual([], play(SittingEpisodes(), 0, 60, lambda _: seen(track_id=None)))

    def test_forgotten_people_do_not_pile_up(self):
        episodes = SittingEpisodes()
        for person in range(200):
            play(episodes, person * 40, 1, lambda _: seen(track_id=person))
        self.assertLess(len(episodes), 3)


if __name__ == "__main__":
    unittest.main()
