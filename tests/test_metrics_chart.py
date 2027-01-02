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

"""Tests for the time graphs of the metrics, in ecosystem/docs/metrics_chart.py"""

import json
from datetime import date
from unittest import TestCase
from unittest.mock import Mock

from ecosystem.docs.metrics_chart import MetricsChart, MonthlyChange

ROWS = [
    {"date": "2026-01-01", "member": "banana_1", "stars": "1"},
    {"date": "2026-01-02", "member": "banana_1", "stars": ""},
    {"date": "2026-01-03", "member": "banana_1", "stars": "3"},
]


class TestMetricsChart(TestCase):
    """A column of CSV rows, as a Vega-Lite line"""

    def chart(self):
        """The stars of `ROWS`"""
        return MetricsChart(title="GitHub stars", unit="stars").add(ROWS, "stars")

    def test_an_empty_cell_is_no_point(self):
        """Not a zero: the field was not there that day"""
        self.assertEqual(
            [{"date": "2026-01-01", "value": 1}, {"date": "2026-01-03", "value": 3}],
            self.chart().points,
        )

    def test_one_point_is_empty(self):
        """There is no line through a single sample"""
        self.assertTrue(MetricsChart("t", "u").add(ROWS[:1], "stars").is_empty)
        self.assertEqual([], MetricsChart("t", "u").add(ROWS[:1], "stars").lines())
        self.assertFalse(self.chart().is_empty)

    def test_a_row_holds_until_the_next(self):
        """The history has a row only when a value changed, so no slope between rows"""
        self.assertEqual(
            "step-after", self.chart().spec()["layer"][0]["mark"]["interpolate"]
        )

    def test_one_series_has_no_legend(self):
        """A repository is one line, and a legend would name it twice"""
        self.assertNotIn("color", self.chart().spec()["layer"][0]["encoding"])

    def test_several_packages_are_a_line_each(self):
        """Coloured by package, which the tooltip names first"""
        chart = MetricsChart("t", "u").add(ROWS, "stars", "a").add(ROWS, "stars", "b")
        encoding = chart.spec()["layer"][0]["encoding"]
        self.assertEqual("series", encoding["color"]["field"])
        self.assertEqual("series", encoding["tooltip"][0]["field"])

    def test_the_block_is_a_vegalite_fence(self):
        """What `mkdocs-charts-plugin` renders, with the data inline"""
        lines = self.chart().lines()
        self.assertEqual(["```vegalite", "```", ""], [lines[0], lines[2], lines[3]])
        self.assertEqual(
            self.chart().points, json.loads(lines[1])["layer"][0]["data"]["values"]
        )

    def test_a_line_along_zero_is_empty(self):
        """A repository nobody depends on has no dependents chart"""
        zeros = [{"date": f"2026-01-0{d}", "stars": "0"} for d in (1, 2, 3)]
        self.assertTrue(MetricsChart("t", "u").add(zeros, "stars").is_empty)


class TestMonthlyChange(TestCase):
    """A running total, as what it grew each month"""

    ROWS = [
        {"date": "2026-01-10", "stars": "10"},
        {"date": "2026-01-20", "stars": "12"},
        {"date": "2026-02-15", "stars": "15"},
        {"date": "2026-04-02", "stars": "16"},
    ]

    def chart(self, sampled):
        """The stars of `ROWS`, with those months sampled in the whole file"""
        return MonthlyChange("New stars", "new stars", sampled=set(sampled)).add(
            self.ROWS, "stars"
        )

    def test_a_bar_is_the_month_end_minus_the_month_before(self):
        """The first month has no month before it, so no bar"""
        chart = self.chart({"2026-01", "2026-02", "2026-03", "2026-04"})
        self.assertEqual(
            [("2026-02-01", 3), ("2026-03-01", 0), ("2026-04-01", 1)],
            [(p["date"], p["value"]) for p in chart.points],
        )

    def test_a_month_without_a_row_of_this_member_kept_its_value(self):
        """The history has a row only when the value changed, so March is a zero"""
        chart = self.chart({"2026-01", "2026-02", "2026-03", "2026-04"})
        self.assertEqual(0, chart.points[1]["value"])

    def test_a_month_nobody_sampled_and_the_one_after_have_no_bar(self):
        """Their delta would be two months of growth under one month's name"""
        chart = self.chart({"2026-01", "2026-02", "2026-04"})
        self.assertEqual(["2026-02-01"], [p["date"] for p in chart.points])

    def test_the_bars_run_to_the_last_month_sampled(self):
        """A member that stopped changing still gets its zeros up to today"""
        chart = self.chart({"2026-01", "2026-02", "2026-03", "2026-04", "2026-05"})
        self.assertEqual(("2026-05-01", 0), tuple(chart.points[-1].values()))

    def test_the_total_is_the_subtitle(self):
        """The running total is one number, not a second axis"""
        self.assertEqual(16, self.chart({"2026-01"}).total)

    def test_stacked_kinds_are_totalled_apart(self):
        """A sum of direct and indirect dependents is no number anybody reads"""
        rows = [
            {"date": "2026-01-01", "direct": "3", "indirect": "1"},
            {"date": "2026-02-01", "direct": "5", "indirect": "2"},
        ]
        sampled = Mock(months={"2026-01", "2026-02"})
        kinds = {"direct": "direct", "indirect": "indirect"}
        chart = MonthlyChange.stacked(sampled, rows, kinds, title="t", unit="u")
        self.assertEqual(["5 direct and 2 indirect in total"], chart.subtitles())
        self.assertEqual(
            [("direct", 2), ("indirect", 1)],
            [(p["series"], p["value"]) for p in chart.points],
        )

    def test_bars_by_month(self):
        """A bar per month, on a month axis"""
        spec = self.chart({"2026-01", "2026-02"}).spec()
        self.assertEqual("bar", spec["layer"][0]["mark"]["type"])
        self.assertEqual("yearmonth", spec["layer"][0]["encoding"]["x"]["timeUnit"])


class TestReleaseMarkers(TestCase):
    """The releases of a package, as dotted rules on its charts"""

    RELEASES = [
        {"version": "0.9", "date": "2025-12-01"},
        {"version": "1.0rc1", "date": "2026-01-01"},
        {"version": "1.0", "date": "2026-01-02"},
        {"version": "1.1.0-alpha", "date": "2026-01-02"},
        {"version": "1.1", "date": "2026-02-01"},
    ]

    def test_only_final_releases_within_the_chart(self):
        """Before the first sample, or a pre-release, is no marker"""
        chart = MetricsChart("t", "u", releases=self.RELEASES).add(ROWS, "stars")
        self.assertEqual(["1.0"], [r["version"] for r in chart.markers()])

    def test_markers_are_layers_and_a_subtitle(self):
        """A visible rule, a wider one to hover, and a line saying what they are"""
        spec = MetricsChart("t", "u", releases=self.RELEASES).add(ROWS, "stars").spec()
        self.assertEqual(
            ["line", "rule", "rule"], [l["mark"]["type"] for l in spec["layer"]]
        )
        self.assertEqual("dotted lines are releases", spec["title"]["subtitle"])

    def test_no_markers_no_layers(self):
        """A package without releases is the chart alone"""
        spec = MetricsChart("t", "u").add(ROWS, "stars").spec()
        self.assertEqual(1, len(spec["layer"]))
        self.assertNotIn("subtitle", spec["title"])

    def test_a_bar_covers_its_whole_month(self):
        """A release late in the last month sampled is under its bar"""
        rows = [
            {"date": "2026-01-10", "stars": "1"},
            {"date": "2026-02-03", "stars": "2"},
        ]
        releases = [{"version": "1.1", "date": "2026-02-20"}]
        chart = MonthlyChange(
            "t", "u", releases=releases, sampled={"2026-01", "2026-02"}
        ).add(rows, "stars")
        self.assertEqual(releases, chart.markers())
        self.assertEqual(
            ["2 in total", "dotted lines are releases"],
            chart.spec()["title"]["subtitle"],
        )


class TestTheAxis(TestCase):
    """Counts tick at whole numbers"""

    def test_a_small_scale_ticks_at_every_whole_number(self):
        """Zero included, where the scale starts"""
        spec = MetricsChart("t", "u").add(ROWS, "stars").spec()
        self.assertEqual(
            [0, 1, 2, 3], spec["layer"][0]["encoding"]["y"]["axis"]["values"]
        )

    def test_a_large_scale_is_left_to_vega(self):
        """Thousands of downloads get the usual ticks"""
        rows = [{"date": "2026-01-01", "n": "10"}, {"date": "2026-01-02", "n": "900"}]
        spec = MetricsChart("t", "u").add(rows, "n").spec()
        self.assertEqual({}, spec["layer"][0]["encoding"]["y"]["axis"])

    def test_stacked_bars_reach_their_sum(self):
        """Two kinds of dependents in one month are one bar"""
        chart = MonthlyChange("t", "u", sampled={"2026-01", "2026-02"})
        rows = [
            {"date": "2026-01-01", "a": "0", "b": "0"},
            {"date": "2026-02-01", "a": "2", "b": "3"},
        ]
        chart.add(rows, "a", "a").add(rows, "b", "b")
        self.assertEqual((0, 5), chart.extent())


class TestTotals(TestCase):
    """Several totals over time, a line each"""

    ROWS = [
        {"date": "2026-01-01", "direct": "3", "indirect": "1"},
        {"date": "2026-02-01", "direct": "5", "indirect": ""},
    ]

    def chart(self, last):
        """The `ROWS`, in a file whose newest sample is `last`"""
        sampled = Mock(last_sampled=Mock(return_value=date.fromisoformat(last)))
        kinds = {"direct": "direct", "indirect": "indirect"}
        return MetricsChart.totals(sampled, self.ROWS, kinds, title="t", unit="u")

    def test_a_line_per_kind_holds_to_the_newest_sample(self):
        """An empty cell is no point, and the last value holds until the file's end"""
        self.assertEqual(
            [
                ("2026-01-01", 3, "direct"),
                ("2026-02-01", 5, "direct"),
                ("2026-03-01", 5, "direct"),
                ("2026-01-01", 1, "indirect"),
                ("2026-03-01", 1, "indirect"),
            ],
            [
                (p["date"], p["value"], p["series"])
                for p in self.chart("2026-03-01").points
            ],
        )

    def test_a_line_sampled_up_to_the_end_is_as_it_is(self):
        """Only `indirect`, whose February cell is empty, is held"""
        points = self.chart("2026-02-01").points
        self.assertEqual(["direct", "direct"], [p["series"] for p in points[:2]])
        self.assertEqual(4, len(points))


class TestTheTimeAxis(TestCase):
    """Vega ticks hours on a chart of a few days"""

    def chart(self, *days):
        """A line through those days of January"""
        rows = [{"date": f"2027-01-{day:02d}", "n": "1"} for day in days]
        return MetricsChart("t", "u").add(rows, "n").spec()["layer"][0]["encoding"]["x"]

    def test_a_week_ticks_by_day(self):
        """The first weeks of a weekly sample"""
        self.assertEqual({"interval": "day"}, self.chart(1, 8)["axis"]["tickCount"])

    def test_a_longer_span_is_left_to_vega(self):
        """Months and years label themselves well"""
        self.assertNotIn("axis", self.chart(1, 30))
