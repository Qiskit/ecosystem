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
DAO for json db.

File structure:

    root_path
    └── members
        └── repo-name.toml
"""

from pathlib import Path
import shutil
import toml
from toml import TomlEncoder as TomlEncoderUpstream

from ecosystem.error_handling import logger, EcosystemError
from ecosystem.member import Member
from ecosystem.metrics import MetricsStorage
from ecosystem.qiskit_requirement import QiskitReleases


class TomlEncoder(TomlEncoderUpstream):
    """TOML encoder that keeps short lists on a single line.

    Upstream's encoder always dumps lists multiline, which makes the diffs of
    the member TOML files noisy. This subclass renders lists inline when they
    are short enough to stay readable, and falls back to one element per line
    otherwise.
    """

    def dump_list(self, v):
        """Override to keep a list on one line, as `taplo fmt` does.

        Whether it fits cannot be decided here: that depends on the length of the whole
        line, key included, and this only sees the values. `wrap_long_arrays` does it
        afterwards, on the text, which is how `taplo` decides too.
        """
        return f"[{', '.join( str(self.dump_value(u)) for u in v )}]"


#: The order the tables of a member file are written in: what the submission said, then the
#: repository and its badge, then what each registry and manifest says, then the check ups.
#: `toml` would put every `[[array]]` above every `[table]` instead, which reads backwards
#: and would reshuffle every file on the next write.
SECTION_ORDER = (
    "github",
    "badge",
    "pypi",
    "crates",
    "julia",
    "cargo",
    "python",
    "requirements",
    "checks",
)


#: Where `taplo fmt` wraps a line, which is its `column_width` default. Measured against
#: taplo 0.10: an 81 character line is wrapped, an 80 character one is left alone.
COLUMN_WIDTH = 80


def wrap_long_arrays(text):
    """Wraps an array that does not fit on a line, the way `taplo fmt` would.

    Several workflows run `taplo fmt` over the member files, so a line it would reflow is a
    line that gets rewritten behind the updater's back: written in one shape by an updater
    and formatted into another by the next job that touches the file. One element per line,
    two spaces, trailing comma, which is what `taplo` writes.
    """
    lines = []
    for line in text.splitlines(keepends=True):
        key, separator, values = line.partition(" = [")
        if (
            not separator
            or len(line.rstrip("\n")) <= COLUMN_WIDTH
            or not values.rstrip("\n").endswith("]")
        ):
            lines.append(line)
            continue
        items = values.rstrip("\n").removesuffix("]")
        lines.append(f"{key} = [\n")
        lines += [f"  {item.strip()},\n" for item in items.split(", ") if item.strip()]
        lines.append("]\n")
    return "".join(lines)


def dumps(member_dict):
    """A member as TOML text, with its tables in the order the dict has them.

    `toml` collects the arrays of tables into a string of their own and hands the plain
    sub-tables back to the caller, so whatever the dict says the output is always scalars,
    then every `[[array]]`, then every `[table]`. That puts `[[pypi]]` above `[github]`,
    which is not where a reader of a member file looks for it, and it would reshuffle every
    file the next time an updater writes one.

    So the blocks are put back in the order of the keys of `Member.to_dict`: the submission's
    own values, then `[github]` and `[badge]`, then the package sections, then `[[checks.*]]`.
    """
    text = toml.dumps(member_dict, encoder=TomlEncoder(preserve=True))
    blocks, current = [], []
    for line in text.splitlines(keepends=True):
        if line.startswith("[") and current:
            blocks.append(current)
            current = []
        current.append(line)
    blocks.append(current)
    # `toml` writes the parent table of a keyed array of tables, so `[checks]` appears above
    # the first `[[checks.<ID>]]` with nothing in it. The array creates it implicitly
    blocks = [block for block in blocks if "".join(block).strip() not in ("[checks]",)]

    def position(block):
        """Where the section this block belongs to goes in a member file"""
        header = block[0]
        if not header.startswith("["):
            return -1  # the scalars of the submission, which stay at the top
        section = header.strip().strip("[]").split(".", 1)[0].strip('"')
        if section not in SECTION_ORDER:
            # an unknown section lands with the packaging ones rather than past `[checks]`
            return SECTION_ORDER.index("requirements")
        return SECTION_ORDER.index(section)

    arranged = sorted(
        range(len(blocks)), key=lambda index: (position(blocks[index]), index)
    )
    # One blank line between blocks, whatever order they ended up in, and none at the end.
    # The separation cannot be decided while the text is being written: `toml` emits an
    # array of tables right after the scalars of its table, so a blank line written there
    # stays with the scalars when the arranging above moves the array past `[badge]`, and
    # the array then butts against the last value of whatever block precedes it.
    return wrap_long_arrays(
        "\n\n".join("".join(blocks[index]).strip("\n") for index in arranged) + "\n"
    )


class TomlStorage:
    """Read / write TOML files from a dict where keys are repo URLs, and values are Member objects.

    Can use as a context manager like so:

    with TomlStorage() as data:  # Data is read from TOML files
        data[name_id] = new_repo # Mutate the data
                                 # Changes are saved on exit
    """

    def __init__(self, root_path: str):
        self.toml_dir = Path(root_path, "members")
        self.metrics = MetricsStorage(root_path)
        self._data = None  # for use with context manager
        self.name_id = None  # for use with context manager (to write only one file)

    def __call__(self, name_id: str = None):
        self.name_id = name_id
        return self

    def _name_id_to_path(self, name_id):
        return self.toml_dir / f"{name_id}.toml"

    def read(self, short_id: str = None) -> dict:
        """
        Search for TOML files and read into dict with types:
        { url (str): repo (Submission) }
        """
        data = {}
        toml_patter = "*.toml"
        if short_id:
            toml_patter = (
                f"*_{short_id}.toml" if len(short_id) == 8 else f"*{short_id}.toml"
            )
        for path in self.toml_dir.glob(toml_patter):
            try:
                member_dict = self.metrics.inject(path.stem, toml.load(path))
                repo = Member.from_dict(QiskitReleases.expand(member_dict))
                repo._filename = path.stem  # pylint: disable=protected-access
            except TypeError as exc:
                raise EcosystemError(f"TOML empty? {path}") from exc
            except toml.decoder.TomlDecodeError as err:
                raise EcosystemError(f"{path} unparsable TOML. {err.args[0]}") from err
            data[path.stem] = repo
        return data

    def refresh_files(self):
        """Forces dumping the DAO to files"""
        # Erase existing TOML files
        # (we erase everything to clean up any deleted repos from data)
        if self.toml_dir.exists():
            shutil.rmtree(self.toml_dir)
        self.write(self._data)

    def write(self, data: dict):
        """
        Dump everything to TOML files from dict of types
        { key (any): repo (Submission) }
        """
        if not self.toml_dir.exists():
            self.toml_dir.mkdir()

        # Write to human-readable TOML
        members = [data[self.name_id]] if self.name_id else list(data.values())
        for submission in members:
            with open(self._name_id_to_path(submission.name_id), "w") as file:
                # the daily numbers live in `metrics/*.csv`, see `ecosystem.metrics`
                member_dict = MetricsStorage.strip(submission.to_dict())
                file.write(dumps(QiskitReleases.compress(member_dict)))

    def __enter__(self) -> dict:
        if self._data is None:
            self._data = self.read()
        return self._data

    def __exit__(self, _type, _value, exception):
        if _type is not None:
            return False
        self.write(self._data)
        self.name_id = None
        return True


class DAO:
    """
    Data access object for repository database.
    """

    def __init__(self, path: str):
        """
        Args:
            path: path to store database in
        """
        self.storage = TomlStorage(path)

    def write(self, repo: Member):
        """
        Update or insert repo (identified by ID).
        """
        with self.storage(repo.name_id) as data:
            data[repo.name_id] = repo

    def delete(self, name_id: str = None):
        """Deletes repository from database.

        Args:
            name_id: ID of the project. Typically, the name of the TOML file
        """
        with self.storage() as data:
            del data[name_id]

    def get_by_url(self, url: str) -> Member:
        """
        Returns project by URL. None if the repo is not found
        """
        for project in self.get_all():
            if project.url == url:
                return project
        return None

    def __getitem__(self, name_id):
        """gets a project by name in the most inefficient way"""
        for project in self.get_all():
            if project.name_id == name_id:
                return project
        raise KeyError(f"No project with name : {name_id}")

    def get_all(self, short_id: str | None = None, sort_key=None) -> list[Member]:
        """
        Returns list of all repositories.
        """
        projects = self.storage().read(str(short_id) if short_id else None).values()
        if sort_key:
            return sorted(projects, key=sort_key)
        return projects

    def update(self, name_id: str = None, **kwargs):
        """
        Update attributes of repository.

        Args:
            name_id (str): ID of the project. Typically, name of the TOML file.
            kwargs: Names of attributes and new values. If `member` in kargs,
            the value of the argument is used to update the full project first.

        Example usage:
            update("aer_474599a", github=github_data_instance)  # updates github section
            update("aer_474599a", member=member_instance)       # updates the full member
        """
        with self.storage(name_id) as data:
            if "member" in kwargs:
                data[name_id] = kwargs["member"]
                del kwargs["member"]
            for arg, value in kwargs.items():
                current_value = data[name_id].__dict__.get(arg)
                DAO.log_update(current_value, value, arg, name_id)
                data[name_id].__dict__[arg] = value

    def refresh_files(self):
        """Forces dumping the DAO to files"""
        self.storage().refresh_files()

    @classmethod
    def log_update(cls, current_value, new_value, arg, project):
        """Logs the update in the DAO"""
        if isinstance(new_value, dict) and isinstance(current_value, dict):
            for key, n_value in new_value.items():
                c_value = current_value.get(key, "")
                if c_value != n_value:
                    DAO.log_update(c_value, n_value, f"{arg}.{key}", project)
        elif hasattr(new_value, "to_dict") and hasattr(current_value, "to_dict"):
            DAO.log_update(current_value.to_dict(), new_value.to_dict(), arg, project)
        else:
            if current_value != new_value:
                logger.info(
                    "Updating %s: %s (%s -> %s)",
                    project,
                    arg,
                    current_value,
                    str(new_value),
                )
