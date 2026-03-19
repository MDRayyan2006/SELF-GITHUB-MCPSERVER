import json
from typing import Optional, List
from mcp.types import CallToolResult, TextContent
from mcp_client import MCPClient


class ToolManager:
    @classmethod
    async def get_all_tools(cls, clients: dict[str, MCPClient]) -> list[dict]:
        """Gets all tools from the provided clients in Groq-compatible format."""
        tools = []
        for client in clients.values():
            tool_models = await client.list_tools()
            tools += [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.inputSchema,
                    }
                }
                for t in tool_models
            ]
        return tools

    @classmethod
    async def _find_client_with_tool(
        cls, clients: list[MCPClient], tool_name: str
    ) -> Optional[MCPClient]:
        """Finds the first client that has the specified tool."""
        for client in clients:
            tools = await client.list_tools()
            tool = next((t for t in tools if t.name == tool_name), None)
            if tool:
                return client
        return None

    @classmethod
    def _build_tool_message(
        cls,
        tool_call_id: str,
        text: str,
    ) -> dict:
        """Builds a Groq/OpenAI-compatible tool message."""
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": text,
        }

    @classmethod
    async def execute_tool_requests(
        cls, clients: dict[str, MCPClient], message: any
    ) -> List[dict]:
        """Executes tool requests and returns Groq-compatible tool messages."""
        # Handle Groq's ChatCompletion response format
        tool_requests = []
        
        # Try to get tool calls from Groq response format
        if hasattr(message, "choices") and message.choices:
            choice = message.choices[0]
            if hasattr(choice, "message") and hasattr(choice.message, "tool_calls"):
                tool_requests = choice.message.tool_calls or []
        
        # Fall back to Claude-style message.content format
        if not tool_requests and hasattr(message, "content"):
            tool_requests = [
                block for block in message.content if block.type == "tool_use"
            ]
        
        tool_result_messages: list[dict] = []
        
        for tool_request in tool_requests:
            # Handle both Groq's ToolCall and Claude's tool_use formats
            if hasattr(tool_request, "id"):
                tool_use_id = tool_request.id
                tool_name = tool_request.function.name if hasattr(tool_request, "function") else tool_request.name
                tool_input = tool_request.function.arguments if hasattr(tool_request, "function") else tool_request.input
                
                # Parse tool input if it's a string (Groq returns JSON string)
                if isinstance(tool_input, str):
                    import json
                    try:
                        tool_input = json.loads(tool_input)
                    except:
                        pass
            else:
                continue

            client = await cls._find_client_with_tool(
                list(clients.values()), tool_name
            )

            if not client:
                tool_result_message = cls._build_tool_message(
                    tool_use_id,
                    json.dumps({"error": "Could not find that tool"}),
                )
                tool_result_messages.append(tool_result_message)
                continue

            try:
                tool_output: CallToolResult | None = await client.call_tool(
                    tool_name, tool_input
                )
                items = []
                if tool_output:
                    items = tool_output.content
                content_list = [
                    item.text for item in items if isinstance(item, TextContent)
                ]
                content_json = json.dumps(content_list)
                tool_result_message = cls._build_tool_message(
                    tool_use_id,
                    content_json,
                )
            except Exception as e:
                error_message = f"Error executing tool '{tool_name}': {e}"
                print(error_message)
                tool_result_message = cls._build_tool_message(
                    tool_use_id,
                    json.dumps({"error": error_message}),
                )

            tool_result_messages.append(tool_result_message)
        return tool_result_messages

    @classmethod
    async def call_tool_by_name(
        cls, clients: dict[str, MCPClient], tool_name: str, tool_input: dict
    ) -> str:
        """Call a tool directly and return combined text output."""
        client = await cls._find_client_with_tool(
            list(clients.values()), tool_name
        )
        if not client:
            raise ValueError(f"Tool '{tool_name}' is not available")

        tool_output = await client.call_tool(tool_name, tool_input)
        if not tool_output or not tool_output.content:
            return ""

        text_parts = [
            item.text for item in tool_output.content if isinstance(item, TextContent)
        ]
        return "\n".join(text_parts).strip()
