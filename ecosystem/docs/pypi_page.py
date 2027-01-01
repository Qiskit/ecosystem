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

from ecosystem.docs.metrics_chart import MetricsChart
from ecosystem.docs import command_block
from ecosystem.docs.card import (
    ProjectSummaryCard,
    PypiPackageCard,
    qiskit_compatibility,
)
from .project_page import ProjectPage


class PypiPage(ProjectPage):
    """represents a markdown file in docs/pypi/"""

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
        lines += qiskit_compatibility(self.package, heading=True)
        # lines += self.checkups()
        return lines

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
