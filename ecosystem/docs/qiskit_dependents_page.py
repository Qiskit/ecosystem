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

"""The `qiskit-dependents.md` page: who depends on Qiskit, and how the indirect ones do"""

import mkdocs_gen_files

from ecosystem.docs import cell
from ecosystem.docs.metrics_chart import MetricsChart, MonthlyChange
from ecosystem.docs.project_page import ProjectPage
from ecosystem.metrics import MetricsStorage
from ecosystem.qiskit_requirement import QiskitReleases


class QiskitDependentsPage:
    """Qiskit's dependents as deps.dev counts them, and the paths of the indirect ones"""

    FILENAME = "qiskit-dependents.md"

    def __init__(self, metrics: MetricsStorage, members: set[str] = frozenset()):
        """
        Args:
            metrics: the `resources/metrics/` files.
            members: the PyPI names that have a page of their own, to link them.
        """
        self.metrics = metrics
        self.members = members

    @property
    def series(self) -> list[dict]:
        """Qiskit's weekly counts, oldest first"""
        return self.metrics.dependents["pypi"].series(
            QiskitReleases.MEMBER, QiskitReleases.PACKAGE
        )

    def link(self, name: str) -> str:
        """A package, linked to its page here if it has one, or to PyPI"""
        if name in self.members:
            return f"[{cell(name)}](pypi/{name}.md)"
        return f"[{cell(name)}](https://pypi.org/project/{name}/)"

    @staticmethod
    def label(text: str) -> str:
        """Text inside a Mermaid label: `<` and `>` as entities, not as tags"""
        return text.replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")

    @classmethod
    def graph(cls, name: str, version: str, paths: list[str]) -> list[str]:
        """A Mermaid flowchart of the stored paths of one dependent, into Qiskit.

        A node is a release (name and version), so paths through the same one merge; an
        arrow carries the requirement it met.
        """
        nodes, edges = {(name, version): "n0"}, []
        for path in paths:
            previous = nodes[(name, version)]
            for step in path.split(" > "):
                step_name, step_version, *requirement = step.split(" ", 2)
                node = nodes.setdefault((step_name, step_version), f"n{len(nodes)}")
                edge = (previous, node, requirement[0][1:-1] if requirement else "")
                if edge not in edges:
                    edges.append(edge)
                previous = node
        lines = ["```mermaid", "flowchart LR"]
        lines += [
            f'  {i}["{cls.label(n)}<br>{cls.label(v)}"]' for (n, v), i in nodes.items()
        ]
        for start, end, requirement in edges:
            arrow = f'-->|"{cls.label(requirement)}"|' if requirement else "-->"
            lines.append(f"  {start} {arrow} {end}")
        return lines + ["```"]

    def summary(self) -> list[str]:
        """The latest counts, and the charts of them over time and of each month's new"""
        if not self.series:
            return ["deps.dev has not been sampled yet.", ""]
        last = self.series[-1]
        lines = [
            f"On {last['date']}, **{int(last['direct']):,}** packages on PyPI have a "
            f"release that depends on `qiskit` directly, and "
            f"**{int(last['indirect']):,}** only through other packages.",
            "",
        ]
        dependents = self.metrics.dependents["pypi"]
        kinds = {"direct": "direct", "indirect": "indirect"}
        charts = [
            MetricsChart.totals(
                dependents,
                self.series,
                kinds,
                title="Dependent packages",
                unit="dependents",
                subtitle=ProjectPage.COUNTED["pypi"],
            ),
            MonthlyChange.stacked(
                dependents,
                self.series,
                kinds,
                title="New dependent packages per month",
                unit="new dependents",
            ),
        ]
        drawn = [line for chart in charts for line in chart.lines()]
        if not drawn:
            return lines
        return lines + ['<div class="grid" markdown>', "", *drawn, "</div>", ""]

    def indirect_graphs(self) -> list[str]:
        """A graph per indirect dependent, from its release to the Qiskit it resolves to"""
        rows = self.metrics.qiskit_indirect_dependents.read()
        if not rows:
            return []
        paths = {}
        for row in rows:
            paths.setdefault((row["dependent"], row["version"]), []).append(row["path"])
        lines = [
            "## Indirect dependents",
            "",
            "The shortest paths from the newest release of each that reaches Qiskit, as "
            "deps.dev resolves it, with the requirement each step meets on its arrow.",
            "",
        ]
        for (name, version), its_paths in paths.items():
            lines += [
                f"**{self.link(name)}** {cell(version)}",
                "",
                *self.graph(name, version, its_paths),
                "",
            ]
        return lines

    def lines(self) -> list[str]:
        """The whole page"""
        return [
            "# Qiskit dependents",
            "",
            "The packages on PyPI that depend on `qiskit`, as "
            "[deps.dev](https://deps.dev/pypi/qiskit) resolves them, sampled weekly. A "
            "package counts once, whatever versions of it depend on whatever versions of "
            "Qiskit, and keeps counting after a release that drops it: deps.dev lists "
            "every release. deps.dev resolves a plain install, so a package that gets Qiskit "
            "only through an extra (`pip install something[qiskit]`) is not here.",
            "",
            *self.summary(),
            *self.indirect_graphs(),
        ]

    def write_page(self):
        """Writes the page through `mkdocs_gen_files`"""
        with mkdocs_gen_files.open(self.FILENAME, "w") as page:
            page.write("\n".join(self.lines()))
