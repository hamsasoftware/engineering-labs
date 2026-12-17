"""Read-only cross-checks. This script deliberately has no dependency on replay.py."""
import csv
import hashlib
import sys
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent / "recorded"
MANIFEST_SHA256 = "42626c57ef74c6e3c94bbc65598289a3c0ab1f2d0b25ab85015c3170f206218d"


def verify_files():
    manifest = ROOT / "SHA256SUMS"
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA256:
        sys.exit("Recorded manifest changed")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            sys.exit(f"Checksum mismatch in {name}")


def rows(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def seconds(instant):
    return int(datetime.fromisoformat(instant).timestamp())


def is_unit(job):
    return job["name"].startswith(("Fast unit tests (", "Slow unit tests ("))


def check():
    if not __debug__:
        sys.exit("Run without -O to enable checks")
    verify_files()
    index = {r["id"]: r for r in rows("index.csv")}
    sampled = {k: r for k, r in index.items() if 1 <= int(r["rank"] or 0) <= 1200}
    assert len(index) == 2050 and len(sampled) == 1200
    assert len({r["head"] for r in sampled.values()}) == 1200
    later = {k: r for k, r in sampled.items()
             if r["created"] >= "2026-12-08" and int(r["rank"]) > 150}
    red = {k for k, r in later.items() if r["outcome"] == "failure"}
    assert (len(later), len(red)) == (430, 147)

    all_jobs = defaultdict(list)
    for job in rows("jobs.csv"):
        if job["run_id"] in later and job["outcome"] != "skipped":
            all_jobs[job["run_id"]].append(job)
    # Select from job rows independently of decisions.csv, screening labels and ranking.
    matrix = {j["name"] for j in all_jobs["48090591091"] if is_unit(j)}
    assert len(matrix) == 16
    paired, wider = set(), set()
    for run, jobs in all_jobs.items():
        if any(j["outcome"] not in {"success", "failure"} for j in jobs):
            continue
        names = Counter(j["name"] for j in jobs)
        if all(names[name] == 1 for name in matrix):
            wider.add(run)
            if names["impacted-go-tests"] == 1:
                paired.add(run)
    assert (len(paired), len(paired & red), len(wider)) == (329, 55, 339)
    assert len({later[k]["branch"] for k in paired}) == 160
    assert paired == {d["run"] for d in rows("decisions.csv") if d["phase"] == "eval"}
    assert sum(all_jobs[k][0]["outcome"] == "empty" for k in red) == 81
    print("Eligible runs: 274/283 successes, 55/147 failures. 81 failures had no job rows.")

    details = {j["job_id"]: j for j in rows("job_details.csv")}
    assert len(details) == 18314
    order = [r["name"] for r in rows("training.csv")]
    assert len(order) == 16 and set(order) == matrix
    work, removed, last, by_name = (Counter() for _ in range(4))
    before, after, lost = {}, {}, {}
    states, stopped_work = Counter(), Counter()
    pending = 0
    affected, at_risk = set(), set()
    failures = {k: [j for j in all_jobs[k] if j["outcome"] == "failure"] for k in wider}
    assert {k for k in wider if failures[k]} == red & wider

    for run in paired:
        labels = {}
        for job in all_jobs[run]:
            item = details.pop(job["job_id"])
            assert item["run_id"] == run
            start, end = int(job["start_epoch"]), int(job["end_epoch"])
            assert end >= start
            label = labels[job["job_id"]] = item["label"]
            work[label] += end - start
            by_name[job["name"]] += end - start
            if not is_unit(job):
                continue
            removed[label] += end - start
            if run in red:
                cutoff = min(int(j["end_epoch"]) for j in failures[run]) + 30
                if end <= cutoff:
                    continue
                affected.add(run)
                pending += 1
                stopped_work[later[run]["created"][:10]] += end - max(cutoff, start)
                if job["outcome"] == "failure":
                    at_risk.add(run)
                    a, b = int(item["failed_unit_step_start"]), int(item["failed_unit_step_end"])
                    assert start <= a <= b <= end and cutoff not in (a, b)
                    states["future" if cutoff < a else "active" if cutoff < b else "ended"] += 1

        if run in red:
            if all(is_unit(j) for j in failures[run]):
                lost[run] = {j["name"] for j in failures[run]}
            continue
        ordered = sorted((j for j in all_jobs[run] if j["name"] != "Summarize workflow timing"),
                         key=lambda j: -int(j["end_epoch"]))
        start = seconds(later[run]["created"])
        before[run] = int(ordered[0]["end_epoch"]) - start
        after[run] = int(next(j["end_epoch"] for j in ordered if not is_unit(j))) - start
        label, = {labels[j["job_id"]] for j in ordered if j["end_epoch"] == ordered[0]["end_epoch"]}
        last[label] += 1

    assert not details
    assert work == {"ubuntu-latest": 2863802, "macos-latest": 68555, "windows-latest": 50921}
    assert removed == {"ubuntu-latest": 1347177}
    assert last == {"macos-latest": 171, "windows-latest": 25, "ubuntu-latest": 78}
    assert (len(lost), len({later[k]["branch"] for k in lost})) == (10, 9)
    gains = sorted(before[k] - after[k] for k in before)
    assert (len(gains), gains.count(0), median(gains), gains[246]) == (274, 200, 0, 72)
    assert (median(before.values()), median(after.values())) == (653.5, 641.5)
    print(f"Removed {removed.total():,}/{work.total():,} job-seconds "
          f"({100 * removed.total() / work.total():.3f}%). {len(lost)}/55 failures disappear.")
    print(f"Paired median gain {median(gains)}s. {gains.count(0)}/274 unchanged. "
          f"Group medians {median(before.values())}s and {median(after.values())}s.")

    for run, expected_work, expected_end, expected_gain in (
        ("48090591091", 3939, 505, 0), ("49001900083", 4221, 654, 58)
    ):
        units = [j for j in all_jobs[run] if is_unit(j)]
        unit_work = sum(int(j["end_epoch"]) - int(j["start_epoch"]) for j in units)
        unit_end = max(int(j["end_epoch"]) for j in units) - seconds(later[run]["created"])
        assert (unit_work, unit_end) == (expected_work, expected_end)
        assert (before[run], before[run] - after[run]) == (654, expected_gain)
        print(f"{run}: {unit_work:,} unit job-seconds. {before[run]}s to {after[run]}s. "
              f"Gain {before[run] - after[run]}s.")

    # Reconcile both policies, including the ten revisions missing the targeted check.
    slow = {name for name in matrix if name.startswith("Slow")}
    for omitted, saved, hidden in ((set(order[:4]), 360004, 9), (slow, 358333, 4)):
        assert sum(by_name[name] for name in omitted) == saved
        assert sum(j["name"] in omitted for k in paired for j in failures[k]) == hidden
        missing = {k for k in red & wider if all(j["name"] in omitted for j in failures[k])}
        assert missing == {"48795307258"} and not missing & paired
    for universe, expected_counts in (
        (order, (495, 46)), ([r["name"] for r in rows("training.csv") if int(r["unique"]) == 0], (15, 1))
    ):
        sets = [s for s in combinations(universe, 4) if not any(f <= set(s) for f in lost.values())]
        assert (len(sets), sum(sum(by_name[n] for n in s) >= 360004 for s in sets)) == expected_counts

    rerun = sum(int(j["end_epoch"]) - int(j["start_epoch"]) for k in at_risk for j in all_jobs[k])
    assert (len(affected), pending, len(at_risk)) == (52, 761, 26)
    assert states == {"future": 37, "active": 24, "ended": 1}
    assert (stopped_work.total(), rerun) == (174247, 236665)
    case = later["49021556596"]
    only, = failures[case["id"]]
    assert (case["linked_pr"], case["current_head"], only["job_id"]) == ("87798", "1", "150785148355")
    assert seconds(case["merged_utc"]) - int(only["end_epoch"]) == 249
    for n, margin in [(2995, 0.001), (5990, 0.0005)]:
        assert (1 - margin) ** n < 0.05 <= (1 - margin) ** (n - 1)
    print("PASS. Checksums, inclusion, work, paired times, omissions, early stopping and PR timing.")


if __name__ == "__main__":
    check()
