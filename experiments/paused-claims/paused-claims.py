"""Hamsa Software | Paused claims across a release and its rollback.

Run with Python 3.14 in an isolated environment. See claim-dependencies.txt.
python paused-claims.py --out results
No LLM, network request, insurance data or payment system is needed.
The SQLite checkpoints are temporary. All amounts in the CSV are integer pence.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import shutil
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from typing import TypedDict

# Suppress optional external trace export, even on a configured developer machine.
for key in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2",
            "LANGSMITH_TRACING_V2"):
    os.environ[key] = "false"

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class Claim(TypedDict, total=False):
    case: str
    entry_release: int
    pause: str
    amount: int
    interim: int
    basis: str
    proposal: int


# The ledger is an independent fixture. The running graph sees only a tool result.
# The extra field "basis" enables the corrected reader. Both naive versions ignore it.
LEDGER = {
    f"C{n:04}": (total * 100, interim * 100)
    for n, (total, interim) in enumerate(
        ((g, a) for g in range(800, 3300, 5) for a in (0, 50, 100, 250, 400)), 1)
}
KINDS = {1: "agreed_total", 2: "remaining_balance"}


def outstanding(amount: int, interim: int, basis: str) -> int:
    if basis == "agreed_total":
        return amount - interim
    if basis == "remaining_balance":
        return amount
    raise ValueError("Unknown amount basis. Reconcile with the source.")


def graph(release, policy, saver):
    def intake(s):
        if s["pause"] == "before":
            interrupt("Evidence ready?")
        return {}

    def lookup(s):
        agreed, paid = LEDGER[s["case"]]
        amount = agreed if release == 1 else agreed - paid
        return dict(amount=amount, interim=paid, basis=KINDS[release])

    def check(s):
        if s["pause"] == "after":
            interrupt("Evidence ready?")
        return {}

    def propose(s):
        # 'same' and 'crossed' both assume the current reader wrote the value.
        # 'entry' assumes the release that began the thread wrote it.
        if policy == "tagged":
            basis = s.get("basis", "")
        elif policy == "entry":
            basis = KINDS[s["entry_release"]]
        else:
            basis = KINDS[release]
        return dict(proposal=outstanding(s["amount"], s["interim"], basis))

    builder = StateGraph(Claim)
    nodes = [("intake", intake), ("lookup", lookup), ("check", check), ("propose", propose)]
    previous = START
    for name, fn in nodes:
        builder.add_node(name, fn)
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile(checkpointer=saver)


def cases():
    for start in (1, 2):
        for pause in ("before", "after"):
            for case, (agreed, paid) in LEDGER.items():
                thread = f"{start}-{pause}-{case}"
                cfg = {"configurable": {"thread_id": thread}, "max_concurrency": 1}
                yield start, pause, case, agreed, paid, cfg


def connect(path):
    c = sqlite3.connect(path, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    return c


def prepare(path):
    with closing(connect(path)) as c:
        saver = SqliteSaver(c)
        apps = {i: graph(i, "same", saver) for i in (1, 2)}
        for n, (start, pause, case, _, _, cfg) in enumerate(cases(), 1):
            result = apps[start].invoke(dict(case=case, pause=pause, entry_release=start), config=cfg)
            assert len(result["__interrupt__"]) == 1
            assert ("amount" in result) == (pause == "after")
            assert result.get("basis") == (KINDS[start] if pause == "after" else None)
            assert "proposal" not in result
            if n % 2500 == 0:
                print(f"Paused {n:,} threads", flush=True)
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert n == 10_000


def run_branch(path, policy, writer):
    groups = {}
    with closing(connect(path)) as c:
        saver = SqliteSaver(c)
        apps = {i: graph(i, policy, saver) for i in (1, 2)}
        for start, pause, case, agreed, paid, cfg in cases():
            end = start if policy == "same" else 3 - start
            key = f"v{start} to v{end} / {pause}"
            totals = groups.setdefault(key, Counter(completed=0, wrong=0, expected=0,
                                                      proposed=0, delta=0, absolute=0,
                                                      outside_range=0))
            result = apps[end].invoke(Command(resume=True), config=cfg)
            assert not result.get("__interrupt__") and result["case"] == case
            assert result["entry_release"] == start
            assert result["basis"] == KINDS[start if pause == "after" else end]
            expected = agreed - paid
            proposed = result["proposal"]
            diff = proposed - expected
            totals.update(completed=1, wrong=int(diff != 0), expected=expected,
                          proposed=proposed, delta=diff, absolute=abs(diff),
                          outside_range=int(not 0 <= proposed <= agreed))
            writer.writerow([policy, start, end, pause, case, agreed, paid,
                             result["basis"], result["amount"], expected, proposed, diff])
    print(policy, json.dumps(groups, indent=2), flush=True)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New results directory")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    meta = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "packages": {p: version(p) for p in
                         ("langgraph", "langgraph-checkpoint", "langgraph-checkpoint-sqlite")},
            "units": "GBP pence", "policies": {}}
    for bad in ("", "unknown"):
        try:
            outstanding(120_000, 25_000, bad)
        except ValueError:
            continue
        raise AssertionError("Unrecognised basis was accepted")
    with tempfile.TemporaryDirectory(dir=out) as tmp, (out / "cases.csv").open(
            "x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["policy", "start", "end", "pause", "case", "agreed", "interim",
                         "basis", "amount", "expected", "proposal", "delta"])
        db = Path(tmp) / "paused.db"
        prepare(db)
        for policy in ("same", "crossed", "entry", "tagged"):
            # The only connection is closed before copying, including WAL checkpointing.
            with tempfile.TemporaryDirectory(dir=tmp) as tmp2:
                branch = Path(tmp2) / "branch.db"
                shutil.copyfile(db, branch)
                groups = run_branch(branch, policy, writer)
                assert sum(row["completed"] for row in groups.values()) == 10_000
                if policy in ("same", "tagged"):
                    assert all(row["absolute"] == 0 for row in groups.values())
                meta["policies"][policy] = groups
    (out / "claim-results.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
