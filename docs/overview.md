---
hide:
  - edit
---

# Qiskit Ecosystem project overview

The Qiskit Ecosystem consists of projects, tools, utilities, libraries and tutorials from a broad community of developers and researchers.
The goal of the Ecosystem is to recognize, support and accelerate development of quantum technologies using Qiskit.

## Contents

- [Background](#background)
  - [Adding a project to the ecosystem](#adding-a-project-to-the-ecosystem)
- [Check ups](#check-ups)
  - [Importance and cure period](#importance-and-cure-period)
  - [Categories](#categories)
  - [When automation runs](#when-automation-runs)
  - [How a failing check up is recorded](#how-a-failing-check-up-is-recorded)
  - [One record per failing place](#one-record-per-failing-place)
  - [Check ups that are not tests](#check-ups-that-are-not-tests)
  - [A URL that does not resolve](#a-url-that-does-not-resolve)
  - [Expected failures](#expected-failures)
  - [The whole list](#the-whole-list)
- [For project maintainers](#for-project-maintainers)
- [Architecture](#architecture)
  - [Storage](#storage)
  - [Webpage](#webpage)
  - [Calendar](#calendar)

## Background

As number of projects in Qiskit ecosystem is growing, we found it useful to create 
a curated list of libraries, open source repos, guides, games, demos, and other resources in order to
accelerate development of quantum technologies and provide more visibility for community projects.

### Adding a project to the ecosystem

Anyone can add their project for review to be included in the ecosystem by
[submitting an issue](https://qisk.it/add-to-ecosystem/).
A submission is reviewed against the same [check ups](#check-ups) that keep running afterwards,
so a project joins by passing them and stays by keeping them passing.

## Check ups

Membership in the Qiskit Ecosystem is not a one-time decision: it is checked continuously.
A **check up** is a single, named membership criterion, such as _"have a commit within the last 12 months"_ or _"have an OSI-approved license"_.

Every check up has:

- an **id** of three characters, like `[G07]` or `[001]`, which is what shows up in the project pages and in the project data,
- an **importance**, which determines how much time there is to fix it (see [below](#importance-and-cure-period)),
- a **category**, which says what kind of criterion it is (see [below](#categories)),
- an **applies to**, since not every criterion makes sense for every project. For example, `Python packages` check ups are only run on projects that publish to PyPI.

All the check ups are declared in
[`resources/checks.toml`](https://github.com/Qiskit/ecosystem/blob/main/resources/checks.toml),
which is the single source of truth: the [check up list](checkups.md) and every project page are generated from it.
Most check ups also declare a `checker`, which is the [PyTest](https://docs.pytest.org) test that implements them, under
[`ecosystem/validation/`](https://github.com/Qiskit/ecosystem/tree/main/ecosystem/validation).
For instance, `[G07]` is implemented by `checkup_github.py::checkup_G07`.

### Importance and cure period

Every check up has a **cure period**: how many days a member can keep failing it before losing its
membership. A cure period of _0 days_ means the check up has to pass at all times, while
_no deadline_ (`cure_period_in_days = -1`) means the opposite: the check up shows up as pending, so
the project is [_Under revision_](classifications.md#under-revision), but it never retires the project on
its own.

The cure period is a property of the check up, and most check ups do not state one: they take the
default of their importance level.

{{ read_raw('docs/assets/checkup-importance.md') }}

The cure period each check up ends up with is in the [check up list](checkups.md).

### Categories

{{ read_raw('docs/assets/checkup-categories.md') }}

### When automation runs

All the automation run by [GitHub Actions](https://github.com/Qiskit/ecosystem/tree/main/.github/workflows):

- **Daily**, `Daily | Update member data` refreshes the data that the check ups look at (GitHub repository activity, PyPI and Julia package metadata, ...) and commits it into the project files.
  It also asks every submitted URL whether it still resolves, and records the ones that do not (see [A URL that does not resolve](#a-url-that-does-not-resolve)).
  This is why a fix in a project can take a day to be visible, and a release can take a day to be noticed.
- **Weekly** (Thursdays), `Weekly | Update member status` runs `python manager.py members update_checkups` on every non-alumni member, and then recomputes the [membership status](classifications.md#status) with `python manager.py members update_status`.
  The result is not pushed directly: it opens a pull request labeled `member update`, so a human reviews any status change before it reaches the website.
- Both commands take `-e`, a list of things to leave out of the run. A value is a check up
  [importance](#importance-and-cure-period) or [category](#categories) ("a check up of this kind
  does not change the status"), or a [membership status](classifications.md#status) ("projects already in this
  status are left alone"). So the weekly run is `update_checkups -e alumni` followed by
  `update_status -e "recommendation, alumni, qiskit-project"`: alumni stay alumni, _Qiskit
  Projects_ are governed differently, and a recommendation alone is not enough to put a project
  under revision.
- **On submission and on member updates**, `Member validations` runs the check ups on the single project of the pull request.
  A new candidate has to pass everything but the recommendations before it can be merged.

### How a failing check up is recorded

Each member is a TOML file under
[`resources/members`](https://github.com/Qiskit/ecosystem/tree/main/resources/members).
A check up that does not pass is stored there as a `[[checks.<ID>]]` table:

```toml
[[checks.Q03]]
since = 2026-07-09
details = "The qiskit requirement in the qiskit-algorithms release on PyPI allows a not-yet-released major version of Qiskit"
subtest = "pypi:qiskit-algorithms"
```

- `since` is the date the check up started failing. It is **not** reset while the check up keeps failing, so `since` + cure period is the deadline.
- `details` is the assertion message of the checker: the concrete reason, with the offending package, URL or date.
- `subtest` is the place of the project the record is about, for a check up that reads several of them (see below).
- `discussion` and `source` may point to the issue where the situation is being discussed or tracked.

A passing check up leaves no trace: if the failure is fixed, the whole `[[checks.<ID>]]` table disappears on the next weekly run, and with it the deadline.

### One record per failing place

Some check ups ask the same question of every place a project declares something. [`[Q03]`](checkups.md#Q03), for instance, wants a cap on the major version of the qiskit dependency, and a project can declare that dependency in a published distribution, in a packaging manifest of its repository and in any number of requirements files.
Each of those is a `subtest` of the check up, and each failing one gets **its own table**, which is why `[[checks.<ID>]]` is an array:

```toml
[[checks.Q03]]
since = 2026-10-02
details = "The qiskit requirement in requirements-dev.txt allows a not-yet-released major version of Qiskit"
subtest = "requirements:requirements-dev.txt"
xfailed = "A lint environment, pinned on purpose"

[[checks.Q03]]
since = 2026-04-01
details = "The qiskit requirement in requirements.txt allows a not-yet-released major version of Qiskit"
subtest = "requirements:requirements.txt"
```

Each record is on its own: the explanation above applies to the lint file only, so the other one keeps counting, and each one counts from its own `since`, so a file that starts failing later gets the full cure period rather than inheriting a deadline.
A record with no `subtest` is about the project as a whole, which is what a check up with one answer per member records, and what an explanation written before the places were recorded still means.

### Check ups that are not tests

Some criteria cannot be tested automatically: whether a project [interfaces with Qiskit or the IBM Quantum services in a meaningful way](checkups.md#000), for example, or whether a primitive implementation is [V2-compatible](checkups.md#020).
Those check ups have no `checker`.
Instead, they are created by a human and carry a `source`, the URL of the GitHub issue where the problem is tracked, usually in the project's own repository:

```toml
[[checks.Q20]]
since = 2026-09-15
source = "https://github.com/rigetti/qiskit-rigetti/issues/53"
```

For these, the weekly run does not execute a test: it looks at the state of that issue.
If the issue is closed, that is noted in `details` (`the source issue is closed as completed`, for instance) and a human decides what to do.
A closed issue does not remove the check up by itself, because closing an issue does not necessarily mean the situation is solved.

### A URL that does not resolve

Most check ups read only the member file, which is what makes the weekly run fast and
independent of two dozen external hosts being up. Asking whether a link still works cannot be
answered that way, so it is split in two: the daily run asks, and the check up reads the answer.

`python manager.py members update_urls` requests URL a project submitted (`url`,
`website`, `documentation`, `reference_paper` and each entry of `packages`) and records a dead
one **in the field itself**, by replacing the scheme:

```toml
url = "status-404://<domain>.com/<non-existing>/<project>"
website = "status-404://<broken-url>.org"
```

The scheme is `status-<code>://`, where the code is the HTTP status that was answered. 
The rest of the URL is kept exactly as it was, which is
deliberate: it is the only record of what the link was meant to be, and therefore the only clue
for fixing it. [`[016]`](checkups.md#016) is the check up that reads the scheme, so it needs no
network of its own.

### Expected failures

A check up can be failing for a good reason.
In that case, a maintainer of the Qiskit Ecosystem adds an `xfailed` entry with the explanation, and the failure stops counting towards the membership status:

```toml
[[checks.G07]]
xfailed = "The project is feature-complete and the maintainers still answer issues"
xfailed_until = 2027-01-31
```

`xfailed_until` is optional and makes the explanation expire.
An explanation without it never expires.
Once the date passes, the check up is evaluated as a regular one again, which is a way of saying _"this is fine for now, let us look at it again in six months"_.

### The whole list

Every check up, with the projects that are currently failing it, is listed in
[Check ups](checkups.md).

## For project maintainers

Your project is a member of the Qiskit Ecosystem, and the [check ups](#check-ups) above run on it every week.
Here is what that means in practice.

### Where to see how your project is doing

Your project page (`https://qiskit.github.io/ecosystem/p/<short uuid>/`) has a **Checkups** section.
If everything passes, it says _All good_.
Otherwise, it lists one line per failing check up: the icon is the [importance](#importance-and-cure-period), the `[ID]` links to [that check up](checkups.md), and the text is the concrete reason.

The [badge](badges.md) is the other signal: it turns orange when the project is _Under revision_, so adding it to your `README.md` is also a way of noticing that something needs your attention.

### What happens if a check up fails

Failing a check up is not an immediate removal, unless its importance is `CRITICAL`.
The project moves to the [_Under revision_](classifications.md#under-revision) status and the cure period of the check up starts counting from its `since` date.
If it is still failing (and unexplained) when the cure period is over, the project becomes [_Alumni_](classifications.md#alumni) and is removed from [the website](https://qisk.it/ecosystem).

Being _Alumni_ is reversible: a project can be reconsidered at any point by opening a pull request that removes the `member.status` entry from its TOML file.

### What you can do about it

1. **Fix it upstream.** Most check ups look at your repository or at your published packages, so the fix lives there: a release compatible with the latest Qiskit, a `LICENSE` file GitHub can recognize, a commit. The data is refreshed daily and the check ups run weekly, so give it a few days before worrying.
2. **Fix the metadata.** Some check ups are about what the Qiskit Ecosystem knows about your project (a broken URL, a too-long description, a wrong category). Those are fixed in your project's TOML file, either with a pull request to [this repository](https://github.com/Qiskit/ecosystem) or by [opening an update issue](https://github.com/Qiskit/ecosystem/issues/new?template=02_update.yml).
   One exception: a URL recorded as `status-404://...` is a link we found to be dead, and the record clears itself once the page answers again, so if the page has moved it is the address that needs updating, and if you have restored it there is nothing to do here.
3. **Explain it.** If a check up genuinely does not apply to your project, say so in an issue. If we agree, it is recorded as an [expected failure](#expected-failures) and stops affecting your status.
4. **Declare your support expectations.** A project that is intentionally not maintained anymore is not a problem, as long as it says so: setting the [maturity](classifications.md#maturity) to `as-is` or `deprecated` marks it as [_Unmaintained_](classifications.md#unmaintained) and exempts it from the activity check ups.

### Where to ask

- Open an issue in [the Qiskit Ecosystem repository](https://github.com/Qiskit/ecosystem/issues).
- Ask in the [`#qiskit-ecosystem` Slack channel](https://qiskit.slack.com/archives/C04RHE56N93) ([sign up](https://qisk.it/join-slack) if you are not in the workspace yet).

## Architecture

The rest of this page is about how the repository itself is put together, which is what you
need when changing the Qiskit Ecosystem rather than taking part in it.

Everything is designed to run through GitHub Actions, so the `ecosystem` Python package is a
runner of CLI commands to be executed from steps in those workflows. There is no server and no
database: the member files in the repository are the data, and the website is a build artifact.

The entrypoint is the ``manager.py`` file in the root of the repository.

```shell
python manager.py <CMD> <NAME_OF_FUNCTION_IN_MANAGER_FILE> <POSITIONAL_ARGUMENT> [FLAGS]
```

The commands that run the check ups (`members update_checkups` and `members update_status`) are
the ones described in [When automation runs](#when-automation-runs).

### Storage

We store each member of the ecosystem as a TOML file under
[`resources/members`](https://github.com/Qiskit/ecosystem/tree/main/resources/members);
these are the files you should edit when adding / updating members to the
ecosystem. Access to these files is handled programmatically through the
[`DAO`](https://github.com/Qiskit/ecosystem/blob/main/ecosystem/dao.py)
class.

### Webpage

This documentation site is built with [ProperDocs](https://properdocs.org) (the drop-in
continuation of MkDocs 1.x) from the `docs/` directory, configured in `properdocs.yml`.
Some of its pages are not written by hand: the project pages under `docs/p/` are generated at build
time from the member files, and the tables injected with `read_raw`/`read_json` come from
`docs/assets/`, which is regenerated by `python manager.py members update_docs_assets`.

To build everything, run:

```sh
tox -e website
```

The result lands in `website/`, and a GitHub action publishes it on every push to main.
Besides the pages, the command generates:

- `website/ecosystem.json`, the machine-readable dump of all the member data,
- `website/b/`, the [shields.io](https://shields.io) endpoints behind the [badges](badges.md),
- `website/index.html`, an HTML file that redirects to the ecosystem page. This is needed because we
  used to host the ecosystem page on GitHub pages, so it overwrites the index that ProperDocs generates.

### Calendar

The Qiskit SDK release schedule lives in
[`resources/releases.toml`](https://github.com/Qiskit/ecosystem/blob/main/resources/releases.toml),
with one entry per minor release, newest first:

```toml
["2.7"]
stable = 2027-02-18
rc = 2027-02-04
freeze = 2027-01-21
milestone = "https://github.com/Qiskit/qiskit/milestone/95"
project_board = "https://github.com/orgs/Qiskit/projects/70"
release_summary = "https://www.ibm.com/quantum/blog/qiskit-2-7-release-summary"
```

The dates come from the [Qiskit milestones](https://github.com/Qiskit/qiskit/milestones).
Once a version is out, `stable` and `rc` are the PyPI upload dates (UTC) of `x.y.0` and
`x.y.0rc1`; `freeze` and the dates of unreleased versions stay the planned ones. Patch releases
are not listed. An entry for a major, such as `["1"]`, is only needed to override the rules below.

`tox -e website` turns that file into two outputs:

- `website/qiskit.ics` (`python manager.py calendar`), the feed behind the [calendar](calendar.md)
  page and [qisk.it/release-ical](https://qisk.it/release-ical). It has the feature freeze, release
  candidate and stable release of each minor, and the end of bugfix support and end of life of
  each major. The links of an entry go in its event description.
- `website/calendar/support.json` (`python manager.py support`), read by
  [endoflife.date/qiskit](https://endoflife.date/qiskit) to keep its support dates up to date.

Support dates follow the [versioning policy](https://qisk.it/semver):

- a minor gets bugfix and security support until the next minor of its major is released;
- a major gets bugfix support for 6 months and security support for 12 months after the next
  major's `x.0`. Until the next major is in `releases.toml`, its end dates are unknown;
- the last minor of a major is its LTS, and has the support dates of the major;
- `bugfix_until` and `security_until`, set on a minor or on a major entry, override the rules.
  For example, `["1"]` sets the actual end of 1.x support: bugfixes until 1.4.5, security fixes
  until 1.4.6.

`support.json` only lists cycles that are already released, because endoflife.date raises an
alert for every cycle that its product page does not declare. Once a major reaches its end of
life, its minors are dropped and only the major (labelled `v1`, `v2`...) stays. The link of each
cycle is its `release_summary`, or the one of its `x.0` for a major.

To keep both up to date:

1. When a release gets a milestone, add its entry with the planned dates.
2. When it is out, replace `stable` and `rc` with the PyPI dates, and add `release_summary` once
   the blog post is published.
3. endoflife.date does not add new cycles by itself: the first release of a minor (or a major)
   still needs its `releaseCycle` declared in
   [`products/qiskit.md`](https://github.com/endoflife-date/endoflife.date/blob/master/products/qiskit.md).
   Everything else (dates, LTS, label, link, and the latest patch from PyPI) is filled in by their
   bot.
