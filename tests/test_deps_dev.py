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

"""Tests for deps.dev's dependents, in ecosystem/deps_dev.py"""

import shutil
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ecosystem.cli.ci import CliCI
from ecosystem.deps_dev import DependencyPath, Dependents, DepsDevPackage
from ecosystem.error_handling import EcosystemError
from ecosystem.metrics import MetricsStorage
from tests.test_crates import reverse_dependencies


def listed(*names, version="1.0"):
    """A `directSample` or `indirectSample` of the website endpoint"""
    return [{"package": {"name": name}, "version": version} for name in names]


def answer(direct=(), indirect=(), direct_count=None, indirect_count=None):
    """The website's dependents of one version"""
    return {
        "directSample": listed(*direct),
        "indirectSample": listed(*indirect),
        "directCount": len(direct) if direct_count is None else direct_count,
        "indirectCount": len(indirect) if indirect_count is None else indirect_count,
    }


def fake_deps_dev(versions, answers, graphs=None):
    """`request_json` as deps.dev would answer it: `answers` by version, None a 404"""

    def request(url, **_):
        if url.endswith("/dependents"):
            version = url.split("/v/")[1].split("/")[0]
            if answers.get(version) is None:
                raise EcosystemError(f"Bad response {url}: Not Found (404)")
            if answers[version] == "down":
                raise EcosystemError(f"Bad response {url}: Unavailable (503)")
            return answers[version]
        if url.endswith(":dependencies"):
            name = url.split("/packages/")[1].split("/")[0]
            version = url.split("/versions/")[1].split(":")[0]
            # a graph of one release, or of whichever is asked
            found = (graphs or {}).get((name, version), (graphs or {}).get(name))
            if found is None:
                raise EcosystemError(f"Bad response {url}: Not Found (404)")
            return found
        return {
            "versions": [
                {"versionKey": {"version": v}, "isDefault": v == versions[-1]}
                for v in versions
            ]
        }

    return patch("ecosystem.deps_dev.request_json", side_effect=request)


def graph(*edges, nodes):
    """A deps.dev resolved graph: `nodes` as (name, version), node 0 the root"""
    return {
        "nodes": [{"versionKey": {"name": n, "version": v}} for n, v in nodes],
        "edges": [{"fromNode": f, "toNode": t, "requirement": r} for f, t, r in edges],
    }


class TestCounts(TestCase):
    """A package's dependents, out of its versions'"""

    def counts(self, answers):
        """The counts of a package with those versions"""
        with fake_deps_dev(list(answers), answers):
            return DepsDevPackage("pypi", "banana").counts()

    def test_a_dependent_of_two_versions_counts_once(self):
        """Two releases of a dependent can resolve to two releases of ours"""
        counts = self.counts(
            {"1.0": answer(["apple", "kiwi"]), "2.0": answer(["kiwi", "lime"])}
        )
        self.assertEqual(Dependents(direct=3, indirect=0), counts)

    def test_indirect_is_only_through_others(self):
        """A package direct of one version and indirect of another is direct"""
        counts = self.counts(
            {"1.0": answer(["apple"], ["kiwi"]), "2.0": answer([], ["apple", "lime"])}
        )
        self.assertEqual(Dependents(direct=1, indirect=2), counts)

    def test_a_version_listing_fewer_than_it_counts_is_the_floor(self):
        """The list stops at 100 names, so the union would miss the rest"""
        counts = self.counts(
            {"1.0": answer(["apple"]), "2.0": answer(["kiwi"], direct_count=570)}
        )
        self.assertEqual(570, counts.direct)

    def test_a_version_deps_dev_has_no_list_of_is_left_out(self):
        """A 404, like a release it has not resolved yet, is no dependents"""
        counts = self.counts({"1.0": answer(["apple"]), "2.0": None})
        self.assertEqual(Dependents(direct=1, indirect=0), counts)

    def test_a_version_that_failed_fails_the_package(self):
        """All or nothing: a count missing a version is a smaller number"""
        with self.assertRaises(EcosystemError):
            self.counts({"1.0": answer(["apple"]), "2.0": "down"})

    def test_the_newest_version_of_a_dependent_is_kept(self):
        """It is the one whose graph says how it reaches us"""
        answers = {"1.0": answer(), "2.0": answer()}
        answers["1.0"]["indirectSample"] = listed("kiwi", version="0.9")
        answers["2.0"]["indirectSample"] = listed("kiwi", version="0.10")
        with fake_deps_dev(list(answers), answers):
            dependents = DepsDevPackage("pypi", "banana").indirect_dependents()
        self.assertEqual({"kiwi": "0.10"}, dependents)


class TestNewest(TestCase):
    """The default version, which deps.dev takes as the current one"""

    def test_the_default_version(self):
        """Not the last listed, which can be a pre-release"""
        versions = {"versions": [{"versionKey": {"version": v}} for v in ("1", "2")]}
        versions["versions"][0]["isDefault"] = True
        with patch("ecosystem.deps_dev.request_json", return_value=versions):
            self.assertEqual("1", DepsDevPackage("pypi", "banana").newest())

    def test_a_package_deps_dev_does_not_know(self):
        """Is no newest, not a failure"""
        error = EcosystemError("Bad response: Not Found (404)")
        with patch("ecosystem.deps_dev.request_json", side_effect=error):
            self.assertIsNone(DepsDevPackage("pypi", "banana").newest())


class TestPaths(TestCase):
    """How an indirect dependent reaches the package"""

    NODES = [
        ("kiwi", "1.0"),
        ("apple", "2.0"),
        ("lime", "3.0"),
        ("qiskit", "2.6.3"),
    ]

    def test_the_shortest_paths_first(self):
        """With the version of every step and the requirement it met"""
        resolved = graph(
            (0, 1, "~=2.0"),
            (1, 3, "<3"),
            (0, 2, ""),
            (2, 1, ">=2"),
            nodes=self.NODES,
        )
        version, paths = DepsDevPackage.paths_in(resolved, "qiskit")
        self.assertEqual("2.6.3", version)
        self.assertEqual(
            [
                "apple 2.0 (~=2.0) > qiskit 2.6.3 (<3)",
                "lime 3.0 > apple 2.0 (>=2) > qiskit 2.6.3 (<3)",
            ],
            [str(path) for path in paths],
        )

    def test_no_more_than_max_paths(self):
        """A big graph has many more, and the shortest say how"""
        nodes = [("kiwi", "1.0")] + [(f"p{i}", "1") for i in range(9)]
        nodes.append(("qiskit", "2.6.3"))
        edges = [(0, i, "") for i in range(1, 10)] + [(i, 10, "") for i in range(1, 10)]
        _, paths = DepsDevPackage.paths_in(graph(*edges, nodes=nodes), "qiskit")
        self.assertEqual(DepsDevPackage.MAX_PATHS, len(paths))

    def test_a_graph_without_the_package(self):
        """deps.dev resolved it differently since it listed the dependent"""
        resolved = graph((0, 1, ""), nodes=self.NODES[:2])
        self.assertEqual((None, []), DepsDevPackage.paths_in(resolved, "qiskit"))

    def test_a_path_prints_as_its_steps(self):
        """What `qiskit_indirect_dependents.csv` stores"""
        path = DependencyPath((("apple", "2.0", "~=2.0"), ("qiskit", "2.6.3", "")))
        self.assertEqual("apple 2.0 (~=2.0) > qiskit 2.6.3", str(path))


class TestUpdateDependents(TestCase):
    """`ci update_dependents`, on a resources directory with one member"""

    MEMBER = """name = "Banana"
url = "https://github.com/banana-org/banana"

[[pypi]]
package_name = "banana"
"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        (self.path / "members").mkdir()
        (self.path / "members" / "banana_1.toml").write_text(self.MEMBER)
        self.addCleanup(shutil.rmtree, self.path)
        self.metrics = MetricsStorage(self.path)

    def run_it(self, answers, graphs=None, every_days=7):
        """The command, against deps.dev answering `answers` for every package"""
        with fake_deps_dev(list(answers), answers, graphs):
            CliCI.update_dependents(resources_dir=str(self.path), every_days=every_days)

    def direct(self):
        """The direct counts stored"""
        return {row["direct"] for row in self.metrics.dependents["pypi"].read()}

    def test_a_row_per_package_and_qiskit(self):
        """Qiskit is the row with no member"""
        self.run_it({"1.0": answer(["apple"], ["kiwi"])})
        rows = self.metrics.dependents["pypi"].read()
        self.assertEqual(
            [("", "qiskit", "1", "1"), ("banana_1", "banana", "1", "1")],
            [(r["member"], r["package"], r["direct"], r["indirect"]) for r in rows],
        )

    def test_crates_come_from_crates_io(self):
        """deps.dev's cargo resolver fails most crates"""
        member = self.path / "members" / "banana_1.toml"
        member.write_text(self.MEMBER + '\n[[crates]]\npackage_name = "banana_rs"\n')
        with reverse_dependencies({"banana_rs": {"apple": "normal"}}):
            self.run_it({"1.0": answer(["kiwi"])})
        rows = self.metrics.dependents["crates"].read()
        self.assertEqual(
            [("banana_1", "banana_rs", "1", "0")],
            [(r["member"], r["package"], r["direct"], r["indirect"]) for r in rows],
        )

    def test_the_paths_of_qiskit_indirect_dependents(self):
        """A row per path"""
        graphs = {
            "kiwi": graph(
                (0, 1, ""),
                (1, 2, ">=2"),
                nodes=[("kiwi", "1.0"), ("apple", "2.0"), ("qiskit", "2.6.3")],
            )
        }
        self.run_it({"1.0": answer(["apple"], ["kiwi"])}, graphs)
        self.assertEqual(
            [
                {
                    "dependent": "kiwi",
                    "version": "1.0",
                    "qiskit_version": "2.6.3",
                    "path": "apple 2.0 > qiskit 2.6.3 (>=2)",
                }
            ],
            self.metrics.qiskit_indirect_dependents.read(),
        )

    def test_the_newest_release_of_every_package_on_the_paths(self):
        """The dependent, each step and Qiskit, for the graphs to color"""
        graphs = {
            "kiwi": graph(
                (0, 1, ""),
                (1, 2, ">=2"),
                nodes=[("kiwi", "1.0"), ("apple", "2.0"), ("qiskit", "2.6.3")],
            )
        }
        self.run_it({"1.0": answer(["apple"], ["kiwi"])}, graphs)
        self.assertEqual(
            {"apple": "1.0", "kiwi": "1.0", "qiskit": "1.0"},
            self.metrics.qiskit_indirect_newest.read(),
        )

    def member_at(self, version):
        """A member whose package is kiwi, at `version`"""
        member = self.path / "members" / "kiwi_1.toml"
        member.write_text(
            'name = "Kiwi"\nurl = "https://github.com/kiwi-org/kiwi"\n\n'
            f'[[pypi]]\npackage_name = "kiwi"\nversion = "{version}"\n'
        )

    def test_a_members_current_release_is_resolved_first(self):
        """deps.dev lists an older one, for most of them"""
        self.member_at("2.0")
        nodes = [("kiwi", "2.0"), ("lime", "3.0"), ("qiskit", "2.6.3")]
        graphs = {
            ("kiwi", "1.0"): graph(
                (0, 1, ""), nodes=[("kiwi", "1.0"), ("qiskit", "2.0")]
            ),
            ("kiwi", "2.0"): graph((0, 1, ""), (1, 2, ""), nodes=nodes),
        }
        self.run_it({"1.0": answer([], ["kiwi"])}, graphs)
        (row,) = self.metrics.qiskit_indirect_dependents.read()
        self.assertEqual(
            ("2.0", "lime 3.0 > qiskit 2.6.3"), (row["version"], row["path"])
        )

    def test_a_current_release_deps_dev_has_not_resolved_is_not_the_one(self):
        """it lags weeks behind new releases"""
        self.member_at("2.0")
        old = [("kiwi", "1.0"), ("lime", "3.0"), ("qiskit", "2.0")]
        graphs = {("kiwi", "1.0"): graph((0, 1, ""), (1, 2, ""), nodes=old)}
        self.run_it({"1.0": answer([], ["kiwi"])}, graphs)
        (row,) = self.metrics.qiskit_indirect_dependents.read()
        self.assertEqual("1.0", row["version"])

    def test_a_current_release_requiring_qiskit_itself_is_not_the_one(self):
        """deps.dev counts the package as indirect for the older one"""
        self.member_at("2.0")
        old = [("kiwi", "1.0"), ("lime", "3.0"), ("qiskit", "2.0")]
        graphs = {
            ("kiwi", "1.0"): graph((0, 1, ""), (1, 2, ""), nodes=old),
            ("kiwi", "2.0"): graph(
                (0, 1, ""), nodes=[("kiwi", "2.0"), ("qiskit", "2.6.3")]
            ),
        }
        self.run_it({"1.0": answer([], ["kiwi"])}, graphs)
        self.assertEqual(
            {"1.0"},
            {r["version"] for r in self.metrics.qiskit_indirect_dependents.read()},
        )

    def test_once_a_week(self):
        """The daily workflow calls it every day"""
        self.run_it({"1.0": answer(["apple"])})
        self.run_it({"1.0": answer(["apple", "kiwi"])})
        self.assertEqual({"1"}, self.direct())
        self.run_it({"1.0": answer(["apple", "kiwi"])}, every_days=0)
        self.assertEqual({"2"}, self.direct())

    def test_nothing_is_written_for_what_could_not_be_fetched(self):
        """No row, and the paths as they were"""
        self.metrics.qiskit_indirect_dependents.write(
            [
                {
                    "dependent": "kiwi",
                    "version": "1.0",
                    "qiskit_version": "2.0.0",
                    "path": "apple 2.0 > qiskit 2.0.0",
                }
            ]
        )
        self.run_it({"1.0": "down"})
        self.assertEqual([], self.metrics.dependents["pypi"].read())
        self.assertEqual(
            "2.0.0", self.metrics.qiskit_indirect_dependents.read()[0]["qiskit_version"]
        )

    def test_the_sample_date_is_today(self):
        """In UTC, like the other samples"""
        self.run_it({"1.0": answer(["apple"])})
        self.assertEqual(
            MetricsStorage.today(), self.metrics.dependents["pypi"].last_sampled()
        )
        self.assertIsInstance(self.metrics.dependents["pypi"].last_sampled(), date)
