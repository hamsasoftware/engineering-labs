"""Independent checks on the recorded CSV. Run with Python 3.11 or later."""
import csv
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict
from itertools import product


def verify(folder):
    expected_grid = set(product(("same", "crossed", "entry", "tagged"), (1, 2),
                                ("before", "after"), range(80_000, 330_000, 500),
                                (0, 5_000, 10_000, 25_000, 40_000)))
    rows = defaultdict(Counter)
    delta_ids = defaultdict(set)
    ambiguous = defaultdict(set)
    with (folder / "cases.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            p, s, e, w = r["policy"], int(r["start"]), int(r["end"]), r["pause"]
            g, a, m, due, offer, diff = [
                int(r[x]) for x in ("agreed", "interim", "amount", "expected", "proposal", "delta")]
            expected_grid.remove((p, s, w, g, a))
            assert e == (s if p == "same" else 3-s)
            assert due + a == g
            assert offer - due == diff
            writer = s if w == "after" else e
            assert (m, r["basis"]) == ((g, "agreed_total") if writer == 1
                                      else (due, "remaining_balance"))
            wrong_side = (p, w) in {("crossed", "after"), ("entry", "before")}
            expected_error = (a if writer == 1 else -a) if wrong_side else 0
            assert diff == expected_error
            key = (p, f"v{s} to v{e} / {w}")
            rows[key].update(completed=1, expected=due, proposed=offer, wrong=int(diff != 0),
                             delta=diff, absolute=abs(diff), outside_range=int(offer > g or offer < 0))
            if diff:
                delta_ids[p].add((s, w, r["case"]))
            if p == "crossed" and w == "after":
                ambiguous[(m, a)].add(due)
    assert not expected_grid
    results = json.loads((folder / "claim-results.json").read_text())
    assert len(rows) == 16
    for (p, name), counts in rows.items():
        assert dict(counts) == results["policies"][p][name]
    assert delta_ids["crossed"].isdisjoint(delta_ids["entry"])
    assert ambiguous[120000, 25000] == {95000, 120000}
    print("40,000 outcomes verified. Conflicting answers for a single number pair:",
          sum(len(v) > 1 for v in ambiguous.values()))
    for p in results["policies"]:
        subset = [counts for (policy, _), counts in rows.items() if policy == p]
        totals = {k:sum(row[k] for row in subset) for k in subset[0]}
        print(p, totals)
        assert totals["expected"] == totals["proposed"] == 1_887_500_000
        assert totals["absolute"] == (80_000_000 if p in ("crossed", "entry") else 0)
        assert totals["wrong"] == (4_000 if p in ("crossed", "entry") else 0)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
