# Hamsa Software · Engineering Labs

Runnable experiments behind Hamsa Software articles and videos. Each investigation has its own directory with the question, method, source, recorded results and a way to check them locally.

## Experiments

| Investigation | Question | Evidence |
| --- | --- | --- |
| [CI verification budget](experiments/ci-verification-budget/) | How much sooner does CI finish when you remove 45% of the work? | 329 evaluation runs, 55,527 job records across the full sample, offline replay |
| [Paused claims](experiments/paused-claims/) | When an agent resumes after a deployment, which version knows what a saved amount means? | 10,000 SQLite checkpoints, four reading strategies, 40,000 proposals |

## Start with the evidence

Clone the repository and run the independent checkers with Python 3.11 or later. They use only the standard library.

```sh
git clone https://github.com/hamsasoftware/engineering-labs.git
cd engineering-labs
python3 -IB experiments/ci-verification-budget/check.py
python3 experiments/paused-claims/check-claims.py experiments/paused-claims/recorded
```

To recreate a published result, check out the commit linked in its article and follow that experiment’s instructions. The [paused claims method](experiments/paused-claims/claims-method.md) explains the assumptions behind the numbers and the limits of the test.
