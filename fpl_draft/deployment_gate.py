"""Verify that a commit passed every deployment check.

This module has no provider dependencies.  It is used by GitHub Actions and
unit tests to require exact, successful conclusions for the same commit SHA.
"""

from __future__ import annotations

import json
import os
from typing import Iterable, Mapping
from urllib.error import HTTPError
from urllib.request import Request, urlopen


REQUIRED_CHECKS = (
    "backend tests",
    "frontend tests",
    "frontend build",
)


def deployment_allowed(
    conclusions: Mapping[str, str | None],
    required_checks: Iterable[str] = REQUIRED_CHECKS,
) -> bool:
    """Return True only when every required check has conclusion `success`."""

    return all(conclusions.get(name) == "success" for name in required_checks)


def fetch_commit_conclusions(
    repository: str,
    sha: str,
    token: str,
) -> dict[str, str | None]:
    """Fetch check-run conclusions and commit statuses for one exact SHA."""

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "fpl-deployment-gate",
    }
    base = f"https://api.github.com/repos/{repository}/commits/{sha}"

    conclusions: dict[str, str | None] = {}
    try:
        check_request = Request(
            f"{base}/check-runs?per_page=100",
            headers=headers,
        )
        with urlopen(check_request, timeout=30) as response:
            payload = json.load(response)
        for check in payload.get("check_runs", []):
            conclusions[check["name"]] = check.get("conclusion")

        status_request = Request(f"{base}/status", headers=headers)
        with urlopen(status_request, timeout=30) as response:
            payload = json.load(response)
        for context in payload.get("statuses", []):
            conclusions[context["context"]] = context.get("state")
    except HTTPError as exc:
        raise RuntimeError(
            f"GitHub API returned HTTP {exc.code} while checking deployment gate"
        ) from exc

    return conclusions


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY")
    sha = os.environ.get("DEPLOYMENT_GATE_SHA")
    token = os.environ.get("GITHUB_TOKEN")

    if not repository or not sha or not token:
        raise RuntimeError(
            "GITHUB_REPOSITORY, DEPLOYMENT_GATE_SHA, and GITHUB_TOKEN are required"
        )

    conclusions = fetch_commit_conclusions(repository, sha, token)
    missing_or_unpassed = [
        name
        for name in REQUIRED_CHECKS
        if conclusions.get(name) != "success"
    ]
    if missing_or_unpassed:
        print(
            "Deployment blocked: required checks did not succeed for "
            f"{sha}: {', '.join(missing_or_unpassed)}"
        )
        return 1

    print(f"Deployment allowed: all required checks passed for {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
