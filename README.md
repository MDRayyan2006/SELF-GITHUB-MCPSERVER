# DEMO OF GITHUB SERVER 


<img width="1169" height="425" alt="image" src="https://github.com/user-attachments/assets/ea49086e-258d-416e-b46c-8acb212cdf0c" />
<img width="1126" height="670" alt="image" src="https://github.com/user-attachments/assets/bbc52062-fe33-413e-a729-2c21cc24c960" />




# MCP Chat

MCP Chat is a command-line interface application that enables interactive chat capabilities with AI models through the Groq API. The application supports document retrieval, command-based prompts, and extensible tool integrations via the MCP (Model Control Protocol) architecture.

## Prerequisites

- Python 3.9+
- Groq API Key

## Setup

### Step 1: Configure the environment variables

1. Create or edit the `.env` file in the project root and verify that the following variables are set correctly:

```
GROQ_MODEL="mixtral-8x7b-32768"  # Or another Groq-supported model
GROQ_API_KEY=""  # Enter your Groq API secret key
GITHUB_TOKEN=""  # Optional: GitHub personal access token for GitHub MCP server
```

### Step 2: Install dependencies

#### Option 1: Setup with uv (Recommended)

[uv](https://github.com/astral-sh/uv) is a fast Python package installer and resolver.

1. Install uv, if not already installed:

```bash
pip install uv
```

2. Create and activate a virtual environment:

```bash
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. Install dependencies:

```bash
uv pip install -e .
```

4. Run the project

```bash
uv run main.py
```

If GITHUB_TOKEN is set in .env, GitHub MCP tools are auto-enabled.

#### Option 2: Setup without uv

1. Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install groq python-dotenv prompt-toolkit "mcp[cli]==1.8.0"
```

3. Run the project

```bash
python main.py
```

If GITHUB_TOKEN is set in .env, GitHub MCP tools are auto-enabled.

## Usage

### Basic Interaction

Simply type your message and press Enter to chat with the model.

### Document Retrieval

Use the @ symbol followed by a document ID to include document content in your query:

```
> Tell me about @deposition.md
```

### Commands

Use the / prefix to execute commands defined in the MCP server:

```
> /summarize deposition.md
```

Commands will auto-complete when you press Tab.

### GitHub Q&A

If GITHUB_TOKEN is configured, ask questions like:

```text
> List my repositories on GitHub
> Show open issues in owner/repo
> Get details for issue 123 in owner/repo
```

## Tool Reference

This app uses MCP tools from two servers:

1. Document MCP server from `mcp_server.py`
2. GitHub MCP server from `github_mcp_server.py`

### Document MCP Tools

1. `read_doc`
- Input:
	- `doc_id`: document id (for example, `plan.md`)
- Behavior:
	- Returns the current document text from the in-memory `docs` store.

2. `edit_doc`
- Input:
	- `doc_id`: document id
	- `old_string`: text to replace
	- `new_string`: replacement text
- Behavior:
	- Replaces `old_string` with `new_string` in the target doc and returns a success message.

### Document MCP Resources

1. `docs://documents`
- Returns a JSON array of document ids.

2. `docs://documents/{doc_id}`
- Returns plain-text content of one document.

### Document MCP Prompts

1. `format`
- Input:
	- `doc_id`
- Behavior:
	- Provides a formatting prompt workflow for markdown conversion.
- Note:
	- The app also has a built-in deterministic `/format <doc_id>` command path in `core/cli_chat.py`.

### GitHub MCP Tools

1. `github_get_authenticated_user`
- Input: none
- Behavior:
	- Returns profile info for the account linked to GITHUB_TOKEN.

2. `github_list_user_repos`
- Input:
	- `username` (empty uses authenticated user)
	- `per_page` (1-100)
	- `page` (>=1)
- Behavior:
	- Returns repositories for the user with pagination support.

3. `github_get_repo`
- Input:
	- `owner`
	- `repo`
- Behavior:
	- Returns repository metadata.

4. `github_list_repo_issues`
- Input:
	- `owner`
	- `repo`
	- `state` (`open`, `closed`, `all`)
	- `per_page`
- Behavior:
	- Returns issues for the repository.

5. `github_get_issue`
- Input:
	- `owner`
	- `repo`
	- `issue_number`
- Behavior:
	- Returns details for one issue.

6. `github_search_repositories`
- Input:
	- `query`
	- `per_page`
- Behavior:
	- Returns repository search results.

7. `github_create_repo`
- Input:
	- `name`
	- `description`
	- `private`
	- `auto_init`
- Behavior:
	- Creates a new repository for the authenticated user.

8. `github_read_repo_readme`
- Input:
	- `owner`
	- `repo`
- Behavior:
	- Reads README from GitHub, decodes base64 content, and returns metadata plus README text.

## How Tool Calls Work In This App

1. User enters a prompt in CLI (`core/cli.py`).
2. Chat engine (`core/chat.py`) builds message history and available tool schemas from all connected MCP clients.
3. Groq model receives messages plus tool definitions.
4. If model requests tools:
- The app executes tools through MCP clients (`core/tools.py`).
- Tool results are appended as tool-role messages.
- Model is called again with tool output.
5. Final text response is printed.

### Deterministic GitHub Fallbacks

For reliability, common GitHub intents have deterministic fallback logic in `core/chat.py`:

1. Listing repo names.
2. Getting repo details (about/open repo queries).
3. Reading and summarizing README content.

This prevents hallucinations and handles model tool-call failures.

## Development

### Adding New Documents

Edit the `mcp_server.py` file to add new documents to the `docs` dictionary.

### Implementing MCP Features

To fully implement the MCP features:

1. Complete the TODOs in `mcp_server.py`
2. Implement the missing functionality in `mcp_client.py`

### Linting and Typing Check

There are no lint or type checks implemented.
