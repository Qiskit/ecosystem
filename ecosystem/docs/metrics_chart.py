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

    def spec(self) -> dict:
        """The Vega-Lite specification.

        `step-after`: a row is the value from that day until the next row, and the history
        has a row only when the value changed, so a slope between two rows would be made up.
        """
        multiple = any("series" in p for p in self.points)
        tooltip = [
            {"field": "date", "type": "temporal", "title": "date"},
            {
                "field": "value",
                "type": "quantitative",
                "title": self.unit,
                "format": ",",
            },
        ]
        encoding = {
            "x": {"field": "date", "type": "temporal", "title": None},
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
            "mark": {
                "type": "line",
                "interpolate": "step-after",
                "point": {"size": 12, "opacity": 0},
            },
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
