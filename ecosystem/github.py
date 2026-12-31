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

"""GitHub section."""

from os import getenv
from re import match
from functools import reduce
from jsonpath import findall

from .license import License
from .serializable import JsonSerializable, parse_date
from .error_handling import EcosystemError, logger
from .request import (
    request_json,
    parse_github_package_ids,
    parse_github_dependants,
    parse_github_contributors_sidebar,
    URL,
)

BRANCHES_QUERY = """
query($owner: String!, $repo: String!, $after: String) {
  repository(owner: $owner, name: $repo) {
    refs(refPrefix: "refs/heads/", first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        target {
          ... on Commit {
            history(first: 20) { nodes { committedDate author { name email } } }
          }
        }
      }
    }
  }
}
"""


def is_bot(author):
    """Whether a commit author is a bot, which GitHub writes as `name[bot]`"""
    return any("[bot]" in ((author or {}).get(k) or "") for k in ("name", "email"))


def last_human_commit(branches):
    """The date of the newest commit not authored by a bot, on any branch.

    `branches` is the list of `refs` nodes `BRANCHES_QUERY` returns. Only the last 20
    commits of each branch are read: on a branch with 20 bot commits in a row, the oldest
    of them stands in for the human one, which is older still. None if there are none.
    """
    dates = []
    for branch in branches:
        commits = ((branch.get("target") or {}).get("history") or {}).get("nodes") or []
        human = [c for c in commits if not is_bot(c.get("author"))]
        if human:
            dates.extend(parse_date(c["committedDate"]) for c in human)
        elif commits:
            dates.append(min(parse_date(c["committedDate"]) for c in commits))
    return max(dates, default=None)


class GitHubData(JsonSerializable):
    """
    The GitHub data related to a project
    """

    dict_keys = [
        "url",
        "owner",
        "repo",
        "tree",
        "stars",
        "homepage",
        "license",
        "description",
        "estimated_contributors",
        "total_dependent_repositories",
        "total_dependent_packages",
        "private",
        "archived",
        "disabled",
        "created_at",
        "last_commit",
        "last_activity",
        "topics",
    ]
    aliases = {
        "stars": "stargazers_count",
        "url": "html_url",
    }
    json_types = {
        "homepage": lambda x: x or None,
        "private": lambda x: x or None,
        "archived": lambda x: x or None,
        "disabled": lambda x: x or None,
        "topics": lambda x: x or None,
        "description": lambda x: x[:131] + "..." if len(str(x)) > 135 else x,
        "pushed_at": parse_date,
        "created_at": parse_date,
    }
    reduce = {}

    def __init__(self, owner: str, repo: str, tree: str = None, **kwargs):
        """
        Args:
            owner: GitHub owner.
            repo: GitHub repository name.
            tree: What followed `/tree/` in the submitted URL, which GitHub writes as
                `<ref>/<path>`: the branch first, then the directory of it this member is
                about. Either part can stand alone, so `main/chemistry/sqd_pcm`, plain
                `migration-to-csharp` and nothing at all are all valid. It is one field
                because it is one thing the submitter wrote; `ref` and `subdirectory` read
                the halves, and neither is stored.
        """
        self.owner = owner
        self.repo = repo
        self.tree = tree
        self._kwargs = kwargs or {}
        self._json_repo = None
        self._json_events = None
        self._json_package_ids = None
        self._json_dependants = None
        self._json_contributors_sidebar = None
        self._json_branches = None

    def to_dict(self, keys=None) -> dict:
        return super().to_dict(keys=keys or GitHubData.dict_keys)

    @classmethod
    def from_dict(cls, dictionary: dict):
        if "license" in dictionary and dictionary["license"] is not None:
            dictionary["license"] = License(dictionary["license"], where="github")
        return super().from_dict(dictionary)

    @classmethod
    def from_url(cls, github_project_url: URL):
        """
        Builds a GitHubSection from an url. Returns None
        if the given url is not a GitHub url
        """
        if "github.com" not in github_project_url.hostname:
            # github_project_url is not a GitHub URL
            return None

        tree_path = None
        url_path = github_project_url.path.replace("github.com", "")
        if "/tree/" in url_path:
            new_path, tree_path = url_path.split("/tree/")
            logger.debug(
                "%s includes a branch or a subdirectories: %s | %s",
                url_path,
                new_path,
                tree_path,
            )
            url_path = new_path
        try:
            owner, repo = [
                c for c in url_path.split("/") if match(r"^[A-Za-z0-9_.-]+$", c)
            ]
        except ValueError as exc:
            raise EcosystemError(f"invalid GitHub url: {github_project_url}") from exc

        return GitHubData(owner=owner, repo=repo, tree=tree_path)

    @property
    def subdirectory(self):
        """The directory of the repository this member is about, or None for all of it.

        `tree` is whatever followed `/tree/` in the submitted URL, so it carries the ref
        first: `main/chemistry/sqd_pcm`. What the fetchers need is the path after it. A URL
        that names a branch and nothing else (`/tree/main`) points at the whole repository,
        which is None here.

        It is what keeps a member that is one directory of a shared repository from
        claiming what the repository as a whole declares: two templates of
        `qiskit-function-templates` are two members, and neither of them is the
        distribution its root `pyproject.toml` publishes.
        """
        if not self.tree or "/" not in self.tree:
            return None
        return self.tree.split("/", 1)[1].strip("/") or None

    @property
    def ref(self):
        """The branch this member is about, or None for the default one.

        The other half of `tree`, which carries the ref first: the `main` of
        `main/chemistry/sqd_pcm`, and the whole of it for a URL that names a branch and
        nothing else. A project can keep a rewrite on a branch while the default one stays
        on the old implementation, and then the default branch is not what the member is
        about (issue #1428).

        None rather than `"HEAD"` for the common case, so that a member with no `tree`
        builds the request it built before this existed.
        """
        if not self.tree:
            return None
        return self.tree.split("/", 1)[0].strip("/") or None

    def update_json(self):
        """
        Fetches remote data from:
          - api.github.com/repos/{self.owner}/{self.repo}
          - github.com/{self.owner}/{self.repo}/network/dependents
          - github.com/{self.owner}/{self.repo}
          - api.github.com/networks/{self.owner}/{self.repo}/events
          - api.github.com/graphql, for the branches (only with a GH_TOKEN)

        """
        gh_token = getenv("GH_TOKEN")
        self._json_repo = request_json(
            f"api.github.com/repos/{self.owner}/{self.repo}", token=gh_token
        )
        self._json_events = request_json(
            f"api.github.com/networks/{self.owner}/{self.repo}/events", token=gh_token
        )
        self._json_contributors_sidebar = request_json(
            f"github.com/{self.owner}/{self.repo}/contributors_list?deferred=true",
            parser=parse_github_contributors_sidebar,
        )
        self._json_package_ids = request_json(
            f"github.com/{self.owner}/{self.repo}/network/dependents?dependent_type=REPOSITORY",
            parser=parse_github_package_ids,
        )
        self._json_package_ids = {
            v: k
            for v, k in self._json_package_ids.items()
            if isinstance(v, str) and not v.startswith("__")
        }
        self._json_dependants = {}
        for package, package_id in self._json_package_ids.items():
            try:
                self._json_dependants[package] = request_json(
                    f"github.com/{self.owner}/{self.repo}/network/dependents?"
                    f"dependent_type=REPOSITORY&package_id={package_id}",
                    parser=parse_github_dependants,
                )
            except EcosystemError:
                # a sum without this package is a smaller number, not an unknown one
                logger.warning(
                    "dependents of %s/%s (%s) could not be fetched, the stored totals stay",
                    self.owner,
                    self.repo,
                    package,
                )
                self._json_dependants = {}
                break
        if gh_token:
            self._json_branches = self._fetch_branches(gh_token)

    def _fetch_branches(self, gh_token):
        """The `refs` nodes of every branch, or None if GraphQL fails"""
        branches, after = [], None
        while True:
            try:
                response = request_json(
                    "api.github.com/graphql",
                    post={
                        "query": BRANCHES_QUERY,
                        "variables": {
                            "owner": self.owner,
                            "repo": self.repo,
                            "after": after,
                        },
                    },
                    token=gh_token,
                )
                refs = response["data"]["repository"]["refs"]
            except (EcosystemError, KeyError, TypeError):
                logger.warning(
                    "branches of %s/%s could not be fetched", self.owner, self.repo
                )
                return None
            branches.extend(refs["nodes"])
            if not refs["pageInfo"]["hasNextPage"]:
                return branches
            after = refs["pageInfo"]["endCursor"]

    def __getattr__(self, item):
        if self._json_repo:
            if item in GitHubData.aliases:
                item = GitHubData.aliases[item]

            json_elements = findall(item, self._json_repo)
            if item in GitHubData.json_types:
                json_elements = [GitHubData.json_types[item](e) for e in json_elements]

            if len(json_elements) == 1:
                return json_elements[0]

            if len(json_elements) >= 2:
                return reduce(GitHubData.reduce[item], json_elements)

            raise AttributeError(
                f"'{type(self).__name__}' object has no " f"attribute '{item}'"
            )

        if item in self._kwargs:
            return self._kwargs[item]

        raise AttributeError(
            f"'{type(self).__name__}' object has no attribute '{item}'"
        )

    def update_owner_repo(self):
        """
        Updates GitHub page when the repo was moved or renamed
        """
        if self._json_repo is None:
            self.update_json()
        owner = self._json_repo["owner"]["login"]
        repo = self._json_repo["name"]
        if self.owner != owner or self.repo != repo:
            logger.info("%s/%s moved to %s/%s", self.owner, self.repo, owner, repo)
            self.owner = owner
            self.repo = repo

    def dependants(self, refresh=False):
        """get the dependant data from (cached) JSON"""
        if refresh:
            self.update_json()
        return self._json_dependants

    def contributors_sidebar_data(self, refresh=False):
        """get the front page data from (cached) JSON"""
        if refresh:
            self.update_json()
        return self._json_contributors_sidebar

    @property
    def estimated_contributors(self):
        """..."""
        if self.contributors_sidebar_data():
            return self.contributors_sidebar_data()["estimated_contributors"]
        return self._kwargs.get("estimated_contributors")

    def _total_dependents(self, kind: str):
        """The sum over the packages, or the stored total when a package has no count.

        A count the page did not give is unknown, not zero.
        """
        dependants = self.dependants()
        if dependants and all(kind in counts for counts in dependants.values()):
            return sum(counts[kind] for counts in dependants.values())
        return self._kwargs.get(f"total_dependent_{kind}")

    @property
    def total_dependent_repositories(self):
        """Sum of repository dependants"""
        return self._total_dependents("repositories")

    @property
    def total_dependent_packages(self):
        """Sum of package dependants"""
        return self._total_dependents("packages")

    @property
    def last_commit(self):
        """The newest commit not authored by a bot, on any branch.

        `pushed_at` is not that: a push to any branch moves it, so a bot bumping its
        own branches keeps a dormant repository looking alive. It is still what is used
        when the branches could not be fetched.
        """
        if self._json_branches:
            found = last_human_commit(self._json_branches)
            if found:
                return found
        if self._json_repo:
            return self.pushed_at  # through __getattr__, a date by json_types
        if "last_commit" in self._kwargs:
            return parse_date(self._kwargs["last_commit"])
        # like any other missing field, which [G07] and [G16] rely on
        raise AttributeError(
            f"'{type(self).__name__}' object has no attribute 'last_commit'"
        )

    @property
    def last_activity(self):
        """The creation of the last event"""
        if self._json_events and self._json_events["data"]:
            return parse_date(self._json_events["data"][0]["created_at"])
        return parse_date(self._kwargs.get("last_activity"))

    @property
    def license(self):
        """The creation of the last event"""
        json_license_name = self._json_repo.get("license", {}).get("name")
        if json_license_name:
            return License(json_license_name, "github")
        if "license" in self._kwargs:
            if isinstance(self._kwargs["license"], License):
                return self._kwargs["license"]
            return License(self._kwargs["license"], "github")
        return None
