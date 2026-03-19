from mcp.server.fastmcp import FastMCP
from pydantic import Field
from mcp.server.fastmcp.prompts import base
mcp = FastMCP("DocumentMCP", log_level="ERROR")


docs = {
    "deposition.md": "This deposition covers the testimony of Angela Smith, P.E.",
    "report.pdf": "The report details the state of a 20m condenser tower.",
    "financials.docx": "These financials outline the project's budget and expenditures.",
    "outlook.pdf": "This document presents the projected future performance of the system.",
    "plan.md": "The plan outlines the steps for the project's implementation.",
    "spec.txt": "These specifications define the technical requirements for the equipment.",
}


@mcp.tool("read_doc", description="Read the contents of a document")
def read_doc(
    doc_id: str=Field(description="The ID of the document to read")) :
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")
    return docs[doc_id]

@mcp.tool("edit_doc", description="Edit the contents of a document by replacin gstring ")
def edit_doc(
    doc_id: str=Field(description="The ID of the document to edit"),
    old_string: str=Field(description="The string in the document to replace"),
    new_string: str=Field(description="The new content for the document")) :
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")
    docs[doc_id] = docs[doc_id].replace(old_string, new_string)
    return f"Document '{doc_id}' updated successfully."

# TODO: Write a resource to return all doc id's
@mcp.resource(
    "docs://documents",
    mime_type="application/json",#mime_type is like how our output string looks like json but its not actually json so we cant use application/json but we can use it as a hint to the client that its a list of strings
)
def list_docs()-> list[str]:
    return list(docs.keys())

# TODO: Write a resource to return the contents of a particular doc
@mcp.resource(
    "docs://documents/{doc_id}",
    mime_type="text/plain",
)
def get_doc(doc_id: str) -> str:
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")
    return docs[doc_id]
# TODO: Write a prompt to rewrite a doc in markdown format
@mcp.prompt(
    name="format",
    description="Rewrite a document in markdown format",
)
def format_doc(
    doc_id: str=Field(description="The ID of the document to format"),
) -> list[base.Message]:
    prompt = f"""Your goal is to reformat a document to be written with markdown syntax.

Document ID: {doc_id}

Follow these steps:
1) Use the 'read_doc' tool with doc_id='{doc_id}' to fetch the current content.
2) Rewrite the content in markdown with useful structure (headers, bullet points, and tables when appropriate).
3) Use the 'edit_doc' tool with:
   - doc_id='{doc_id}'
   - old_string=<original full content>
   - new_string=<reformatted markdown content>
4) Return a short success summary.
"""
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")

    return [base.UserMessage(prompt)]

    
# TODO: Write a prompt to summarize a doc


if __name__ == "__main__":
    mcp.run(transport="stdio")
