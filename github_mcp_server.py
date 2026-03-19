import os
from typing import Any
import base64

import requests
from mcp.server.fastmcp import FastMCP
from pydantic import Field


mcp = FastMCP("GitHubMCP", log_level="ERROR")

GITHUB_API_BASE = "https://api.github.com"


def _headers() -> dict[str, str]:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise ValueError("GITHUB_TOKEN is not set. Add it in .env and restart.")

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _request(path: str, params: dict[str, Any] | None = None) -> Any:
    response = requests.get(
        f"{GITHUB_API_BASE}{path}",
        headers=_headers(),
        params=params,
        timeout=30,
    )

    if response.status_code >= 400:
        try:
            payload = response.json()
            message = payload.get("message", response.text)
        except Exception:
            message = response.text
        raise ValueError(f"GitHub API error {response.status_code}: {message}")

    return response.json()


def _post(path: str, payload: dict[str, Any]) -> Any:
    response = requests.post(
        f"{GITHUB_API_BASE}{path}",
        headers=_headers(),
        json=payload,
        timeout=30,
    )

    if response.status_code >= 400:
        try:
            data = response.json()
            message = data.get("message", response.text)
        except Exception:
            message = response.text
        raise ValueError(f"GitHub API error {response.status_code}: {message}")

    return response.json()


@mcp.tool("github_get_authenticated_user", description="Get authenticated GitHub user profile")
def github_get_authenticated_user() -> dict:
    return _request("/user")


@mcp.tool("github_list_user_repos", description="List repositories for a GitHub user")
def github_list_user_repos(
    username: str = Field(description="GitHub username. Leave empty to use authenticated user"),
    per_page: int = Field(default=20, description="Max repos to return (1-100)"),
    page: int = Field(default=1, description="Page number for pagination (>=1)"),
) -> list[dict]:
    page_size = max(1, min(per_page, 100))
    page_num = max(1, page)
    if username.strip():
        return _request(
            f"/users/{username}/repos",
            params={"per_page": page_size, "page": page_num},
        )
    return _request("/user/repos", params={"per_page": page_size, "page": page_num})


@mcp.tool("github_get_repo", description="Get a repository details by owner and repo name")
def github_get_repo(
    owner: str = Field(description="Repository owner"),
    repo: str = Field(description="Repository name"),
) -> dict:
    return _request(f"/repos/{owner}/{repo}")


@mcp.tool("github_list_repo_issues", description="List issues from a repository")
def github_list_repo_issues(
    owner: str = Field(description="Repository owner"),
    repo: str = Field(description="Repository name"),
    state: str = Field(default="open", description="Issue state: open, closed, all"),
    per_page: int = Field(default=20, description="Max issues to return (1-100)"),
) -> list[dict]:
    page_size = max(1, min(per_page, 100))
    issue_state = state if state in {"open", "closed", "all"} else "open"
    return _request(
        f"/repos/{owner}/{repo}/issues",
        params={"state": issue_state, "per_page": page_size},
    )


@mcp.tool("github_get_issue", description="Get a specific issue from a repository")
def github_get_issue(
    owner: str = Field(description="Repository owner"),
    repo: str = Field(description="Repository name"),
    issue_number: int = Field(description="Issue number"),
) -> dict:
    return _request(f"/repos/{owner}/{repo}/issues/{issue_number}")


@mcp.tool("github_search_repositories", description="Search repositories on GitHub")
def github_search_repositories(
    query: str = Field(description="Search query"),
    per_page: int = Field(default=10, description="Max results to return (1-100)"),
) -> dict:
    if not query.strip():
        raise ValueError("query cannot be empty")

    page_size = max(1, min(per_page, 100))
    return _request("/search/repositories", params={"q": query, "per_page": page_size})


@mcp.tool("github_create_repo", description="Create a new GitHub repository for the authenticated user")
def github_create_repo(
    name: str = Field(description="Repository name"),
    description: str = Field(default="", description="Repository description"),
    private: bool = Field(default=False, description="Whether repository should be private"),
    auto_init: bool = Field(default=True, description="Initialize repository with a README"),
) -> dict:
    repo_name = name.strip()
    if not repo_name:
        raise ValueError("Repository name cannot be empty")

    payload = {
        "name": repo_name,
        "description": description,
        "private": private,
        "auto_init": auto_init,
    }
    return _post("/user/repos", payload)


@mcp.tool("github_read_repo_readme", description="Read the README file from a repository")
def github_read_repo_readme(
    owner: str = Field(description="Repository owner"),
    repo: str = Field(description="Repository name"),
) -> dict:
    data = _request(f"/repos/{owner}/{repo}/readme")

    encoded = data.get("content", "")
    encoding = data.get("encoding", "")
    readme_text = ""

    if encoding == "base64" and isinstance(encoded, str):
        normalized = encoded.replace("\n", "")
        readme_text = base64.b64decode(normalized).decode("utf-8", errors="replace")
    elif isinstance(encoded, str):
        readme_text = encoded

    return {
        "name": data.get("name", "README"),
        "path": data.get("path", "README"),
        "sha": data.get("sha", ""),
        "html_url": data.get("html_url", ""),
        "content": readme_text,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
