import asyncio
import sys
import os
from dotenv import load_dotenv
from contextlib import AsyncExitStack

from mcp_client import MCPClient
from core.groq import Groq

from core.cli_chat import CliChat
from core.cli import CliApp

load_dotenv()

# Groq Config
groq_model = os.getenv("GROQ_MODEL", "")
groq_api_key = os.getenv("GROQ_API_KEY", "")


assert groq_model, "Error: GROQ_MODEL cannot be empty. Update .env"
assert groq_api_key, (
    "Error: GROQ_API_KEY "
)


async def main():
    groq_service = Groq(model=groq_model)

    server_scripts = sys.argv[1:]
    clients = {}

    command, args = (
        ("uv", ["run", "mcp_server.py"])
        if os.getenv("USE_UV", "0") == "1"
        else ("python", ["mcp_server.py"])
    )

    async with AsyncExitStack() as stack:
        doc_client = await stack.enter_async_context(
            MCPClient(command=command, args=args)
        )
        clients["doc_client"] = doc_client

        for i, server_script in enumerate(server_scripts):
            client_id = f"client_{i}_{server_script}"
            client = await stack.enter_async_context(
                MCPClient(command="uv", args=["run", server_script])
            )
            clients[client_id] = client

        chat = CliChat(
            doc_client=doc_client,
            clients=clients,
            groq_service=groq_service,
        )

        cli = CliApp(chat)
        await cli.initialize()
        await cli.run()




if __name__ == "__main__":
    asyncio.run(main())
