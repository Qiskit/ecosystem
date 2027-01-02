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

"""The `pypi/qiskit-dependents.md` page: who depends on Qiskit, how the indirect ones do"""

import mkdocs_gen_files
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from ecosystem.docs import cell
from ecosystem.docs.metrics_chart import MetricsChart, MonthlyChange
from ecosystem.docs.project_page import ProjectPage
from ecosystem.metrics import MetricsStorage
from ecosystem.qiskit_requirement import QiskitReleases, QiskitRequirement


def requirements_through(rows: list[dict]) -> list[QiskitRequirement]:
    """What the stored paths of one dependent ask of Qiskit, one per dependency they start at.

    The paths are one resolved install, so everything through a dependency applies at
    once: the requirements are intersected, and written without the clauses that tell no
    Qiskit release apart.
    """
    through = {}
    for row in rows:
        steps = [step.split(" ", 2) for step in row["path"].split(" > ")]
        if len(steps) < 2:
            continue  # a direct requirement is the package's own, not through anything
        first, last = steps[0], steps[-1]
        via = first[0] + (first[2][1:-1] if len(first) > 2 else "")
        specifier = last[2][1:-1] if len(last) > 2 else ""
        through.setdefault(via, []).append(specifier)
    return [
        QiskitRequirement(specifier=simplest(specifiers), via=via)
        for via, specifiers in through.items()
    ]


def simplest(specifiers: list[str]) -> str:
    """The intersection of some specifiers, keeping only the tightest bound on each side.

    Not against the releases there are: `<3` rules out none today and is still the cap.
    """
    lower, upper, others = None, None, set()
    for clause in (c for s in specifiers for c in SpecifierSet(s or "")):
        try:
            bound = Version(clause.version)
        except InvalidVersion:
            others.add(str(clause))
            continue
        # at the same version, the exclusive one is the tighter
        if clause.operator in (">=", ">"):
            key = (bound, clause.operator == ">")
            lower = max(lower or (key, clause), (key, clause), key=lambda b: b[0])
        elif clause.operator in ("<=", "<"):
            key = (bound, clause.operator == "<=")
            upper = min(upper or (key, clause), (key, clause), key=lambda b: b[0])
        else:
            others.add(str(clause))
    kept = others | {str(b[1]) for b in (lower, upper) if b}
    return str(SpecifierSet(",".join(kept))) or ">=0"


class DependencyGraph:
    """Mermaid flowcharts of how a dependent reaches Qiskit, for the pages in `pypi/`"""

    #: what the shapes and colors say, for a page to put next to the graphs
    LEGEND = (
        "A rounded box is a package in the Qiskit ecosystem, and opens its page. Green is "
        "the newest release of its package, yellow a Qiskit 2 release that is not the "
        "newest, both as of the sample, and red a Qiskit older than 2.0. A thick yellow "
        "arrow is a requirement that rules out the newest release of where it points: "
        "what holds it back."
    )

    def __init__(self, members: set[str], newest: dict[str, str]):
        """
        Args:
            members: the PyPI names that have a page of their own, to link them.
            newest: {package: its newest release}, `qiskit_indirect_newest.csv`.
        """
        # deps.dev names are normalized, member files are not always
        self.pages = {canonicalize_name(name): name for name in members}
        self.newest = newest

    def page(self, name: str) -> str | None:
        """The name of the package's page here, if it is a member's"""
        return self.pages.get(canonicalize_name(name))

    @staticmethod
    def label(text: str) -> str:
        """Text inside a Mermaid label: `<` and `>` as entities, not as tags"""
        return text.replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")

    #: how a release is told apart: the newest of its package, a Qiskit 2 behind it, a
    #: Qiskit older than 2.0
    CLASSES = {
        "newest": "fill:#a7f0ba,stroke:#198038,color:#161616",
        "behind": "fill:#fddc69,stroke:#8e6a00,color:#161616",
        "old": "fill:#ffb3b8,stroke:#da1e28,color:#161616",
    }

    def node_class(self, name: str, version: str) -> str | None:
        """`newest` for the newest release, `behind` for an older Qiskit 2, `old` for a
        Qiskit before 2.0"""
        newest = self.newest.get(name)
        if newest == version:
            return "newest"
        if name != QiskitReleases.PACKAGE:
            return None
        try:
            major = Version(version).major
        except InvalidVersion:
            return None
        if major < 2:
            return "old"
        return "behind" if newest and major == 2 else None

    def node(self, node_id: str, name: str, version: str) -> list[str]:
        """A box, or a rounded one linking its page for a member's package"""
        text = f'"{self.label(name)}<br>{self.label(version)}"'
        page = self.page(name)
        if not page:
            lines = [f"  {node_id}[{text}]"]
        else:
            # relative to a page in `pypi/`, as the URLs are `pypi/<name>/`
            lines = [
                f"  {node_id}([{text}])",
                f'  click {node_id} href "../{page}/" "{self.label(name)} in the '
                'Qiskit ecosystem"',
            ]
        if self.node_class(name, version):
            lines.append(f"  class {node_id} {self.node_class(name, version)}")
        return lines

    #: an arrow whose requirement rules out the newest release of where it points
    FORCING = "stroke:#d2a106,stroke-width:3px"

    def forces(self, requirement: str, name: str, version: str) -> bool:
        """The requirement rules out the newest release, so the step holds this one back"""
        newest = self.newest.get(name)
        if not requirement or not newest or newest == version:
            return False
        try:
            return not SpecifierSet(requirement).contains(newest, prereleases=True)
        except (InvalidSpecifier, InvalidVersion):
            return False

    @staticmethod
    def merged(name: str, version: str, paths: list[str]):
        """{node id: release} and the arrows (from, to, requirement) of the paths.

        A node is a release (name and version), so paths through the same one merge.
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
        return {node_id: release for release, node_id in nodes.items()}, edges

    def lines(self, name: str, version: str, paths: list[str]) -> list[str]:
        """A Mermaid flowchart of the stored paths of one dependent, into Qiskit, an
        arrow carrying the requirement it met"""
        releases, edges = self.merged(name, version, paths)
        lines = ["```mermaid", "flowchart LR"]
        for node_id, (node_name, node_version) in releases.items():
            lines += self.node(node_id, node_name, node_version)
        forcing = []
        for position, (start, end, requirement) in enumerate(edges):
            arrow = f'-->|"{self.label(requirement)}"|' if requirement else "-->"
            lines.append(f"  {start} {arrow} {end}")
            if self.forces(requirement, *releases[end]):
                forcing.append(str(position))
        lines += [f"  classDef {kind} {style}" for kind, style in self.CLASSES.items()]
        if forcing:
            # Mermaid numbers the arrows in the order they are written
            lines.append(f"  linkStyle {','.join(forcing)} {self.FORCING}")
        return lines + ["```"]


class QiskitDependentsPage:
    """Qiskit's dependents as deps.dev counts them, and the paths of the indirect ones"""

    #: under "in PyPI" on the left, as it is about PyPI only
    FILENAME = "pypi/qiskit-dependents.md"

    def __init__(self, metrics: MetricsStorage, members: set[str] = frozenset()):
        """
        Args:
            metrics: the `resources/metrics/` files.
            members: the PyPI names that have a page of their own, to link them.
        """
        self.metrics = metrics
        self.graphs = DependencyGraph(members, metrics.qiskit_indirect_newest.read())

    @property
    def series(self) -> list[dict]:
        """Qiskit's weekly counts, oldest first"""
        return self.metrics.dependents["pypi"].series(
            QiskitReleases.MEMBER, QiskitReleases.PACKAGE
        )

    def link(self, name: str) -> str:
        """A package, linked to its page here if it has one, or to PyPI"""
        if self.graphs.page(name):
            return f"[{cell(name)}]({self.graphs.page(name)}.md)"
        return f"[{cell(name)}](https://pypi.org/project/{name}/)"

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
            "deps.dev resolves it, with the requirement each step meets on its arrow. "
            + DependencyGraph.LEGEND,
            "",
        ]
        for (name, version), its_paths in paths.items():
            lines += [
                f"**{self.link(name)}** {cell(version)}",
                "",
                *self.graphs.lines(name, version, its_paths),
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
