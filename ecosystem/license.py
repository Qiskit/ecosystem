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

"""License class for name normalization to SPDX ids."""

from license_expression import (
    ExpressionError,
    Licensing,
    build_spdx_licensing,
    get_license_index,
)

OSI_APPROVED = {
    "AGPL-3.0-only",
    "AGPL-3.0-or-later",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "GPL-3.0-only",
    "GPL-3.0-or-later",
    "LGPL-2.1-only",
    "LGPL-2.1-or-later",
    "LGPL-3.0-only",
    "LGPL-3.0-or-later",
    "MIT",
}


def _spdx_licensing() -> Licensing:
    """The SPDX licensing from license_expression, plus our own aliases"""
    index = get_license_index()
    aliases = {
        entry["spdx_license_key"]: entry["other_spdx_license_keys"]
        for entry in index
        if entry.get("spdx_license_key")
    }
    # aliases are matched ignoring case.
    aliases["AGPL-3.0-only"] += [
        "GNU Affero General Public License v3.0",
    ]
    aliases["Apache-2.0"] += [
        "Apache Software License@pypi",  # The trove classifier `License :: OSI Approved ::
        # Apache Software License` carries no version, but
        # version 2.0 is what a project
        # using it means in practice
        "Apache License, Version 2.0",
        "Apache 2",
        "Apache 2.0",
        "Apache License 2.0",
        "Apache 2.0 License",
        "Apache V2",
    ]
    aliases["BSD-2-Clause"] += [
        'BSD 2-Clause "Simplified" License',
        'BSD 2-Clause "Simplified" or "FreeBSD" license',
    ]
    aliases["BSD-3-Clause"] += [
        "BSD (3-clause)",
        'BSD 3-Clause "New" or "Revised" License',
    ]
    aliases["GPL-3.0-only"] += [
        "GNU General Public License (GPL)",
        "GNU General Public License v3.0",
        "GNU General Public License v3 (GPLv3)",
        "GPL v3.0",
    ]
    aliases["LGPL-2.1-only"] += [
        "GNU Lesser General Public License v2.1",
        'GNU Library or "Lesser" General Public License (LGPL)',
    ]
    aliases["LGPL-3.0-only"] += [
        "GNU Lesser General Public License v3.0",
    ]
    aliases["MIT"] += [
        "MIT License",
    ]
    return build_spdx_licensing(index)


licensing = _spdx_licensing()


class License:
    """
    The License class to compute equivalencies
    """

    def __init__(self, license_name: str, where: str = None):
        if "@" in license_name:
            license_name, where = license_name.split("@")
        self.license_name = license_name
        self.where = where

    @property
    def spdx_id(self):
        """
        The SPDX expression for the name, or None if empty, malformed, or with an unknown license.

        An alias ending in `@where` only applies to names from that source, so that is tried first.
        """
        names = [self.license_name]
        if self.where:
            names.insert(0, f"{self.license_name}@{self.where}")
        for name in names:
            try:
                expression = licensing.parse(name)
            except ExpressionError:
                continue
            if expression is not None and not licensing.unknown_license_keys(
                expression
            ):
                return str(expression)
        return None

    def is_osi_approved(self):
        """Every license in the expression is in `OSI_APPROVED`"""
        if self.license_name.lower() == "other":
            return None
        if self.spdx_id is None:
            return False
        return all(key in OSI_APPROVED for key in licensing.license_keys(self.spdx_id))

    def __str__(self):
        if self.spdx_id:
            return self.spdx_id
        return self.license_name

    def __repr__(self):
        if self.spdx_id:
            return self.spdx_id
        if self.where:
            return f"{self.license_name}@{self.where}"
        return f"{self.license_name}"

    def __eq__(self, other):
        return repr(self) == repr(other)
