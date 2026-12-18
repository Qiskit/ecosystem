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

"""Tests for ecosystem.request.License."""

# pylint: disable=redefined-builtin,too-many-public-methods

from unittest import TestCase

from ecosystem.license import License, licensing


class TestLicense(TestCase):
    """Test class for ecosystem.license.License class."""

    def test_without_where(self):
        """A license string without a source should leave `where` unset."""
        license = License("AnyLicense")
        self.assertEqual(license.license_name, "AnyLicense")
        self.assertIsNone(license.where)

    def test_with_where(self):
        """A license string with an at should split name and `where`."""
        license = License("AnyLicense@anyplace")
        self.assertEqual(license.license_name, "AnyLicense")
        self.assertEqual(license.where, "anyplace")

    def test_spdx_id_without_where(self):
        """A known license name should resolve to its SPDX identifier."""
        license = License("Apache 2.0")
        self.assertEqual(license.spdx_id, "Apache-2.0")

    def test_spdx_id_with_where(self):
        """License normalization should consider the source when resolving SPDX."""
        license = License("Apache Software License@pypi")
        self.assertEqual(license.spdx_id, "Apache-2.0")

    def test_the_generic_apache_classifier_is_read_as_version_2(self):
        """`License :: OSI Approved :: Apache Software License` is Apache 2."""
        self.assertEqual("Apache-2.0", str(License("Apache Software License", "pypi")))
        self.assertTrue(License("Apache Software License", "pypi").is_osi_approved())

    def test_a_spelled_out_apache_2_is_normalized(self):
        """It used to pass through unmapped, so it read as not OSI-approved"""
        license = License("Apache License, Version 2.0")
        self.assertEqual("Apache-2.0", str(license))
        self.assertTrue(license.is_osi_approved())

    def test_spdx_id_with_spdxid(self):
        """An SPDX-formatted license name should be preserved."""
        license = License("Apache-2.0")
        self.assertEqual(license.spdx_id, "Apache-2.0")

    def test_is_osi_approved_other(self):
        """A generic placeholder license should yield an indeterminate OSI result."""
        license = License("Other")
        self.assertIsNone(license.is_osi_approved())

    def test_is_osi_approved_true(self):
        """A recognized OSI-approved license should return True."""
        license = License("Apache Software License@pypi")
        self.assertTrue(license.is_osi_approved())

    def test_is_osi_approved_false(self):
        """An unrecognized license should return False for OSI approval."""
        license = License("BananaLicense")
        self.assertFalse(license.is_osi_approved())

    def test_repr_apache2(self):
        """`repr` should use the normalized SPDX form when available."""
        license = License("Apache 2.0")
        self.assertEqual(repr(license), "Apache-2.0")

    def test_repr_spdxid(self):
        """`repr` should preserve an already-normalized SPDX identifier."""
        license = License("Apache-2.0")
        self.assertEqual(repr(license), "Apache-2.0")

    def test_repr_not_valid_license(self):
        """`repr` should fall back to the original license text when unknown."""
        license = License("Banana License")
        self.assertEqual(repr(license), "Banana License")

    def test_repr_anyother(self):
        """`repr` should include the source suffix when present."""
        license = License("Banana License", "bananaland")
        self.assertEqual(repr(license), "Banana License@bananaland")

    def test_eq(self):
        """Equivalent license spellings should compare equal."""
        license1 = License("BSD (3-clause)")
        license2 = License('BSD 3-Clause "New" or "Revised" License')
        self.assertEqual(license1, license2)

    def test_neq(self):
        """Different sources should prevent licenses from comparing equal."""
        license1 = License("Apache Software License", where="pypi")
        license2 = License('BSD 3-Clause "New" or "Revised" License')
        self.assertNotEqual(license1, license2)

    def test_licensing_reads_spdx_ids_names_as_aliases(self):
        """An added alias parses to its SPDX id inside an expression"""
        expression = licensing.parse("MIT License OR Apache License, Version 2.0")
        self.assertEqual("MIT OR Apache-2.0", str(expression))

    def test_licensing_alias_with_an_or_inside(self):
        """`or` inside a known name is part of the name, not an operator"""
        expression = licensing.parse('BSD 3-Clause "New" or "Revised" License')
        self.assertEqual("BSD-3-Clause", str(expression))

    def test_licensing_keeps_or_later_ids(self):
        """An `-or-later` id is its own SPDX license, not an alias of `-only`"""
        self.assertEqual("GPL-3.0-or-later", str(licensing.parse("GPL-3.0-or-later")))

    def test_old_short_ids_read_as_only(self):
        """`GPL-3.0` is a deprecated SPDX id for `GPL-3.0-only`"""
        self.assertEqual("GPL-3.0-only", License("GPL-3.0").spdx_id)
        self.assertEqual("LGPL-2.1-only", License("LGPL-2.1").spdx_id)

    def test_or_later_id_is_its_own_license(self):
        """It used to fold into `-only`, and `LGPL-2.1-or-later` into `LGPL-3.0`"""
        self.assertEqual("LGPL-2.1-or-later", License("LGPL-2.1-or-later").spdx_id)
        self.assertTrue(License("LGPL-2.1-or-later").is_osi_approved())

    def test_expression_spdx_id(self):
        """An expression of aliases is normalized as a whole"""
        license = License("MIT License OR Apache 2.0", "github")
        self.assertEqual("MIT OR Apache-2.0", license.spdx_id)

    def test_expression_is_osi_approved(self):
        """Every license in the expression has to be OSI-approved"""
        self.assertTrue(License("MIT OR Apache-2.0").is_osi_approved())
        self.assertFalse(License("MIT OR PolyForm-Strict-1.0.0").is_osi_approved())

    def test_expression_with_an_unknown_license(self):
        """An unknown license anywhere in it leaves the expression unresolved"""
        license = License("MIT OR Banana License")
        self.assertIsNone(license.spdx_id)
        self.assertEqual("MIT OR Banana License", str(license))
        self.assertFalse(license.is_osi_approved())

    def test_malformed_expression(self):
        """A name that does not parse is unresolved"""
        self.assertIsNone(License("MIT OR").spdx_id)

    def test_a_where_alias_is_only_for_that_source(self):
        """`Apache Software License@pypi` is the trove classifier, it means nothing elsewhere"""
        self.assertEqual(
            "Apache-2.0", License("Apache Software License", "pypi").spdx_id
        )
        self.assertIsNone(License("Apache Software License").spdx_id)
        self.assertIsNone(License("Apache Software License", "github").spdx_id)

    def test_a_where_alias_inside_an_expression(self):
        """The source applies to the whole declared expression"""
        license = License("MIT OR Apache Software License", "pypi")
        self.assertEqual("MIT OR Apache-2.0", license.spdx_id)

    def test_a_plain_alias_applies_from_any_source(self):
        """Trying the `@where` form first must not hide the plain alias"""
        self.assertEqual("Apache-2.0", License("Apache V2", "github").spdx_id)
        self.assertEqual("Apache-2.0", License("Apache V2").spdx_id)
