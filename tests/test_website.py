"""Tests for the files generated next to the website."""

import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase

from ecosystem.cli.website import build_calendar, build_support

RELEASES = """
["3.0"]
stable = 2027-06-01

["2.1"]
stable = 2026-09-01
rc = 2026-08-15

["2.0"]
stable = 2026-05-01

["1.1"]
stable = 2026-02-01
security_until = 2026-12-01

["1.0"]
stable = 2025-11-01

["0.9"]
stable = 2025-08-01

["1"]
bugfix_until = 2026-08-01
security_until = 2027-02-01
"""


class TestBuildSupport(TestCase):
    """build_support: releases.toml to the endoflife.date support.json"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.toml = self.tmp / "releases.toml"
        self.toml.write_text(RELEASES)

    def support(self, **kwargs):
        """cycles by name, as of 2026-10-01"""
        output = self.tmp / "calendar" / "support.json"
        build_support(str(self.toml), str(output), today=date(2026, 10, 1), **kwargs)
        return {c["cycle"]: c for c in json.loads(output.read_text())["cycles"]}

    def test_minor_supported_until_next_minor(self):
        """2.0 ends when 2.1 is released"""
        self.assertEqual(
            self.support()["2.0"],
            {
                "cycle": "2.0",
                "releaseDate": "2026-05-01",
                "bugfixUntil": "2026-09-01",
                "securityUntil": "2026-09-01",
            },
        )

    def test_unreleased_cycle_still_ends_the_previous_one(self):
        """2.1 is not out yet on 2026-06-01, but its stable date ends 2.0"""
        output = self.tmp / "support.json"
        build_support(str(self.toml), str(output), today=date(2026, 6, 1))
        cycles = {c["cycle"]: c for c in json.loads(output.read_text())["cycles"]}
        self.assertNotIn("2.1", cycles)
        self.assertEqual(cycles["2.0"]["bugfixUntil"], "2026-09-01")

    def test_no_dates_without_a_next_minor_or_a_major_entry(self):
        """2.1 is followed by 3.0, so it is the LTS, but there is no ["2"]"""
        self.assertEqual(set(self.support()["2.1"]), {"cycle", "releaseDate", "lts"})

    def test_no_lts_before_the_next_major_is_listed(self):
        """2.1 is not known to be the last 2.x while there is no 3.0"""
        self.toml.write_text(RELEASES.replace('["3.0"]\nstable = 2027-06-01\n', ""))
        self.assertNotIn("lts", self.support()["2.1"])

    def test_last_minor_inherits_the_major(self):
        """1.1 is the LTS, takes bugfix_until from ["1"] and keeps its own security_until"""
        cycles = self.support()
        self.assertEqual(cycles["1.1"]["bugfixUntil"], "2026-08-01")
        self.assertEqual(cycles["1.1"]["securityUntil"], "2026-12-01")
        self.assertIs(cycles["1.1"]["lts"], True)
        self.assertNotIn("lts", cycles["1.0"])
        self.assertEqual(
            cycles["1"],
            {
                "cycle": "1",
                "releaseDate": "2025-11-01",
                "bugfixUntil": "2026-08-01",
                "securityUntil": "2027-02-01",
            },
        )

    def test_since(self):
        """0.9 is before the default since, and since narrows the list"""
        self.assertNotIn("0.9", self.support())
        self.assertEqual(list(self.support(since="2.0")), ["2.1", "2.0"])

    def test_order(self):
        """newest first, each major right after its x.0; 3.0 is not released yet"""
        self.assertEqual(list(self.support()), ["2.1", "2.0", "1.1", "1.0", "1"])

    def test_calendar(self):
        """freeze, rc and stable of each minor, and the end of support of each major"""
        output = self.tmp / "qiskit.ics"
        build_calendar(str(self.toml), str(output))
        ics = output.read_text()
        self.assertEqual(ics.count("BEGIN:VEVENT"), 9)
        self.assertIn("SUMMARY:Qiskit 1.x end of bugfix support", ics)
        self.assertIn("DTSTART;VALUE=DATE:20260801", ics)
        self.assertIn("SUMMARY:Qiskit 1.x end of life", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270201", ics)
        self.assertNotIn(
            "SUMMARY:Qiskit 1.1 end of life", ics
        )  # security_until on a minor
