# This code is part of Qiskit.
#
# (C) Copyright IBM 2026.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at https://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

"""The member numbers that change every day, as a time series.

One CSV per source in `resources/metrics/`, one row per sample. The member files keep
what describes a project; a count on a given day is a sample, so it is appended here
rather than overwriting yesterday's value in the TOML.

The TOML loses these fields on write (`MetricsStorage.strip`) and gets the latest sample
back on read (`MetricsStorage.inject`), so everything that reads a member sees the same
attributes as before.

`releases.csv` is the other kind: not a sample, but the list of releases of each package.
"""

import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Column:
    """A CSV column: either a section `field`, or the days since the date field `since`"""

    name: str
    field: str | None = None
    since: str | None = None

    def value(self, section, on: date) -> int | None:
        """This column of a section, an object or a TOML dict, on the date `on`"""
        if self.since:
            since = self.as_date(self.read(section, self.since))
            return (on - since).days if since else None
        return self._as_int(self.read(section, self.field))

    @staticmethod
    def read(section, name):
        """A field of a section, whether it is an object or a TOML dict"""
        if isinstance(section, dict):
            return section.get(name)
        return getattr(section, name, None)

    @staticmethod
    def as_date(value) -> date | None:
        """A date, a datetime or an ISO string, as a date"""
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value)[:10])

    @staticmethod
    def _as_int(value) -> int | None:
        if value is None or value == "":
            return None
        return int(value)


@dataclass(frozen=True)
class Source:
    """A member section whose numbers go to `<section>.csv`"""

    section: str
    columns: tuple[Column, ...]
    per_package: bool = True

    @property
    def key_columns(self) -> tuple[str, ...]:
        """The columns that identify a sample"""
        return ("date", "member", "package") if self.per_package else ("date", "member")

    @property
    def header(self) -> list[str]:
        """The CSV header"""
        return [*self.key_columns, *(c.name for c in self.columns)]

    @property
    def fields(self) -> list[str]:
        """The section fields that live in the CSV, not in the TOML"""
        return [c.field for c in self.columns if c.field]

    def sections(self, member) -> list[tuple[str | None, object]]:
        """The (package, section) pairs of a member, an object or a TOML dict"""
        value = Column.read(member, self.section)
        if not value:
            return []
        if not self.per_package:
            return [(None, value)]
        return [
            (Column.read(section, "package_name"), section)
            for section in value
            if Column.read(section, "package_name")
        ]

    def sample(self, section, on: date) -> dict:
        """{column: value}: one section on the date `on`"""
        return {column.name: column.value(section, on) for column in self.columns}

    def rows(self, member_id: str, member, on: date) -> list[dict]:
        """The CSV rows of a member on the date `on`.

        A row with no value at all is dropped: it says nothing a missing row would not.
        """
        rows = []
        for package, section in self.sections(member):
            values = self.sample(section, on)
            if all(v is None for v in values.values()):
                continue
            row = {"date": on.isoformat(), "member": member_id}
            if self.per_package:
                row["package"] = package
            rows.append(row | values)
        return rows

    def strip(self, member_dict: dict):
        """Removes, in place, the fields of this source from a TOML dict"""
        for _, section in self.sections(member_dict):
            if isinstance(section, dict):
                for field in self.fields:
                    section.pop(field, None)

    def key(self, row: dict) -> tuple:
        """What identifies a row: two rows with the same key are the same sample"""
        return tuple(row.get(k) or "" for k in self.key_columns)

    def newest(self, rows: list[dict]) -> dict:
        """{(member, package): {field: value}}: the fields of the newest row of each.

        Newest by date, and by position within a date, so a re-run on the same day wins.
        An empty cell is a field the member does not have, as a missing key in the TOML.
        """
        newest = {}
        for position, row in enumerate(rows):
            ident = (row["member"], row.get("package") or None)
            order = (row["date"], position)
            if order >= newest.get(ident, (("", -1), None))[0]:
                newest[ident] = (order, row)
        return {
            ident: {
                c.field: int(row[c.name])
                for c in self.columns
                if c.field and row.get(c.name) not in (None, "")
            }
            for ident, (_, row) in newest.items()
        }


SOURCES = (
    Source(
        "github",
        (
            Column("stars", "stars"),
            Column("dependent_repositories", "total_dependent_repositories"),
            Column("dependent_packages", "total_dependent_packages"),
            Column("contributors", "estimated_contributors"),
            Column("days_since_last_commit", since="last_commit"),
        ),
        per_package=False,
    ),
    Source(
        "pypi",
        (
            Column("last_month_downloads", "last_month_downloads"),
            Column("last_180_days_downloads", "last_180_days_downloads"),
        ),
    ),
    Source(
        "crates",
        (
            Column("total_downloads", "total_downloads"),
            Column("last_90_days_downloads", "last_90_days_downloads"),
        ),
    ),
    Source(
        "julia",
        (
            Column("total_downloads", "total_downloads"),
            Column("monthly_downloads", "monthly_downloads"),
            Column("estimated_unique_users", "estimated_unique_users"),
        ),
    ),
)


#: The dependents of each package, a sample a week: deps.dev's for PyPI
#: (`ecosystem.deps_dev`), crates.io's for crates (`crates.CratesDependents`). No member
#: section has them, so they never reach the TOML; Qiskit is the row with no member
DEPENDENTS = {
    section: Source(f"{section}_dependents", (Column("direct"), Column("indirect")))
    for section in ("pypi", "crates")
}


class MetricsFile:
    """The CSV of one source: read once per change on disk, appended to, compacted"""

    def __init__(self, source: Source, path: Path):
        self.source = source
        self.path = path
        self._stamp = None
        self._rows = []
        self._latest = {}
        self._series = {}
        self._months = set()

    def read(self) -> list[dict]:
        """All the rows, as strings, in file order"""
        if not self.path.exists():
            return []
        stat = self.path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp != self._stamp:
            with open(self.path, newline="") as file:
                self._rows = list(csv.DictReader(file))
            self._latest = self.source.newest(self._rows)
            self._series = {}
            for row in self._rows:
                ident = (row["member"], row.get("package") or None)
                self._series.setdefault(ident, []).append(row)
            for rows in self._series.values():
                rows.sort(key=lambda row: row["date"])
            self._months = {row["date"][:7] for row in self._rows}
            self._stamp = stamp
        return self._rows

    def last_sampled(self) -> date | None:
        """The newest date in the file"""
        dates = [row["date"] for row in self.read()]
        return date.fromisoformat(max(dates)) if dates else None

    @property
    def months(self) -> set[str]:
        """The months (`YYYY-MM`) with a row of anybody: when the source was sampled"""
        self.read()
        return self._months if self.path.exists() else set()

    def series(self, member_id: str, package: str | None = None) -> list[dict]:
        """The rows of one member, or of one of its packages, oldest first"""
        self.read()
        if not self.path.exists():
            return []
        return self._series.get((member_id, package), [])

    def latest(self) -> dict:
        """{(member, package): {field: value}}, see `Source.newest`"""
        self.read()
        return self._latest if self.path.exists() else {}

    def inject(self, member_id: str, member_dict: dict):
        """Adds, in place, the latest sample of a member to its TOML dict.

        A value the TOML still carries wins: it is a file not migrated yet.
        """
        pairs = self.source.sections(member_dict)
        if not pairs:
            return
        latest = self.latest()
        for package, section in pairs:
            for field, value in latest.get((member_id, package), {}).items():
                section.setdefault(field, value)

    def append(self, rows: list[dict]):
        """Appends rows, writing the header on a new file.

        A file with another header, from before a column was added or removed, is
        rewritten with the current one first, or the new rows would land in the wrong
        columns.
        """
        if not rows:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists() or self.path.stat().st_size == 0
        if not new:
            with open(self.path, newline="") as file:
                if next(csv.reader(file), []) != self.source.header:
                    self.compact()
        with open(self.path, "a", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=self.source.header)
            if new:
                writer.writeheader()
            writer.writerows(rows)

    def compact(self):
        """Rewrites the file with one row per sample key, the last written, sorted"""
        if not self.path.exists():
            return
        deduplicated = {self.source.key(row): row for row in self.read()}
        with open(self.path, "w", newline="") as file:
            writer = csv.DictWriter(
                file, fieldnames=self.source.header, extrasaction="ignore"
            )
            writer.writeheader()
            writer.writerows(deduplicated[k] for k in sorted(deduplicated))


class ReleasesFile:
    """`releases.csv`: every release of every package, as its registry lists them.

    Not a sample: the registry gives the whole list every time, so recording a package
    replaces its rows. A list of dates, rather than the days since the last one, is what
    a chart can mark.
    """

    HEADER = ["member", "source", "package", "version", "date"]

    def __init__(self, path: Path):
        self.path = path
        self._stamp = None
        self._releases = {}

    def read(self) -> dict:
        """{(member, source, package): {version: date}}, the dates as strings"""
        if not self.path.exists():
            self._stamp, self._releases = None, {}
            return self._releases
        stat = self.path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp != self._stamp:
            self._releases = {}
            with open(self.path, newline="") as file:
                for row in csv.DictReader(file):
                    ident = (row["member"], row["source"], row["package"])
                    self._releases.setdefault(ident, {})[row["version"]] = row["date"]
            self._stamp = stamp
        return self._releases

    @staticmethod
    def from_pypi(pypi_json: dict) -> dict:
        """{version: date of its first upload} out of a PyPI JSON, yanked ones left out"""
        return {
            version: Column.as_date(min(f["upload_time"] for f in files))
            for version, files in (pypi_json or {}).get("releases", {}).items()
            if files and not all(f.get("yanked") for f in files)
        }

    def releases(self, member_id: str, source: str, package: str) -> list[dict]:
        """[{"version", "date"}] of a package, oldest first"""
        versions = self.read().get((member_id, source, package), {})
        return [
            {"version": version, "date": day}
            for version, day in sorted(versions.items(), key=lambda item: item[1])
        ]

    def record(self, member_id: str, source: str, package: str, releases: dict):
        """Replaces the releases of a package with {version: date}; none is a no-op"""
        if not releases:
            return
        versions = {version: str(day)[:10] for version, day in releases.items()}
        ident = (member_id, source, package)
        everything = self.read()
        if everything.get(ident) == versions:
            return
        everything = {**everything, ident: versions}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(self.HEADER)
            for key in sorted(everything):
                for version, day in sorted(
                    everything[key].items(), key=lambda item: (item[1], item[0])
                ):
                    writer.writerow([*key, version, day])


class IndirectDependentsFile:
    """`qiskit_indirect_dependents.csv`: who reaches Qiskit through other packages, how.

    A row per path, the shortest first, rewritten every week: it is a list of today's
    graphs, not a series.
    """

    HEADER = ["dependent", "version", "qiskit_version", "path"]

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> list[dict]:
        """The rows, in file order"""
        if not self.path.exists():
            return []
        with open(self.path, newline="") as file:
            return list(csv.DictReader(file))

    def write(self, rows: list[dict]):
        """Replaces the file, sorted by dependent and keeping each one's path order"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        order = {id(row): position for position, row in enumerate(rows)}
        with open(self.path, "w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=self.HEADER)
            writer.writeheader()
            writer.writerows(
                sorted(rows, key=lambda r: (r["dependent"].lower(), order[id(r)]))
            )


class NewestReleasesFile:
    """`qiskit_indirect_newest.csv`: the newest release of every package on those paths.

    Taken with the paths, so a graph can tell a release that is the newest from one that
    is behind, as they were that week.
    """

    HEADER = ["package", "version"]

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> dict[str, str]:
        """{package: newest version}"""
        if not self.path.exists():
            return {}
        with open(self.path, newline="") as file:
            return {row["package"]: row["version"] for row in csv.DictReader(file)}

    def write(self, newest: dict[str, str | None]):
        """Replaces the file, sorted by package; a package with no version is left out"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(self.HEADER)
            writer.writerows(
                (name, newest[name])
                for name in sorted(newest, key=str.lower)
                if newest[name]
            )


class MetricsStorage:
    """The `resources/metrics/` files: the samples, the releases and the dependents"""

    def __init__(self, root_path):
        self.metrics_dir = Path(root_path, "metrics")
        self.files = {
            source.section: MetricsFile(
                source, self.metrics_dir / f"{source.section}.csv"
            )
            for source in SOURCES
        }
        self.releases = ReleasesFile(self.metrics_dir / "releases.csv")
        self.dependents = {
            section: MetricsFile(source, self.metrics_dir / f"{source.section}.csv")
            for section, source in DEPENDENTS.items()
        }
        self.qiskit_indirect_dependents = IndirectDependentsFile(
            self.metrics_dir / "qiskit_indirect_dependents.csv"
        )
        self.qiskit_indirect_newest = NewestReleasesFile(
            self.metrics_dir / "qiskit_indirect_newest.csv"
        )

    @staticmethod
    def today() -> date:
        """The sample date, in UTC like the daily run"""
        return datetime.now(timezone.utc).date()

    @staticmethod
    def strip(member_dict: dict) -> dict:
        """Removes, in place, the fields that live in the CSVs from a TOML dict"""
        for source in SOURCES:
            source.strip(member_dict)
        return member_dict

    def inject(self, member_id: str, member_dict: dict) -> dict:
        """Adds, in place, the latest samples to a member dict read from TOML"""
        for metrics_file in self.files.values():
            metrics_file.inject(member_id, member_dict)
        return member_dict

    def record(self, member_id: str, member, on: date, sections=None):
        """Appends the samples of a member, an object or a TOML dict, on the date `on`.

        `sections` narrows it to those that were fetched; None is all of them.
        """
        for section, metrics_file in self.files.items():
            if sections is None or section in sections:
                metrics_file.append(metrics_file.source.rows(member_id, member, on))
                for package, data in metrics_file.source.sections(member):
                    self.releases.record(
                        member_id, section, package, Column.read(data, "releases")
                    )

    def compact(self):
        """Compacts every file, see `MetricsFile.compact`"""
        for metrics_file in [*self.files.values(), *self.dependents.values()]:
            metrics_file.compact()
