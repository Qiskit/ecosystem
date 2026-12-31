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

"""Tests for the time series of the member numbers, in ecosystem/metrics.py"""

import shutil
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from ecosystem.dao import DAO
from ecosystem.github import GitHubData
from ecosystem.member import Member
from ecosystem.metrics import SOURCES, MetricsStorage
from ecosystem.pypi import PyPIData

DAY = date(2026, 12, 29)
GITHUB, PYPI = (
    next(s for s in SOURCES if s.section == name) for name in ("github", "pypi")
)


def member_dict():
    """A member as read from TOML, with a repository and a package"""
    return {
        "name": "Banana",
        "github": {
            "owner": "banana-org",
            "repo": "banana",
            "stars": 42,
            "total_dependent_repositories": 3,
            "last_commit": date(2026, 12, 19),
        },
        "pypi": [
            {
                "package_name": "banana",
                "version": "1.0",
                "last_release_date": date(2026, 12, 1),
                "last_month_downloads": 1000,
            }
        ],
    }


class TestRows(TestCase):
    """What a sample of a member is"""

    def test_a_field_is_a_column(self):
        """Renamed where the TOML name says more than the CSV needs"""
        [row] = GITHUB.rows("banana_1", member_dict(), DAY)
        self.assertEqual(
            {
                "date": "2026-12-29",
                "member": "banana_1",
                "stars": 42,
                "dependent_repositories": 3,
                "dependent_packages": None,
                "contributors": None,
                "days_since_last_commit": 10,
            },
            row,
        )

    def test_a_package_is_a_row_of_its_own(self):
        """Keyed by its name"""
        [row] = PYPI.rows("banana_1", member_dict(), DAY)
        self.assertEqual("banana", row["package"])
        self.assertEqual(1000, row["last_month_downloads"])
        self.assertNotIn("days_since_last_release", row)

    def test_a_section_with_nothing_to_sample_has_no_row(self):
        """A row of empty cells says nothing a missing row would not"""
        member = {"github": {"owner": "banana-org", "repo": "banana"}}
        self.assertEqual([], GITHUB.rows("banana_1", member, DAY))

    def test_the_objects_are_read_like_the_dicts(self):
        """The daily run samples the fetched `Member`, not its file"""
        member = Member(
            name="Banana",
            url="https://github.com/banana-org/banana",
            github=GitHubData(owner="banana-org", repo="banana", stars=7),
            pypi=[PyPIData(package_name="banana", last_month_downloads=5)],
        )
        self.assertEqual(7, GITHUB.rows("banana_1", member, DAY)[0]["stars"])
        self.assertEqual(
            5, PYPI.rows("banana_1", member, DAY)[0]["last_month_downloads"]
        )

    def test_strip_removes_the_numbers_and_keeps_the_dates(self):
        """The dates are what the check ups read, so they stay in the TOML"""
        stripped = MetricsStorage.strip(member_dict())
        self.assertNotIn("stars", stripped["github"])
        self.assertEqual(date(2026, 12, 19), stripped["github"]["last_commit"])
        self.assertNotIn("last_month_downloads", stripped["pypi"][0])
        self.assertEqual("1.0", stripped["pypi"][0]["version"])


class TestStorage(TestCase):
    """The CSV files, appended to and read back"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        self.storage = MetricsStorage(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.path)

    def append(self, on, member_id="banana_1", **github):
        """A sample of a member with the github fields given"""
        member = {"github": github, "pypi": []}
        self.storage.record(member_id, member, on)

    def test_the_newest_row_wins(self):
        """By date, whatever the order in the file"""
        self.append(date(2026, 12, 2), stars=2)
        self.append(date(2026, 12, 1), stars=1)
        injected = self.storage.inject("banana_1", {"github": {"owner": "b"}})
        self.assertEqual(2, injected["github"]["stars"])

    def test_an_empty_cell_is_a_field_the_member_does_not_have(self):
        """And not yesterday's value: removing a field is a change too"""
        self.append(date(2026, 12, 1), stars=1, total_dependent_packages=4)
        self.append(date(2026, 12, 2), stars=2)
        injected = self.storage.inject("banana_1", {"github": {"owner": "b"}})
        self.assertNotIn("total_dependent_packages", injected["github"])

    def test_inject_needs_the_section(self):
        """A member without `[github]` does not get one from its history"""
        self.append(date(2026, 12, 1), stars=1)
        self.assertEqual({}, self.storage.inject("banana_1", {}))

    def test_a_value_still_in_the_toml_wins(self):
        """A file not migrated yet says what it says"""
        self.append(date(2026, 12, 1), stars=1)
        injected = self.storage.inject("banana_1", {"github": {"stars": 9}})
        self.assertEqual(9, injected["github"]["stars"])

    def test_record_only_the_sections_asked_for(self):
        """`update_member_data` samples only what it fetched"""
        self.storage.record("banana_1", member_dict(), DAY, sections={"pypi"})
        self.assertFalse(self.storage.files["github"].path.exists())
        self.assertTrue(self.storage.files["pypi"].path.exists())

    def test_an_old_header_is_rewritten_before_appending(self):
        """A column removed since: the new rows would land under the wrong names"""
        pypi = self.path / "metrics" / "pypi.csv"
        pypi.parent.mkdir()
        pypi.write_text(
            "date,member,package,last_month_downloads,last_180_days_downloads,"
            "days_since_last_release\n2026-12-01,banana_1,banana,1,2,3\n"
        )
        self.storage.record("banana_1", member_dict(), DAY, sections={"pypi"})
        self.assertEqual(
            [
                "date,member,package,last_month_downloads,last_180_days_downloads",
                "2026-12-01,banana_1,banana,1,2",
                "2026-12-29,banana_1,banana,1000,",
            ],
            pypi.read_text().splitlines(),
        )

    def test_compact_keeps_the_last_row_of_a_day_sorted(self):
        """A re-run on the same day replaces the earlier sample"""
        self.append(date(2026, 12, 2), stars=2)
        self.append(date(2026, 12, 1), stars=1)
        self.append(date(2026, 12, 2), stars=3)
        self.storage.compact()
        lines = (self.path / "metrics" / "github.csv").read_text().splitlines()
        self.assertEqual(
            [
                "date,member,stars,dependent_repositories,dependent_packages,"
                "contributors,days_since_last_commit",
                "2026-12-01,banana_1,1,,,,",
                "2026-12-02,banana_1,3,,,,",
            ],
            lines,
        )


class TestReleases(TestCase):
    """`releases.csv`, the list of releases each package has"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        self.storage = MetricsStorage(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.path)

    @staticmethod
    def member(releases):
        """A fetched member, as far as `record` reads it"""
        package = SimpleNamespace(package_name="banana", releases=releases)
        return SimpleNamespace(github=None, pypi=[package])

    def test_the_fetched_releases_are_recorded(self):
        """Oldest first, as the dates the registry gives"""
        releases = {"1.0": date(2026, 1, 2), "0.9": date(2025, 12, 1)}
        self.storage.record("banana_1", self.member(releases), DAY)
        self.assertEqual(
            [
                {"version": "0.9", "date": "2025-12-01"},
                {"version": "1.0", "date": "2026-01-02"},
            ],
            self.storage.releases.releases("banana_1", "pypi", "banana"),
        )

    def test_a_package_is_replaced_and_the_others_kept(self):
        """The registry lists them all every time, so the last list is the list"""
        self.storage.releases.record("other_1", "pypi", "other", {"2.0": "2026-01-01"})
        self.storage.record("banana_1", self.member({"1.0": date(2026, 1, 2)}), DAY)
        self.storage.record("banana_1", self.member({"1.1": date(2026, 2, 2)}), DAY)
        self.assertEqual(
            [
                "member,source,package,version,date",
                "banana_1,pypi,banana,1.1,2026-02-02",
                "other_1,pypi,other,2.0,2026-01-01",
            ],
            self.storage.releases.path.read_text().splitlines(),
        )

    def test_a_section_not_fetched_has_no_releases(self):
        """A TOML dict has none, and it does not empty what the file has"""
        self.storage.record("banana_1", self.member({"1.0": date(2026, 1, 2)}), DAY)
        self.storage.record("banana_1", member_dict(), DAY)
        self.assertEqual(
            1, len(self.storage.releases.releases("banana_1", "pypi", "banana"))
        )


class TestDAO(TestCase):
    """A member file carries no numbers, and a read member has them"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        (self.path / "members").mkdir()
        self.dao = DAO(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.path)

    def test_round_trip(self):
        """Written without `stars`, read with the latest sample of it"""
        member = Member(
            name="Banana",
            url="https://github.com/banana-org/banana",
            github=GitHubData(owner="banana-org", repo="banana", stars=7),
        )
        self.dao.write(member)
        text = (self.path / "members" / f"{member.name_id}.toml").read_text()
        self.assertNotIn("stars", text)
        MetricsStorage(self.path).record(member.name_id, member, DAY)
        [read] = self.dao.get_all()
        self.assertEqual(7, read.github.stars)
