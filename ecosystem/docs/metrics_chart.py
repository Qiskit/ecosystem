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

"""A time graph of one column of `resources/metrics/*.csv`, as a `vegalite` block."""

import json
from datetime import date
from dataclasses import dataclass, field

from packaging.version import InvalidVersion, Version

from ecosystem.metrics import MetricsStorage


@dataclass
class MetricsChart:
    """One metric over time, a line per series (a package, or the repository)"""

    title: str
    unit: str
    subtitle: str | None = None
    points: list[dict] = field(default_factory=list)
    releases: list[dict] = field(default_factory=list)

    #: fewer samples than this is a dot, not a trend
    MIN_POINTS = 2
    #: sections whose packages have a list in `releases.csv`
    RELEASED = ("pypi", "crates")

    def add(self, rows: list[dict], column: str, series: str | None = None):
        """Adds the non-empty `column` of some CSV rows as one series"""
        for row in rows:
            if row.get(column) not in (None, ""):
                point = {"date": row["date"], "value": int(row[column])}
                if series:
                    point["series"] = series
                self.points.append(point)
        return self

    @classmethod
    def from_metrics(  # pylint: disable=too-many-arguments
        cls,
        metrics: MetricsStorage,
        section: str,
        column: str,
        member_id: str,
        packages: list[str | None],
        **kwargs,
    ) -> "MetricsChart":
        """The `column` of `section` for some packages of a member, a series each.

        `packages` is `[None]` for a section with no packages, like `github`.
        """
        chart = cls(**kwargs)
        for package in packages:
            series = metrics.files[section].series(member_id, package)
            chart.add(series, column, package if len(packages) > 1 else None)
        if section in cls.RELEASED and len(packages) == 1:
            # the releases of several packages on one chart are noise, not markers
            chart.releases = metrics.releases.releases(member_id, section, packages[0])
        return chart

    @classmethod
    def totals(cls, metrics_file, rows: list[dict], kinds: dict, **kwargs):
        """The totals of several kinds, {column: name}, a line each.

        A line holds to the newest sample of the file: a file with a row only when the
        value changed would end it at the last change.
        """
        chart = cls(**kwargs)
        last = metrics_file.last_sampled()
        for column, name in kinds.items():
            kept = [row for row in rows if row.get(column) not in (None, "")]
            if kept and last and kept[-1]["date"] < last.isoformat():
                kept.append(kept[-1] | {"date": last.isoformat()})
            chart.add(kept, column, name)
        return chart

    @staticmethod
    def is_final(version: str) -> bool:
        """Not a pre-release or a dev release, which would crowd the markers"""
        try:
            parsed = Version(version)
        except InvalidVersion:
            return "-" not in version  # a semver pre-release, like a crate's 1.0.0-rc.1
        return not (parsed.is_prerelease or parsed.is_devrelease)

    def span(self) -> tuple[str, str]:
        """The first and last date the chart covers"""
        dates = [point["date"] for point in self.points]
        return min(dates), max(dates)

    def markers(self) -> list[dict]:
        """The final releases within the chart's dates"""
        if not self.points:
            return []
        first, last = self.span()
        return [
            release
            for release in self.releases
            if first <= release["date"] <= last and self.is_final(release["version"])
        ]

    @property
    def is_empty(self) -> bool:
        """Too few points to draw a line through any series, or a line along zero.

        Most repositories have no dependents at all, and a flat zero says nothing.
        """
        counts = {}
        for point in self.points:
            counts[point.get("series")] = counts.get(point.get("series"), 0) + 1
        too_few = all(count < self.MIN_POINTS for count in counts.values())
        return too_few or not any(point["value"] for point in self.points)

    def mark(self) -> dict:
        """`step-after`: a row is the value from that day until the next row.

        The history has a row only when the value changed, so a slope between two rows
        would be made up.
        """
        return {
            "type": "line",
            "interpolate": "step-after",
            "point": {"size": 12, "opacity": 0},
        }

    def x(self) -> dict:
        """The time axis, and how the tooltip names a point on it"""
        return {"field": "date", "type": "temporal", "title": None}

    #: a chart spanning fewer days than this ticks once a day: Vega would tick hours
    SHORT_SPAN = 21

    def x_axis(self) -> dict:
        """The first weeks of a weekly sample, labelled as days, not 06 AM and 06 PM"""
        if not self.points:
            return {}
        first, last = (date.fromisoformat(day) for day in self.span())
        if (last - first).days >= self.SHORT_SPAN:
            return {}
        return {"format": "%b %d", "tickCount": {"interval": "day"}}

    def spec(self) -> dict:
        """The Vega-Lite specification"""
        multiple = any("series" in p for p in self.points)
        tooltip = [
            {**self.x(), "title": "date"},
            {
                "field": "value",
                "type": "quantitative",
                "title": self.unit,
                "format": ",",
            },
        ]
        encoding = {
            "x": self.x() | ({"axis": self.x_axis()} if self.x_axis() else {}),
            "y": {
                "field": "value",
                "type": "quantitative",
                "title": self.unit,
                "axis": self.y_axis(),
            },
            "tooltip": tooltip,
        }
        if multiple:
            encoding["color"] = {"field": "series", "type": "nominal", "title": None}
            tooltip.insert(0, {"field": "series", "type": "nominal", "title": " "})
        layers = [
            {"data": {"values": self.points}, "mark": self.mark(), "encoding": encoding}
        ]
        subtitles = self.subtitles()
        markers = self.markers()
        if markers:
            subtitles.append("dotted lines are releases")
            layers += self.release_layers(markers)
        title = {"text": self.title}
        if subtitles:
            title["subtitle"] = subtitles[0] if len(subtitles) == 1 else subtitles
        return {"title": title, "layer": layers}

    #: a scale narrower than this gets a tick at every whole number
    FEW_TICKS = 10

    def extent(self) -> tuple[int, int]:
        """The lowest and highest value drawn, and the zero the scale starts at"""
        values = [point["value"] for point in self.points]
        return min([0, *values]), max([0, *values])

    def y_axis(self) -> dict:
        """Counts on a small scale tick at whole numbers, not at half a star.

        Vega-Lite ignores `tickMinStep` here, so the ticks are given.
        """
        low, high = self.extent()
        if high - low > self.FEW_TICKS:
            return {}
        return {"values": list(range(low, high + 1)), "format": "d"}

    def subtitles(self) -> list[str]:
        """The lines under the title"""
        return [self.subtitle] if self.subtitle else []

    @staticmethod
    def release_layers(markers: list[dict]) -> list[dict]:
        """A dotted rule per release, and a wider invisible one to hover it"""
        encoding = {
            "x": {"field": "date", "type": "temporal"},
            "tooltip": [
                {"field": "version", "type": "nominal", "title": "release"},
                {"field": "date", "type": "temporal", "title": "date"},
            ],
        }
        data = {"values": markers}
        return [
            {
                "data": data,
                "mark": {"type": "rule", "color": "#888", "strokeDash": [2, 3]},
                "encoding": encoding,
            },
            {
                "data": data,
                "mark": {"type": "rule", "strokeWidth": 8, "opacity": 0},
                "encoding": encoding,
            },
        ]

    def lines(self) -> list[str]:
        """The `vegalite` fenced block, or nothing when there is no line to draw"""
        if self.is_empty:
            return []
        # one line: a point per day for years would be thousands of lines indented
        return [
            "```vegalite",
            json.dumps(self.spec(), separators=(",", ":")),
            "```",
            "",
        ]


@dataclass
class MonthlyChange(MetricsChart):
    """A running total as what it grew each month, a bar per month.

    A month gets a bar only when it and the month before it have samples, in the whole
    file and not only for this member: the delta across a month nobody sampled would be
    two months of growth under one month's name.
    """

    sampled: set[str] = field(default_factory=set)
    total: int = 0

    @classmethod
    def from_metrics(  # pylint: disable=too-many-arguments
        cls, metrics, section, column, member_id, packages, **kwargs
    ) -> "MonthlyChange":
        kwargs.setdefault("sampled", metrics.files[section].months)
        return super().from_metrics(
            metrics, section, column, member_id, packages, **kwargs
        )

    @classmethod
    def stacked(cls, metrics_file, rows: list[dict], kinds: dict, **kwargs):
        """A running total of several kinds, {column: name}, stacked in each bar.

        The subtitle names the totals apart: a sum of repositories and packages, or of
        direct and indirect dependents, is no number anybody reads.
        """
        chart = cls(sampled=metrics_file.months, **kwargs)
        totals = []
        for column, name in kinds.items():
            chart.add(rows, column, name)
            last = next((int(r[column]) for r in reversed(rows) if r.get(column)), 0)
            totals.append(f"{last:,} {name}")
        chart.subtitle = " and ".join(totals) + " in total"
        return chart

    def subtitles(self) -> list[str]:
        """The running total is the subtitle: one number, not a second axis"""
        if self.subtitle or not self.total:
            return super().subtitles()
        return [f"{self.total:,} in total"]

    def add(self, rows: list[dict], column: str, series: str | None = None):
        """Adds the month-to-month change of the non-empty `column` as one series"""
        month_end = {}
        for row in sorted(rows, key=lambda row: row["date"]):
            if row.get(column) not in (None, ""):
                month_end[row["date"][:7]] = int(row[column])
        if not month_end:
            return self
        self.total += month_end[max(month_end)]
        months = self._months(min(month_end), max(self.sampled | set(month_end)))
        previous, value = None, None
        for month in months:
            value = month_end.get(month, value)  # a month with no row kept its value
            if previous is not None and self._is_whole(month):
                point = {"date": f"{month}-01", "value": value - previous}
                if series:
                    point["series"] = series
                self.points.append(point)
            previous = value
        return self

    def x_axis(self) -> dict:
        """A bar a month never ticks hours"""
        return {}

    def span(self) -> tuple[str, str]:
        """A bar is a whole month, so the last one covers the days to its end"""
        first, last = super().span()
        return first, f"{last[:7]}-31"

    def extent(self) -> tuple[int, int]:
        """The series of a month are stacked, so its bar is their sum"""
        ups, downs = {0: 0}, {0: 0}
        for point in self.points:
            stack = ups if point["value"] > 0 else downs
            stack[point["date"]] = stack.get(point["date"], 0) + point["value"]
        return min(downs.values()), max(ups.values())

    def _is_whole(self, month: str) -> bool:
        """The month and the one before it were both sampled"""
        return month in self.sampled and self._months_before(month) in self.sampled

    @staticmethod
    def _months_before(month: str) -> str:
        year, number = map(int, month.split("-"))
        return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"

    @staticmethod
    def _months(first: str, last: str) -> list[str]:
        year, number = map(int, first.split("-"))
        months = []
        while f"{year:04d}-{number:02d}" <= last:
            months.append(f"{year:04d}-{number:02d}")
            year, number = (year + 1, 1) if number == 12 else (year, number + 1)
        return months

    def mark(self) -> dict:
        """Bars, rounded at the end away from zero"""
        return {"type": "bar", "cornerRadiusEnd": 2}

    def x(self) -> dict:
        return {
            "field": "date",
            "type": "temporal",
            "timeUnit": "yearmonth",
            "title": None,
        }
