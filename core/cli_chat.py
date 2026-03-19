from typing import List, Tuple
from mcp.types import Prompt, PromptMessage

from core.chat import Chat
from core.groq import Groq
from mcp_client import MCPClient


class CliChat(Chat):
    def __init__(
        self,
        doc_client: MCPClient,
        clients: dict[str, MCPClient],
        groq_service: Groq,
    ):
        super().__init__(clients=clients, groq_service=groq_service)

        self.doc_client: MCPClient = doc_client

    def _extract_tool_text(self, tool_result) -> str:
        if not tool_result or not getattr(tool_result, "content", None):
            return ""

        parts = []
        for item in tool_result.content:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                parts.append(text)
        return "\n".join(parts).strip()

    def _format_as_markdown(self, doc_id: str, content: str) -> str:
        lines = [
            f"# {doc_id}",
            "",
        ]

        sentences = [s.strip() for s in content.split(".") if s.strip()]
        if len(sentences) <= 1:
            lines.append(content.strip())
        else:
            lines.append("## Summary")
            lines.append("")
            for sentence in sentences:
                lines.append(f"- {sentence}.")

        return "\n".join(lines).strip()

    async def _execute_builtin_command(self, query: str) -> str | None:
        if not query.startswith("/"):
            return None

        words = query.split()
        if not words:
            return None

        command = words[0].replace("/", "")
        if command != "format":
            return None

        if len(words) < 2:
            return "Usage: /format <doc_id> (example: /format plan.md)"

        doc_id = words[1]

        try:
            read_result = await self.doc_client.call_tool(
                "read_doc", {"doc_id": doc_id}
            )
            original_content = self._extract_tool_text(read_result)
            if not original_content:
                return f"Could not read document '{doc_id}'."

            markdown_content = self._format_as_markdown(
                doc_id, original_content
            )

            await self.doc_client.call_tool(
                "edit_doc",
                {
                    "doc_id": doc_id,
                    "old_string": original_content,
                    "new_string": markdown_content,
                },
            )

            return (
                f"Document '{doc_id}' has been reformatted and saved in markdown.\n\n"
                f"Reformatted content:\n{markdown_content}"
            )
        except Exception as exc:
            return f"Command '/format' failed: {exc}"

    async def run(self, query: str) -> str:
        builtin_result = await self._execute_builtin_command(query)
        if builtin_result is not None:
            return builtin_result

        # Avoid sending incomplete slash commands to the model.
        if query.startswith("/"):
            words = query.split()
            if len(words) < 2:
                return "Usage: /<command> <doc_id> (example: /format plan.md)"

            command = words[0].replace("/", "")
            doc_id = words[1]

            try:
                prompts = await self.list_prompts()
                prompt_names = {p.name for p in prompts}
                if command not in prompt_names:
                    available = ", ".join(sorted(prompt_names)) or "(none)"
                    return f"Unknown command '/{command}'. Available commands: {available}"

                # Validate command arguments up front so failures are user-friendly.
                await self.get_prompt(command, doc_id)
            except Exception as exc:
                return f"Command '/{command}' failed: {exc}"

        return await super().run(query)

    async def list_prompts(self) -> list[Prompt]:
        return await self.doc_client.list_prompts()

    async def list_docs_ids(self) -> list[str]:
        return await self.doc_client.read_resource("docs://documents")

    async def get_doc_content(self, doc_id: str) -> str:
        return await self.doc_client.read_resource(f"docs://documents/{doc_id}")

    async def get_prompt(
        self, command: str, doc_id: str
    ) -> list[PromptMessage]:
        return await self.doc_client.get_prompt(command, {"doc_id": doc_id})

    async def _extract_resources(self, query: str) -> str:
        mentions = [word[1:] for word in query.split() if word.startswith("@")]

        doc_ids = await self.list_docs_ids()
        mentioned_docs: list[Tuple[str, str]] = []

        for doc_id in doc_ids:
            if doc_id in mentions:
                content = await self.get_doc_content(doc_id)
                mentioned_docs.append((doc_id, content))

        return "".join(
            f'\n<document id="{doc_id}">\n{content}\n</document>\n'
            for doc_id, content in mentioned_docs
        )

    async def _process_command(self, query: str) -> bool:
        if not query.startswith("/"):
            return False

        words = query.split()
        if not words:
            return False

        # Commands require at least '/command <doc_id>'.
        if len(words) < 2:
            return False

        command = words[0].replace("/", "")

        try:
            messages = await self.doc_client.get_prompt(
                command, {"doc_id": words[1]}
            )
        except Exception:
            return False

        self.messages += convert_prompt_messages_to_message_params(messages)
        return True

    async def _process_query(self, query: str):
        if await self._process_command(query):
            return

        added_resources = await self._extract_resources(query)

        prompt = f"""
        The user has a question:
        <query>
        {query}
        </query>

        The following context may be useful in answering their question:
        <context>
        {added_resources}
        </context>

        Note the user's query might contain references to documents like "@report.docx". The "@" is only
        included as a way of mentioning the doc. The actual name of the document would be "report.docx".
        If the document content is included in this prompt, you don't need to use an additional tool to read the document.
        Answer the user's question directly and concisely. Start with the exact information they need. 
        Don't refer to or mention the provided context in any way - just use it to inform your answer.
        """

        self.messages.append({"role": "user", "content": prompt})


def convert_prompt_message_to_message_param(
    prompt_message: "PromptMessage",
) -> dict:
    role = "user" if prompt_message.role == "user" else "assistant"

    content = prompt_message.content

    # Check if content is a dict-like object with a "type" field
    if isinstance(content, dict) or hasattr(content, "__dict__"):
        content_type = (
            content.get("type", None)
            if isinstance(content, dict)
            else getattr(content, "type", None)
        )
        if content_type == "text":
            content_text = (
                content.get("text", "")
                if isinstance(content, dict)
                else getattr(content, "text", "")
            )
            return {"role": role, "content": content_text}

    if isinstance(content, list):
        text_blocks = []
        for item in content:
            # Check if item is a dict-like object with a "type" field
            if isinstance(item, dict) or hasattr(item, "__dict__"):
                item_type = (
                    item.get("type", None)
                    if isinstance(item, dict)
                    else getattr(item, "type", None)
                )
                if item_type == "text":
                    item_text = (
                        item.get("text", "")
                        if isinstance(item, dict)
                        else getattr(item, "text", "")
                    )
                    text_blocks.append({"type": "text", "text": item_text})

        if text_blocks:
            return {"role": role, "content": text_blocks}

    return {"role": role, "content": ""}


def convert_prompt_messages_to_message_params(
    prompt_messages: List[PromptMessage],
) -> List[dict]:
    return [
        convert_prompt_message_to_message_param(msg) for msg in prompt_messages
    ]
