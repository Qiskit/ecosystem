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

"""Tests for the `purl` field of the package sections"""

from unittest import TestCase

from ecosystem.crates import CratesData
from ecosystem.julia import JuliaData
from ecosystem.pypi import PyPIData

UUID = "91d9a17d-f964-4b6c-a3c4-2f4cfdea2c95"


class TestPurl(TestCase):
    """A purl is derived from `package_name`, never read back from the stored value"""

    def test_pypi_uses_the_canonical_name(self):
        """The purl spec normalizes pypi names the way PyPI does"""
        self.assertEqual("pkg:pypi/banana-compiler", PyPIData("Banana_Compiler").purl)

    def test_cargo_keeps_the_name(self):
        """crates.io names are not normalized"""
        self.assertEqual("pkg:cargo/banana_parser", CratesData("banana_parser").purl)

    def test_julia(self):
        """Julia names keep their case, and the spec requires the uuid"""
        self.assertEqual(
            f"pkg:julia/BananaCompiler?uuid={UUID}",
            JuliaData(package_name="BananaCompiler", uuid=UUID).purl,
        )

    def test_julia_without_a_uuid_has_no_purl(self):
        """without its uuid a Julia purl is not valid"""
        data = JuliaData(package_name="BananaCompiler")
        self.assertIsNone(data.purl)
        self.assertNotIn("purl", data.to_dict())

    def test_julia_without_a_name_has_no_purl(self):
        """a juliapackages.com URL names no package until it is resolved"""
        data = JuliaData(
            juliapackages_url="https://juliapackages.com/p/banana", uuid=UUID
        )
        self.assertIsNone(data.purl)

    def test_julia_outside_general_has_no_purl(self):
        """another registry needs a `repository_url` qualifier, which is not stored"""
        data = JuliaData(package_name="BananaCompiler", registry="Banana", uuid=UUID)
        self.assertIsNone(data.purl)

    def test_a_stored_purl_is_recomputed(self):
        """a stale value in the member file is overwritten on the next write"""
        for cls, stored_dict, purl in (
            (PyPIData, {"package_name": "banana"}, "pkg:pypi/banana"),
            (CratesData, {"package_name": "banana"}, "pkg:cargo/banana"),
            (
                JuliaData,
                {"package_name": "Banana", "uuid": UUID},
                f"pkg:julia/Banana?uuid={UUID}",
            ),
        ):
            with self.subTest(cls.__name__):
                stored = cls.from_dict({**stored_dict, "purl": "pkg:x/stale"})
                self.assertEqual(purl, stored.purl)
                self.assertEqual(purl, stored.to_dict()["purl"])
