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
as its registry does, and Qiskit's own (the rows with no member).

`pypi_dependents.csv` and `crates_dependents.csv` are the packages that depend on each
package, directly and indirectly: as [deps.dev](https://deps.dev) resolves them for PyPI,
and from crates.io's reverse dependencies for crates. They are sampled weekly, and
Qiskit's are the rows with no member.
`qiskit_indirect_dependents.csv` has a row per path from each indirect dependent of
Qiskit to the Qiskit it resolves to, and `qiskit_indirect_newest.csv` the newest release
of every package on those paths; both are rewritten on every sample.

`highest_supported_qiskit_version = "LATEST"` in a member file means the newest Qiskit
release, read from Qiskit's rows in `releases.csv`, so a Qiskit release does not rewrite
every member file. A package that supports less than the newest release keeps the
version. Its release date is not stored: it is looked up from the version, and
`members.json` still has it.
