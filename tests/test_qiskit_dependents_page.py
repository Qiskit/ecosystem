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

"""Tests for the `qiskit-dependents.md` page"""

import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

from ecosystem.docs.qiskit_dependents_page import QiskitDependentsPage
from ecosystem.metrics import MetricsStorage


class TestQiskitDependentsPage(TestCase):
    """The page, out of an empty temporary `resources/`"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.path)
        self.metrics = MetricsStorage(self.path)

    def sample(self, month, direct, indirect):
        """Qiskit's counts, as `ci update_dependents` appends them"""
        self.metrics.dependents["pypi"].append(
            [
                {
                    "date": f"2026-{month:02d}-01",
                    "member": "",
                    "package": "qiskit",
                    "direct": direct,
                    "indirect": indirect,
                }
            ]
        )

    def paths(self, *rows):
        """`qiskit_indirect_dependents.csv`, a (dependent, path) per row"""
        self.metrics.qiskit_indirect_dependents.write(
            [
                {
                    "dependent": dependent,
                    "version": "1.0",
                    "qiskit_version": "2.6.3",
                    "path": path,
                }
                for dependent, path in rows
            ]
        )

    def rendered(self, members=frozenset()):
        """The whole page, as one string"""
        return "\n".join(QiskitDependentsPage(self.metrics, members).lines())

    def test_the_latest_counts(self):
        """Before there are months enough for a bar"""
        self.sample(1, 570, 109)
        self.assertIn(
            "On 2026-01-01, **570** packages on PyPI have a release that depends on "
            "`qiskit` directly, and **109** only through other packages.",
            self.rendered(),
        )

    def test_the_months_are_bars_of_both_kinds(self):
        """Stacked, with both totals in the subtitle"""
        for month, direct, indirect in ((1, 500, 100), (2, 520, 104), (3, 570, 109)):
            self.sample(month, direct, indirect)
        self.assertIn(
            '"subtitle":"570 direct and 109 indirect in total"', self.rendered()
        )

    def test_the_totals_and_the_months_side_by_side(self):
        """A line of the totals next to the bars"""
        for month, direct, indirect in ((1, 500, 100), (2, 520, 104), (3, 570, 109)):
            self.sample(month, direct, indirect)
        page = self.rendered()
        self.assertIn('<div class="grid" markdown>', page)
        self.assertLess(
            page.index('"text":"Dependent packages"'),
            page.index('"text":"New dependent packages per month"'),
        )

    def test_one_sample_is_no_chart(self):
        """And no empty grid either"""
        self.sample(1, 570, 109)
        page = self.rendered()
        self.assertNotIn("vegalite", page)
        self.assertNotIn('<div class="grid"', page)

    def test_not_sampled_yet(self):
        """A page all the same, since the navigation names it"""
        page = self.rendered()
        self.assertIn("# Qiskit dependents", page)
        self.assertIn("deps.dev has not been sampled yet.", page)
        self.assertNotIn("## Indirect dependents", page)

    def test_a_row_per_dependent_with_its_paths(self):
        """The steps of a path as arrows, a path per line of the cell"""
        self.paths(
            ("kiwi", "apple 2.0 (~=2.0) > qiskit 2.6.3 (<3)"),
            ("kiwi", "lime 3.0 > qiskit 2.6.3"),
        )
        self.assertIn(
            "| [kiwi](https://pypi.org/project/kiwi/) | 1.0 | 2.6.3 "
            "| [apple](https://pypi.org/project/apple/) 2.0 (~=2.0) → "
            "[qiskit](https://pypi.org/project/qiskit/) 2.6.3 (<3)"
            "<br>[lime](https://pypi.org/project/lime/) 3.0 → "
            "[qiskit](https://pypi.org/project/qiskit/) 2.6.3 |",
            self.rendered(),
        )

    def test_a_member_package_links_to_its_page(self):
        """Rather than to PyPI"""
        self.paths(("kiwi", "apple 2.0 > qiskit 2.6.3"))
        self.assertIn("[apple](pypi/apple.md) 2.0", self.rendered({"apple"}))
