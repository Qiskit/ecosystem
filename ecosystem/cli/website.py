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

import json
import re
import tomllib
from datetime import date, timedelta
from pathlib import Path
import icalendar
from dateutil.relativedelta import relativedelta

NEW_URL = "https://ibm.com/quantum/ecosystem"

LABELS = {
    "freeze": "Qiskit {version} feature freeze",
    "rc": "Qiskit {version} release candidate",
    "stable": "Qiskit {version} stable release",
    "milestone": "Milestone",
    "project_board": "Project board",
    "release_summary": "Release summary",
}
# Keyed by major, so they go in the calendar only once per major.
MAJOR_LABELS = {
    "bugfix_until": "Qiskit {version}.x end of bugfix support",
    "security_until": "Qiskit {version}.x end of life",
}
SUPPORT_KEYS = tuple(MAJOR_LABELS)
# How long a major is supported after the next major's x.0, per https://qisk.it/semver.
MAJOR_SUPPORT = {
    "bugfix_until": relativedelta(months=6),
    "security_until": relativedelta(months=12),
}


def minor_releases(releases: dict) -> list[tuple[tuple[int, ...], dict]]:
    """The x.y entries of releases.toml, sorted by version."""
    return sorted(
        (tuple(int(n) for n in name.split(".")), release)
        for name, release in releases.items()
        if "." in name
    )


def major_support(releases: dict) -> dict[int, dict]:
    """
    Support dates of each major: MAJOR_SUPPORT after the next major's x.0 stable date,
    overridden by `bugfix_until`/`security_until` in an `["N"]` entry.
    """
    minors = minor_releases(releases)
    majors = {v[0] for v, _ in minors} | {int(n) for n in releases if "." not in n}
    support = {}
    for major in sorted(majors):
        later = [r for v, r in minors if v[0] > major and "stable" in r]
        until = (
            {key: later[0]["stable"] + delta for key, delta in MAJOR_SUPPORT.items()}
            if later
            else {}
        )
        explicit = releases.get(str(major), {})
        support[major] = until | {k: explicit[k] for k in SUPPORT_KEYS if k in explicit}
    return support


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

    One all-day event per date in LABELS, plus the end of bugfix support and the end of life
    of each major (MAJOR_LABELS, from major_support). The URL keys there are optional and go
    in the event body; the milestone is also the event URL.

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
        [
            (value, version, key)
            for version, release in releases.items()
            if "." in version
            for key, value in release.items()
            if key in LABELS and isinstance(value, date)
        ]
        + [
            (value, str(major), key)
            for major, until in major_support(releases).items()
            for key, value in until.items()
        ]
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
        release = releases.get(version, {}) if "." in version else {}
        labels = LABELS if "." in version else MAJOR_LABELS
        body = "\n".join(
            f"{LABELS[key]}: {url}"
            for key, url in release.items()
            if isinstance(url, str)
        )
        cal.add_component(
            icalendar.Event.new(
                # Stable, so regenerating updates events instead of duplicating them.
                uid=f"{version}-{stage}@qiskit.org",
                summary=labels[stage].format(version=version),
                start=day,  # a date rather than a datetime makes it all-day
                description=body or None,
                url=release.get("milestone"),
                transparency=icalendar.TRANSP.TRANSPARENT,
            )
        )

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_bytes(cal.to_ical())


def build_support(
    releases_toml: str, output: str, since: str = "1.0", today: date | None = None
) -> None:
    """
    Generates the support.json read by https://endoflife.date/qiskit, based on releases_toml.

    A minor is supported until the next minor of its major is released. The last minor of a
    major is its LTS and has the dates of the major (major_support). `bugfix_until` and
    `security_until` set on a minor override the rule. Majors are labelled `vN`. The link of
    a cycle is its `release_summary`. A major without one takes the one of its x.0.

    Only cycles released by today and from `since` on are listed: endoflife.date alerts on
    every cycle that its qiskit.md does not declare. Once a major reaches its end of life,
    only its major row is listed, not its minors.
    """
    today = today or date.today()
    releases = tomllib.loads(Path(releases_toml).read_text())
    minors = minor_releases(releases)
    majors = major_support(releases)
    since_version = tuple(int(n) for n in since.split("."))

    def released(version, release):
        return version >= since_version and release.get("stable", date.max) <= today

    def major_supported(major):
        return majors[major].get("security_until", date.max) >= today

    def entry(cycle, release, until):
        fields = {
            "cycle": cycle,
            "releaseDate": release["stable"],
            "bugfixUntil": until.get("bugfix_until"),
            "securityUntil": until.get("security_until"),
            "lts": until.get("lts"),
            "link": release.get("release_summary"),
        }
        return {
            k: v.isoformat() if isinstance(v, date) else v
            for k, v in fields.items()
            if v
        }

    def support_until(i):
        version, release = minors[i]
        later = [v for v, _ in minors[i + 1 :]]
        if later and later[0][0] == version[0]:
            stable = minors[i + 1][1]["stable"]
            until = {"bugfix_until": stable, "security_until": stable}
        elif any(v[0] > version[0] for v in later):  # last minor of its major
            until = majors.get(version[0], {}) | {"lts": True}
        else:
            until = {}
        return until | {k: release[k] for k in SUPPORT_KEYS if k in release}

    cycles = [
        (v, entry(".".join(map(str, v)), r, support_until(i)))
        for i, (v, r) in enumerate(minors)
        if released(v, r) and major_supported(v[0])
    ]
    for major, until in majors.items():
        first_minor = dict(minors).get((major, 0), {})
        if released((major, 0), first_minor):
            label = {"releaseLabel": f"v{major}"}
            if summary := releases.get(str(major), {}).get("release_summary"):
                label["link"] = summary
            # (major, -1) sorts the major right after its x.0
            cycles.append(((major, -1), entry(str(major), first_minor, until) | label))

    document = {
        "schemaVersion": 1,
        "product": "Qiskit SDK",
        "policy": "https://qisk.it/semver",
        "cycles": [c for _, c in sorted(cycles, key=lambda c: c[0], reverse=True)],
    }
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(document, indent=2) + "\n")
