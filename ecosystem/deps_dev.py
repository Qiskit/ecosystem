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

"""Who depends on a package, directly or through others, according to deps.dev.

deps.dev counts dependents per version, and the counts overlap: two releases of one
dependent can resolve to two releases of ours. So a package's dependents are the union of
the names over all its versions, which only the endpoint behind the deps.dev website gives
(undocumented, and at most `LISTED` names per list). A version with more than that is
counted by its own number instead, so a package that big gets a lower bound.

deps.dev resolves a plain install: a package that reaches qiskit only through an extra
(`qsharp[qiskit]`) is not a dependent here.
"""

from dataclasses import dataclass
from urllib.parse import quote

from packaging.version import InvalidVersion, Version

from .error_handling import EcosystemError
from .request import request_json


@dataclass(frozen=True)
class Dependents:
    """How many packages depend on one: directly, or only through other packages"""

    direct: int
    indirect: int


@dataclass(frozen=True)
class DependencyPath:
    """How a dependent reaches a package: each step a (name, version, requirement)"""

    steps: tuple[tuple[str, str, str], ...]

    def __str__(self):
        return " > ".join(
            f"{name} {version}" + (f" ({requirement})" if requirement else "")
            for name, version, requirement in self.steps
        )


class DepsDevPackage:
    """A package of a registry, as deps.dev knows it"""

    API = "api.deps.dev/v3/systems"
    WEB = "deps.dev/_/s"
    #: registry section: deps.dev system. Not cargo: its resolver fails most crates, and
    #: `crates.CratesDependents` asks crates.io instead
    SYSTEMS = {"pypi": "pypi"}
    #: names the website endpoint lists, at most, for each kind of dependent
    LISTED = 100
    #: paths kept per dependent, shortest first; a big graph has many more
    MAX_PATHS = 5

    def __init__(self, source: str, name: str):
        self.source = source
        self.name = name
        self.system = self.SYSTEMS[source]
        self._per_version = None

    def package(self) -> dict:
        """deps.dev's package: its versions, and which one is the default"""
        return request_json(f"{self.API}/{self.system}/packages/{quote(self.name)}")

    def versions(self) -> list[str]:
        """Every version deps.dev has of the package"""
        return [v["versionKey"]["version"] for v in self.package()["versions"]]

    def newest(self) -> str | None:
        """The default version, the registry's newest final release; a 404 is None"""
        try:
            versions = self.package()["versions"]
        except EcosystemError as error:
            if "(404)" in str(error):
                return None
            raise
        return next(
            (v["versionKey"]["version"] for v in versions if v.get("isDefault")), None
        )

    def version_dependents(self, version: str) -> dict | None:
        """The website's dependents of one version, or None when deps.dev has no list"""
        try:
            return request_json(
                f"{self.WEB}/{self.system}/p/{quote(self.name)}/v/{quote(version)}"
                "/dependents"
            )
        except EcosystemError as error:
            if "(404)" in str(error):
                return None
            raise

    @property
    def per_version(self) -> list[dict]:
        """The dependents of every version that has a list; an error is an exception.

        All or nothing: a count missing some versions is a smaller number, not a fetched
        one.
        """
        if self._per_version is None:
            # one at a time: the requests cache is a SQLite file, and threads crash it
            answers = [self.version_dependents(v) for v in self.versions()]
            self._per_version = [answer for answer in answers if answer]
        return self._per_version

    def listed(self, kind: str) -> dict[str, str]:
        """{name: newest version listed} of the `kind` ("direct", "indirect") dependents"""
        names = {}
        for answer in self.per_version:
            for dependent in answer.get(f"{kind}Sample") or []:
                name, version = dependent["package"]["name"], dependent["version"]
                if name not in names or self._newer(version, names[name]):
                    names[name] = version
        return names

    def counts(self) -> Dependents:
        """The union over the versions; a version that lists fewer than it counts makes
        its own count the floor, as the union would miss the rest"""
        direct = self.listed("direct")
        indirect = {k: v for k, v in self.listed("indirect").items() if k not in direct}
        counted = {"direct": len(direct), "indirect": len(indirect)}
        for answer in self.per_version:
            for kind in counted:
                count = answer.get(f"{kind}Count") or 0
                if len(answer.get(f"{kind}Sample") or []) < count:
                    counted[kind] = max(counted[kind], count)
        return Dependents(**counted)

    def indirect_dependents(self) -> dict[str, str]:
        """{name: version} of the packages that depend on this one only indirectly"""
        direct = self.listed("direct")
        return {k: v for k, v in self.listed("indirect").items() if k not in direct}

    def paths_from(self, name: str, version: str) -> tuple[str | None, list]:
        """(the version of this package it resolves to, its `DependencyPath`s)"""
        try:
            graph = request_json(
                f"{self.API}/{self.system}/packages/{quote(name)}"
                f"/versions/{quote(version)}:dependencies"
            )
        except EcosystemError as error:
            if "(404)" in str(error):  # deps.dev has not resolved that version
                return None, []
            raise
        return self.paths_in(graph, self.name)

    @classmethod
    def paths_in(cls, graph: dict, target: str) -> tuple[str | None, list]:
        """(target version, shortest `DependencyPath`s from the root) in a deps.dev graph"""
        nodes = graph.get("nodes") or []
        keys = [(n["versionKey"]["name"], n["versionKey"]["version"]) for n in nodes]
        ends = [i for i, (name, _) in enumerate(keys) if name == target]
        if not ends:
            return None, []
        edges = {}
        for edge in graph.get("edges") or []:
            edges.setdefault(edge["fromNode"], []).append(edge)
        # breadth first from the root, so the paths come out shortest first
        paths, frontier = [], [(0, ())]
        while frontier and len(paths) < cls.MAX_PATHS:
            following = []
            for node, steps in frontier:
                for edge in edges.get(node, []):
                    to = edge["toNode"]
                    if any(to == seen for seen, _ in steps) or to == 0:
                        continue
                    path = steps + ((to, edge.get("requirement") or ""),)
                    if to == ends[0]:
                        paths.append(path)
                    else:
                        following.append((to, path))
            frontier = following
        return keys[ends[0]][1], [
            DependencyPath(tuple((*keys[n], req) for n, req in path))
            for path in paths[: cls.MAX_PATHS]
        ]

    @staticmethod
    def _newer(version: str, than: str) -> bool:
        try:
            return Version(version) > Version(than)
        except InvalidVersion:
            return version > than
