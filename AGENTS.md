# Hamsa Software engineering articles

This public repository holds the experiments behind articles and videos. Start with the [index](README.md), then read the relevant experiment’s README and method. Keep article drafts, credentials, customer data and production media outside this repository.

## Working on an article

- For an earlier article, start from its cited commit. Preserve the original evidence. If the results change, record the new inputs, environment and reason for the difference alongside the correction. Distinguish a reconstruction from the original run.
- For an existing investigation, keep the code, tests and data together under its current path. Run the documented checks and write fresh results to a separate directory. Compare them with the published results before drawing conclusions.
- For a new investigation, give it a descriptive folder under `experiments/` and add it to the index. Explain what a reader can reproduce, the data source, any dependencies, expected outputs and the limits of the evidence. Choose the tools that suit the question.

## Evidence and publication

Trace each numerical claim to the relevant input, calculation and output. State the unit and denominator. Keep failed and incomplete runs visible. Separate recorded observations, controlled examples and proposals for further work.

Use the article’s own example to explain the mechanism and a practical trade-off. Check external claims against primary sources. Link readers to the exact Git commit behind the article. Keep the link stable when later work changes the default branch.

Before sharing changes, inspect the staged files for private data and local paths. Respect the author’s approval boundaries for external writes, paid services and publication. A request to prepare a draft leaves it unpublished.
