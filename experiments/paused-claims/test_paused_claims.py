"""Quick regression tests using the actual graph and SQLite checkpointer."""
import runpy
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

lab = runpy.run_path(str(Path(__file__).with_name("paused-claims.py")))


class PausedClaims(unittest.TestCase):
    def test_unrecognised_basis_stops_calculation(self):
        for label in ("", "unknown"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                lab["outstanding"](120000, 25000, label)

    def test_upgrade_and_rollback(self):
        # Expected proposals in pence for the three cross-release policies.
        waits = {
            (1, "before"): (95000, 70000, 95000),
            (1, "after"): (120000, 95000, 95000),
            (2, "before"): (95000, 120000, 95000),
            (2, "after"): (70000, 95000, 95000),
        }
        for (start, pause), outcomes in waits.items():
            for policy, expected in zip(("crossed", "entry", "tagged"), outcomes):
                with self.subTest(start=start, pause=pause, policy=policy):
                    self.check_wait(start, pause, policy, expected)

    def check_wait(self, start, pause, policy, expected):
        config = {"configurable": {"thread_id": "C0404"}}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.db"
            with closing(lab["connect"](db)) as conn:
                saver = lab["SqliteSaver"](conn)
                old = lab["graph"](start, "same", saver)
                initial = dict(case="C0404", entry_release=start, pause=pause)
                saved = old.invoke(initial, config=config)
                self.assertEqual(len(saved["__interrupt__"]), 1)
                self.assertEqual("amount" in saved, pause == "after")
            with closing(lab["connect"](db)) as conn:
                saver = lab["SqliteSaver"](conn)
                new = lab["graph"](3 - start, policy, saver)
                result = new.invoke(lab["Command"](resume=True), config=config)
                self.assertFalse(result.get("__interrupt__"))
                self.assertEqual(result["proposal"], expected)


if __name__ == "__main__":
    unittest.main()
