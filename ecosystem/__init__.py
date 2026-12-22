# This code is part of Qiskit.
#
# (C) Copyright IBM 2023.
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at https://www.apache.org/licenses/LICENSE-2.0.
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

"""Ecosystem main module."""

import fire

from ecosystem.cli import (
    CliMembers,
    CliCI,
    build_website,
    build_calendar,
    build_support,
)


def main():
    # pylint: disable=missing-function-docstring
    fire.Fire(
        {
            "members": CliMembers,
            "build": build_website,
            "calendar": build_calendar,
            "support": build_support,
            "ci": CliCI,
        }
    )
