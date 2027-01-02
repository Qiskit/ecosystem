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


"""Pages in https://qiskit.github.io/ecosystem/pypi/<package-name>"""

from packaging.utils import canonicalize_name

from ecosystem.docs.metrics_chart import MetricsChart
from ecosystem.docs import command_block
from ecosystem.docs.card import (
    ProjectSummaryCard,
    PypiPackageCard,
    qiskit_compatibility,
)
from .project_page import ProjectPage
from .qiskit_dependents_page import DependencyGraph, requirements_through


class PypiPage(ProjectPage):
    """represents a markdown file in docs/pypi/"""

    #: the PyPI names with a page here, for the graphs to link; set by
    #: `generate_project_pages`, which knows them all before writing any
    ecosystem: set[str] = frozenset()

    def __init__(self, package, project, filename):
        """each of the files in docs/pypi/*.md"""
        super().__init__(project, filename)
        self.package = package

    def generate_all_lines(self):
        """Returns all the docs/p/<uuid>.md lines"""
        lines = []
        lines += self.front_matter()
        lines += self.title(self.package.package_name) + [""]
        lines += self.description() + [""]
        lines += self.general_summary()
        lines += self.over_time()
        lines += self.compatibility()
        lines += self.through_other_packages()
        # lines += self.checkups()
        return lines

    def indirect_rows(self) -> list[dict]:
        """The stored paths to Qiskit of this package, if deps.dev lists it as indirect"""
        name = canonicalize_name(self.package.package_name)
        return [
            row
            for row in self.metrics.qiskit_indirect_dependents.read()
            if canonicalize_name(row["dependent"]) == name
        ]

    def through_others(self) -> list[dict]:
        """The paths, if it reaches Qiskit only through other packages.

        deps.dev wins for the current release, since a stored `requires_qiskit` outlives a
        release that dropped qiskit. For an older one, a qiskit declaration wins.
        """
        rows = self.indirect_rows()
        if rows and rows[0]["version"] == self.package.version:
            return rows
        if getattr(self.package, "qiskit_declarations", None):
            return []
        return rows

    def resolved_release(self, rows) -> str:
        """Which release the paths are of, and the current one if that is another"""
        version = rows[0]["version"]
        if version == self.package.version:
            return f"deps.dev resolves {version}"
        return (
            f"deps.dev resolves {version}, the newest release it lists as reaching Qiskit "
            f"(the current one is {self.package.version})"
        )

    def compatibility(self):
        """Its own Qiskit requirements, or what the packages it reaches Qiskit through ask"""
        rows = self.through_others()
        if not rows:
            return qiskit_compatibility(self.package, heading=True)
        lines = qiskit_compatibility(
            self.package, heading=True, declarations=requirements_through(rows)
        )
        note = (
            "It requires Qiskit only through other packages, so this is what they ask, "
            f"as {self.resolved_release(rows)}."
        )
        return lines[:2] + [note, ""] + lines[2:]

    def through_other_packages(self):
        """The graph of how the package reaches Qiskit, if it does only through others"""
        rows = self.through_others()
        if not rows:
            return []
        graphs = DependencyGraph(
            self.ecosystem, self.metrics.qiskit_indirect_newest.read()
        )
        first = rows[0]
        return [
            "\n---\n### :material-graph-outline: Qiskit through other packages\n",
            f"How {first['version']} reaches Qiskit {first['qiskit_version']}: the "
            "shortest paths, with the requirement each step meets on its arrow. "
            f"{DependencyGraph.LEGEND} See [all the Qiskit dependents]"
            "(qiskit-dependents.md).",
            "",
            *graphs.lines(
                first["dependent"], first["version"], [r["path"] for r in rows]
            ),
            "",
        ]

    def charts(self):
        """The time graphs of this package, out of `metrics/pypi*.csv`"""
        charts = [
            MetricsChart.from_metrics(
                self.metrics,
                "pypi",
                column,
                self.project.name_id,
                [self.package.package_name],
                title=title,
                unit="downloads",
            )
            for column, title in (
                ("last_month_downloads", "Downloads, last month"),
                ("last_180_days_downloads", "Downloads, last 180 days"),
            )
        ]
        # this package's own dependents; GitHub's are the repository's, on the project page
        charts += [
            self.package_dependents_totals("pypi", self.package.package_name),
            self.package_dependents_chart("pypi", self.package.package_name),
        ]
        return [chart for chart in charts if not chart.is_empty]

    def general_summary(self):
        return (
            ['<div class="grid cards" markdown>', ""]
            + self.pypi_card()
            + self.project_card()
            + ["</div>"]
        )

    def description(self):
        """package summary, pip install command and the PyPI project page"""
        lines = []
        if self.package.description:
            lines += [f"> {self.package.description}", ""]
        lines += command_block(f"pip install {self.package.package_name}")
        lines += ["", f":simple-pypi: [{self.pypi_url}]({self.pypi_url})"]
        return lines

    @property
    def pypi_url(self):
        """The PyPI project page of the package.

        `self.package.url` comes from PyPI itself, but a package that was never fetched (or
        does not exist anymore) has none, and the URL is a function of the name anyway.
        """
        return (
            self.package.url or f"https://pypi.org/project/{self.package.package_name}/"
        )

    def pypi_card(self):
        """Python pacakge"""
        card = PypiPackageCard.from_pypi_data(self.package)
        card.title = None
        card.body_lines += self.package_dependents_lines(
            "pypi", self.package.package_name
        )
        return card.generate()

    def project_card(self):
        """Project summary, with project name in the title"""
        card = ProjectSummaryCard.from_project(self.project)
        card.body_lines = [
            f":material-code-tags: **Project** [{self.project.name}]"
            f"(../p/{self.project.short_uuid}.md)",
            "",
        ] + card.body_lines
        return card.generate()
