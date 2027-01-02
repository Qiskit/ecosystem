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

"""Tests for the per-package pages in docs/pypi/"""

import shutil
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ecosystem.docs.pypi_page import PypiPage
from ecosystem.github import GitHubData
from ecosystem.docs.project_page import ProjectPage
from ecosystem.member import Member
from ecosystem.metrics import MetricsStorage
from ecosystem.pypi import PyPIData
from ecosystem.qiskit_requirement import QiskitRequirement

OWNER = "banana-org"
REPO = "banana-repo"
UUID = "banana00-0000-0000-0000-000000000000"


class PypiPageTestCase(TestCase):
    """A page about one published distribution, rendered from stored values only.

    The metrics are an empty temporary directory, not `resources/metrics/`.
    """

    def setUp(self) -> None:
        self.metrics_dir = Path(tempfile.mkdtemp())
        patcher = patch.object(ProjectPage, "metrics", MetricsStorage(self.metrics_dir))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.metrics_dir)

    @staticmethod
    def package(**kwargs):
        """A distribution as a member file stores it"""
        kwargs.setdefault("version", "1.0.0")
        kwargs.setdefault("last_release_date", "2026-01-15")
        return PyPIData(package_name="banana", **kwargs)

    def page(self, package=None, **kwargs):
        """The page about such a package, belonging to such a member"""
        project = Member(
            name="Banana",
            url=f"https://github.com/{OWNER}/{REPO}",
            uuid=UUID,
            maturity="experimental",
            github=GitHubData(owner=OWNER, repo=REPO),
            **kwargs,
        )
        return PypiPage(package or self.package(), project, "pypi/banana.md")

    def rendered(self, package=None, **kwargs):
        """The whole page, as one string"""
        return "\n".join(self.page(package, **kwargs).generate_all_lines())


class TestTheCardsStaySeparate(PypiPageTestCase):
    """Two cards in a `grid cards` list, not one.

    A card is a `-` list item and a blank line is what ends it, so a card whose last
    line is content swallows the next one. The compatibility table used to supply that
    blank line, and moving it out of the card merged the two.
    """

    def test_a_card_ends_with_a_blank_line(self):
        """Two list items in the grid, so two cards"""
        rendered = self.rendered(
            self.package(last_month_downloads=5, last_180_days_downloads=9)
        )
        cards = rendered[rendered.index("grid cards") :]

        self.assertEqual(2, cards.count("\n-   "))

    def test_the_cards_are_separated_without_the_table(self):
        """The distribution requires no qiskit, so nothing follows the downloads"""
        rendered = self.rendered(
            self.package(last_month_downloads=5, last_180_days_downloads=9)
        )

        self.assertNotIn("Qiskit compatibility", rendered)
        self.assertIn("\n\n-   ", rendered[rendered.index("grid cards") :])


class TestTheQiskitCompatibilitySection(PypiPageTestCase):
    """The table is a section of the page, not a bullet inside the card.

    A card is one column of a grid and the table has up to five columns of its own, so
    it never fitted; `pip-source/` renders it the same way.
    """

    def test_the_table_is_a_section_with_a_heading(self):
        """Its own heading, like the other sections of a page"""
        rendered = self.rendered(self.package(requires_qiskit="<3,>=2.0"))

        self.assertIn("### :simple-qiskit: Qiskit compatibility", rendered)
        self.assertIn("| Requires | V1 | V2 | Highest supported |", rendered)

    def test_the_section_sits_after_the_cards(self):
        """A reader meets the distribution before what it requires"""
        rendered = self.rendered(self.package(requires_qiskit="<3,>=2.0"))

        self.assertLess(
            rendered.index("</div>"), rendered.index("Qiskit compatibility")
        )

    def test_a_conditional_requirement_gets_a_row_naming_its_extra(self):
        """Two rows of one distribution need the extra to tell them apart"""
        rendered = self.rendered(
            self.package(
                requires=[
                    QiskitRequirement(specifier="<3,>=2.0", extra="qiskit"),
                    QiskitRequirement(specifier="<3,>=2.0", extra="benchmarking"),
                ]
            )
        )

        self.assertIn(
            "| Requires | Needed by | V1 | V2 | Highest supported |", rendered
        )
        self.assertIn("`[qiskit]`", rendered)
        self.assertIn("`[benchmarking]`", rendered)

    def test_a_package_requiring_no_qiskit_has_no_section(self):
        """Most distributions: nothing to say, so nothing is said"""
        self.assertNotIn("Qiskit compatibility", self.rendered())


class TestThePypiPage(PypiPageTestCase):
    """What a reader who arrived looking for the package needs"""

    def test_the_page_is_titled_after_the_package(self):
        """Not after the project: several packages can share one member file"""
        page = self.rendered()
        self.assertIn("# banana [:material-file-edit-outline:]", page)
        self.assertIn("resources/members/banana_banana00.toml", page)

    def test_the_description_is_the_package_summary(self):
        """The one PyPI shows, which is not necessarily the project description"""
        page = self.rendered(self.package(description="Compiles bananas"))
        self.assertIn("> Compiles bananas", page)

    def test_the_install_line_is_the_point_of_the_page(self):
        """Whatever else is on it, this is what a reader came for"""
        self.assertIn("```bash\npip install banana\n```", self.rendered())

    def test_the_pypi_project_page_is_linked(self):
        """As the stored URL, which is what PyPI itself reported"""
        page = self.rendered(self.package(url="https://pypi.org/project/banana/"))
        self.assertIn(
            ":simple-pypi: [https://pypi.org/project/banana/]"
            "(https://pypi.org/project/banana/)",
            page,
        )

    def test_the_link_is_built_from_the_name_when_none_was_fetched(self):
        """A package that was never fetched still has a page, and a predictable URL"""
        self.assertEqual("https://pypi.org/project/banana/", self.page().pypi_url)

    def test_the_package_card_carries_no_title(self):
        """The page is already about the package, so the card would repeat the name"""
        card = "\n".join(self.page().pypi_card())
        self.assertNotIn("PyPI `banana`", card)
        self.assertEqual("-   ", card.splitlines()[0])

    def test_the_project_card_links_back_to_the_project_page(self):
        """Which is the only way from here to the rest of what the ecosystem knows"""
        card = "\n".join(self.page().project_card())
        self.assertIn(
            ":material-code-tags: **Project** [Banana](../p/banana00.md)", card
        )
        self.assertIn("**Qiskit Ecosystem Member**", card)

    def test_the_front_matter_is_the_status_of_the_project(self):
        """The package has no status of its own; it is as retired as its project is"""
        self.assertIn("icon: material/account-remove", self.rendered(status="Alumni"))


class TestTheOverTimeSection(PypiPageTestCase):
    """The time graphs of a package page"""

    def sample_dependents(self, month, direct, indirect):
        """deps.dev's counts of the package, as `ci update_dependents` appends them"""
        ProjectPage.metrics.dependents["pypi"].append(
            [
                {
                    "date": f"2026-{month:02d}-01",
                    "member": self.page().project.name_id,
                    "package": "banana",
                    "direct": direct,
                    "indirect": indirect,
                }
            ]
        )

    def test_the_package_dependents_are_bars_of_both_kinds(self):
        """deps.dev counts them per package; GitHub's are the project page's"""
        for month, direct, indirect in ((1, 3, 1), (2, 4, 1), (3, 6, 2)):
            self.sample_dependents(month, direct, indirect)
        page = self.rendered()
        self.assertIn('"text":"New dependent packages per month"', page)
        self.assertIn('"subtitle":"6 direct and 2 indirect in total"', page)
        self.assertNotIn("New GitHub dependents per month", page)

    def test_the_package_dependents_are_lines_of_both_kinds(self):
        """The totals, saying that deps.dev counts every release"""
        for month, direct, indirect in ((1, 3, 1), (2, 4, 1)):
            self.sample_dependents(month, direct, indirect)
        page = self.rendered()
        self.assertIn(
            '"text":"Dependent packages","subtitle":"a package counts if any of its '
            'releases depends on it"',
            page,
        )
        self.assertIn('{"date":"2026-02-01","value":1,"series":"indirect"}', page)

    def test_one_sample_is_no_line(self):
        """The first sample, until the next week's"""
        self.sample_dependents(1, 3, 1)
        self.assertNotIn('"text":"Dependent packages"', self.rendered())

    def test_the_card_says_the_latest_counts(self):
        """Before there are months enough for a bar"""
        self.sample_dependents(1, 1234, 56)
        self.assertIn(
            "**Dependents** 1,234 direct, 56 indirect "
            "([deps.dev](https://deps.dev/pypi/banana))",
            self.rendered(),
        )


class TestQiskitThroughOtherPackages(PypiPageTestCase):
    """The graph of the Qiskit dependents page, on the page of a dependent in it"""

    def setUp(self) -> None:
        super().setUp()
        ProjectPage.metrics.qiskit_indirect_dependents.write(
            [
                {
                    "dependent": "banana",
                    "version": "1.0.0",
                    "qiskit_version": "2.6.3",
                    "path": "qiskit-aer 0.18.4 (<0.19) > qiskit 2.6.3 (<3)",
                }
            ]
        )

    def test_a_package_reaching_qiskit_through_others_has_its_graph(self):
        """Linking the page of them all"""
        page = self.rendered()
        self.assertIn(
            "### :material-graph-outline: Qiskit through other packages", page
        )
        self.assertIn('n0["banana<br>1.0.0"]', page)
        self.assertIn("[all the Qiskit dependents](qiskit-dependents.md)", page)

    def test_the_ecosystem_packages_on_the_way_are_rounded(self):
        """As on the Qiskit dependents page, the same directory"""
        with patch.object(PypiPage, "ecosystem", {"qiskit-aer"}):
            page = self.rendered()
        self.assertIn('  click n1 href "../qiskit-aer/"', page)

    def test_a_qiskit_compatibility_section_out_of_the_paths(self):
        """What the packages it reaches Qiskit through ask, saying which release"""
        page = self.rendered()
        self.assertIn("### :simple-qiskit: Qiskit compatibility", page)
        self.assertIn("| Requires | Needed by | V1 | V2 | Highest supported |", page)
        self.assertIn("| <3 | through `qiskit-aer<0.19` |", page)
        self.assertIn(
            "It requires Qiskit only through other packages, so this is what they ask, "
            "as deps.dev resolves 1.0.0.",
            page,
        )

    def test_an_older_release_than_the_current_one_is_said(self):
        """deps.dev lags behind new releases, by weeks"""
        page = self.rendered(self.package(version="1.1.0"))
        self.assertIn(
            "as deps.dev resolves 1.0.0, the newest release it lists as reaching Qiskit "
            "(the current one is 1.1.0).",
            page,
        )

    def test_a_package_requiring_qiskit_itself_keeps_its_own(self):
        """And no graph of an older release that did not"""
        page = self.rendered(self.package(version="1.1.0", requires_qiskit=">=2.0"))
        self.assertIn("| >=2.0 |", page)
        self.assertNotIn("through other packages", page)

    def test_a_stored_requirement_the_current_release_dropped_is_not_its_own(self):
        """`requires_qiskit` stays in the file after a release stops declaring qiskit"""
        page = self.rendered(self.package(requires_qiskit=">=2.0"))
        self.assertNotIn("| >=2.0 |", page)
        self.assertIn("| <3 | through `qiskit-aer<0.19` |", page)
        self.assertIn(
            "### :material-graph-outline: Qiskit through other packages", page
        )

    def test_a_package_that_is_not_an_indirect_dependent_has_none(self):
        """Most of them: they depend on Qiskit directly, or not at all"""
        page = "\n".join(
            self.page(PyPIData(package_name="cherry")).generate_all_lines()
        )
        self.assertNotIn("through other packages", page)
