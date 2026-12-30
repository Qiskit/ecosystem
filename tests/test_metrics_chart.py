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
from unittest import TestCase

from ecosystem.docs.metrics_chart import MetricsChart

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
        self.assertEqual("step-after", self.chart().spec()["mark"]["interpolate"])

    def test_one_series_has_no_legend(self):
        """A repository is one line, and a legend would name it twice"""
        self.assertNotIn("color", self.chart().spec()["encoding"])

    def test_several_packages_are_a_line_each(self):
        """Coloured by package, which the tooltip names first"""
        chart = MetricsChart("t", "u").add(ROWS, "stars", "a").add(ROWS, "stars", "b")
        encoding = chart.spec()["encoding"]
        self.assertEqual("series", encoding["color"]["field"])
        self.assertEqual("series", encoding["tooltip"][0]["field"])

    def test_the_block_is_a_vegalite_fence(self):
        """What `mkdocs-charts-plugin` renders, with the data inline"""
        lines = self.chart().lines()
        self.assertEqual(["```vegalite", "```", ""], [lines[0], lines[2], lines[3]])
        self.assertEqual(self.chart().points, json.loads(lines[1])["data"]["values"])

    def test_a_line_along_zero_is_empty(self):
        """A repository nobody depends on has no dependents chart"""
        zeros = [{"date": f"2026-01-0{d}", "stars": "0"} for d in (1, 2, 3)]
        self.assertTrue(MetricsChart("t", "u").add(zeros, "stars").is_empty)
