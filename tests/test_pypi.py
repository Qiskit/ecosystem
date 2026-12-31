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

"""Tests for ecosystem/pypi.py."""

from datetime import date
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ecosystem.error_handling import EcosystemError
from ecosystem.pypi import PyPIData
from ecosystem.qiskit_requirement import QiskitRequirement
from ecosystem.request import URL

# all_qiskit_versions() lives in the QiskitRequirementMixin
QISKIT_VERSIONS_REQUEST = "ecosystem.qiskit_requirement.request_json"


def conditions(requirement):
    """The condition fields of a `QiskitRequirement`, without what it derives.

    The derived four are `QiskitRequirement`'s own business and are covered where that
    class is tested; these cases are about which condition was read off the marker.
    """
    return {
        key: value
        for key, value in requirement.to_dict().items()
        if key in ("specifier", "extra", "environment", "via")
    }


class TestPyPIData(unittest.TestCase):  # pylint: disable=too-many-public-methods
    """Tests for PyPIData."""

    def _update_with_pypi_json(self, pypi_data, pypi_payload):
        """Populate a PyPIData object through its public update flow."""
        with patch("ecosystem.pypi.request_json", return_value=pypi_payload):
            with patch.object(PyPIData, "request_pypistats", return_value={}):
                pypi_data.update_json()

    def test_package_names_are_canonicalized_and_serialized(self):
        """Package names are normalized and dicts omit missing values."""
        pypi_data = PyPIData(
            "banana-compiler",
            version="1.0.0",
            requires_qiskit=">=1,<2",
            last_month_downloads=123,
        )
        qiskit_versions = {
            "1.0.0": {"upload_at": date(2024, 1, 1)},
            "2.0.0": {"upload_at": date(2025, 1, 1)},
        }

        self.assertEqual("banana-compiler", pypi_data.package_name)
        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            self.assertDictEqual(
                {
                    "package_name": "banana-compiler",
                    "purl": "pkg:pypi/banana-compiler",
                    "version": "1.0.0",
                    "requires_qiskit": ">=1,<2",
                    "compatible_with_qiskit_v1": True,
                    "compatible_with_qiskit_v2": False,
                    "highest_supported_qiskit_release_date": date(2024, 1, 1),
                    "highest_supported_qiskit_version": "1.0.0",
                    "last_month_downloads": 123,
                },
                pypi_data.to_dict(),
            )
            self.assertIsInstance(repr(pypi_data), str)

    def test_package_name_validation(self):
        """Invalid package names are rejected by canonicalization."""
        with self.assertRaises(ValueError):
            PyPIData("invalid package name")

    def test_from_url_accepts_pypi_project_urls(self):
        """PyPI project URLs are converted to data objects."""
        pypi_data = PyPIData.from_url(URL("https://pypi.org/project/banana-compiler/"))

        self.assertEqual("banana-compiler", pypi_data.package_name)

    def test_from_url_ignores_non_pypi_urls(self):
        """Non-PyPI URLs are ignored."""
        self.assertIsNone(
            PyPIData.from_url(URL("https://example.com/project/banana-compiler/"))
        )

    def test_from_url_rejects_invalid_pypi_urls(self):
        """Malformed PyPI project URLs raise an ecosystem error."""
        with self.assertLogs("ecosystem", level="ERROR"):
            with self.assertRaises(EcosystemError):
                PyPIData.from_url(URL("https://pypi.org/simple/banana-compiler/"))

    def test_update_json_fetches_pypi_and_pypistats_data(self):
        """update_json stores PyPI and stats payloads."""
        pypi_payload = {"info": {"version": "1.2.3"}}
        pypi_simple_payload = {"project-status": {"status": "active"}}
        stats_payload = {"recent_downloads": {"last_month": 10}}
        pypi_data = PyPIData("banana-compiler")

        with patch.object(
            PyPIData, "request_pypi", return_value=pypi_payload
        ) as request_pypi:
            with patch.object(
                PyPIData, "request_pypi_simple", return_value=pypi_simple_payload
            ) as request_simple:
                with patch.object(
                    PyPIData, "request_pypistats", return_value=stats_payload
                ) as request_stats:
                    pypi_data.update_json()

        request_pypi.assert_called_once_with()
        request_simple.assert_called_once_with()
        request_stats.assert_called_once_with()
        self.assertEqual(pypi_payload, pypi_data.pypi_json)
        self.assertEqual("active", pypi_data.status)
        self.assertEqual(10, pypi_data.last_month_downloads)

    def test_update_json_ignores_pypi_fetch_errors(self):
        """update_json tolerates unavailable PyPI package JSON."""
        pypi_data = PyPIData("banana-compiler")

        def raise_error(*_args, **_kwargs):
            raise EcosystemError("boom")

        with patch("ecosystem.pypi.request_json", side_effect=raise_error):
            with patch.object(PyPIData, "request_pypistats", return_value={}):
                with self.assertLogs("ecosystem", level="ERROR"):
                    pypi_data.update_json()

        self.assertFalse(pypi_data.pypi_json)

    def test_requires_records_the_condition_of_each_qiskit_line(self):
        """A release can ask for qiskit several times, each under its own condition.

        `requires_qiskit` is only the effective one, so without this the database says a
        dependency is unconditional when a plain install does not create it at all.
        """
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": [
                        "numpy>=2",
                        'qiskit<3,>=1.4.1; extra == "qiskit"',
                        'qiskit>=2; python_version >= "3.14" and extra == "qiskit"',
                    ]
                }
            },
        )

        self.assertEqual(
            [
                {"specifier": "<3,>=1.4.1", "extra": "qiskit"},
                {
                    "specifier": ">=2",
                    "extra": "qiskit",
                    "environment": 'python_version >= "3.14"',
                },
            ],
            [conditions(row) for row in pypi_data.requires],
        )

    def test_the_releases_are_the_first_upload_of_each_version(self):
        """Not a version that has no files left, or only yanked ones"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "releases": {
                    "1.0": [
                        {"upload_time": "2026-01-03T10:00:00"},
                        {"upload_time": "2026-01-02T10:00:00"},
                    ],
                    "0.9": [{"upload_time": "2025-12-01T10:00:00", "yanked": True}],
                    "0.8": [],
                }
            },
        )
        self.assertEqual({"1.0": date(2026, 1, 2)}, pypi_data.releases)

    def test_an_unconditional_requirement_is_not_recorded(self):
        """The common case, where the section itself already says it

        An entry with no condition would restate `requires_qiskit` and its four derived
        fields, so the presence of an entry is what means something: a condition.
        """
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["qiskit>=1.1.0"]}}
        )

        self.assertIsNone(pypi_data.requires)
        self.assertEqual(">=1.1.0", pypi_data.requires_qiskit)

    def test_an_environment_marker_without_an_extra_is_kept(self):
        """`qiskit-superstaq` asks a different qiskit of a newer interpreter"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": [
                        'qiskit<3,>=1.3.0; python_version < "3.14"',
                        'qiskit<3,>=2.1.0; python_version >= "3.14"',
                    ]
                }
            },
        )

        self.assertEqual(
            [
                {"specifier": "<3,>=1.3.0", "environment": 'python_version < "3.14"'},
                {"specifier": "<3,>=2.1.0", "environment": 'python_version >= "3.14"'},
            ],
            [conditions(row) for row in pypi_data.requires],
        )

    def test_a_requirement_named_in_any_case_is_recognized(self):
        """`Requirement("Qiskit>=2").name` is `Qiskit`, so the comparison has to canonicalize"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["Qiskit>=2.0"]}}
        )

        self.assertEqual(">=2.0", pypi_data.requires_qiskit)

    def test_a_requirement_named_in_any_case_is_recognized_in_an_extra(self):
        """The same canonicalization, on the path that records the condition"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ['Qiskit>=2.0; extra == "all"']}}
        )

        self.assertEqual(
            [{"specifier": ">=2.0", "extra": "all"}],
            [conditions(row) for row in pypi_data.requires],
        )

    def test_a_bare_qiskit_is_recorded_as_any_version(self):
        """`hlquantum` and `quantum-learn` declare qiskit with no specifier at all"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ['qiskit; extra == "all"']}}
        )

        self.assertEqual(
            [{"specifier": ">=0", "extra": "all"}],
            [conditions(row) for row in pypi_data.requires],
        )

    def test_a_hand_written_via_survives_a_refresh(self):
        """It says what the release is reached through, which PyPI cannot contradict"""
        pypi_data = PyPIData(
            "banana-compiler",
            requires=[{"specifier": "<3,>=2.3.0", "via": "qiskit-ibm-runtime>=0.30.0"}],
        )
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["qiskit>=1.1.0"]}}
        )

        # the unconditional `>=1.1.0` PyPI declares stays on the section, not in an entry
        self.assertEqual(
            [{"specifier": "<3,>=2.3.0", "via": "qiskit-ibm-runtime>=0.30.0"}],
            [conditions(row) for row in pypi_data.requires],
        )
        self.assertEqual(">=1.1.0", pypi_data.requires_qiskit)

    def test_a_release_with_no_qiskit_keeps_what_was_stored(self):
        """A release that never mentioned qiskit, or an indirect one declared by hand"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["numpy>=2"]}}
        )

        self.assertIsNone(pypi_data.requires)

    def test_a_conditional_dependency_is_not_claimed_by_the_distribution(self):
        """`pip install mitiq` installs no qiskit, so the section must not say it does.

        The specifier and what it resolves to move to the entries, each under its own
        condition, so nothing at this level asserts an unconditional dependency.
        """
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": [
                        'qiskit<3,>=2.0; extra == "qiskit"',
                        'qiskit<3,>=2.0; extra == "benchmarking"',
                    ]
                }
            },
        )
        section = pypi_data.to_dict()

        for field in (
            "requires_qiskit",
            "compatible_with_qiskit_v1",
            "compatible_with_qiskit_v2",
            "highest_supported_qiskit_release_date",
            "highest_supported_qiskit_version",
        ):
            with self.subTest(field=field):
                self.assertNotIn(field, section)
        self.assertEqual(2, len(section["requires"]))
        self.assertTrue(
            all("compatible_with_qiskit_v2" in row for row in section["requires"])
        )

    def test_an_unconditional_dependency_is_still_claimed(self):
        """A plain install does require qiskit, so the section keeps saying so"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["qiskit>=1.1.0"]}}
        )
        section = pypi_data.to_dict()

        self.assertEqual(">=1.1.0", section["requires_qiskit"])
        self.assertTrue(section["compatible_with_qiskit_v1"])

    def test_one_unconditional_line_keeps_the_claim(self):
        """A release asking for qiskit outright and again under an extra still requires it"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": [
                        "qiskit>=1.1.0",
                        'qiskit<3,>=2.0; extra == "qiskit"',
                    ]
                }
            },
        )

        self.assertEqual(">=1.1.0", pypi_data.to_dict()["requires_qiskit"])

    def test_a_stored_section_keeps_its_qiskit_fields(self):
        """Writing a member file without fetching must not drop what it already says.

        An unconditional requirement lives in `requires_qiskit` and gets no entry of its
        own, so a section read back from a member file lists the conditional ones and
        nothing else. `all()` over those is true, and the drop rule would fire on a release
        that does require qiskit outright: `update_status` writes every member without
        fetching, and that is how five fields went missing from `qseqsim` and
        `qiskit-ionq` on every run.
        """
        stored = {
            "package_name": "banana-compiler",
            "requires_qiskit": "<3,>=2.4",
            "compatible_with_qiskit_v1": False,
            "compatible_with_qiskit_v2": True,
            "highest_supported_qiskit_release_date": "2026-11-05",
            "highest_supported_qiskit_version": "2.6.2",
            "requires": [{"specifier": "==2.4.2", "extra": "benchmark"}],
        }
        section = PyPIData.from_dict(dict(stored)).to_dict()

        self.assertEqual("<3,>=2.4", section["requires_qiskit"])
        for field in (
            "compatible_with_qiskit_v1",
            "compatible_with_qiskit_v2",
            "highest_supported_qiskit_release_date",
            "highest_supported_qiskit_version",
        ):
            with self.subTest(field=field):
                self.assertIn(field, section)

    def test_a_stored_all_conditional_section_stays_without_the_fields(self):
        """The other direction: a release whose qiskit is only behind an extra has no such
        fields to keep, and an unfetched write does not invent them."""
        stored = {
            "package_name": "banana-compiler",
            "requires": [
                {"specifier": "<3,>=1.4.1", "extra": "all"},
                {"specifier": ">=2", "extra": "all"},
            ],
        }
        section = PyPIData.from_dict(dict(stored)).to_dict()

        self.assertNotIn("requires_qiskit", section)
        self.assertEqual(2, len(section["requires"]))

    def test_each_entry_resolves_its_own_specifier(self):
        """eigenkit asks a different qiskit of a newer interpreter, so v1 differs by entry"""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": [
                        'qiskit<3,>=1.4.1; extra == "qiskit"',
                        'qiskit>=2; python_version >= "3.14" and extra == "qiskit"',
                    ]
                }
            },
        )

        self.assertEqual(
            [True, False],
            [row.compatible_with_qiskit_v1 for row in pypi_data.requires],
        )

    def test_a_specifier_no_release_satisfies_resolves_to_nothing(self):
        """`>=99` is a question the release history cannot answer yet.

        It used to raise a TypeError instead, which nothing hit while every stored
        specifier was satisfiable.
        """
        requirement = QiskitRequirement(specifier=">=99")

        self.assertIsNone(requirement.highest_supported_qiskit_version)
        self.assertIsNone(requirement.highest_supported_qiskit_release_date)

    def test_getattr_reads_aliases_from_pypi_json(self):
        """Aliased attributes are read from fetched PyPI JSON."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "version": "1.2.3",
                    "package_url": "https://pypi.org/project/banana-compiler/",
                    "license_expression": "Apache-2.0",
                }
            },
        )

        self.assertEqual("1.2.3", pypi_data.version)
        self.assertEqual("https://pypi.org/project/banana-compiler/", pypi_data.url)
        self.assertEqual("Apache-2.0", pypi_data.license.spdx_id)
        with self.assertRaises(AttributeError):
            getattr(pypi_data, "$.missing")

    def test_getattr_applies_json_type_and_reduce_hooks(self):
        """Custom JSONPath hooks can convert and combine multiple JSON values."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(pypi_data, {"values": ["1", "2", "3"]})
        PyPIData.json_types["$.values.*"] = int
        PyPIData.reduce["$.values.*"] = lambda left, right: left + right

        try:
            self.assertEqual(6, getattr(pypi_data, "$.values.*"))
        finally:
            del PyPIData.json_types["$.values.*"]
            del PyPIData.reduce["$.values.*"]

    def test_getattr_reads_kwargs_without_pypi_json(self):
        """Keyword arguments are the fallback data source."""
        pypi_data = PyPIData("banana-compiler", version="1.2.3")

        self.assertEqual("1.2.3", pypi_data.version)
        with self.assertRaises(AttributeError):
            getattr(pypi_data, "$.missing")

    def test_last_release_date_prefers_explicit_value(self):
        """Explicit release dates are returned without inspecting JSON."""
        release_date = date(2024, 1, 1)
        pypi_data = PyPIData("banana-compiler", last_release_date=release_date)

        self.assertEqual(release_date, pypi_data.last_release_date)

    def test_last_release_date_uses_latest_file_upload(self):
        """The most recent upload for the current version is used."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {"version": "1.2.3"},
                "releases": {
                    "1.2.3": [
                        {"upload_time": "2024-01-01"},
                        {"upload_time": "2024-02-03"},
                    ]
                },
            },
        )

        self.assertEqual(date(2024, 2, 3), pypi_data.last_release_date)

    def test_last_release_date_returns_none_without_release_files(self):
        """Missing current release file metadata yields no release date."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"version": "1.2.3"}, "releases": {}}
        )

        self.assertIsNone(pypi_data.last_release_date)

    def test_requires_qiskit_reads_dependency_specifier(self):
        """requires_dist is parsed to find the qiskit specifier."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data,
            {
                "info": {
                    "requires_dist": ["numpy>=2", "qiskit>=1,<3; python_version>'3'"]
                }
            },
        )

        self.assertEqual("<3,>=1", pypi_data.requires_qiskit)

    def test_requires_qiskit_forces_empty_specifier(self):
        """A bare qiskit dependency is treated as qiskit>=0."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(pypi_data, {"info": {"requires_dist": ["qiskit"]}})

        with self.assertLogs("ecosystem", level="WARNING"):
            self.assertEqual(">=0", pypi_data.requires_qiskit)

    def test_requires_qiskit_returns_none_when_absent(self):
        """Packages without a qiskit dependency return None."""
        pypi_data = PyPIData("banana-compiler")
        self._update_with_pypi_json(
            pypi_data, {"info": {"requires_dist": ["numpy>=2"]}}
        )

        self.assertIsNone(pypi_data.requires_qiskit)

    def test_qiskit_compatibility_and_highest_supported_version(self):
        """Compatibility helpers inspect available Qiskit releases."""
        pypi_data = PyPIData("banana-compiler", requires_qiskit=">=1,<2")
        qiskit_versions = {
            "0.45.0": {"upload_at": date(2023, 1, 1)},
            "1.0.0": {"upload_at": date(2024, 1, 1)},
            "1.2.0": {"upload_at": date(2024, 5, 1)},
            "2.0.0": {"upload_at": date(2025, 1, 1)},
        }

        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            self.assertTrue(pypi_data.compatible_with_qiskit_v1)
            self.assertFalse(pypi_data.compatible_with_qiskit_v2)
            self.assertEqual("1.2.0", pypi_data.highest_supported_qiskit_version)
            self.assertEqual(
                date(2024, 5, 1), pypi_data.highest_supported_qiskit_release_date
            )
            self.assertEqual(
                ("1.2.0", date(2024, 5, 1)),
                (
                    pypi_data.highest_supported_qiskit_version,
                    pypi_data.highest_supported_qiskit_release_date,
                ),
            )

    def test_highest_supported_version_skips_release_candidates(self):
        """A prerelease is not a release a project supports, so it is not reported."""
        pypi_data = PyPIData("banana-compiler", requires_qiskit=">=1")
        qiskit_versions = {
            "2.0.0": {"upload_at": date(2025, 1, 1)},
            "2.1.0": {"upload_at": date(2025, 5, 1)},
            "2.2.0rc1": {"upload_at": date(2025, 8, 1)},
        }

        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            self.assertEqual(
                ("2.1.0", date(2025, 5, 1)),
                (
                    pypi_data.highest_supported_qiskit_version,
                    pypi_data.highest_supported_qiskit_release_date,
                ),
            )

    def test_a_requirement_asking_for_a_prerelease_still_gets_one(self):
        """A specifier naming a release candidate is asking for them (`qiskit>=1.3.0rc1`)."""
        pypi_data = PyPIData("banana-compiler", requires_qiskit=">=2.2.0rc1")
        qiskit_versions = {
            "2.1.0": {"upload_at": date(2025, 5, 1)},
            "2.2.0rc1": {"upload_at": date(2025, 8, 1)},
        }

        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            self.assertEqual(
                ("2.2.0rc1", date(2025, 8, 1)),
                (
                    pypi_data.highest_supported_qiskit_version,
                    pypi_data.highest_supported_qiskit_release_date,
                ),
            )

    def test_a_serialized_section_still_resolves_fresh_once_fetched(self):
        """The order `ci.py` uses: `dao.update` serializes after every updater, and
        serializing reads these properties, so a read before `update_pypi` must not
        freeze the stored answer (a specifier whose ceiling moved never resolved again).
        """
        pypi_data = PyPIData(
            "banana-compiler",
            requires_qiskit=">=2.4,<3",
            highest_supported_qiskit_version="2.4.2",
        )
        qiskit_versions = {
            "2.4.2": {"upload_at": date(2026, 4, 24)},
            "2.6.0": {"upload_at": date(2026, 10, 1)},
        }

        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            # the serialize an earlier updater triggers
            self.assertEqual(
                "2.4.2", pypi_data.to_dict()["highest_supported_qiskit_version"]
            )
            self._update_with_pypi_json(
                pypi_data, {"info": {"requires_dist": ["qiskit>=2.4,<3"]}}
            )
            self.assertEqual(
                ("2.6.0", date(2026, 10, 1)),
                (
                    pypi_data.highest_supported_qiskit_version,
                    pypi_data.highest_supported_qiskit_release_date,
                ),
            )
            self.assertEqual(
                "2.6.0", pypi_data.to_dict()["highest_supported_qiskit_version"]
            )

    def test_qiskit_compatibility_returns_none_without_requirement(self):
        """Compatibility is unknown when no qiskit requirement exists."""
        pypi_data = PyPIData("banana-compiler")

        self.assertIsNone(pypi_data.compatible_with_qiskit(1))
        self.assertIsNone(pypi_data.highest_supported_qiskit_version)
        self.assertIsNone(pypi_data.highest_supported_qiskit_release_date)

    def test_highest_supported_version_returns_none_without_matching_version(self):
        """No supported release yields no highest supported version, nor a date."""
        pypi_data = PyPIData("banana-compiler", requires_qiskit=">=3")
        qiskit_versions = {
            "1.0.0": {"upload_at": date(2024, 1, 1)},
            "2.0.0": {"upload_at": date(2025, 1, 1)},
        }

        with patch.object(
            PyPIData, "all_qiskit_versions", return_value=qiskit_versions
        ):
            self.assertIsNone(pypi_data.highest_supported_qiskit_version)
            self.assertIsNone(pypi_data.highest_supported_qiskit_release_date)

    def test_all_qiskit_versions_loads_the_releases_file(self):
        """Qiskit's rows of `metrics/releases.csv`, the ones with no member"""
        with tempfile.TemporaryDirectory() as tmpdir:
            metrics = Path(tmpdir, "metrics")
            metrics.mkdir()
            (metrics / "releases.csv").write_text(
                "member,source,package,version,date\n"
                ",pypi,qiskit,1.0.0,2024-01-01\n"
                "banana_1,pypi,qiskit,9.0.0,2024-01-01\n"
            )
            with patch.dict(os.environ, {"ECOSYSTEM_RESOURCES_DIR": tmpdir}):
                versions = PyPIData("banana-compiler").all_qiskit_versions()
        self.assertEqual({"1.0.0": {"upload_at": date(2024, 1, 1)}}, versions)

    def test_all_qiskit_versions_fetches_and_records_when_forced(self):
        """The first upload of each version, as `releases.csv` keeps every package"""
        qiskit_payload = {
            "releases": {
                "1.0.0": [
                    {"upload_time": "2024-01-02T10:00:00"},
                    {"upload_time": "2024-01-01T10:00:00"},
                ],
                "2.0.0": [{"upload_time": "2025-01-01T10:00:00"}],
            }
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"ECOSYSTEM_RESOURCES_DIR": tmpdir}):
                with patch(QISKIT_VERSIONS_REQUEST, return_value=qiskit_payload):
                    versions = PyPIData("banana-compiler").all_qiskit_versions(
                        force_update=True
                    )
                rows = Path(tmpdir, "metrics", "releases.csv").read_text()
        self.assertEqual(date(2024, 1, 1), versions["1.0.0"]["upload_at"])
        self.assertIn(",pypi,qiskit,2.0.0,2025-01-01", rows)

    def test_all_qiskit_versions_fetches_when_the_file_has_none(self):
        """A checkout without the rows gets them back from PyPI"""
        qiskit_payload = {"releases": {"1.0.0": [{"upload_time": "2024-01-01"}]}}
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"ECOSYSTEM_RESOURCES_DIR": tmpdir}):
                with patch(QISKIT_VERSIONS_REQUEST, return_value=qiskit_payload):
                    with self.assertLogs("ecosystem", level="WARNING"):
                        versions = PyPIData("banana-compiler").all_qiskit_versions()
        self.assertEqual(date(2024, 1, 1), versions["1.0.0"]["upload_at"])

    def test_all_qiskit_versions_needs_some_release(self):
        """A payload with no release left is an error, not an empty table"""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"ECOSYSTEM_RESOURCES_DIR": tmpdir}):
                with patch(
                    QISKIT_VERSIONS_REQUEST, return_value={"releases": {"1.0.0": []}}
                ):
                    with self.assertLogs("ecosystem", level="ERROR"):
                        with self.assertRaises(EcosystemError):
                            PyPIData("banana-compiler").all_qiskit_versions(
                                force_update=True
                            )

    def test_request_pypistats_combines_recent_and_overall_data(self):
        """PyPIStats recent and overall responses are normalized."""
        pypi_data = PyPIData("banana-compiler")
        recent = {"type": "recent_downloads", "data": {"last_month": 42}}
        overall = {
            "type": "overall_downloads",
            "data": [
                {"category": "with_mirrors", "downloads": 10},
                {"category": "with_mirrors", "downloads": 11},
                {"category": "without_mirrors", "downloads": 7},
                {"category": "without_mirrors", "downloads": 8},
            ],
        }

        with patch(
            "ecosystem.pypi.request_json", side_effect=[recent, overall]
        ) as request:
            stats = pypi_data.request_pypistats()

        self.assertEqual(
            {
                "recent_downloads": {"last_month": 42},
                "overall_downloads": {"with_mirrors": 21, "without_mirrors": 15},
            },
            stats,
        )
        self.assertEqual(
            [
                "https://pypistats.org/api/packages/banana-compiler/recent",
                "https://pypistats.org/api/packages/banana-compiler/overall",
            ],
            [call.args[0] for call in request.call_args_list],
        )

    def test_request_pypistats_returns_partial_data_for_missing_package(self):
        """A PyPIStats 404 stops fetching and returns data collected so far."""
        pypi_data = PyPIData("banana-compiler")
        recent = {"type": "recent_downloads", "data": {"last_month": 42}}

        def missing_package(*_args, **_kwargs):
            if missing_package.calls == 0:
                missing_package.calls += 1
                return recent
            raise EcosystemError("Bad response: Not Found (404)")

        missing_package.calls = 0

        with patch("ecosystem.pypi.request_json", side_effect=missing_package):
            with self.assertLogs("ecosystem", level="ERROR"):
                self.assertEqual(
                    {"recent_downloads": {"last_month": 42}},
                    pypi_data.request_pypistats(),
                )

    def test_request_pypistats_reraises_non_404_errors(self):
        """Unexpected PyPIStats errors are re-raised."""
        pypi_data = PyPIData("banana-compiler")

        def raise_error(*_args, **_kwargs):
            raise EcosystemError("rate limited")

        with patch("ecosystem.pypi.request_json", side_effect=raise_error):
            with self.assertLogs("ecosystem", level="ERROR"):
                with self.assertRaises(EcosystemError):
                    pypi_data.request_pypistats()

    def test_download_properties_fall_back_to_kwargs(self):
        """Download properties use kwargs until stats JSON has been fetched."""
        pypi_data = PyPIData(
            "banana-compiler", last_month_downloads=1, last_180_days_downloads=2
        )

        self.assertEqual(1, pypi_data.last_month_downloads)
        self.assertEqual(2, pypi_data.last_180_days_downloads)

    def test_download_properties_read_pypistats_json(self):
        """Download properties read normalized PyPIStats JSON."""
        pypi_data = PyPIData("banana-compiler")
        stats_payload = {
            "recent_downloads": {"last_month": 3},
            "overall_downloads": {"without_mirrors": 4},
        }

        with patch("ecosystem.pypi.request_json", return_value={}):
            with patch.object(
                PyPIData, "request_pypistats", return_value=stats_payload
            ):
                pypi_data.update_json()

        self.assertEqual(3, pypi_data.last_month_downloads)
        self.assertEqual(4, pypi_data.last_180_days_downloads)
