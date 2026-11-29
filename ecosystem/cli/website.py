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

"""CliWebsite class for controlling all CLI functions."""

import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path
import ics
from ics.grammar.parse import ContentLine

NEW_URL = "https://ibm.com/quantum/ecosystem"

MILESTONES = {
    "freeze": "Qiskit {version} feature freeze",
    "rc": "Qiskit {version} release candidate",
    "stable": "Qiskit {version} stable release",
}


def build_website(output: str) -> None:
    """
    Generates a HTML redirect to the new ecosystem web page.
    """
    html = f"""
    <!DOCTYPE HTML>
    <html lang="en-US">
        <head>
            <meta charset="UTF-8">
            <meta http-equiv="refresh" content="0; url={NEW_URL}">
            <script type="text/javascript">
                window.location.href = "{NEW_URL}"
            </script>
            <title>Qiskit ecosystem</title>
        </head>
        <body>
            If you are not redirected automatically, go to <a href="{NEW_URL}">{NEW_URL}</a>.
        </body>
    </html>
    """
    html = re.sub(r"\n\s*", "", html)
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(html)


def build_calendar(coming_releases_toml: str, output: str) -> None:
    """
    Generates calendar (ICS) for coming releases, based on a toml linked in coming_releases_toml.

    One all-day event per milestone, named after MILESTONES.

    The TOML format should be:
    ```toml
    ["2.8"]
    stable = 2027-04-29
    rc = 2027-04-15
    freeze = 2027-04-01
    ```
    """
    if coming_releases_toml.startswith("http"):
        ...
        # fetch the TOML from the URL.
        # with urllib.request.urlopen(coming_releases_toml) as response:
        #     releases = tomllib.load(response)
    else:
        releases = tomllib.loads(Path(coming_releases_toml).read_text())
    now = datetime.now(timezone.utc)

    cal = ics.Calendar(creator="-//Qiskit//Coming releases//EN")
    cal.extra.append(ContentLine("X-WR-CALNAME", value="Qiskit releases"))

    for version, milestones in releases.items():
        for milestone, day in milestones.items():
            event = ics.Event(
                name=MILESTONES[milestone].format(version=version),
                begin=day,
                uid=f"{version}-{milestone}@qiskit.org",
                created=now,
                transparent=True,
            )
            event.make_all_day()
            cal.events.add(event)

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    # Every content line ends in CRLF, including the last one.
    Path(output).write_text(cal.serialize() + "\r\n", newline="")
