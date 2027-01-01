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

"""Tests for Qiskit's releases and the `LATEST` keyword, in qiskit_requirement.py"""

import os
import shutil
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ecosystem.dao import DAO
from ecosystem.member import Member
from ecosystem.pypi import PyPIData
from ecosystem.qiskit_requirement import QiskitReleases

RELEASES = (
    "member,source,package,version,date\n"
    ",pypi,qiskit,2.5.0,2026-08-01\n"
    ",pypi,qiskit,2.6.0,2026-11-01\n"
    ",pypi,qiskit,2.7.0rc1,2026-12-01\n"
)


class QiskitReleasesTestCase(TestCase):
    """A resources directory whose `releases.csv` has Qiskit up to 2.6.0"""

    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp())
        (self.path / "members").mkdir()
        (self.path / "metrics").mkdir()
        (self.path / "metrics" / "releases.csv").write_text(RELEASES)
        self.environ = patch.dict(
            os.environ, {"ECOSYSTEM_RESOURCES_DIR": str(self.path)}
        )
        self.environ.start()

    def tearDown(self) -> None:
        self.environ.stop()
        shutil.rmtree(self.path)

    def add_release(self, version, day):
        """A Qiskit release published since"""
        with open(self.path / "metrics" / "releases.csv", "a") as file:
            file.write(f",pypi,qiskit,{version},{day}\n")


class TestTheKeyword(QiskitReleasesTestCase):
    """`compress` and `expand`, on member dicts"""

    @staticmethod
    def section(version, day=None):
        """A PyPI section as `to_dict` gives it, the release date included"""
        section = {
            "package_name": "banana",
            "requires_qiskit": ">=2",
            "highest_supported_qiskit_version": version,
        }
        if day:
            section["highest_supported_qiskit_release_date"] = date.fromisoformat(day)
        return section

    def test_the_latest_final_release(self):
        """A release candidate is not the latest"""
        self.assertEqual("2.6.0", QiskitReleases.latest())

    def test_the_latest_is_a_keyword(self):
        """Without a date, as every version"""
        member = QiskitReleases.compress(
            {"pypi": [self.section("2.6.0", "2026-11-01")]}
        )
        self.assertEqual(self.section("LATEST"), member["pypi"][0])

    def test_an_older_version_stays_without_its_date(self):
        """The version is the one value that says something about the member; the date
        is a lookup of it, so no member file stores one"""
        member = QiskitReleases.compress(
            {"pypi": [self.section("2.5.0", "2026-08-01")]}
        )
        self.assertEqual(self.section("2.5.0"), member["pypi"][0])

    def test_a_nested_requirement_too(self):
        """`[[pypi.requires]]` resolves its own specifier"""
        requirement = {"specifier": ">=2", "extra": "qiskit"} | {
            "highest_supported_qiskit_version": "2.6.0",
        }
        member = QiskitReleases.compress({"pypi": [{"requires": [requirement]}]})
        self.assertEqual(
            "LATEST",
            member["pypi"][0]["requires"][0]["highest_supported_qiskit_version"],
        )

    def test_expand_leaves_it_to_the_resolution(self):
        """Without the version, the section resolves against the releases"""
        member = QiskitReleases.expand({"pypi": [self.section("LATEST")]})
        self.assertEqual(
            {"package_name": "banana", "requires_qiskit": ">=2"}, member["pypi"][0]
        )

    def test_without_qiskit_releases_nothing_is_compressed(self):
        """A resources directory with no table writes what it has"""
        (self.path / "metrics" / "releases.csv").unlink()
        member = QiskitReleases.compress(
            {"pypi": [self.section("2.6.0", "2026-11-01")]}
        )
        self.assertEqual(self.section("2.6.0"), member["pypi"][0])


class TestTheMemberFile(QiskitReleasesTestCase):
    """Through the DAO: `LATEST` in the file, the version on the object"""

    def setUp(self) -> None:
        super().setUp()
        self.dao = DAO(self.path)

    def member(self, requires_qiskit):
        """A member whose package requires that"""
        return Member(
            name="Banana",
            url="https://github.com/banana-org/banana",
            pypi=[PyPIData("banana", requires_qiskit=requires_qiskit)],
        )

    def written(self, member):
        """The member file as text"""
        return (self.path / "members" / f"{member.name_id}.toml").read_text()

    def test_the_file_says_latest_and_the_object_the_version(self):
        """Pages and `members.json` read the object, so they get the version"""
        member = self.member(">=2")
        self.dao.write(member)
        self.assertIn(
            'highest_supported_qiskit_version = "LATEST"', self.written(member)
        )
        self.assertNotIn("highest_supported_qiskit_release_date", self.written(member))
        [read] = self.dao.get_all()
        self.assertEqual("2.6.0", read.pypi[0].highest_supported_qiskit_version)
        self.assertEqual(
            date(2026, 11, 1), read.pypi[0].highest_supported_qiskit_release_date
        )

    def test_a_qiskit_release_changes_no_member_file(self):
        """What the keyword is for"""
        member = self.member(">=2")
        self.dao.write(member)
        before = self.written(member)
        self.add_release("2.6.1", "2026-12-15")
        [read] = self.dao.get_all()
        self.assertEqual("2.6.1", read.pypi[0].highest_supported_qiskit_version)
        self.dao.write(read)
        self.assertEqual(before, self.written(member))

    def test_a_ceiling_the_latest_passes_is_written_as_its_version(self):
        """The keyword resolves the specifier, so `<2.7` stops at 2.6.0"""
        member = self.member(">=2,<2.7")
        self.dao.write(member)
        self.add_release("2.7.0", "2026-12-20")
        [read] = self.dao.get_all()
        self.assertEqual("2.6.0", read.pypi[0].highest_supported_qiskit_version)
        self.dao.write(read)
        self.assertIn('highest_supported_qiskit_version = "2.6.0"', self.written(read))
        self.assertNotIn("highest_supported_qiskit_release_date", self.written(read))
        [read] = self.dao.get_all()
        self.assertEqual(
            date(2026, 11, 1), read.pypi[0].highest_supported_qiskit_release_date
        )
