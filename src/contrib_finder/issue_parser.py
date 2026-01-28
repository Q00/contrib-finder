"""GitHub issue fetching and parsing."""

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

import httpx

from .models import GitHubIssue


class GitHubIssueFetcher:
    """Fetcher for GitHub issues with offline support."""

    def __init__(self, repo_path: str, use_api: bool = True):
        """Initialize issue fetcher.

        Args:
            repo_path: Path to the local repository
            use_api: Whether to use GitHub API (requires network)
        """
        self.repo_path = Path(repo_path).resolve()
        self.use_api = use_api
        self._owner: Optional[str] = None
        self._repo: Optional[str] = None
        self._cache_file = self.repo_path / ".contrib-finder-cache" / "issues.json"

    def _detect_github_remote(self) -> tuple[Optional[str], Optional[str]]:
        """Detect GitHub owner/repo from git remote."""
        if self._owner and self._repo:
            return self._owner, self._repo

        try:
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                url = result.stdout.strip()
                # Parse GitHub URL patterns
                patterns = [
                    r"github\.com[:/]([^/]+)/([^/\.]+)",  # HTTPS or SSH
                    r"github\.com/([^/]+)/([^/]+?)(?:\.git)?$",
                ]
                for pattern in patterns:
                    match = re.search(pattern, url)
                    if match:
                        self._owner = match.group(1)
                        self._repo = match.group(2).replace(".git", "")
                        return self._owner, self._repo
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

        return None, None

    def fetch_issues(
        self,
        labels: Optional[list[str]] = None,
        state: str = "open",
        limit: int = 100,
    ) -> list[GitHubIssue]:
        """Fetch issues from GitHub.

        Args:
            labels: Filter by labels (e.g., ["good first issue", "bug"])
            state: Issue state ("open", "closed", "all")
            limit: Maximum number of issues to fetch

        Returns:
            List of GitHubIssue objects
        """
        # Try to load from cache first
        cached = self._load_cache()
        if cached and not self.use_api:
            return self._filter_issues(cached, labels, state)

        owner, repo = self._detect_github_remote()
        if not owner or not repo:
            # Return cached issues if available, otherwise empty
            return self._filter_issues(cached, labels, state) if cached else []

        issues = []

        # Try GitHub CLI first (respects local auth)
        gh_issues = self._fetch_via_gh_cli(owner, repo, labels, state, limit)
        if gh_issues:
            issues = gh_issues
        elif self.use_api:
            # Fall back to API
            api_issues = self._fetch_via_api(owner, repo, labels, state, limit)
            if api_issues:
                issues = api_issues

        # Cache the results
        if issues:
            self._save_cache(issues)
        elif cached:
            # Use cache if fetch failed
            return self._filter_issues(cached, labels, state)

        return issues

    def _fetch_via_gh_cli(
        self,
        owner: str,
        repo: str,
        labels: Optional[list[str]],
        state: str,
        limit: int,
    ) -> list[GitHubIssue]:
        """Fetch issues using GitHub CLI."""
        try:
            cmd = [
                "gh", "issue", "list",
                "--repo", f"{owner}/{repo}",
                "--state", state,
                "--limit", str(limit),
                "--json", "number,title,body,labels,url,state,comments,createdAt",
            ]
            # Note: Multiple --label flags create AND condition in gh CLI
            # We use only the first label to avoid empty results
            if labels and len(labels) > 0:
                cmd.extend(["--label", labels[0]])

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0:
                data = json.loads(result.stdout)
                return [
                    GitHubIssue(
                        number=item["number"],
                        title=item["title"],
                        body=item.get("body", "") or "",
                        labels=[l["name"] for l in item.get("labels", [])],
                        url=item["url"],
                        state=item.get("state", "open"),
                        comments_count=len(item.get("comments", [])),
                        created_at=item.get("createdAt"),
                    )
                    for item in data
                ]
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            pass

        return []

    def _fetch_via_api(
        self,
        owner: str,
        repo: str,
        labels: Optional[list[str]],
        state: str,
        limit: int,
    ) -> list[GitHubIssue]:
        """Fetch issues using GitHub REST API."""
        try:
            params = {
                "state": state,
                "per_page": min(limit, 100),
                "sort": "created",
                "direction": "desc",
            }
            if labels:
                params["labels"] = ",".join(labels)

            headers = {"Accept": "application/vnd.github.v3+json"}

            # Check for GitHub token in environment
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            if token:
                headers["Authorization"] = f"token {token}"

            with httpx.Client(timeout=30) as client:
                response = client.get(
                    f"https://api.github.com/repos/{owner}/{repo}/issues",
                    params=params,
                    headers=headers,
                )

                if response.status_code == 200:
                    data = response.json()
                    return [
                        GitHubIssue(
                            number=item["number"],
                            title=item["title"],
                            body=item.get("body", "") or "",
                            labels=[l["name"] for l in item.get("labels", [])],
                            url=item["html_url"],
                            state=item.get("state", "open"),
                            comments_count=item.get("comments", 0),
                            created_at=item.get("created_at"),
                        )
                        for item in data
                        if "pull_request" not in item  # Filter out PRs
                    ]
        except (httpx.HTTPError, json.JSONDecodeError):
            pass

        return []

    def _filter_issues(
        self,
        issues: list[GitHubIssue],
        labels: Optional[list[str]],
        state: str,
    ) -> list[GitHubIssue]:
        """Filter cached issues by criteria."""
        result = issues

        if state != "all":
            result = [i for i in result if i.state == state]

        if labels:
            label_set = {l.lower() for l in labels}
            result = [
                i for i in result
                if any(l.lower() in label_set for l in i.labels)
            ]

        return result

    def _load_cache(self) -> list[GitHubIssue]:
        """Load issues from cache."""
        if not self._cache_file.exists():
            return []

        try:
            with open(self._cache_file, "r") as f:
                data = json.load(f)
                return [
                    GitHubIssue(**item)
                    for item in data
                ]
        except (json.JSONDecodeError, IOError, TypeError):
            return []

    def _save_cache(self, issues: list[GitHubIssue]) -> None:
        """Save issues to cache."""
        try:
            self._cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._cache_file, "w") as f:
                json.dump(
                    [
                        {
                            "number": i.number,
                            "title": i.title,
                            "body": i.body,
                            "labels": i.labels,
                            "url": i.url,
                            "state": i.state,
                            "comments_count": i.comments_count,
                            "created_at": i.created_at,
                        }
                        for i in issues
                    ],
                    f,
                    indent=2,
                )
        except (IOError, OSError):
            pass


def extract_keywords_from_issue(issue: GitHubIssue) -> list[str]:
    """Extract relevant keywords from issue title and body for code mapping."""
    text = f"{issue.title} {issue.body}".lower()

    # Common code-related patterns
    patterns = [
        r"`([a-zA-Z_][a-zA-Z0-9_]*)`",  # Code in backticks
        r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\(",  # Function calls
        r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.(py|js|ts|java|go|rs)\b",  # File names
        r"class\s+([A-Z][a-zA-Z0-9_]*)",  # Class names
        r"def\s+([a-z_][a-z0-9_]*)",  # Python functions
        r"function\s+([a-z_][a-z0-9_]*)",  # JS functions
    ]

    keywords = set()
    for pattern in patterns:
        matches = re.findall(pattern, text)
        for match in matches:
            if isinstance(match, tuple):
                match = match[0]
            if len(match) > 2 and not match.startswith("_"):
                keywords.add(match)

    # Also extract words that look like identifiers
    words = re.findall(r"\b[a-z_][a-z0-9_]+\b", text)
    for word in words:
        if len(word) > 3 and word not in {
            "this", "that", "when", "what", "where", "which", "with",
            "from", "have", "been", "were", "does", "should", "could",
            "would", "will", "about", "after", "before", "between",
            "other", "some", "such", "than", "then", "these", "those",
            "through", "under", "very", "your", "also", "just", "only",
            "both", "each", "into", "like", "make", "made", "over",
            "same", "work", "works", "working",
        }:
            keywords.add(word)

    return list(keywords)[:20]  # Limit to top 20 keywords
