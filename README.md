# Hamsa Software · Engineering Labs

Runnable experiments behind Hamsa Software articles and videos. Each investigation has its own directory with the question, method, source, recorded results and a way to check them locally.

## Experiments

| Investigation | Question | Evidence |
| --- | --- | --- |
| [Paused claims](experiments/paused-claims/) | When an agent resumes after a deployment, which version knows what a saved amount means? | 10,000 SQLite checkpoints, four reading strategies, 40,000 proposals |

## Start with the evidence

Clone the repository and run the independent checker with Python 3.11 or later. It uses only the standard library.

```sh
git clone https://github.com/hamsasoftware/engineering-labs.git
cd engineering-labs/experiments/paused-claims
python3 check-claims.py recorded
```

To recreate a published result, check out the commit linked in its article and follow that experiment’s instructions. The [paused claims method](experiments/paused-claims/claims-method.md) explains the assumptions behind the numbers and the limits of the test.
