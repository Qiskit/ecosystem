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
from dataclasses import dataclass, field

from ecosystem.metrics import MetricsStorage


@dataclass
class MetricsChart:
    """One metric over time, a line per series (a package, or the repository)"""

    title: str
    unit: str
    subtitle: str | None = None
    points: list[dict] = field(default_factory=list)

    #: fewer samples than this is a dot, not a trend
    MIN_POINTS = 2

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
        return chart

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
            "x": self.x(),
            "y": {"field": "value", "type": "quantitative", "title": self.unit},
            "tooltip": tooltip,
        }
        if multiple:
            encoding["color"] = {"field": "series", "type": "nominal", "title": None}
            tooltip.insert(0, {"field": "series", "type": "nominal", "title": " "})
        title = {"text": self.title}
        if self.subtitle:
            title["subtitle"] = self.subtitle
        return {
            "title": title,
            "data": {"values": self.points},
            "mark": self.mark(),
            "encoding": encoding,
        }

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

    def spec(self) -> dict:
        """The running total is the subtitle: one number, not a second axis"""
        spec = super().spec()
        if self.total:
            spec["title"].setdefault("subtitle", f"{self.total:,} in total")
        return spec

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
