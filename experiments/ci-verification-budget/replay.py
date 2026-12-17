"""Rebuild the December 2026 job-removal experiment from the frozen run and job ledgers."""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median

RECORDED = Path(__file__).resolve().parent / "recorded"
CUT = "2026-12-08"
BOUNDARY = datetime.fromisoformat(CUT + "T00:00:00Z").timestamp()
TARGET = "impacted-go-tests"
TIMING = "Summarize workflow timing"
FAST = {f"Fast unit tests ({group})" for group in
        ("A", "B", "C", "D", "E-G", "H-J", "K-M", "N-R", "S", "T", "U-V", "W-Z and other")}
SLOW = {f"Slow unit tests ({group})" for group in
        ("Repository sweeps", "Azure runtime", "CLI, parser and workqueue", "Workflow readers")}
MATRIX = FAST | SLOW


def read(name):
    with (RECORDED / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def pct(count, total):
    return round(100 * count / total, 3) if total else None


def quantile(values, p):
    return sorted(values)[math.ceil(p * len(values)) - 1]


@dataclass(frozen=True)
class Job:
    name: str
    start: int
    end: int
    failed: bool
    step: str


@dataclass
class Run:
    record: dict
    phase: str
    paired: bool
    jobs: list[Job]

    def __post_init__(self):
        self.failures = {job.name for job in self.jobs if job.failed}
        self.work = sum(job.end - job.start for job in self.jobs)
        self.branch = self.record["branch"]
        self.day = self.record["created"][:10]

    def lost(self, omit):
        return bool(self.failures) and self.failures <= omit

    def saving(self, omit):
        return sum(job.end - job.start for job in self.jobs if job.name in omit)

    def gain(self, omit):
        """Paired difference in finish times. The reporting job never sets the finish."""
        jobs = [job for job in self.jobs if job.name != TIMING]
        return max(job.end for job in jobs) - max(job.end for job in jobs if job.name not in omit)

    def stop(self, grace):
        if not self.failures:
            return 0
        cutoff = min(job.end for job in self.jobs if job.failed) + grace
        return sum(max(0, job.end - max(job.start, cutoff))
                   for job in self.jobs if job.name in MATRIX)


def sample(index):
    """Reconstruct the deterministic sample without relying on recorded ranks."""
    first = {}
    for r in sorted(index, key=lambda r: (r["created"], int(r["id"]))):
        if r["attempt"] == "1" and r["outcome"] in {"success", "failure"}:
            first.setdefault(r["head"], r["id"])
    ordered = sorted(first.values(), key=lambda k: hashlib.sha256(k.encode()).digest())
    return {run_id: rank for rank, run_id in enumerate(ordered, 1)}


def classify(rows, outcome):
    if not rows:
        return "unavailable"
    if rows[0]["outcome"] == "empty":
        return "no job rows"
    if any(j["outcome"] not in {"success", "failure"} for j in rows):
        return "cancelled or unresolved job"
    if any(not j["start_epoch"] or not j["end_epoch"] or
           int(j["start_epoch"]) > int(j["end_epoch"]) for j in rows):
        return "timestamps"
    if any(j["outcome"] == "failure" for j in rows) != (outcome == "failure"):
        return "inconsistent workflow"
    names = Counter(j["name"] for j in rows)
    if any(names[name] != 1 for name in MATRIX) or names[TARGET] > 1:
        return "different matrix"
    return "paired" if names[TARGET] else "matrix alone"


def load():
    index = read("index.csv")
    ranks = sample(index)
    active = defaultdict(list)
    for row in read("jobs.csv"):
        if row["outcome"] != "skipped":
            active[row["run_id"]].append(row)

    eligible, screened = [], []
    for r in index:
        rank = ranks.get(r["id"])
        if str(rank or "") != r["rank"]:
            raise ValueError(f"Sample rank differs for {r['id']}")
        if not rank or rank > 1200:
            continue
        rows = active[r["id"]]
        reason = classify(rows, r["outcome"])
        screened.append(dict(run=r["id"], outcome=r["outcome"], reason=reason))
        if reason not in {"paired", "matrix alone"}:
            continue

        jobs = [Job(j["name"], int(j["start_epoch"]), int(j["end_epoch"]),
                    j["outcome"] == "failure", j["failed_steps"]) for j in rows]
        phase = "reserved"
        if r["created"] < CUT and max(j.end for j in jobs) < BOUNDARY:
            phase = "train"
        elif r["created"] >= CUT and rank > 150:
            phase = "eval"
        eligible.append(Run(r, phase, reason == "paired", jobs))
    return index, screened, eligible


def ranking(training):
    rows = []
    for name in MATRIX:
        seconds = sum(r.saving({name}) for r in training)
        unique = sum(r.lost({name}) for r in training)
        rows.append(dict(name=name, unique=unique, seconds=seconds, per_hour=3600 * unique / seconds))
    return sorted(rows, key=lambda r: (r["per_hour"], -r["seconds"], r["name"]))


def summary(runs, omit):
    total = sum(r.work for r in runs)
    saved = sum(r.saving(omit) for r in runs)
    lost = [r for r in runs if r.lost(omit)]
    gains = [r.gain(omit) for r in runs if not r.failures]
    red = len(runs) - len(gains)
    return dict(n=len(runs), red=red, branches=len({r.branch for r in runs}), miss=len(lost),
                miss_branches=len({r.branch for r in lost}), lost_pct=pct(len(lost), red),
                all_pct=pct(len(lost), len(runs)), work_s=total, saved_s=saved,
                saved_pct=pct(saved, total), median_green_delta=median(gains),
                p90_green_delta=quantile(gains, 0.9), green_improved=sum(x > 0 for x in gains),
                green=len(gains))


def diagnostics(runs, omit):
    delays = []
    lost = affected = removed = red = 0
    for run in runs:
        errors = [j for j in run.jobs if j.failed]
        if not errors:
            continue
        red += 1
        retained = [j for j in errors if j.name not in omit]
        removed += len(errors) - len(retained)
        affected += len(errors) != len(retained)
        if not retained:
            lost += 1
            continue
        delay = min(j.end for j in retained) - min(j.end for j in errors)
        if delay > 0:
            delays.append(delay)
    return dict(red=red, any_error_removed=affected, failed_jobs_removed=removed, lost=lost,
                delayed=len(delays), median_delayed_s=median(delays) if delays else 0,
                max_s=max(delays, default=0))


def decision(run, policies):
    r = run.record
    row = dict(run=r["id"], pr=r["linked_pr"], head=r["head"], day=run.day, phase=run.phase,
               branch=run.branch, copilot=r["copilot"], jobs=len(run.jobs), work_s=run.work,
               failures=" | ".join(sorted(run.failures)),
               failed_steps=" | ".join(sorted(j.step for j in run.jobs if j.failed)),
               stop30=run.stop(30))
    for policy, omit in policies.items():
        row[policy + "_loss"] = int(run.lost(omit))
        row[policy + "_s"] = run.saving(omit)
    return row


def curve(runs, order):
    """Compare ranked omissions with two analytical random policies on fixed records."""
    base = summary(runs, MATRIX)
    for k in range(len(order) + 1):
        result = summary(runs, set(order[:k]))
        # Remove all 16 on a proportion of runs to match the expected work saved.
        fraction = result["saved_s"] / base["saved_s"]
        # Or remove exactly k uniformly at random. Each loss requires all failed jobs to vanish.
        expected = 0.0
        for r in runs:
            failures = len(r.failures)
            if r.lost(MATRIX) and failures <= k:
                expected += math.comb(k, failures) / math.comb(len(order), failures)
        yield dict(removed=k, added_to_omissions=order[k - 1] if k else "", **result,
                   equal_cost_lottery_expected_loss=round(fraction * base["miss"], 3),
                   random_k_expected_loss=round(expected, 3),
                   random_k_expected_saving=round(base["saved_pct"] * k / len(order), 3))


def resample(runs, omit):
    """Preserve branch groups in each draw. This ignores common day or service effects."""
    groups = defaultdict(list)
    for r in runs:
        groups[r.branch].append(r)
    table = [(len(rows), sum(r.lost(omit) for r in rows),
              sum(r.saving(omit) for r in rows), sum(r.work for r in rows))
             for rows in groups.values()]
    rng = random.Random(1191)
    lost_rates, savings = [], []
    for _ in range(3000):
        count, lost, saved, work = map(sum, zip(*rng.choices(table, k=len(table))))
        lost_rates.append(lost / count)
        savings.append(saved / work)
    return {name: [pct(quantile(values, p), 1) for p in (0.025, 0.975)]
            for name, values in [("lost_all_pct", lost_rates), ("saved_pct", savings)]}


def partition(run):
    if not run.failures:
        return "clean"
    if run.failures == {TARGET}:
        return "target only"
    if run.lost(MATRIX):
        return "matrix only"
    if run.lost(MATRIX | {TARGET}):
        return "both alone"
    return "other failure retained"


def capacity(growth):
    limit = 0.001 / growth
    return dict(required_cut=pct(1 - 1 / growth, 1), max_lost_probability=limit,
                zero_loss_n=math.ceil(math.log(0.05) / math.log1p(-limit)))


def generate(out):
    index, screened, eligible = load()
    paired = [r for r in eligible if r.paired]
    training = [r for r in paired if r.phase == "train"]
    later = [r for r in paired if r.phase == "eval"]
    ranked = ranking(training)
    order = [row["name"] for row in ranked]
    policies = dict(keep=set(), drop_target={TARGET}, drop_slow=SLOW, drop_fast=FAST,
                    drop_matrix=MATRIX, rank_four=set(order[:4]))
    first = {}
    for run in later:
        first.setdefault(run.branch, run)
    train_branches = {r.branch for r in training}
    cohorts = dict(all_pairs=paired, train=training, holdout=later,
                   marked=[r for r in later if r.record["copilot"] == "1"],
                   unmarked=[r for r in later if r.record["copilot"] == "0"],
                   first_per_branch=list(first.values()),
                   new_branch=[r for r in later if r.branch not in train_branches],
                   wider=[r for r in eligible if r.phase == "eval"])
    write(out / "screen.csv", screened)
    write(out / "training.csv", ranked)
    write(out / "decisions.csv", [decision(r, policies) for r in paired])
    write(out / "policies.csv", [
        dict(sample=name, policy=p, **summary(group, omit))
        for name, group in cohorts.items() for p, omit in policies.items()
        if (name, p) != ("wider", "drop_target")
    ])
    write(out / "delays.csv", [
        dict(sample=name, policy=p, **diagnostics(cohorts[name], omit))
        for name in ("all_pairs", "holdout") for p, omit in policies.items() if omit
    ])
    write(out / "curve.csv", list(curve(later, order)))
    report = dict(
        index=len(index),
        workflow=Counter("rerun" if r["attempt"] != "1" else r["outcome"] for r in index),
        distinct=sum(bool(r["rank"]) for r in index),
        screen=Counter(r["reason"] for r in screened),
        empty_outcomes=Counter(r["outcome"] for r in screened if r["reason"] == "no job rows"),
        phase=Counter(r.phase for r in paired),
        marked_pairs=sum(int(r.record["copilot"]) for r in paired),
        paired_pr=len({r.record["linked_pr"] for r in paired if r.record["linked_pr"]}),
        unique_eval_pr=len({r.record["linked_pr"] for r in later if r.record["linked_pr"]}),
        unlinked_eval=sum(not r.record["linked_pr"] for r in later),
        partition=Counter(partition(r) for r in later),
        byday={day: summary([r for r in later if r.day == day], MATRIX)
               for day in sorted({r.day for r in later})},
        stop_after={delay: pct(sum(r.stop(delay) for r in later), sum(r.work for r in later))
                    for delay in (0, 30, 60, 120)},
        resample={p: resample(later, omit) for p, omit in policies.items() if omit},
        break_even={str(g): capacity(g) for g in (1, 1.25, 1.5, 2, 3)},
    )
    with (out / "summary.json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")


def reproduce(out):
    out = out.resolve()
    if out.is_relative_to(RECORDED.resolve()):
        raise SystemExit("Keep recorded/ intact. Choose a new output directory outside it.")
    if out.exists():
        raise SystemExit(f"Refusing to reuse {out}. Choose a new output directory.")
    out.mkdir()
    generate(out)
    outputs = ["screen.csv", "training.csv", "decisions.csv", "policies.csv",
               "delays.csv", "curve.csv", "summary.json"]
    differences = [f for f in outputs if (out / f).read_bytes() != (RECORDED / f).read_bytes()]
    if differences:
        raise SystemExit("Differences from recorded/ in " + ", ".join(differences))
    print(f"PASS. All seven outputs in {out} match recorded/ byte for byte.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory for this replay")
    reproduce(parser.parse_args().out)
