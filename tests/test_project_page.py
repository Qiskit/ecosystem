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

"""Tests for the project pages in docs/p/, and the cards they are built from."""

import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from mkdocs_gen_files.editor import FilesEditor

from ecosystem.badge import BadgeData
from ecosystem.check import CheckData
from ecosystem.crates import CratesData
from ecosystem.docs.project_page import ProjectPage
from ecosystem.github import GitHubData
from ecosystem.julia import JuliaData
from ecosystem.member import Member
from ecosystem.metrics import MetricsStorage
from ecosystem.python import PythonData
from ecosystem.pypi import PyPIData
from ecosystem.qiskit_requirement import QiskitRequirement
from ecosystem.requirements import RequirementsData
from ecosystem.request import URL

OWNER = "banana-org"
REPO = "banana-repo"
UUID = "banana00-0000-0000-0000-000000000000"


def banana_on_pypi():
    """A published distribution, as a member file stores one"""
    return PyPIData(
        package_name="banana",
        version="1.0.0",
        url="https://pypi.org/project/banana/",
        last_release_date="2026-01-15",
        last_month_downloads=1234,
        last_180_days_downloads=56789,
        requires_qiskit=">=1.4,<3",
        compatible_with_qiskit_v1=True,
        compatible_with_qiskit_v2=True,
        highest_supported_qiskit_version="2.1.0",
    )


class ProjectPageTestCase(TestCase):
    """A page rendered from a stored member, the way the documentation build does.

    Everything these build carries stored values only, so nothing here reaches the
    network. The metrics are an empty temporary directory, not `resources/metrics/`, so a
    test that wants a time graph writes the samples it needs.
    """

    def setUp(self) -> None:
        self.metrics_dir = Path(tempfile.mkdtemp())
        patcher = patch.object(ProjectPage, "metrics", MetricsStorage(self.metrics_dir))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.metrics_dir)

    @staticmethod
    def project(**kwargs):
        """A member with the fields every page needs, plus whatever the test adds"""
        kwargs.setdefault("github", GitHubData(owner=OWNER, repo=REPO))
        kwargs.setdefault("maturity", "experimental")
        return Member(
            name="Banana",
            url=f"https://github.com/{OWNER}/{REPO}",
            uuid=UUID,
            **kwargs,
        )

    def page(self, **kwargs):
        """The page object for such a member"""
        return ProjectPage(self.project(**kwargs), "p/banana00.md")

    def rendered(self, **kwargs):
        """The whole page, as one string"""
        return "\n".join(self.page(**kwargs).generate_all_lines())

    @staticmethod
    def checkup(id_, since=0, **kwargs):
        """The records of a failing check up that started `since` days ago.

        A list, as a member file stores it: one record per failing place, and most check ups
        have just the one.
        """
        return [
            CheckData(id_, since=str(CheckData.today - timedelta(days=since)), **kwargs)
        ]


class TestTheWholePage(ProjectPageTestCase):
    """What `generate_all_lines` puts together, in the order it does"""

    def test_the_sections_are_in_their_order(self):
        """The reader meets the project before its packages and its check ups"""
        page = self.rendered(
            description="Compiles bananas",
            badge=BadgeData(url="https://bit.ly/banana", style="flat"),
            pypi=[banana_on_pypi()],
        )
        headings = [
            "# Banana [:material-file-edit-outline:]",
            "Compiles bananas",
            "### :material-web: URLs",
            "### :simple-shieldsdotio: Badge",
            "### :material-list-status: Checkups",
            "### :material-package-variant: Packages",
            "### :simple-qiskit: Qiskit requirements",
        ]
        found = [page.index(heading) for heading in headings]
        self.assertEqual(sorted(found), found)

    def test_a_bare_member_renders_without_the_optional_sections(self):
        """Most members have no badge, no packages and nothing to describe"""
        page = self.rendered()
        self.assertNotIn("Badge", page)
        self.assertNotIn("Packages", page)
        self.assertIn(":material-check-all: All good", page)

    def test_the_description_is_quoted(self):
        """It is somebody else's prose, so it is rendered as a block quote"""
        self.assertEqual(
            [">", "Compiles bananas"],
            self.page(description="Compiles bananas").description(),
        )
        self.assertEqual([], self.page().description())

    def test_the_title_links_to_the_member_file(self):
        """The pencil beside the name is how a maintainer finds what to edit"""
        self.assertIn(
            "(https://github.com/Qiskit/ecosystem/edit/main/resources/"
            "members/banana_banana00.toml)",
            self.page().title()[0],
        )

    def test_the_title_can_be_something_other_than_the_name(self):
        """The PyPI pages reuse it for a package name"""
        self.assertIn("# banana ", self.page().title("banana")[0])

    def test_the_page_is_written_where_the_filename_says(self):
        """And the edit link points at the member file, not at the generated Markdown"""
        # mkdocs_gen_files forwards every call to the editor of the running build,
        # so that editor is what there is to stand in for outside one
        with patch.object(FilesEditor, "current") as editor:
            self.page().write_page()
        editor.return_value.open.assert_called_once_with("p/banana00.md", "w")
        editor.return_value.set_edit_path.assert_called_once_with(
            "p/banana00.md", "resources/members/banana00.toml"
        )


class TestTheFrontMatter(ProjectPageTestCase):
    """The icon beside the page in the navigation, which is the status"""

    def assert_icon(self, icon, **kwargs):
        """The front matter of such a member asks for `icon`"""
        self.assertEqual(
            ["---", f"icon: {icon}", "---"], self.page(**kwargs).front_matter()
        )

    def test_every_status_has_its_own_icon(self):
        """They are the same icons the summary page lists the projects with"""
        self.assert_icon("simple/qiskit", status="Qiskit Project")
        self.assert_icon("material/account-remove", status="Alumni")
        self.assert_icon("material/account-alert", status="Under review")
        self.assert_icon("material/heart-broken", status="Unmaintained")
        self.assert_icon("material/sprout", status="Early Project")
        self.assert_icon("material/seed", status="Very Early Project")

    def test_a_regular_member_gets_the_plain_icon(self):
        """Which is most of them: `Member`, or nothing stored yet"""
        self.assert_icon("material/account", status="Member")
        self.assert_icon("material/account")


class TestTheSummaryCard(ProjectPageTestCase):
    """The classifications card, which is the first thing on the page"""

    def card(self, **kwargs):
        """The summary card of such a member, as one string"""
        return "\n".join(self.page(**kwargs).classification_card())

    def test_every_status_titles_the_card(self):
        """The title is what tells a reader what kind of member this is"""
        for status, title in [
            ("Qiskit Project", "**Qiskit Project**"),
            ("Alumni", "**Alumni project**"),
            ("Under revision", "**Project under revision**"),
            ("Unmaintained", "**Unmaintained project**"),
            ("Early Project", "**Early Project**"),
            ("Very Early Project", "**Very Early Project**"),
            ("Member", "**Qiskit Ecosystem Member**"),
        ]:
            with self.subTest(status=status):
                card = self.card(status=status)
                self.assertIn(title, card)
                self.assertIn("../classifications.md#", card)

    def test_the_maturity_says_what_support_to_expect(self):
        """Three groups: full support, limited support and none"""
        self.assertIn(
            ":material-check-outline: **production-ready**",
            self.card(maturity="production-ready"),
        )
        self.assertIn("**Limited support**", self.card(maturity="bugfixing only"))
        self.assertIn("**No support**", self.card(maturity="as-is"))

    def test_an_alumni_project_has_no_maturity_to_promise(self):
        """It is retired, so what it used to declare is not a promise anymore"""
        card = self.card(status="Alumni", maturity="production-ready")
        self.assertNotIn("production-ready", card)

    def test_the_license_is_a_bullet_of_its_own(self):
        """A member with no license is a failing check up, not a blank bullet"""
        self.assertIn(
            ":material-scale-balance: **License** Apache-2.0",
            self.card(license="Apache-2.0"),
        )
        self.assertNotIn("**License**", self.card())

    def test_the_interfaces_are_counted_in_the_label(self):
        """One interface is an interface, two are interfaces"""
        self.assertIn(
            "**Interface** `qiskit.transpiler`",
            self.card(interfaces=["qiskit.transpiler"]),
        )
        self.assertIn(
            "**Interfaces**", self.card(interfaces=["qiskit.transpiler", "BackendV2"])
        )

    def test_each_interface_links_to_the_projects_with_it(self):
        """The annotations are numbered in the order of the values"""
        card = self.card(interfaces=["qiskit.transpiler", "BackendV2"])
        self.assertIn("`qiskit.transpiler`(1)", card)
        self.assertIn("`BackendV2`(2)", card)
        self.assertIn("1.  [All the projects with qiskit.transpiler interface]", card)

    def test_the_category_links_to_its_section(self):
        """Every project has one, and it is what the summary page groups by"""
        card = self.card(category="Circuit compilation")
        self.assertIn("**Category** `Circuit compilation`", card)
        self.assertIn("../classifications.md#circuit-compilation", card)

    def test_having_no_labels_is_said_out_loud(self):
        """A blank where the labels go would read as a rendering bug"""
        self.assertIn(":material-tag-off-outline: **No labels**", self.card())
        self.assertIn("**Labels** `C++`(1)", self.card(labels=["C++"]))

    def test_ibm_maintained_is_only_mentioned_when_it_is_true(self):
        """It says who to ask about the project, so there is nothing to say otherwise"""
        self.assertIn(
            ":material-office-building: IBM maintained", self.card(ibm_maintained=True)
        )
        self.assertNotIn("IBM maintained", self.card())


class TestTheURLsCard(ProjectPageTestCase):
    """The links card beside the summary"""

    def card(self, **kwargs):
        """The URLs card of such a member, as one string"""
        return "\n".join(self.page(**kwargs).urls_card())

    def test_every_stored_url_gets_a_line(self):
        """In reading order: where it lives, its code, its docs"""
        card = self.card(
            website="https://banana-org.example",
            documentation="https://banana.readthedocs.io",
        )
        self.assertIn("[Website](https://banana-org.example)", card)
        self.assertIn("[Source code](https://github.com/banana-org/banana-repo)", card)
        self.assertIn("[Documentation](https://banana.readthedocs.io)", card)

    def test_the_reference_paper_is_iconed_after_its_host(self):
        """A reader recognizes arXiv or IEEE faster than a generic newspaper"""
        for host, icon in [
            ("https://arxiv.org/abs/2601.00001", ":simple-arxiv:"),
            ("https://doi.org/10.1000/banana", ":simple-doi:"),
            ("https://ieeexplore.ieee.org/document/1", ":simple-ieee:"),
            ("https://dl.acm.org/doi/10.1145/banana", ":simple-acm:"),
            ("https://banana-org.example/paper.pdf", ":material-newspaper:"),
        ]:
            with self.subTest(paper=host):
                self.assertIn(
                    f"{icon} [Reference paper]({host})", self.card(reference_paper=host)
                )


class TestTheQiskitRequirementsOfAConditionalDependency(ProjectPageTestCase):
    """A distribution whose qiskit is behind an extra still belongs in the table.

    It has no section-level `requires_qiskit` to read, so a page built from that alone
    showed nothing at all about a dependency the project really has.
    """

    def table(self, **kwargs):
        """The Qiskit requirements table of such a member, as one string"""
        return "\n".join(self.page(**kwargs).qiskit_requirements())

    def test_a_row_per_condition_names_the_extra(self):
        """Each extra is its own declaration, so each is its own row"""
        table = self.table(
            pypi=[
                PyPIData(
                    package_name="banana-compiler",
                    requires=[
                        QiskitRequirement(specifier="<3,>=2.0", extra="qiskit"),
                        QiskitRequirement(specifier="<3,>=2.0", extra="benchmarking"),
                    ],
                )
            ]
        )

        self.assertIn("`[qiskit]`", table)
        self.assertIn("`[benchmarking]`", table)
        self.assertEqual(2, table.count("`<3,>=2.0`"))

    def test_an_environment_is_named_too(self):
        """Two rows of one distribution need something to tell them apart"""
        table = self.table(
            pypi=[
                PyPIData(
                    package_name="banana-compiler",
                    requires=[
                        QiskitRequirement(
                            specifier=">=2",
                            extra="qiskit",
                            environment='python_version >= "3.14"',
                        )
                    ],
                )
            ]
        )

        self.assertIn('python_version >= "3.14"', table)

    def test_an_unconditional_dependency_is_one_row_as_before(self):
        """The common case is untouched: no condition, so nothing to name"""
        table = self.table(
            pypi=[PyPIData(package_name="banana-compiler", requires_qiskit="<3,>=2.0")]
        )

        self.assertIn("`<3,>=2.0`", table)
        self.assertNotIn("`[", table)


class TestThePackagesSection(ProjectPageTestCase):
    """One table per kind of registry, each with the columns that kind has values for"""

    def packages(self, **kwargs):
        """The packages section of such a member, as one string"""
        return "\n".join(self.page(**kwargs).packages())

    def test_there_is_no_heading_without_packages(self):
        """Which is the case for a repository that publishes nothing"""
        self.assertEqual("", self.packages())

    def test_a_pypi_package_is_a_row_with_its_release_and_its_downloads(self):
        """And a link to the page about the distribution itself"""
        section = self.packages(pypi=[banana_on_pypi()])
        self.assertIn("### :material-package-variant: Packages", section)
        self.assertIn(
            "| PyPI package | Release | Last month | Last 180 days |", section
        )
        self.assertIn("[`banana`](../pypi/banana.md)", section)
        self.assertIn(
            '[1.0.0](https://pypi.org/project/banana/ "Released: 2026-01-15")', section
        )
        self.assertIn("| 1,234 | 56,789 |", section)

    def test_the_compatibility_is_not_repeated_in_the_package_tables(self):
        """It is the Qiskit requirements table below that collects it"""
        section = self.packages(pypi=[banana_on_pypi()])
        self.assertNotIn("Qiskit compatibility", section)
        self.assertNotIn("V1", section)

    def test_a_release_with_nowhere_to_link_is_still_the_version(self):
        """A stored section can name a release without naming the page it is on"""
        section = self.packages(pypi=[PyPIData(package_name="banana", version="1.0.0")])
        self.assertIn("| [`banana`](../pypi/banana.md) | 1.0.0 |", section)

    def test_a_crate_is_a_row_with_its_release_and_its_downloads(self):
        """The Rust columns the registry gives beside the download counts"""
        section = self.packages(
            crates=[
                CratesData(
                    package_name="banana_parser",
                    version="0.7.0",
                    last_release_date="2024-10-30",
                    rust_version="1.70",
                    edition="2021",
                    total_downloads=939802,
                    last_90_days_downloads=166899,
                )
            ]
        )
        self.assertIn(
            "| crates.io crate | Release | Rust | Edition | "
            "Total downloads | Last 90 days |",
            section,
        )
        self.assertIn("[`banana_parser`](../crates/banana_parser.md)", section)
        self.assertIn(
            "[0.7.0](https://crates.io/crates/banana_parser/0.7.0 "
            '"Released: 2024-10-30")',
            section,
        )
        self.assertIn("| 1.70 | 2021 | 939,802 | 166,899 |", section)

    def test_a_crate_is_not_in_the_qiskit_requirements_table(self):
        """Qiskit publishes no crate, so there is nothing on crates.io to require"""
        page = self.page(crates=[CratesData(package_name="banana_parser")])
        self.assertEqual([], page.qiskit_requirements())

    def test_a_julia_package_names_its_registry_and_its_users(self):
        """JuliaHub is the only place to link to, and it is keyed by registry"""
        section = self.packages(
            julia=[
                JuliaData(
                    package_name="Banana",
                    version="1.2.3",
                    release_date="Jan 2026",
                    estimated_unique_users=4242,
                )
            ]
        )
        self.assertIn("| Julia package | Release | Estimated users |", section)
        self.assertIn("https://juliahub.com/ui/Packages/General/Banana", section)
        self.assertIn('"Released: Jan 2026"', section)
        self.assertIn("| 4,242 |", section)

    def test_a_julia_package_with_nothing_fetched_says_so(self):
        """A section can be stored before any of it has been read"""
        section = self.packages(julia=[JuliaData(package_name="Banana")])
        self.assertIn("| `Banana` | N/A |", section)
        self.assertNotIn("Estimated users", section)

    def test_each_other_registry_is_recognized_by_its_host(self):
        """`member.packages` is a list of URLs, so the host is all there is to go by"""
        for url, expected in [
            (
                "https://marketplace.visualstudio.com/items?itemName=banana",
                ":material-microsoft-visual-studio: Visual Studio Marketplace | [banana]",
            ),
            (
                "https://ocaml.org/p/banana/latest",
                ":simple-ocaml: opam (OCaml Package Manager) | [banana]",
            ),
            (
                "https://github.com/banana-org/banana-repo/pkgs/container/banana",
                ":simple-github: GitHub Packages | [banana]",
            ),
            (
                "https://www.npmjs.com/package/banana",
                ":octicons-package-16: [www.npmjs.com]",
            ),
        ]:
            with self.subTest(package=url):
                self.assertIn(expected, self.packages(packages=[URL(url)]))

    def test_a_declared_url_a_section_describes_is_not_a_registry_row(self):
        """`packages` keeps every declaration now, and the tables above already say what
        was read from the claimed ones"""
        section = self.packages(
            pypi=[banana_on_pypi()],
            packages=[
                URL("https://pypi.org/project/banana/"),
                URL("https://www.npmjs.com/package/banana"),
            ],
        )
        # a row of the registry table, which an unclaimed URL is the only source of
        rows = [line for line in section.splitlines() if "octicons-package-16" in line]
        self.assertEqual(1, len(rows))
        self.assertIn("www.npmjs.com", rows[0])

    def test_a_host_with_no_name_to_read_leaves_the_package_column_out(self):
        """The name is in a different part of the URL in every registry"""
        section = self.packages(packages=[URL("https://www.npmjs.com/package/banana")])
        self.assertIn("| Registry |", section)
        self.assertNotIn("Package |", section)

    def test_every_kind_gets_a_table_of_its_own(self):
        """The columns of one kind say nothing about the others"""
        section = self.packages(
            pypi=[banana_on_pypi()],
            julia=[JuliaData(package_name="Banana", version="1.2.3")],
            # a registry with no section of its own: a crates.io URL would be claimed by
            # `[crates.*]` and so would not be a row of the registry table
            packages=[URL("https://www.npmjs.com/package/banana")],
        )
        self.assertEqual(1, section.count("### :material-package-variant: Packages"))
        dividers = [
            line
            for line in section.splitlines()
            if set(line) <= set("| -:") and line.startswith("|")
        ]
        self.assertEqual(3, len(dividers))


class TestTheQiskitRequirementsTable(ProjectPageTestCase):
    """What the project asks of Qiskit, wherever it declares it"""

    def requirements(self, **kwargs):
        """The Qiskit requirements section of such a member, as one string"""
        return "\n".join(self.page(**kwargs).qiskit_requirements())

    @staticmethod
    def declared_in_a_repository():
        """A distribution the repository declares without publishing it"""
        return PythonData(
            package_name="banana-compiler",
            requires_qiskit=">=1.2,<3",
            compatible_with_qiskit_v1=True,
            compatible_with_qiskit_v2=True,
            highest_supported_qiskit_version="2.1.0",
        )

    @staticmethod
    def declared_in_a_file(file="requirements.txt"):
        """A qiskit requirement a repository declares in a requirements file"""
        return RequirementsData(
            file=file,
            requires_qiskit="==1.4",
            compatible_with_qiskit_v1=True,
            compatible_with_qiskit_v2=False,
            highest_supported_qiskit_version="1.4.4",
        )

    def test_there_is_no_section_without_a_requirement(self):
        """Most members declare none, and an empty table says nothing"""
        self.assertEqual("", self.requirements())

    def test_a_requirement_carries_the_specifier_the_marks_and_the_release(self):
        """The four values the compatibility block used to show in every tile"""
        section = self.requirements(pypi=[banana_on_pypi()])
        self.assertIn("### :simple-qiskit: Qiskit requirements", section)
        self.assertIn(
            "| Declared in | Requires | V1 | V2 | Highest supported |", section
        )
        self.assertIn("PyPI [`banana`](../pypi/banana.md) | `>=1.4,<3` |", section)
        self.assertIn(":material-check-circle-outline:", section)
        self.assertIn(
            '[2.1.0](https://pypi.org/project/qiskit/2.1.0/ "Released: 2025-06-19")',
            section,
        )

    def test_an_unsupported_major_version_is_marked_as_one(self):
        """Which is what the [Q02] check up is about"""
        section = self.requirements(requirements=[self.declared_in_a_file()])
        self.assertIn(
            ":material-check-circle-outline: | :material-close-circle-outline:", section
        )

    def test_every_kind_of_declaration_is_a_row_of_the_same_table(self):
        """Comparing them is the reason the table is there"""
        section = self.requirements(
            pypi=[banana_on_pypi()],
            python=[self.declared_in_a_repository()],
            requirements=[self.declared_in_a_file()],
        )
        self.assertEqual(1, section.count("| Declared in |"))
        rows = [line for line in section.splitlines() if line.startswith("| ")]
        self.assertEqual(5, len(rows))
        self.assertIn("PyPI [`banana`]", rows[2])
        self.assertIn(
            "repo [`banana-compiler`](../pip-source/banana-compiler.md)", rows[3]
        )
        self.assertIn("`requirements.txt`", rows[4])

    def test_a_requirements_file_is_linked_on_the_default_branch(self):
        """The branch is not stored anywhere, so the link goes through HEAD"""
        self.assertIn(
            f"[`requirements.txt`](https://github.com/{OWNER}/{REPO}"
            "/blob/HEAD/requirements.txt)",
            self.requirements(requirements=[self.declared_in_a_file()]),
        )

    def test_one_row_per_file(self):
        """A repository can declare qiskit in more than one of them"""
        section = self.requirements(
            requirements=[
                self.declared_in_a_file("requirements.txt"),
                self.declared_in_a_file("requirements-dev.txt"),
            ]
        )
        self.assertIn("`requirements.txt`", section)
        self.assertIn("`requirements-dev.txt`", section)

    def test_a_distribution_that_asks_for_nothing_is_not_a_row(self):
        """A stored section with no specifier has nothing to compare"""
        self.assertEqual("", self.requirements(pypi=[PyPIData(package_name="banana")]))


class TestTheCheckupsTable(ProjectPageTestCase):
    """One row per check up the project is not passing"""

    def table(self, **kwargs):
        """The check ups section of such a member, as one string"""
        return "\n".join(self.page(**kwargs).checkups())

    def test_a_passing_project_is_told_so(self):
        """Most of them, and an empty table would read as a missing one"""
        self.assertIn(":material-check-all: All good", self.table())
        self.assertNotIn("| Check up |", self.table())

    def test_a_row_carries_what_the_check_up_knows(self):
        """Its id, its title, its importance and what it found"""
        table = self.table(checks={"010": self.checkup("010", details="it says TEST")})
        self.assertIn("[`[010]`](../checkups.md#010)", table)
        self.assertIn(CheckData("010").importance, table)
        self.assertIn("it says TEST", table)

    def test_the_most_severe_check_up_comes_first(self):
        """A reader should meet the one that can retire the project first"""
        table = self.table(
            checks={"010": self.checkup("010"), "COC": self.checkup("COC")}
        )
        self.assertLess(table.index("[`[COC]`]"), table.index("[`[010]`]"))

    def test_a_column_with_nothing_in_it_is_dropped(self):
        """A check up with no details of its own leaves that column empty"""
        table = self.table(checks={"COC": self.checkup("COC")})
        self.assertNotIn("What is failing", table)
        self.assertNotIn("Discussion", table)
        self.assertIn("Days left", table)

    def test_the_days_column_goes_too_when_no_row_can_count(self):
        """Every cure period of an alumni project reads the same placeholder"""
        table = self.table(status="Alumni", checks={"COC": self.checkup("COC")})
        self.assertNotIn("Days left", table)


class TestTheDaysLeftCell(ProjectPageTestCase):
    """How long a check up can stay as it is, which is the larger of two clocks"""

    def days_left(self, checkup, **kwargs):
        """The cell for such a check up on such a project. Takes what `self.checkup`
        returns, which is the list a member file stores, or a record on its own."""
        record = checkup[0] if isinstance(checkup, list) else checkup
        return ProjectPage.days_left(self.project(**kwargs), record)

    def test_an_alumni_project_has_nothing_left_to_count(self):
        """Its cure period is what retired it in the first place"""
        self.assertEqual(
            "&mdash;", self.days_left(self.checkup("010"), status="Alumni")
        )

    def test_an_infinite_cure_period_never_runs_out(self):
        """A legacy check up stays pending without ever becoming a reason to retire"""
        self.assertEqual("&infin;", self.days_left(self.checkup("PQ1")))

    def test_an_explanation_with_no_expiry_never_runs_out_either(self):
        """`xfailed` without `xfailed_until` is a permanent waiver"""
        self.assertEqual(
            "&infin;", self.days_left(self.checkup("010", xfailed="by design"))
        )

    def test_the_cure_period_is_counted_from_the_day_it_started_failing(self):
        """Read from checks.toml, so this does not break when [010] changes importance"""
        cure_period = CheckData.checks_toml.cure_period("010")
        self.assertEqual(str(cure_period), self.days_left(self.checkup("010")))
        self.assertEqual(
            str(cure_period - 30), self.days_left(self.checkup("010", since=30))
        )

    def test_the_later_of_the_two_clocks_is_the_one_that_matters(self):
        """The check up needs attention again when both have run out"""
        later = CheckData.checks_toml.cure_period("010") + 20
        until = str(CheckData.today + timedelta(days=later))
        checkup = self.checkup(
            "010", xfailed="waiting on upstream", xfailed_until=until
        )
        self.assertEqual(str(later), self.days_left(checkup))

    def test_a_cure_period_behind_us_is_overdue(self):
        """The number itself is not news anymore; that it ran out is"""
        since = CheckData.checks_toml.cure_period("010") + 1
        self.assertEqual("overdue", self.days_left(self.checkup("010", since=since)))

    def test_there_is_nothing_to_count_without_a_starting_day(self):
        """A check up written by hand may not say when it started failing"""
        self.assertEqual("&mdash;", self.days_left(CheckData("010")))


class TestTheDiscussionCell(ProjectPageTestCase):
    """Why a check up is not being acted on"""

    def test_an_explanation_that_applies_is_shown(self):
        """As the Markdown it was written as, so a link in a member file is a link"""
        cell = ProjectPage.discussion_cell(
            self.checkup("010", xfailed="[agreed](http://x)")[0]
        )
        self.assertEqual("[agreed](http://x)", cell)

    def test_an_expired_explanation_is_not(self):
        """It does not excuse the check up anymore, so it does not excuse it here"""
        yesterday = str(CheckData.today - timedelta(days=1))
        cell = ProjectPage.discussion_cell(
            self.checkup("010", xfailed="was agreed", xfailed_until=yesterday)[0]
        )
        self.assertEqual("", cell)

    def test_the_explanation_and_the_link_sit_side_by_side(self):
        """Both answer the same question, so neither replaces the other"""
        cell = ProjectPage.discussion_cell(
            self.checkup(
                "010", xfailed="agreed", discussion="https://github.com/x/y/issues/1"
            )[0]
        )
        self.assertEqual(
            "agreed &middot; [discussion](https://github.com/x/y/issues/1)", cell
        )


class TestTheBadgeSection(ProjectPageTestCase):
    """The snippet a maintainer copies into their README"""

    def test_there_is_no_section_without_a_badge(self):
        """The badge is created when the member is accepted, not before"""
        self.assertEqual([], self.page().badge())

    def test_the_section_carries_the_image_the_style_and_the_snippet(self):
        """Everything needed to paste it and to understand what it says"""
        section = "\n".join(
            self.page(
                badge=BadgeData(url="https://bit.ly/banana", style="flat")
            ).badge()
        )
        self.assertIn("### :simple-shieldsdotio: Badge", section)
        self.assertIn('<img src="https://bit.ly/banana">', section)
        self.assertIn(
            "[![Qiskit Ecosystem](https://bit.ly/banana)](https://qisk.it/e)", section
        )
        self.assertIn("**Style** `flat`", section)


class TestTheOverTimeSection(ProjectPageTestCase):
    """The time graphs, out of `resources/metrics/*.csv`"""

    def sample(self, on, **kwargs):
        """Records the member as it is in `kwargs` on the date `on`"""
        project = self.project(**kwargs)
        ProjectPage.metrics.record(project.name_id, project, on)

    def test_two_months_of_growth_are_a_chart(self):
        """A bar per month after the first, and one bar is not a trend yet"""
        for month, stars in ((1, 1), (2, 2)):
            github = GitHubData(owner=OWNER, repo=REPO, stars=stars)
            self.sample(date(2026, month, 1), github=github)
        self.assertNotIn("Over time", self.rendered())
        self.sample(
            date(2026, 3, 1), github=GitHubData(owner=OWNER, repo=REPO, stars=5)
        )
        page = self.rendered()
        self.assertIn("### :material-chart-line: Over time", page)
        self.assertIn('"text":"New GitHub stars per month"', page)
        self.assertIn('"subtitle":"5 in total"', page)

    def test_the_section_comes_after_the_packages(self):
        """The tables say today's numbers, the charts how they got there"""
        for day, downloads in ((1, 10), (2, 20)):
            package = PyPIData(package_name="banana", last_month_downloads=downloads)
            self.sample(date(2026, 1, day), pypi=[package])
        page = self.rendered(pypi=[banana_on_pypi()])
        self.assertLess(page.index("Packages"), page.index("Over time"))
        self.assertLess(page.index("Over time"), page.index("Qiskit requirements"))
        self.assertIn('"text":"PyPI downloads, last month"', page)

    def test_a_member_without_samples_has_no_section(self):
        """Most of the history is stars only, and a new member has none at all"""
        self.assertNotIn("Over time", self.rendered(pypi=[banana_on_pypi()]))

    def test_the_dependents_are_bars_of_both_kinds(self):
        """Repositories and packages stacked, each total named in the subtitle"""
        for month, (repositories, packages) in ((1, (3, 1)), (2, (4, 1)), (3, (6, 2))):
            github = GitHubData(
                owner=OWNER,
                repo=REPO,
                total_dependent_repositories=repositories,
                total_dependent_packages=packages,
            )
            self.sample(date(2026, month, 1), github=github)
        page = self.rendered()
        self.assertIn('"text":"New GitHub dependents per month"', page)
        self.assertIn('"subtitle":"6 repositories and 2 packages in total"', page)
        self.assertIn('"series":"repositories"', page)
        self.assertIn('"series":"packages"', page)

    def test_the_dependents_are_lines_of_both_kinds_too(self):
        """Their totals over time, held to the newest sample of anybody"""
        for month, repositories in ((1, 3), (2, 4)):
            github = GitHubData(
                owner=OWNER,
                repo=REPO,
                total_dependent_repositories=repositories,
                total_dependent_packages=1,
            )
            self.sample(date(2026, month, 1), github=github)
        ProjectPage.metrics.files["github"].append(
            [{"date": "2026-05-01", "member": "someone_else", "stars": "1"}]
        )
        page = self.rendered()
        self.assertIn('"text":"GitHub dependents"', page)
        self.assertIn('{"date":"2026-05-01","value":4,"series":"repositories"}', page)

    def test_the_contributors_are_bars(self):
        """A running total, so what it grew each month"""
        for month, contributors in ((1, 2), (2, 3), (3, 5)):
            github = GitHubData(
                owner=OWNER, repo=REPO, estimated_contributors=contributors
            )
            self.sample(date(2026, month, 1), github=github)
        page = self.rendered()
        self.assertIn('"text":"New GitHub contributors per month"', page)
        self.assertIn('"subtitle":"5 in total"', page)

    def test_the_releases_of_a_single_package_are_marked(self):
        """Out of `releases.csv`, within the dates sampled"""
        for day, downloads in ((1, 10), (9, 20)):
            package = PyPIData(package_name="banana", last_month_downloads=downloads)
            self.sample(date(2026, 1, day), pypi=[package])
        ProjectPage.metrics.releases.record(
            self.project().name_id,
            "pypi",
            "banana",
            {"0.1": "2025-01-01", "0.2": "2026-01-05"},
        )
        page = self.rendered(pypi=[banana_on_pypi()])
        self.assertIn('"values":[{"version":"0.2","date":"2026-01-05"}]', page)
