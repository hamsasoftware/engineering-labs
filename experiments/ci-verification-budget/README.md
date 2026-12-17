# How much sooner does CI finish if you cut 45% of the work?

Two successful GitHub Actions runs reached their last substantive job completion **654 seconds** after creation. In an offline replay we omitted 16 parallel unit jobs, kept the targeted Go check and held every other timestamp and outcome fixed.

| Recorded run | Unit job-seconds removed | Last unit finished | Last retained job finished | Time gained |
| --- | ---: | ---: | ---: | ---: |
| [48090591091](https://github.com/github/gh-aw/actions/runs/48090591091) | 3,939 | 505 s | 654 s | 0 s |
| [49001900083](https://github.com/github/gh-aw/actions/runs/49001900083) | 4,221 | 654 s | 596 s | 58 s |

In the first run a macOS build finished last. In the second, unit group C outlasted the macOS build. Each run had over an hour of unit work because the jobs overlapped.

[Read the investigation](https://hamsasoftware.com/blog/ci-verification-budget/) · [Watch the walkthrough](https://youtu.be/Av4y8CbUDrA)

## Reproduce the numbers

From this directory, use Python 3.11 or newer with the standard library. The commands work offline. No installation, credentials or runner access are needed.

```sh
python3 -IB check.py
python3 -B -m unittest -v test_replay
python3 -IB replay.py --out replay
```

[check.py](check.py) verifies the checksums and independently reconstructs the later sample from the job ledger, including the two runs above. [replay.py](replay.py) rebuilds the seven result files and checks each byte against the recorded version. Use a new output directory on every run, for example `--out replay-2`. The reference run used Python 3.14. A mismatch lists the affected files and leaves the rerun available for inspection.

## The three quantities that matter

The baseline includes every recorded job that ran in the selected workflow. The comparison covers 329 later runs over 160 branch keys, with 274 successes and 55 failures. All other workflows, merge requirements and deployment decisions are outside this scope.

* **Work** sums job durations across all 329 runs. Removing 1,347,177 of 2,983,278 job-seconds cuts 45.16%. All of the removed work used Ubuntu runners. Billing and queue effects remain unknown.
* **Elapsed time** uses the last substantive job on each successful run, excluding the timing summary. Of 274, 200 finishes stayed fixed and 74 advanced. The median paired gain was zero seconds and the 90th percentile was 72 seconds. Comparing the two distributions separately gives 653.5 s and 641.5 s. Their 12-second difference answers a different question.
* **Lost warning** means a failed workflow retains no recorded failed job. This happened in 10 of 55 failures across nine branch keys, or 10 of 329 decisions. A failed job may signal a problem with a dependency, setup or assertion. These counts cannot establish the number of bugs, blocked merges, incidents or affected users.

| Omission | Work removed | Failed jobs hidden | Failed runs losing every failure | Successful runs finishing earlier |
| --- | ---: | ---: | ---: | ---: |
| Targeted Go job | 2.32% | 18 | 0/55 | 0/274 |
| Four slow unit jobs | 12.01% | 4 | 0/55 | 18/274 |
| Four jobs selected by ranking | 12.07% | 9 | 0/55 | 17/274 |
| All 16 unit jobs | 45.16% | 73 | 10/55 | 74/274 |

The ranked policy saved only 1,671 job-seconds more than dropping the four slow jobs. Widening eligibility to include ten runs without the targeted check changes **both** four-job policies from zero lost warnings in 329 decisions to one in 339. Removing the targeted job alone delayed the first visible job failure in 12 cases. A binary verdict misses that cost.

One alternative keeps every check until a job fails. Stopping remaining unit work 30 seconds after the first failed job completes could avoid up to 174,247 job-seconds (5.84%). Of 761 unfinished unit jobs, 62 subsequently failed. At the cutoff, the failing step had yet to start in 37, was active in 24 and had already ended in one. One additional full run on each of those 26 affected revisions would cost 236,665 job-seconds at the recorded durations. Actual retries are unknown.

## Who entered the comparison?

The source is [github/gh-aw's CGO pull request workflow](https://github.com/github/gh-aw/actions/workflows/cgo.yml), 1–13 December 2026 UTC. The [original protocol](recorded/protocol.md) describes the exploratory design. The ledger preserves a snapshot. GitHub can subsequently show different attempts or remove old records.

1. Of 2,050 entries, exclude 359 cancellations, 10 awaiting action and 26 with multiple attempts. Keep the earliest eligible run per head commit, breaking ties by run ID. Rank the 1,457 distinct heads by SHA-256 of the decimal run ID. Select the first 1,200.
2. Require the targeted check, all 16 unit jobs and resolved outcomes. Of 909 comparable runs, 532 completed before 8 December and trained the ordering. A further 48 were reserved. The later evaluation excludes the first 150 hash ranks used for pilot observations.
3. Of 430 later candidates after removing pilot cases, 274 of 283 successes qualified. Only 55 of 147 failures qualified. Of the 92 excluded failures, 81 had no job rows, eight had unresolved or cancelled jobs, two had a different matrix and one lacked the targeted check. The direction of selection bias is unknown.
4. Rank unit groups by training runs in which that group was the only failure per runner hour. Break ties by larger work then name. For each proposed cut, check whether **all** observed failures disappear together. Picking another threshold using the later results would require a fresh evaluation.

The branch bootstrap in [summary.json](recorded/summary.json) resamples whole branch keys 3,000 times with seed 1191. The central 95% range for losing all failure signals after dropping the matrix is 1.22–5.12% of eligible decisions. Five losses fell on 12 December alone. Shared outages can affect multiple branches. Keeping only the earliest comparable run per branch leaves 5 losses among 29 failures.

## A release decision

Keep the full checks in force. Record the cheaper policy's decision in parallel and investigate disagreements on the same revision. Measure retries, queue tails, time to a verified fix and consequences for deployed artefacts. Define the acceptable increase in customer harm before testing a release policy.

A hypothetical doubling of comparable changes at full utilisation would require a 50% work reduction in a single fixed pool. Runner pools differ. Measure capacity separately. The data cannot attribute throughput to agents. A Copilot co-author marker is an editable commit trailer and the remaining commits have unknown provenance.

For illustration, allow one additional lost warning per 1,000 decisions. Even under independence, zero losses in 329 trials gives a one-sided 95% upper bound of about 0.91% for a fixed policy. Reaching 0.1% would require at least 2,995 independent zero-loss trials. Repeated branches, policy selection and missing failures all limit this illustration.

## Evidence map

The [manifest](recorded/SHA256SUMS) preserves original SHA-256 entries for the 22 public evidence files. The replay implementation has been reorganised for inspection. The recorded inputs and results retain their original bytes.

| Files in [recorded/](recorded/) | What to inspect |
| --- | --- |
| [index.csv](recorded/index.csv) | Workflow IDs, UTC creation times, attempts, head commits, hashed branch keys, sampling ranks and descriptive PR matches. Matching uses the head repository, branch and open interval. Timing alone cannot establish which check controlled a merge. |
| [jobs.csv](recorded/jobs.csv) | 55,527 job records and 189 explicit empty entries. Starts and ends are Unix seconds. Skipped jobs contribute no work. |
| [job_details.csv](recorded/job_details.csv) | Runner labels for 18,314 non-skipped evaluation jobs and failing step timestamps for failed unit jobs. |
| [examples/](recorded/examples/) | Selected job log digests, extracted test names and step outcomes. An empty name list means the extractor found no matching line. Raw logs are omitted. |
| [screen.csv](recorded/screen.csv), [training.csv](recorded/training.csv), [decisions.csv](recorded/decisions.csv) | Eligibility, frozen ranking and per-run losses and job-seconds by policy. |
| [policies.csv](recorded/policies.csv), [delays.csv](recorded/delays.csv), [curve.csv](recorded/curve.csv), [summary.json](recorded/summary.json) | Cohorts, first-failure delays, all 17 ranked cuts, random-policy expectations, branch resampling and capacity scenarios. |
