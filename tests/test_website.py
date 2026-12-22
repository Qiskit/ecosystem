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
release_summary = "https://example.com/2.1"

["2.0"]
stable = 2026-05-01

["1.1"]
stable = 2026-02-01
security_until = 2026-12-01

["1.0"]
stable = 2025-11-01
release_summary = "https://example.com/1.0"

["0.9"]
stable = 2025-08-01

["1"]
security_until = 2027-02-01
"""
NO_3_0 = RELEASES.replace('["3.0"]\nstable = 2027-06-01\n', "")


class TestBuildSupport(TestCase):
    """build_support: releases.toml to the endoflife.date support.json"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.toml = self.tmp / "releases.toml"
        self.toml.write_text(RELEASES)

    def support(self, today=date(2026, 10, 1), **kwargs):
        """cycles by name, as of 2026-10-01 by default"""
        output = self.tmp / "calendar" / "support.json"
        build_support(str(self.toml), str(output), today=today, **kwargs)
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
        cycles = self.support(today=date(2026, 6, 1))
        self.assertNotIn("2.1", cycles)
        self.assertEqual(cycles["2.0"]["bugfixUntil"], "2026-09-01")

    def test_major_supported_after_next_major(self):
        """2.x: 6 and 12 months after 3.0, also for its last minor, the LTS"""
        cycles = self.support()
        self.assertEqual(
            cycles["2"],
            {
                "cycle": "2",
                "releaseDate": "2026-05-01",
                "bugfixUntil": "2027-12-01",
                "securityUntil": "2028-06-01",
                "releaseLabel": "v2",
            },
        )
        self.assertEqual(
            cycles["2.1"],
            {
                "cycle": "2.1",
                "releaseDate": "2026-09-01",
                "bugfixUntil": "2027-12-01",
                "securityUntil": "2028-06-01",
                "lts": True,
                "link": "https://example.com/2.1",
            },
        )
        self.assertNotIn("lts", cycles["2.0"])

    def test_no_major_dates_nor_lts_before_the_next_major_is_listed(self):
        """without 3.0, the end of 2.x and its last minor are unknown"""
        self.toml.write_text(NO_3_0)
        cycles = self.support()
        self.assertEqual(set(cycles["2"]), {"cycle", "releaseDate", "releaseLabel"})
        self.assertEqual(set(cycles["2.1"]), {"cycle", "releaseDate", "link"})

    def test_major_entry_overrides(self):
        """["1"] overrides security_until, 1.1 overrides it again; bugfix is derived"""
        cycles = self.support()
        self.assertEqual(cycles["1"]["bugfixUntil"], "2026-11-01")
        self.assertEqual(cycles["1"]["securityUntil"], "2027-02-01")
        self.assertEqual(cycles["1.1"]["bugfixUntil"], "2026-11-01")
        self.assertEqual(cycles["1.1"]["securityUntil"], "2026-12-01")
        self.assertIs(cycles["1.1"]["lts"], True)

    def test_link_is_the_release_summary(self):
        """of the minor, and of the x.0 for a major"""
        cycles = self.support()
        self.assertEqual(cycles["2.1"]["link"], "https://example.com/2.1")
        self.assertEqual(cycles["1.0"]["link"], "https://example.com/1.0")
        self.assertEqual(cycles["1"]["link"], "https://example.com/1.0")
        self.assertNotIn("link", cycles["2.0"])
        self.assertNotIn("link", cycles["2"])

    def test_major_release_summary(self):
        """set on ["2"], it is the link of "2" only"""
        self.toml.write_text(
            RELEASES + '\n["2"]\nrelease_summary = "https://example.com/2"\n'
        )
        cycles = self.support()
        self.assertEqual(cycles["2"]["link"], "https://example.com/2")
        self.assertNotIn("link", cycles["2.0"])

    def test_new_major_without_an_entry(self):
        """once 3.0 is out, "3" is listed too, with no dates yet"""
        cycles = self.support(today=date(2027, 7, 1))
        self.assertEqual(
            cycles["3"],
            {"cycle": "3", "releaseDate": "2027-06-01", "releaseLabel": "v3"},
        )
        self.assertEqual(cycles["3.0"], {"cycle": "3.0", "releaseDate": "2027-06-01"})

    def test_no_minors_after_the_end_of_life_of_their_major(self):
        """1.x reaches its end of life on 2027-02-01: "1" stays, 1.0 and 1.1 go"""
        self.assertIn("1.1", self.support(today=date(2027, 2, 1)))
        cycles = self.support(today=date(2027, 2, 2))
        self.assertEqual(list(cycles), ["2.1", "2.0", "2", "1"])
        self.assertEqual(cycles["1"]["securityUntil"], "2027-02-01")

    def test_since(self):
        """0.9 is before the default since, and since narrows the list"""
        self.assertNotIn("0.9", self.support())
        self.assertEqual(list(self.support(since="2.0")), ["2.1", "2.0", "2"])

    def test_order(self):
        """newest first, each major right after its x.0; 3.0 is not released yet"""
        self.assertEqual(list(self.support()), ["2.1", "2.0", "2", "1.1", "1.0", "1"])


class TestBuildCalendar(TestCase):
    """build_calendar: releases.toml to qiskit.ics"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.toml = self.tmp / "releases.toml"

    def calendar(self, releases):
        """the summaries and start dates of the events"""
        self.toml.write_text(releases)
        output = self.tmp / "qiskit.ics"
        build_calendar(str(self.toml), str(output))
        lines = output.read_text().splitlines()
        return [
            (summary[len("SUMMARY:") :], start[-8:])
            for summary, start in zip(lines, lines[1:])
            if summary.startswith("SUMMARY:")
        ]

    def test_calendar(self):
        """freeze, rc and stable of each minor, and the end of support of each major"""
        events = self.calendar(RELEASES)
        self.assertEqual(
            len(events), 13
        )  # 7 for the minors, 2 for each of 0.x, 1.x, 2.x
        self.assertIn(("Qiskit 0.x end of life", "20261101"), events)
        self.assertIn(("Qiskit 1.x end of bugfix support", "20261101"), events)
        self.assertIn(("Qiskit 1.x end of life", "20270201"), events)
        self.assertIn(("Qiskit 2.x end of bugfix support", "20271201"), events)
        self.assertIn(("Qiskit 2.x end of life", "20280601"), events)
        self.assertIn(("Qiskit 2.1 release candidate", "20260815"), events)
        ics = (self.tmp / "qiskit.ics").read_text().replace("\r\n ", "")
        self.assertIn("Release summary: https://example.com/2.1", ics)

    def test_no_major_events_before_the_next_major_is_listed(self):
        """without 3.0, there is no end of 2.x; a minor's own dates are not events"""
        summaries = [summary for summary, _ in self.calendar(NO_3_0)]
        self.assertNotIn("Qiskit 2.x end of life", summaries)
        self.assertNotIn("Qiskit 1.1 end of life", summaries)
