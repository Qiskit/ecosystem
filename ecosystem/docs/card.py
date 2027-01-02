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


"""
Cards for mkdocs grid https://squidfunk.github.io/mkdocs-material/reference/grids/
"""

from dataclasses import dataclass
from typing import Optional

from ecosystem.docs import anchor
from ecosystem.member import Member
from ecosystem.classifications import ClassificationsToml


def tooltip(description: str) -> str:
    """
    Make a classification description safe to use as an attr_list tooltip.

    The descriptions are markdown (they are also rendered as body text in
    docs/assets/), but a tooltip ends up in an HTML title attribute, which is
    plain text. Inline code spans stop attr_list from recognizing the block at
    all, and a single quote would close the attribute value early.
    """
    return description.replace("`", "").replace("'", "&apos;")


@dataclass
class Card:
    """Base class for cards"""

    title: Optional[str] = None
    title_icon: Optional[str] = None
    title_annotation: Optional[str] = None
    body_lines: Optional[list[str]] = None

    def title_lines(self):
        """Lines with titles"""
        full_title = "-   "
        if not self.title:
            return [full_title, ""]

        if self.title_icon:
            full_title += self.title_icon + " "
        full_title += self.title
        annotation_lines = []
        if self.title_annotation:
            full_title += " (1)"
            annotation_lines = [
                "    { .annotate }",
                "",
                f"    1.  {self.title_annotation}",
                "",
            ]

        return (
            [full_title]
            + annotation_lines
            + [
                "",
                "    ---",
                "",
            ]
        )

    def generate(self):
        """Generates the text for the card by combining lines.

        A card ends with a blank line, which is what separates it from the next one in a
        `grid cards` list: without it the next card's `-` is read as a continuation and
        the two render as a single card.
        """
        lines = self.title_lines() + [f"    {l}" for l in self.body_lines]
        if lines and lines[-1].strip():
            lines.append("")
        return lines

    def bullet(self, icon, value, annotation=None):
        """
        Single value bullet, wiht a single annotation (optional)
        Args:
            icon:
            value:
            annotation:

        Returns:
            list: Lines with the bullet
        """
        entry = ""
        if icon:
            entry += f"{icon} "
        entry += value
        annotation_lines = []
        if annotation:
            entry += "(1)"
            annotation_lines += [
                "{ .annotate }",
                "",
                f"1.  {annotation}",
                "",
            ]
        return [entry] + annotation_lines

    def multi_bullet(self, icon, key, values, annotations):
        """
        A key -> values bullet. Each value with an optional annotation
        Args:
            icon:
            key:
            values:
            annotations: Same lenght as values. Use None to skip

        Returns:
            list: Lines with the bullet
        """
        ret = self.bullet(icon, key)
        annotation_lines = []
        for index, value_annotation in enumerate(zip(values, annotations), start=1):
            value, annotation = value_annotation
            if annotation is None:
                continue
            ret[0] += f" {value}({index})"
            annotation_lines.append(f"{index}.  {annotation}")
        if annotation_lines:
            ret += ["{ .annotate }", ""]
            ret += annotation_lines
        ret.append("")
        return ret


class ProjectSummaryCard(Card):
    """Project card, with classifications"""

    classifications = ClassificationsToml()

    def __init__(
        self,
        licence=None,
        interfaces=None,
        category=None,
        labels=None,
        ibm_maintained=None,
        status=None,
        maturity=None,
    ):
        self.license = licence
        self.interfaces = interfaces
        self.category = category
        self.labels = labels
        self.ibm_maintained = ibm_maintained
        self.status = status
        self.maturity = maturity

        super().__init__(
            self.status_title,
            self.status_icon,
            self.status_annotation,
            self.classifications_lines,
        )

    @classmethod
    def from_project(cls, project: Member):
        """Create a card from a Member object"""
        return ProjectSummaryCard(
            licence=project.license,
            status=project.status,
            maturity=project.maturity,
            interfaces=project.interfaces,
            category=project.category,
            labels=project.labels,
            ibm_maintained=project.ibm_maintained,
        )

    @property
    def status_title(self):  # pylint: disable=too-many-return-statements
        """Title with memmber.status"""
        descriptions = self.classifications.status_descriptions
        match self.status:
            case "Qiskit Project":
                return (
                    "**Qiskit Project**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Qiskit Project'])}'}}"
                )
            case "Alumni":
                return (
                    "**Alumni project**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Alumni'])}'}}"
                )
            case "Under revision":
                return (
                    "**Project under revision**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Under revision'])}'}}"
                )
            case "Unmaintained":
                return (
                    "**Unmaintained project**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Unmaintained'])}'}}"
                )
            case "Early Project":
                return (
                    "**Early Project**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Early Project'])}'}}"
                )
            case "Very Early Project":
                return (
                    "**Very Early Project**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Very Early Project'])}'}}"
                )
            case _:
                return (
                    "**Qiskit Ecosystem Member**{style='font-size: 1.25em;' "
                    f"title='{tooltip(descriptions['Member'])}'}}"
                )

    @property
    def status_icon(self):  # pylint: disable=too-many-return-statements
        """Icon for title"""
        match self.status:
            case "Qiskit Project":
                return ":simple-qiskit:"
            case "Alumni":
                return ":material-account-remove:"
            case "Under revision":
                return ":material-account-alert:"
            case "Unmaintained":
                return ":material-archive:"
            case "Early Project":
                return ":material-sprout:"
            case "Very Early Project":
                return ":material-seed:"
            case _:
                return ""

    @property
    def status_annotation(self):  # pylint: disable=too-many-return-statements
        """Annotation for title"""
        match self.status:
            case "Qiskit Project":
                return "[All the Qiskit Projects](../classifications.md#qiskit-project)"
            case "Alumni":
                return "[All the Alumni projects](../classifications.md#alumni)"
            case "Under revision":
                return "[All the projects under revision](../classifications.md#under-revision)"
            case "Unmaintained":
                return "[All the unmaintained projects](../classifications.md#unmaintained)"
            case "Early Project":
                return "[All the early projects](../classifications.md#early-project)"
            case "Very Early Project":
                return (
                    "[All the very early projects](../classifications.md#early-project)"
                )
            case _:
                return (
                    "[All the regular Members](../classifications.md#regular-members)"
                )

    @property
    def classifications_lines(self):
        """All the bullets inthe main card"""
        ret = []
        ret += self.maturity_lines()
        ret += self.license_lines()
        ret += self.interfaces_lines()
        ret += self.category_lines()
        ret += self.labels_lines()
        ret += self.ibm_maintained_lines()
        return ret

    def maturity_lines(self):
        """Bullet with member.maturity"""
        ret = []
        if self.status == "Alumni":
            return ret
        descriptions = self.classifications.maturity_descriptions
        icons = {
            "production-ready": ":material-check-outline:",
            "bugfixing only": ":material-bug-check:",
            "as-is": ":material-image-broken-variant:",
            "deprecated": ":fontawesome-solid-exclamation-triangle:",
            "experimental": ":material-flask:",
            "unmaintained": ":material-archive:",
        }
        maturity_link = (
            f"[All the `{self.maturity}` projects]"
            f"(../classifications.md#{anchor(self.maturity)})"
        )
        if self.maturity == "production-ready":
            # Full support
            return self.bullet(
                icons["production-ready"],
                f"**{self.maturity}**{{title='"
                f"{tooltip(descriptions[self.maturity])}'}}",
                maturity_link,
            )
        if self.maturity in ["bugfixing only", "deprecated", "experimental"]:
            # Limited support
            return self.bullet(
                icons[self.maturity],
                "**Limited support**{title='"
                f"{tooltip(descriptions[self.maturity])}'}} {self.maturity}",
                maturity_link,
            )
        if self.maturity in ["unmaintained", "as-is"]:
            # No support
            return self.bullet(
                icons[self.maturity],
                "**No support**{title='"
                f"{tooltip(descriptions[self.maturity])}'}} {self.maturity}",
                maturity_link,
            )
        return ret

    def license_lines(self):
        """Bullet for member.license"""
        if self.license:
            return self.bullet(
                ":material-scale-balance:",
                f"**License** {self.license}",
            ) + [""]
        return []

    def interfaces_lines(self):
        """Bullet for member.interfaces"""
        if self.interfaces:
            return self.multi_bullet(
                ":material-api:",
                (" **Interface**" if len(self.interfaces) == 1 else " **Interfaces**"),
                [f"`{l}`" for l in self.interfaces],
                [
                    f"[All the projects with {l} interface]"
                    f"(../classifications.md#{anchor(l)})"
                    for l in self.interfaces
                ],
            )
        return []

    def category_lines(self):
        """Bullet for member.category"""
        if self.category:
            return self.bullet(
                ":material-label:",
                f"**Category** `{self.category}`",
                f"[All the projects in the {self.category} category]"
                f"(../classifications.md#{anchor(self.category)})",
            )
        return []

    def labels_lines(self):
        """Multi-bullet with member.labels"""
        if self.labels:
            return self.multi_bullet(
                ":material-tag-multiple-outline:",
                (" **Labels**" if len(self.labels) == 1 else " **Labels**"),
                [f"`{l}`" for l in self.labels],
                [
                    f"[All the projects labeled with `{l}`]"
                    f"(../classifications.md#{anchor(l)})"
                    for l in self.labels
                ],
            )
        return self.bullet(":material-tag-off-outline:", "**No labels**") + [""]

    def ibm_maintained_lines(self):
        """Bullet for member.ibm_maintained"""
        if self.ibm_maintained:
            return self.bullet(
                ":material-office-building:",
                "IBM maintained",
                "[All the projects maintained by IBM]"
                "(../classifications.md#ibm-maintained)",
            )
        return []


class URLsCard(Card):
    """List of URLs"""

    def __init__(self, project: Member):
        """ret += ["- ### :material-web: **URLs**", "", "    ---", ""]"""
        self.project = project
        super().__init__(
            title="URLs",
            title_icon="### :material-web:",
            body_lines=self.list_of_links(),
        )

    def list_of_links(self):
        """List of links for the URL card"""
        ret = []
        if self.project.website:
            ret.append(f":material-web-box: [Website]({self.project.website})  ")
        if self.project.url:
            ret.append(f":octicons-file-code-16: [Source code]({self.project.url})  ")
        if self.project.documentation:
            ret.append(
                f":material-file-document: [Documentation]({self.project.documentation})  "
            )
        if self.project.reference_paper:
            icon = ":material-newspaper:"
            if "arxiv.org" in self.project.reference_paper.hostname:
                icon = ":simple-arxiv:"
            if "doi.org" in self.project.reference_paper.hostname:
                icon = ":simple-doi:"
            if "ieee.org" in self.project.reference_paper.hostname:
                icon = ":simple-ieee:"
            if "acm.org" in self.project.reference_paper.hostname:
                icon = ":simple-acm:"
            ret.append(f"{icon} [Reference paper]({self.project.reference_paper})  ")
        return ret


def compatibility_mark(compatible):
    """Whether a distribution works with a major version of Qiskit, as an icon.

    The project pages collect the same flags in a table of their own
    (`ProjectPage.qiskit_requirements`), so the icons are shared rather than redrawn there.
    """
    return (
        ":material-check-circle-outline:"
        if compatible
        else ":material-close-circle-outline:"
    )


def pip_install_target(owner, repo, path=None):
    """What to `pip install` for a distribution in a repository, or None without a repository.

    A subdirectory goes in a URL fragment, and `#` starts a comment in a shell, so the
    target is quoted when it carries one.
    """
    if not owner or not repo:
        return None
    target = f"git+https://github.com/{owner}/{repo}"
    if path:
        return f'"{target}#subdirectory={path.strip("/")}"'
    return target


def qiskit_compatibility(package, heading=False, declarations=None):
    """The Qiskit compatibility table of a Python distribution.

    A section of the `pypi/` and `pip-source/` pages rather than a bullet inside their
    card: the card is one column of a grid, and a table of up to five columns does not
    fit in one. Both pages render it the same way, and both read the values from
    `QiskitRequirementMixin`, so it is a function of that vocabulary rather than a method
    on either card.
    """
    # a card carries the values flattened onto itself, a section answers with what it
    # declares, which for a conditional distribution is its `requires` entries; a caller
    # can bring its own, like the requirements of the packages it reaches Qiskit through
    if declarations is None:
        declarations = getattr(package, "qiskit_declarations", None)
    if declarations is None:
        declarations = [package] if package.requires_qiskit else []
    if not declarations:
        return []

    conditional = any(getattr(row, "conditional", False) for row in declarations)
    return (
        [
            "",
            (
                "\n---\n### :simple-qiskit: Qiskit compatibility\n"
                if heading
                else ":simple-qiskit: **Qiskit compatibility**\n\n"
            ),
            # the column only earns its place when something is conditional, which is
            # also the case where the distribution itself requires no qiskit
            (
                "| Requires | Needed by | V1 | V2 | Highest supported |"
                if conditional
                else "| Requires | V1 | V2 | Highest supported |"
            ),
            ("| -- | -- | -- | -- | -- |" if conditional else "| -- | -- | -- | -- |"),
        ]
        + [_compatibility_row(row, conditional) for row in declarations]
        + [""]
    )


def _compatibility_row(declaration, conditional):
    """One row of the compatibility table: what it asks, and what that resolves to"""
    version = declaration.highest_supported_qiskit_version
    cells = [declaration.requires_qiskit]
    if conditional:
        cells.append(_needed_by(declaration))
    cells += [
        compatibility_mark(declaration.compatible_with_qiskit_v1),
        compatibility_mark(declaration.compatible_with_qiskit_v2),
        f"[{version}](https://pypi.org/project/qiskit/{version}/ "
        f'"Released: {declaration.highest_supported_qiskit_release_date}")',
    ]
    return "| " + " | ".join(cells) + " |"


def _needed_by(declaration):
    """What has to be true for a requirement to apply, as a table cell"""
    extra = getattr(declaration, "extra", None)
    environment = getattr(declaration, "environment", None)
    via = getattr(declaration, "via", None)
    parts = [f"`[{extra}]`" for extra in (extra,) if extra]
    if environment:
        parts.append(environment)
    if via:
        parts.append(f"through `{via}`")
    return ", ".join(parts) or "the package itself"


class PypiPackageCard(Card):
    """Python package card"""

    def __init__(
        self,
        package_name=None,
        version=None,
        url=None,
        last_release_date=None,
        last_month_downloads=None,
        last_180_days_downloads=None,
        requires_qiskit=None,
        highest_supported_qiskit_release_date=None,
        highest_supported_qiskit_version=None,
        compatible_with_qiskit_v1=None,
        compatible_with_qiskit_v2=None,
        qiskit_declarations=None,
    ):
        self.package_name = package_name
        self.version = version
        self.url = url
        self.last_release_date = last_release_date
        self.last_month_downloads = last_month_downloads
        self.last_180_days_downloads = last_180_days_downloads
        self.requires_qiskit = requires_qiskit
        self.highest_supported_qiskit_release_date = (
            highest_supported_qiskit_release_date
        )
        self.highest_supported_qiskit_version = highest_supported_qiskit_version
        self.compatible_with_qiskit_v1 = compatible_with_qiskit_v1
        self.compatible_with_qiskit_v2 = compatible_with_qiskit_v2
        #: what the section declares, which for a conditional distribution is its
        #: `requires` entries rather than the flattened values above
        self.qiskit_declarations = qiskit_declarations or []

        super().__init__(
            title=f"PyPI `{self.package_name}`",
            title_icon="#### :simple-python:",
            body_lines=self.body(),
        )

    @classmethod
    def from_pypi_data(cls, package):
        """Construct a card from a PyPIData"""
        return PypiPackageCard(
            package_name=package.package_name,
            version=package.version,
            url=package.url,
            last_release_date=package.last_release_date,
            last_month_downloads=package.last_month_downloads,
            last_180_days_downloads=package.last_180_days_downloads,
            requires_qiskit=package.requires_qiskit,
            highest_supported_qiskit_release_date=package.highest_supported_qiskit_release_date,
            highest_supported_qiskit_version=package.highest_supported_qiskit_version,
            compatible_with_qiskit_v1=package.compatible_with_qiskit_v1,
            compatible_with_qiskit_v2=package.compatible_with_qiskit_v2,
            qiskit_declarations=package.qiskit_declarations,
        )

    def body(self):
        """Returns a list of lines for the the card body"""
        if not self.version or not self.url or not self.last_release_date:
            return []
        ret = [
            ":fontawesome-regular-paper-plane: **Current release** "
            f'[{self.version}]( {self.url} "Released: {self.last_release_date}")',
            "",
        ]
        if self.last_month_downloads and self.last_180_days_downloads:
            ret += [
                ":material-download: "
                f"**Last month** {self.last_month_downloads:,} "
                f"**Last 180 days** {self.last_180_days_downloads:,}"
            ]
        return ret


class PipSourcePackageCard(Card):
    """Card for a distribution declared in a repository but not published to a registry"""

    def __init__(
        self,
        package_name=None,
        owner=None,
        repo=None,
        path=None,
        version=None,
        requires_python=None,
        build_backend=None,
        source=None,
        deferred=None,
        requires_qiskit=None,
        highest_supported_qiskit_release_date=None,
        highest_supported_qiskit_version=None,
        compatible_with_qiskit_v1=None,
        compatible_with_qiskit_v2=None,
        qiskit_declarations=None,
    ):
        self.package_name = package_name
        self.owner = owner
        self.repo = repo
        self.path = path
        self.version = version
        self.requires_python = requires_python
        self.build_backend = build_backend
        self.source = source or []
        self.deferred = deferred or []
        self.requires_qiskit = requires_qiskit
        self.highest_supported_qiskit_release_date = (
            highest_supported_qiskit_release_date
        )
        self.highest_supported_qiskit_version = highest_supported_qiskit_version
        self.compatible_with_qiskit_v1 = compatible_with_qiskit_v1
        self.compatible_with_qiskit_v2 = compatible_with_qiskit_v2
        #: what the section declares, which for a conditional distribution is its
        #: `requires` entries rather than the flattened values above
        self.qiskit_declarations = qiskit_declarations or []

        super().__init__(
            title=f"pip-installable repo `{self.package_name}`",
            title_icon="#### :simple-github:",
            body_lines=self.body(),
        )

    @classmethod
    def from_python_data(cls, package, project=None):
        """Construct a card from a PythonData.

        `owner` and `repo` are not part of the section, because they would duplicate
        `[github]`, so they are read back from the project when there is one. Without
        them the card leaves out the install line rather than guessing a URL.
        """
        github = getattr(project, "github", None)
        return PipSourcePackageCard(
            package_name=package.package_name,
            owner=getattr(github, "owner", None),
            repo=getattr(github, "repo", None),
            path=package.path,
            version=package.version,
            requires_python=package.requires_python,
            build_backend=package.build_backend,
            source=package.source,
            deferred=package.deferred,
            requires_qiskit=package.requires_qiskit,
            highest_supported_qiskit_release_date=package.highest_supported_qiskit_release_date,
            highest_supported_qiskit_version=package.highest_supported_qiskit_version,
            compatible_with_qiskit_v1=package.compatible_with_qiskit_v1,
            compatible_with_qiskit_v2=package.compatible_with_qiskit_v2,
            qiskit_declarations=package.qiskit_declarations,
        )

    @property
    def pip_target(self):
        """What to `pip install`, or None without an owner and repo"""
        return pip_install_target(self.owner, self.repo, self.path)

    def manifest_url(self, manifest):
        """A manifest the section was read from, on github.com.

        None without an owner and repo, which live in `[github]`. The branch is not stored
        anywhere, so the link goes through HEAD.
        """
        if not self.owner or not self.repo:
            return None
        directory = f"{self.path.strip('/')}/" if self.path else ""
        return (
            f"https://github.com/{self.owner}/{self.repo}/blob/HEAD/"
            f"{directory}{manifest}"
        )

    def manifest_link(self, manifest):
        """A manifest as inline code, linked when there is a repository to link it in"""
        url = self.manifest_url(manifest)
        return f"[`{manifest}`]({url})" if url else f"`{manifest}`"

    def body(self):
        """Returns a list of lines for the card body.

        Every bullet is followed by a blank line. Without it, Markdown reads a run of
        bullets as one paragraph and the whole card renders as a single wrapped line.
        """
        ret = []
        if self.version:
            ret += self.bullet(
                ":fontawesome-regular-paper-plane:",
                f"**Declared version** {self.version}",
            ) + [""]
        if self.requires_python:
            ret += self.bullet(
                ":material-language-python:",
                f"**Requires Python** {self.requires_python}",
            ) + [""]
        if self.source:
            ret += self.bullet(
                ":material-file-document-outline:",
                "**Declared in** "
                + ", ".join(self.manifest_link(manifest) for manifest in self.source),
            ) + [""]
        if self.build_backend:
            ret += self.bullet(
                ":material-package-variant-closed:",
                f"**Build backend** `{self.build_backend}`",
            ) + [""]
        if self.deferred:
            ret += self.bullet(
                ":material-help-circle-outline:",
                "**Computed at build time** "
                + ", ".join(f"`{field}`" for field in self.deferred),
            ) + [""]
        return ret


class CratesPackageCard(Card):
    """Card for a crate published to crates.io.

    No Qiskit compatibility: Qiskit publishes no crate, so a crate has nothing on that
    registry to depend on and nothing to be compatible with.
    """

    def __init__(self, crate=None):
        self.crate = crate
        super().__init__(
            title=f"crates.io `{crate.package_name}`",
            title_icon="#### :simple-rust:",
            body_lines=self.body(),
        )

    @classmethod
    def from_crates_data(cls, crate):
        """Construct a card from a CratesData.

        Unlike the cards built from a distribution, this one keeps the section rather than
        copying its fields: everything shown is read straight off it.
        """
        return CratesPackageCard(crate=crate)

    @property
    def version_url(self):
        """The page of the release on crates.io, which is where a reader checks it"""
        if not self.crate.version:
            return self.crate.url
        return f"{self.crate.url}/{self.crate.version}"

    def body(self):
        """Returns a list of lines for the card body.

        Every bullet is followed by a blank line, as in `PipSourcePackageCard.body`: a run
        of them without is read as a single wrapped paragraph.
        """
        crate = self.crate
        ret = []
        if crate.version:
            ret += self.bullet(
                ":fontawesome-regular-paper-plane:",
                f"**Current release** [{crate.version}]({self.version_url} "
                f'"Released: {crate.last_release_date}")',
            ) + [""]
        if crate.total_downloads:
            downloads = f"**All time** {crate.total_downloads:,}"
            if crate.last_90_days_downloads:
                downloads += f" **Last 90 days** {crate.last_90_days_downloads:,}"
            ret += self.bullet(":material-download:", downloads) + [""]
        if crate.rust_version:
            requires_rust = f"**Requires Rust** {crate.rust_version}"
            if crate.edition:
                requires_rust += f" **Edition** {crate.edition}"
            ret += self.bullet(":simple-rust:", requires_rust) + [""]
        if crate.license:
            ret += self.bullet(
                ":material-scale-balance:", f"**License** {crate.license}"
            ) + [""]
        if crate.maintainers:
            ret += self.bullet(
                ":fontawesome-solid-users:",
                "**Owners** "
                + ", ".join(
                    f"[{owner.split('/')[-1]}]({owner})" for owner in crate.maintainers
                ),
            ) + [""]
        return ret


class CargoPackageCard(Card):
    """Card for a crate a repository declares but does not publish.

    Not a `CratesPackageCard` with fields missing: there is no release, no download count
    and nothing to `cargo add` by name. What it has is what the manifest declares, and the
    git dependency that is the only way to reach it.
    """

    def __init__(self, crate=None, owner=None, repo=None):
        self.crate = crate
        self.owner = owner
        self.repo = repo
        super().__init__(
            title=f"cargo-installable repo `{crate.package_name}`",
            title_icon="#### :simple-rust:",
            body_lines=self.body(),
        )

    @classmethod
    def from_cargo_data(cls, crate, project=None):
        """Construct a card from a CargoData.

        `owner` and `repo` are not part of the section, because they would duplicate
        `[github]`, so they are read back from the project when there is one. Without
        them the card leaves out the dependency line rather than guessing a URL.
        """
        github = getattr(project, "github", None)
        return CargoPackageCard(
            crate=crate,
            owner=getattr(github, "owner", None),
            repo=getattr(github, "repo", None),
        )

    @property
    def cargo_target(self):
        """The `cargo add` line, or None without an owner and repo.

        A git dependency, which is what a crate that is not on any registry has to be
        depended on as. It is also why such a crate cannot be published itself: crates.io
        rejects a crate with a git dependency.
        """
        if not self.owner or not self.repo:
            return None
        target = f"cargo add --git https://github.com/{self.owner}/{self.repo}"
        return f"{target} {self.crate.package_name}"

    @property
    def manifest_url(self):
        """The manifest the section was read from, on github.com.

        The branch is not stored anywhere, so the link goes through HEAD.
        """
        if not self.owner or not self.repo:
            return None
        return (
            f"https://github.com/{self.owner}/{self.repo}/blob/HEAD/"
            f"{self.crate.manifest_path}"
        )

    def body(self):
        """Returns a list of lines for the card body, one blank-separated bullet each"""
        crate = self.crate
        ret = []
        if crate.version:
            ret += self.bullet(
                ":fontawesome-regular-paper-plane:",
                f"**Declared version** {crate.version}",
            ) + [""]
        if crate.rust_version:
            ret += self.bullet(
                ":simple-rust:", f"**Requires Rust** {crate.rust_version}"
            ) + [""]
        if crate.edition:
            ret += self.bullet(
                ":material-calendar:", f"**Edition** {crate.edition}"
            ) + [""]
        if crate.crate_type:
            ret += self.bullet(
                ":material-package-variant-closed:",
                "**Builds** " + ", ".join(f"`{kind}`" for kind in crate.crate_type),
            ) + [""]
        declared_in = (
            f"[`{crate.manifest_path}`]({self.manifest_url})"
            if self.manifest_url
            else f"`{crate.manifest_path}`"
        )
        ret += self.bullet(
            ":material-file-document-outline:", f"**Declared in** {declared_in}"
        ) + [""]
        if crate.license:
            ret += self.bullet(
                ":material-scale-balance:", f"**License** {crate.license}"
            ) + [""]
        return ret
