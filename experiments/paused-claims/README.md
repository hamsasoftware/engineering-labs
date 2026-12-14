# What happens when a paused AI agent resumes on new code?

An insurer agrees £1,200 and has already paid £250. Version one of a lookup supplies the full settlement. Version two supplies the balance. Both call the field `amount`. A workflow that paused on one release can wake up on the other and deduct the £250 twice.

This is a controlled experiment on the workflow around an agent. It uses real LangGraph interrupts and SQLite checkpoints, a synthetic ledger and a scripted signal to resume. The application changes version. The framework stays fixed. No model, API key, cloud account or payment service is required.

## Read one case

For case `C0404`, the correct balance is £950. Each row below describes a different interrupted thread. In the last three columns, the reader chooses how to interpret the same lookup result.

| Change | Pause | Amount returned | Use current release | Use starting release | Read the amount label |
| --- | --- | ---: | ---: | ---: | ---: |
| v1 → v2 | Before lookup | £950 | £950 | £700 | £950 |
| v1 → v2 | After lookup | £1,200 | £1,200 | £950 | £950 |
| v2 → v1 | Before lookup | £1,200 | £950 | £1,200 | £950 |
| v2 → v1 | After lookup | £950 | £700 | £950 | £950 |

The first two rules fail on different sides of the pause. The label works if the producer describes its output accurately. A claim can be older than the number it contains.

## Check the recorded run

From this directory, with Python 3.11 or later and assertions enabled, run the following command.

```sh
python3 check-claims.py recorded
```

The [checker](check-claims.py) recomputes expectations from the [individual proposals](recorded/cases.csv) and compares all 16 groups with [the recorded summary](recorded/claim-results.json). All monetary fields in these files are in pence.

| Reading rule | Errors in 10,000 | Net difference | Sum of absolute errors |
| --- | ---: | ---: | ---: |
| Same release throughout | 0 | £0 | £0 |
| Release at resumption | 4,000 | £0 | £800,000 |
| Release at entry | 4,000 | £0 | £800,000 |
| Label attached to amount | 0 | £0 | £0 |

We deliberately paired upgrades with rollbacks. Their errors cancel in the total by construction. These counts describe the test grid. They cannot estimate the incidence of production failures.

## Run the workflow

Use Python 3.14 in a fresh virtual environment. The [source](paused-claims.py) constructs every input locally. Installing dependencies needs internet access. Running the experiment takes several minutes.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r claim-dependencies.txt
.venv/bin/python -m unittest -v test_paused_claims
.venv/bin/python paused-claims.py --out replay
.venv/bin/python check-claims.py replay
```

The quick tests exercise the four waits for `C0404` using both releases. For the full replay, use a new output directory each time. See the [method](claims-method.md) for the grid, original runtime versions and interpretation of each column.

## Framework behaviour

- [LangGraph backward compatibility](https://docs.langchain.com/oss/python/langgraph/backward-compatibility) explains how a new graph handles existing threads.
- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) explains why the lookup and the pause occupy separate nodes.
