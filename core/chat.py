from core.groq import Groq
from mcp_client import MCPClient
from groq.types.chat import ChatCompletion
from core.tools import ToolManager
import json
import re


class Chat:
    def __init__(self, groq_service: Groq, clients: dict[str, MCPClient]):
        self.groq_service: Groq = groq_service
        self.clients: dict[str, MCPClient] = clients
        self.messages: list = []
        self.last_repo_name: str | None = None

    async def _process_query(self, query: str):
        self.messages.append({"role": "user", "content": query})

    def _extract_repo_candidate(self, query: str) -> str | None:
        readme_of = re.search(
            r"readme\s+of\s+([A-Za-z0-9_.-]+)",
            query,
            flags=re.IGNORECASE,
        )
        if readme_of:
            return readme_of.group(1).strip()

        quoted = re.search(
            r"['\"]([^'\"]+)['\"]\s*(?:repo|repository)",
            query,
            flags=re.IGNORECASE,
        )
        if quoted:
            return quoted.group(1).strip()

        tokens = re.findall(r"[A-Za-z0-9_.-]+", query)
        stop_words = {
            "my",
            "the",
            "a",
            "an",
            "github",
            "in",
            "on",
            "about",
            "of",
            "is",
            "what",
            "tell",
            "me",
            "can",
            "you",
        }

        for i, token in enumerate(tokens):
            tl = token.lower()
            if tl in {"repo", "repository"}:
                if i > 0 and tokens[i - 1].lower() not in stop_words:
                    return tokens[i - 1]
                if i + 1 < len(tokens) and tokens[i + 1].lower() not in stop_words:
                    return tokens[i + 1]

        return None

    async def _fetch_all_repos(self) -> list[dict]:
        repos: list[dict] = []
        for page in range(1, 6):
            repos_text = await ToolManager.call_tool_by_name(
                self.clients,
                "github_list_user_repos",
                {"username": "", "per_page": 100, "page": page},
            )
            if not repos_text:
                break

            page_repos = self._parse_repo_payload(repos_text)
            if not page_repos:
                break

            repos.extend(page_repos)
            if len(page_repos) < 100:
                break

        return repos

    def _parse_object_payload(self, payload: str) -> dict:
        text = (payload or "").strip()
        if not text:
            return {}

        if text.startswith("```"):
            lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
            text = "\n".join(lines).strip()

        try:
            loaded = json.loads(text)
            return loaded if isinstance(loaded, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _summarize_readme(self, readme_text: str) -> str:
        text = (readme_text or "").strip()
        if not text:
            return "README exists but is empty."

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        preview = "\n".join(lines[:10])
        if len(lines) > 10:
            preview += "\n..."
        return preview

    def _parse_repo_payload(self, payload: str) -> list[dict]:
        """Parse GitHub repo payloads from single or concatenated JSON documents."""
        text = (payload or "").strip()
        if not text:
            return []

        # Remove optional markdown fences if present.
        if text.startswith("```"):
            lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
            text = "\n".join(lines).strip()

        # Fast path: single valid JSON document.
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                return [item for item in loaded if isinstance(item, dict)]
            if isinstance(loaded, dict):
                return [loaded]
        except json.JSONDecodeError:
            pass

        # Fallback: parse concatenated top-level JSON values.
        repos: list[dict] = []
        decoder = json.JSONDecoder()
        idx = 0
        n = len(text)
        while idx < n:
            while idx < n and text[idx].isspace():
                idx += 1
            if idx >= n:
                break

            try:
                value, next_idx = decoder.raw_decode(text, idx)
            except json.JSONDecodeError:
                break

            if isinstance(value, list):
                repos.extend(item for item in value if isinstance(item, dict))
            elif isinstance(value, dict):
                repos.append(value)

            idx = next_idx

        return repos

    async def _github_fallback(self, query: str) -> str | None:
        query_lc = query.lower()
        follow_up = query_lc.strip() in {
            "tell me",
            "tell me more",
            "about it",
            "open it",
            "read it",
            "summary",
        }

        if follow_up and self.last_repo_name:
            query_lc = f"what is {self.last_repo_name} repo about"

        asks_github = (
            "github" in query_lc
            or "repo" in query_lc
            or "repository" in query_lc
            or "issue" in query_lc
            or "readme" in query_lc
            or "summarize" in query_lc
            or "summary" in query_lc
        )
        if not asks_github:
            return None

        try:
            repos = await self._fetch_all_repos()

            if not repos:
                return "No repositories were returned from GitHub."

            repo_candidate = self._extract_repo_candidate(query)
            asks_readme = (
                "readme" in query_lc
                or "summary" in query_lc
                or "summarize" in query_lc
            )

            # Handle README content/summary requests first.
            if asks_readme:
                selected = None
                candidate = repo_candidate or self.last_repo_name
                if candidate:
                    selected = next(
                        (
                            r
                            for r in repos
                            if isinstance(r, dict)
                            and r.get("name", "").lower() == candidate.lower()
                        ),
                        None,
                    )

                if not selected:
                    return "Please specify the repository name to read its README."

                owner = (
                    (selected.get("owner") or {}).get("login")
                    if isinstance(selected.get("owner"), dict)
                    else None
                )
                repo_name = selected.get("name", "")
                self.last_repo_name = repo_name or self.last_repo_name
                if not owner or not repo_name:
                    return "Could not determine repository owner/name for README lookup."

                try:
                    readme_text = await ToolManager.call_tool_by_name(
                        self.clients,
                        "github_read_repo_readme",
                        {"owner": owner, "repo": repo_name},
                    )
                    readme_obj = self._parse_object_payload(readme_text)
                    content = readme_obj.get("content", "") if isinstance(readme_obj, dict) else ""
                    if not content:
                        return f"README was not found for '{repo_name}'."

                    wants_full_content = any(
                        k in query_lc
                        for k in ["content", "contents", "full", "entire", "readme.md"]
                    ) and not any(
                        k in query_lc for k in ["summary", "summarize"]
                    )

                    if wants_full_content:
                        return (
                            f"README content for {owner}/{repo_name}:\n\n{content}"
                        )

                    summary = self._summarize_readme(content)
                    return (
                        f"README summary for {owner}/{repo_name}:\n{summary}"
                    )
                except Exception as exc:
                    return f"Could not read README for '{repo_name}': {exc}"

            asks_repo_about = (
                ("about" in query_lc or "open" in query_lc)
                and ("repo" in query_lc or "repository" in query_lc)
            )

            if asks_repo_about or (repo_candidate and not asks_readme):
                selected = None
                if repo_candidate:
                    selected = next(
                        (
                            r
                            for r in repos
                            if isinstance(r, dict)
                            and r.get("name", "").lower() == repo_candidate.lower()
                        ),
                        None,
                    )

                if selected:
                    name = selected.get("name", "")
                    self.last_repo_name = name or self.last_repo_name
                    description = selected.get("description") or "No description set."
                    visibility = "private" if selected.get("private") else "public"
                    url = selected.get("html_url", "")
                    language = selected.get("language") or "Unknown"
                    stars = selected.get("stargazers_count", 0)
                    return (
                        f"Repository: {name}\n"
                        f"Visibility: {visibility}\n"
                        f"Primary language: {language}\n"
                        f"Stars: {stars}\n"
                        f"Description: {description}\n"
                        f"URL: {url}"
                    )

                if repo_candidate:
                    return (
                        f"I couldn't find repository '{repo_candidate}' in your account. "
                        "Ask 'what are the repo names in my github?' to list exact names."
                    )

            if any(k in query_lc for k in ["name", "names", "list", "repos", "repositories"]):
                names = [r.get("name", "") for r in repos if isinstance(r, dict)]
                names = [n for n in names if n]
                if not names:
                    return "No repositories found on your GitHub account."
                names = sorted(set(names), key=str.lower)
                return "Your repositories:\n- " + "\n- ".join(names)

            # Generic repo answer fallback.
            return "GitHub repositories fetched successfully. Ask for repo names, e.g. 'list my repo names'."
        except Exception as exc:
            return f"GitHub fallback failed: {exc}"

    async def run(
        self,
        query: str,
    ) -> str:
        final_text_response = ""

        await self._process_query(query)

        while True:
            try:
                tools = await ToolManager.get_all_tools(self.clients)

                # If the user asks about GitHub but GitHub tools are unavailable,
                # return a direct actionable message instead of hallucinating.
                query_lc = query.lower()
                asks_github = (
                    "github" in query_lc
                    or "repo" in query_lc
                    or "repository" in query_lc
                    or "issue" in query_lc
                )
                has_github_tools = any(
                    t.get("function", {}).get("name", "").startswith("github_")
                    for t in tools
                )
                if asks_github and not has_github_tools:
                    return (
                        "GitHub tools are not connected. Set GITHUB_TOKEN in .env and run the app again."
                    )

                asks_repo_names = any(
                    k in query_lc
                    for k in ["repo names", "repository names", "list my repo", "list repositories", "repos"]
                )
                asks_repo_details = (
                    ("about" in query_lc or "open" in query_lc)
                    and ("repo" in query_lc or "repository" in query_lc)
                )
                asks_readme = (
                    "readme" in query_lc
                    or "summary" in query_lc
                    or "summarize" in query_lc
                )
                asks_follow_up = query_lc.strip() in {
                    "tell me",
                    "tell me more",
                    "about it",
                    "open it",
                    "read it",
                    "summary",
                }
                if (asks_github or asks_readme) and (asks_repo_names or asks_repo_details or asks_readme or asks_follow_up) and has_github_tools:
                    fallback = await self._github_fallback(query)
                    if fallback is not None:
                        return fallback

                system_prompt = (
                    "You are a tool-using assistant. "
                    "For GitHub questions, call GitHub tools and use only tool results. "
                    "If required data is missing (e.g. owner/repo), ask a brief follow-up question. "
                    "Never fabricate repository names, issues, or statuses."
                )

                response = self.groq_service.chat(
                    messages=self.messages,
                    tools=tools,
                    system=system_prompt,
                )
            except Exception as exc:
                if "tool_use_failed" in str(exc):
                    fallback = await self._github_fallback(query)
                    if fallback is not None:
                        return fallback
                return f"Model request failed: {exc}"

            self.groq_service.add_assistant_message(self.messages, response)

            # Groq API uses finish_reason instead of stop_reason
            stop_reason = self.groq_service.get_stop_reason(response)
            
            if stop_reason == "tool_calls":
                print(self.groq_service.text_from_message(response))
                tool_result_messages = await ToolManager.execute_tool_requests(
                    self.clients, response
                )
                self.messages.extend(tool_result_messages)
            else:
                final_text_response = self.groq_service.text_from_message(
                    response
                )
                break

        return final_text_response
