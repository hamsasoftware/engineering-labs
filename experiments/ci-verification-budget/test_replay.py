"""Regression tests on the recorded cohort and on the output guard."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import replay


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, runs = replay.load()
        cls.later = [r for r in runs if r.phase == "eval" and r.paired]
        cls.by_id = {r.record["id"]: r for r in cls.later}

    def test_no_training_leakage(self):
        _, _, runs = replay.load()
        training = [r for r in runs if r.phase == "train" and r.paired]
        self.assertEqual(len(training), 532)
        self.assertTrue(all(j.end < replay.BOUNDARY for r in training for j in r.jobs))
        self.assertEqual(len(self.later), 329)
        self.assertTrue(all(r.day >= replay.CUT and int(r.record["rank"]) > 150 for r in self.later))

    def test_concurrent_work_and_finish_time(self):
        a, b = self.by_id["48090591091"], self.by_id["49001900083"]
        self.assertEqual((a.saving(replay.MATRIX), a.gain(replay.MATRIX)), (3939, 0))
        self.assertEqual((b.saving(replay.MATRIX), b.gain(replay.MATRIX)), (4221, 58))

    def test_losing_a_diagnostic_and_losing_the_verdict(self):
        matrix = replay.diagnostics(self.later, replay.MATRIX)
        self.assertEqual((matrix["failed_jobs_removed"], matrix["any_error_removed"], matrix["lost"]),
                         (73, 34, 10))
        targeted = replay.diagnostics(self.later, {replay.TARGET})
        self.assertEqual((targeted["lost"], targeted["delayed"], targeted["median_delayed_s"]),
                         (0, 12, 207))

    def test_cancellation_counts_only_unit_work_after_cutoff(self):
        self.assertEqual(sum(r.stop(30) for r in self.later), 174247)
        self.assertTrue(all(r.stop(0) >= r.stop(30) >= r.stop(120) >= 0 for r in self.later))
        self.assertTrue(all(r.stop(30) == 0 for r in self.later if not r.failures))

    def test_protect_snapshot_and_previous_runs(self):
        with self.assertRaisesRegex(SystemExit, "Keep recorded"):
            replay.reproduce(replay.RECORDED / "another-run")
        with TemporaryDirectory() as existing:
            with self.assertRaisesRegex(SystemExit, "Refusing to reuse"):
                replay.reproduce(Path(existing))


if __name__ == "__main__":
    unittest.main()
