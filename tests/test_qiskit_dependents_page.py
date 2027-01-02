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

"""Tests for the `pypi/qiskit-dependents.md` page"""

import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

from ecosystem.docs.qiskit_dependents_page import (
    QiskitDependentsPage,
    requirements_through,
)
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

    def test_a_graph_per_dependent_with_its_paths(self):
        """A node per release, the requirement on the arrow, as Mermaid text"""
        self.paths(
            ("kiwi", "apple 2.0 (~=2.0) > qiskit 2.6.3 (<3)"),
            ("kiwi", "lime 3.0 > qiskit 2.6.3"),
        )
        self.assertIn(
            "\n".join(
                [
                    "**[kiwi](https://pypi.org/project/kiwi/)** 1.0",
                    "",
                    "```mermaid",
                    "flowchart LR",
                    '  n0["kiwi<br>1.0"]',
                    '  n1["apple<br>2.0"]',
                    '  n2["qiskit<br>2.6.3"]',
                    '  n3["lime<br>3.0"]',
                    '  n0 -->|"~=2.0"| n1',
                    '  n1 -->|"#lt;3"| n2',
                    "  n0 --> n3",
                    "  n3 --> n2",
                    "  classDef newest fill:#a7f0ba,stroke:#198038,color:#161616",
                    "  classDef behind fill:#fddc69,stroke:#8e6a00,color:#161616",
                    "  classDef old fill:#ffb3b8,stroke:#da1e28,color:#161616",
                    "```",
                ]
            ),
            self.rendered(),
        )

    def test_a_member_package_is_rounded_and_opens_its_page(self):
        """Matched on the normalized name, as deps.dev normalizes them"""
        self.paths(("kiwi", "qiskit-aer 0.18.4 > qiskit 2.6.3"))
        page = self.rendered({"Qiskit_Aer"})
        self.assertIn('  n1(["qiskit-aer<br>0.18.4"])', page)
        self.assertIn(
            '  click n1 href "../Qiskit_Aer/" "qiskit-aer in the Qiskit ecosystem"',
            page,
        )
        self.assertIn('  n0["kiwi<br>1.0"]', page)

    def test_the_newest_release_is_green(self):
        """Of any package, Qiskit included, as `qiskit_indirect_newest.csv` says"""
        self.paths(("kiwi", "apple 2.0 > qiskit 2.6.3"))
        self.metrics.qiskit_indirect_newest.write(
            {"kiwi": "1.0", "apple": "2.1", "qiskit": "2.6.3"}
        )
        page = self.rendered()
        self.assertIn("  class n0 newest", page)
        self.assertNotIn("class n1", page)
        self.assertIn("  class n2 newest", page)

    def test_a_qiskit_2_behind_the_newest_is_yellow(self):
        """And one before 2.0 is red, whatever the newest"""
        self.paths(
            ("kiwi", "qiskit 2.4.2"),
            ("lime", "qiskit 1.4.5"),
        )
        self.metrics.qiskit_indirect_newest.write({"qiskit": "2.6.3"})
        kiwi, lime = self.rendered().split("**[lime]")
        self.assertIn('  n1["qiskit<br>2.4.2"]\n  class n1 behind', kiwi)
        self.assertIn('  n1["qiskit<br>1.4.5"]\n  class n1 old', lime)

    def test_a_qiskit_before_2_is_red_with_no_newest_known(self):
        """It is old whatever came after it"""
        self.paths(("kiwi", "qiskit 0.46.3"))
        self.assertIn("  class n1 old", self.rendered())

    def test_an_arrow_ruling_out_the_newest_is_yellow(self):
        """Arrows count from 0 in the order written; a box at its newest has none"""
        self.paths(
            ("kiwi", "apple 2.0 (<2.1) > qiskit 2.4.2 (~=2.4.0)"),
            ("kiwi", "lime 3.0 (>=3) > qiskit 2.4.2"),
        )
        self.metrics.qiskit_indirect_newest.write({"apple": "2.1", "qiskit": "2.6.3"})
        page = self.rendered()
        self.assertIn("  linkStyle 0,1 stroke:#d2a106,stroke-width:3px\n```", page)

    def test_no_yellow_arrow_without_a_reason(self):
        """A requirement the newest meets, none at all, or a newest unknown"""
        self.paths(("kiwi", "apple 2.0 (>=1) > qiskit 2.4.2 > lime 1.0 (<2)"))
        self.metrics.qiskit_indirect_newest.write({"apple": "2.1", "qiskit": "2.6.3"})
        self.assertNotIn("linkStyle", self.rendered())

    def test_a_requirement_that_is_no_specifier_is_no_reason(self):
        """deps.dev's text is PEP 440, but a page must not fail on one that is not"""
        self.paths(("kiwi", "apple 2.0 (banana) > qiskit 2.6.3"))
        self.metrics.qiskit_indirect_newest.write({"apple": "2.1"})
        self.assertNotIn("linkStyle", self.rendered())

    def test_paths_through_the_same_release_merge(self):
        """A release is one node, and an arrow is drawn once"""
        self.paths(
            ("kiwi", "apple 2.0 > qiskit 2.6.3"),
            ("kiwi", "apple 2.0 > lime 3.0 > qiskit 2.6.3"),
        )
        page = self.rendered()
        self.assertEqual(1, page.count('["apple<br>2.0"]'))
        self.assertEqual(1, page.count("n0 --> n1"))

    def test_a_member_package_links_to_its_page(self):
        """Rather than to PyPI"""
        self.paths(("apple", "lime 2.0 > qiskit 2.6.3"))
        self.assertIn("**[apple](apple.md)** 1.0", self.rendered({"apple"}))


class TestRequirementsThrough(TestCase):
    """What the paths of one dependent ask of Qiskit, for its compatibility table"""

    @staticmethod
    def rows(*paths):
        """Stored rows of one dependent"""
        return [{"dependent": "kiwi", "version": "1.0", "path": p} for p in paths]

    def test_a_row_per_dependency_the_paths_start_at(self):
        """Named as the release declares it"""
        rows = self.rows(
            "apple 2.0 (~=2.0) > qiskit 2.6.3 (<3,>=2.0)",
            "lime 3.0 > qiskit 2.6.3 (>=1.0)",
        )
        self.assertEqual(
            [("apple~=2.0", "<3,>=2.0"), ("lime", ">=1.0")],
            [(r.via, r.specifier) for r in requirements_through(rows)],
        )

    def test_the_paths_through_one_dependency_apply_at_once(self):
        """Intersected, and the clauses that rule out no release dropped"""
        rows = self.rows(
            "apple 2.0 > qiskit 2.6.3 (<3,>=2.6.3)",
            "apple 2.0 > lime 3.0 > qiskit 2.6.3 (<3.0.0,>=2.3.0)",
        )
        (requirement,) = requirements_through(rows)
        self.assertEqual("<3,>=2.6.3", requirement.specifier)
        self.assertFalse(requirement.compatible_with_qiskit_v1)
        self.assertTrue(requirement.compatible_with_qiskit_v2)

    def test_no_requirement_at_the_end_is_any_qiskit(self):
        """A bare `qiskit`"""
        (requirement,) = requirements_through(self.rows("apple 2.0 > qiskit 2.6.3"))
        self.assertEqual(">=0", requirement.specifier)
