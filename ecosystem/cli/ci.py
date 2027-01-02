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

"""CliCI class for controlling all CLI functions."""

import traceback
import sys
import os
from pathlib import Path

from packaging.utils import canonicalize_name
from slugify import slugify

from ecosystem.check import checker_nodeid, parse_exclusions
from ecosystem.crates import CratesDependents
from ecosystem.dao import DAO
from ecosystem.deps_dev import DepsDevPackage
from ecosystem.error_handling import EcosystemError
from ecosystem.metrics import MetricsStorage
from ecosystem.qiskit_requirement import QiskitReleases
from ecosystem.submission_parser import parse_submission_issue
from ecosystem.error_handling import set_actions_output
from ecosystem.validation import validate_member


class CliCI:
    """CliCI class.
    Entrypoint for all CLI CI commands.

    Each public method of this class is CLI command
    and arguments for method are options/flags for this command.

    Ex: `python manager.py ci add_member_from_issue --body="<SOME_MARKDOWN>"`
    """

    @staticmethod
    def add_member_from_issue(
        body: str, *, number: int | None = None, resources_dir: str | None = None
    ) -> None:
        """Parse an issue created from the issue template and add the member to the database

        Args:
            body: body of the created issue
            number: issue number. optional.
            resources_dir: (For testing) Path to the working directory

        Returns:
            None (side effect is updating database and writing actions output)
        """
        env_resources_dir = os.getenv("ECOSYSTEM_RESOURCES_DIR")
        resources_dir = Path(
            resources_dir or env_resources_dir or (Path.cwd() / "resources")
        )

        parsed_result = parse_submission_issue(body, number)
        DAO(path=resources_dir).write(parsed_result)
        set_actions_output([("SUBMISSION_NAME", parsed_result.name)])
        set_actions_output([("SUBMISSION_SHORT_UUID", parsed_result.short_uuid)])

    @staticmethod
    def create_sections(
        member_id: str | None = None, resources_dir: str | None = None
    ) -> None:
        """unfolds all the sections for the projects

        Args:
            member_id: loads the file ../resources/*_<member_id>.toml
            resources_dir: optional. Path to resource directory.
        Returns:
            None (side effect is updating database and writing actions output)
        """
        env_resources_dir = os.getenv("ECOSYSTEM_RESOURCES_DIR")
        resources_dir = Path(
            resources_dir or env_resources_dir or (Path.cwd() / "resources")
        )

        dao = DAO(path=resources_dir)
        for member in dao.get_all(member_id):
            member.upsert_sections()
            dao.write(member)

    @staticmethod
    def validate_member(
        member_id: str, exclude: str = None, *, resources_dir: str | None = None
    ) -> None:
        """TODO

        Args:
            member_id: loads the file ../resources/*_<member_id>.toml
            exclude: like `-e "recommendation, legacy, best_practice"`. They can be a check up
             category or importance. Excluding here means, "do not exit with error if a failure
             in this category". The values are slugified, like in `CliMembers.update_status`.

        Returns:
            None (it has no side-effect)
        """
        env_resources_dir = os.getenv("ECOSYSTEM_RESOURCES_DIR")
        resources_dir = Path(
            resources_dir or env_resources_dir or (Path.cwd() / "resources")
        )
        exclude_set = parse_exclusions(exclude)
        dao = DAO(path=resources_dir)
        for member in dao.get_all(member_id):
            report = validate_member(member, verbose_level="-v")
            exit_failed = False
            if report.exitcode == 0:
                print(f"::notice::  {member.name} ({member.name_id}) ✅")
                if report.xfailed:
                    print("::group:: some expected fail ☑️")
                    for xfailed in report.xfailed:
                        print(
                            f"::notice:: {checker_nodeid(xfailed.nodeid)} - "
                            f"{xfailed.wasxfail}️"
                        )
                    print("::endgroup::")
            else:
                for test in report.failed:
                    if (
                        slugify(report.checktoml.category_by_pytest_node(test.nodeid))
                        in exclude_set
                        or slugify(
                            report.checktoml.importance_by_pytest_node(test.nodeid)
                        )
                        in exclude_set
                    ):
                        print(
                            f"::warning:: {member.name} ({member.name_id}) - "
                            f"{checker_nodeid(test.nodeid)} failed ❎️ "
                            "(but not hard block) \n"
                        )
                        continue
                    print(
                        f"::error:: {member.name} ({member.name_id}) - "
                        f"{checker_nodeid(test.nodeid)} failed ❌\n"
                    )
                    exit_failed = True
                    print(f"::group:: {test.longreprtext}")
                    print("::endgroup::")
            if exit_failed:
                sys.exit(report.exitcode)

    @staticmethod
    def update_dependents(
        resources_dir: str | None = None, every_days: int = 7
    ) -> None:
        """Samples the dependents of every package, and Qiskit's indirect ones.

        deps.dev's for PyPI, crates.io's for crates. Weekly: a PyPI package costs a
        request per version. A package that could not be fetched gets no row, and
        Qiskit's paths stay as they were if any failed.

        Args:
            every_days: do nothing when the newest sample is younger than this, so the
             daily workflow runs it once a week. 0 always runs.
        """
        env_resources_dir = os.getenv("ECOSYSTEM_RESOURCES_DIR")
        resources_dir = Path(
            resources_dir or env_resources_dir or (Path.cwd() / "resources")
        )
        metrics = MetricsStorage(resources_dir)
        today = MetricsStorage.today()
        last = metrics.dependents["pypi"].last_sampled()
        if last and (today - last).days < every_days:
            print(f"dependents sampled on {last}, next one after {every_days} days")
            return

        counters = {
            "pypi": lambda name: DepsDevPackage("pypi", name).counts(),
            "crates": CratesDependents().counts,
        }

        def sample(member_id, section, name):
            try:
                counts = counters[section](name)
            except EcosystemError as error:
                print(f"::warning::dependents of {name} ({section}): {error}")
                return
            metrics.dependents[section].append(
                [
                    {
                        "date": today.isoformat(),
                        "member": member_id,
                        "package": name,
                        "direct": counts.direct,
                        "indirect": counts.indirect,
                    }
                ]
            )

        members = DAO(path=resources_dir).get_all()
        for member in members:
            if member.is_alumni:
                continue
            for section in metrics.dependents:
                for package in getattr(member, section, None) or []:
                    sample(member.name_id, section, package.package_name)
        sample(QiskitReleases.MEMBER, "pypi", QiskitReleases.PACKAGE)
        metrics.compact()
        current = {
            canonicalize_name(package.package_name): package.version
            for member in members
            for package in member.pypi or []
            if package.version
        }
        CliCI._qiskit_indirect_dependents(metrics, current)

    @staticmethod
    def _qiskit_indirect_dependents(metrics: MetricsStorage, current=None):
        """Rewrites `qiskit_indirect_dependents.csv` and the newest release of every
        package on its paths, or leaves both if anything failed.

        Args:
            current: {normalized PyPI name: version} of the members' packages. deps.dev
             lists an older release than the current one for most, so the current one is
             tried first, and kept when it still reaches Qiskit only through others.
        """
        qiskit = DepsDevPackage("pypi", QiskitReleases.PACKAGE)
        rows, names = [], set()
        try:
            for name, version in sorted(qiskit.indirect_dependents().items()):
                qiskit_version, paths = qiskit.paths_from(name, version)
                newer = (current or {}).get(canonicalize_name(name))
                if newer and newer != version:
                    newer_qiskit, newer_paths = qiskit.paths_from(name, newer)
                    if newer_paths and all(len(p.steps) > 1 for p in newer_paths):
                        version, qiskit_version, paths = (
                            newer,
                            newer_qiskit,
                            newer_paths,
                        )
                for path in paths:
                    rows.append(
                        {
                            "dependent": name,
                            "version": version,
                            "qiskit_version": qiskit_version,
                            "path": str(path),
                        }
                    )
                    names |= {name} | {step[0] for step in path.steps}
            newest = {name: DepsDevPackage("pypi", name).newest() for name in names}
        except EcosystemError as error:
            print(f"::warning::Qiskit's indirect dependents stay as they were: {error}")
            return
        metrics.qiskit_indirect_dependents.write(rows)
        metrics.qiskit_indirect_newest.write(newest)

    @staticmethod
    def update_member_data(
        member_id: str | None = None,
        resources_dir: str | None = None,
        record_metrics: bool = True,
    ) -> None:
        """Update all the member dynamic data

        Args:
            record_metrics: append today's numbers to `metrics/*.csv`. A pull request
             leaves them to the daily run, which is the one writer of those files.
        """
        env_resources_dir = os.getenv("ECOSYSTEM_RESOURCES_DIR")
        resources_dir = Path(
            resources_dir or env_resources_dir or (Path.cwd() / "resources")
        )
        to_update = [
            "github",
            "pypi",
            "crates",
            "cargo",
            "julia",
            "python",
            "requirements",
            "badge",
        ]
        dao = DAO(path=resources_dir)
        metrics = MetricsStorage(resources_dir)
        sample_date = MetricsStorage.today()
        for member in dao.get_all(member_id):
            print(f"\n::group:: {member.name}️ ({member.name_id})")
            if member.is_alumni:
                print("member.is_alumni, so skip")
                print("::endgroup::")
                continue
            fetched = set()
            for update_method_str in to_update:
                print(f"Updating {update_method_str}️")
                update_method = getattr(member, f"update_{update_method_str}")
                try:
                    update_method()
                    dao.update(member.name_id, member=member)
                    fetched.add(update_method_str)
                except Exception as e:
                    print(
                        f"\n::warning file={resources_dir}/members/{member.name_id}.toml::Error "
                        f"updating {member.name_id} when {update_method_str}️ - {e}"
                    )
                    print(traceback.format_exc())
            if record_metrics:
                # a section that failed to fetch has no sample today, not yesterday's
                metrics.record(member.name_id, member, sample_date, sections=fetched)
            print("::endgroup::")
        if record_metrics:
            metrics.compact()
