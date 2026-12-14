# Rerun the paused claims experiment

All data is synthetic. The test creates four LangGraph steps, saves 10,000 interrupted threads in SQLite and reopens copies of the same file. It executes logic from two releases of the example application using the same LangGraph library. There are no model calls, external writes, actual payments or real customer records. Use a clean local environment.

## Run

Use Python 3.14. The recorded run used CPython 3.14.10 with SQLite 3.55.0. Install the packages from PyPI in an isolated directory. The commands assume a POSIX shell and the downloaded files in the current directory. Package installation requires network access. The experiment itself runs locally and takes several minutes.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r claim-dependencies.txt
.venv/bin/python paused-claims.py --out replay
.venv/bin/python check-claims.py replay
```

Choose a new directory name on each run. Leave Python assertions enabled. The script writes replay/cases.csv and replay/claim-results.json. SQLite files are temporary. The checks use the standard library and run on previously generated results as well.

## Read the results

Each case number identifies one settlement and one interim payment. The experimental unit is a thread, identified by its starting release, pause position and case number. Each of the 2,500 input pairs occurs at both pause points under both starting releases. The same thread is tested under four policies.

| Policy | How the reader decides what the number means |
|---|---|
| same | The original release runs throughout. The reader assumes the running release wrote the amount. |
| crossed | The opposite release resumes each thread. The reader still assumes the running release wrote the amount. |
| entry | The opposite release resumes the thread and interprets the amount using the release at entry. |
| tagged | The opposite release resumes the thread and uses the basis supplied by the lookup. |

In the last three runs v1 to v2 represents a rollout and v2 to v1 a rollback. Each is a separate cohort. No thread goes through a second code change. Both versions store the basis and the entry release in every applicable case. All four readers see exactly the same starting checkpoints. The lookup and calculation are separate nodes. The two possible pause locations are their own nodes too. A scripted resume signal stands for the missing evidence.

All monetary columns are integer pence. The original ledger supplies agreed and interim. The independent expected amount is agreed less interim. The stored amount from the tool is either the agreed total or the remaining balance. Delta is proposal less expected. Absolute is the sum of the unsigned differences, calculated before summing. Outside range counts proposals below zero or above the original agreed total.

Filter to C0404 to follow £1,200 with £250 already paid. Compare C0654 for £1,450 with the same £250 interim payment. For the ambiguity calculation select the crossed policy and the after position. Group by amount and interim. Count the groups with more than one expected balance. This exercise ignores the basis deliberately. There is no attempt to recover information using the case number.

## Boundaries

A fixed grid makes forward and reverse discrepancies cancel by construction. It exercises reader compatibility, with no claim about error rates in insurance or in LangGraph. Both protocols use the same graph topology. No service, worker fleet, external deployment, time-dependent ledger change, language model, approval, payment execution, Temporal cluster, database migration or letter queue was tested. The release plan in the article is an engineering recommendation. A missing or unknown basis raises a local error in the example. A real deployment would need a reviewed exception path.
