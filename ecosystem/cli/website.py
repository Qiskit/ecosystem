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
from datetime import date, timedelta
from pathlib import Path
import icalendar

NEW_URL = "https://ibm.com/quantum/ecosystem"

LABELS = {
    "freeze": "Qiskit {version} feature freeze",
    "rc": "Qiskit {version} release candidate",
    "stable": "Qiskit {version} stable release",
    "milestone": "Milestone",
    "project_board": "Project board",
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

    One all-day event per date in LABELS. The URL keys there are optional and go in the
    event body; the milestone is also the event URL.

    The TOML format should be:
    ```toml
    ["2.8"]
    stable = 2027-04-29
    rc = 2027-04-15
    freeze = 2027-04-01
    milestone = "https://github.com/Qiskit/qiskit/milestone/101"
    project_board = "https://github.com/orgs/Qiskit/projects/72"
    ```
    """
    if coming_releases_toml.startswith("http"):
        ...
        # fetch the TOML from the URL.
        # with urllib.request.urlopen(coming_releases_toml) as response:
        #     releases = tomllib.load(response)
    else:
        releases = tomllib.loads(Path(coming_releases_toml).read_text())
    schedule = sorted(
        (value, version, key)
        for version, release in releases.items()
        for key, value in release.items()
        if isinstance(value, date)
    )

    refresh = timedelta(days=1)  # the site rebuilds nightly, so poll daily
    # Fixed calendar UID, new() would otherwise make up a different one per run.
    cal = icalendar.Calendar.new(
        name="Qiskit releases",
        prodid="-//Qiskit//Coming releases//EN",
        uid="coming-releases@qiskit.org",
        refresh_interval=refresh,
    )
    # Outlook reads this one rather than the RFC 7986 REFRESH-INTERVAL.
    cal.add("x-published-ttl", icalendar.vDuration(refresh))
    for day, version, stage in schedule:
        release = releases[version]
        body = "\n".join(
            f"{LABELS[key]}: {url}"
            for key, url in release.items()
            if isinstance(url, str)
        )
        cal.add_component(
            icalendar.Event.new(
                # Stable, so regenerating updates events instead of duplicating them.
                uid=f"{version}-{stage}@qiskit.org",
                summary=LABELS[stage].format(version=version),
                start=day,  # a date rather than a datetime makes it all-day
                description=body or None,
                url=release.get("milestone"),
                transparency=icalendar.TRANSP.TRANSPARENT,
            )
        )

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_bytes(cal.to_ical())
