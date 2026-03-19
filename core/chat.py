from core.groq import Groq
from mcp_client import MCPClient
from groq.types.chat import ChatCompletion
from core.tools import ToolManager


class Chat:
    def __init__(self, groq_service: Groq, clients: dict[str, MCPClient]):
        self.groq_service: Groq = groq_service
        self.clients: dict[str, MCPClient] = clients
        self.messages: list = []

    async def _process_query(self, query: str):
        self.messages.append({"role": "user", "content": query})

    async def run(
        self,
        query: str,
    ) -> str:
        final_text_response = ""

        await self._process_query(query)

        while True:
            try:
                response = self.groq_service.chat(
                    messages=self.messages,
                    tools=await ToolManager.get_all_tools(self.clients),
                )
            except Exception as exc:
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
