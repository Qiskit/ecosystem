Ecosystem data files
====================

This folder contains the actual ecosystem data.

If you want to edit or remove something, go to the [`members`](./members)
folder and edit or delete the TOML file for that repo. On pushing to `main`, a
GitHub action should recompile and publish the website.

The numbers that change every day (stars, dependents, contributors, downloads, and
the days since the last commit) are not in the TOML files. They are a time series in
[`metrics`](./metrics), one CSV per source (`github.csv`, `pypi.csv`, `crates.csv`,
`julia.csv`) with a row per member, package and day. The daily workflow appends to
them. Next to them, `releases.csv` lists every release of each PyPI package and crate,
as its registry does.
