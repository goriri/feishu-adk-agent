from google.adk.agents import Agent
from google.adk.tools import ToolContext
from google.genai import types
from ..doc import FeishuDocClient, FeishuDocError
import json
import os
import re

def _get_client(tool_context: ToolContext) -> FeishuDocClient:
    token = tool_context.state.get("user_access_token")
    if not token:
        raise ValueError("Missing user_access_token. Please authenticate first.")
    return FeishuDocClient(user_access_token=token)

def _handle_tool_error(func_name: str, e: Exception, tool_context: ToolContext) -> dict:
    error_msg = str(e)
    print(f"Error in {func_name}: {error_msg}")
    
    current_scopes = tool_context.state.get("scopes", "")
    
    # Heuristic for permission errors
    if "99991672" in error_msg or "99991679" in error_msg or "Permission denied" in error_msg or "Forbidden" in error_msg or "scope" in error_msg.lower():
        matches = re.findall(r'[a-zA-Z0-9_\-:]+:[a-zA-Z0-9_\-:]+', error_msg)
        if matches:
            print(f"Detected missing scope(s) from error: {matches}")
            
            current_scopes_list = current_scopes.split() if current_scopes else []
            new_scopes = set(current_scopes_list) | set(matches)
            new_scopes_str = " ".join(new_scopes)
            
            try:
                from ..auth import get_feishu_auth
                auth = get_feishu_auth()
                redirect_uri = os.getenv("FEISHU_CALLBACK_URL", "http://127.0.0.1:8080/callback")
                auth_data = auth.generate_auth_url(redirect_uri, scopes=new_scopes_str)
                
                tool_context.state["expected_state"] = auth_data["state"]
                
                return {
                    "status": "error",
                    "message": f"Permission Error in {func_name}. Missing scope(s): {', '.join(matches)}. Please click this new URL to re-authorize with the expanded permissions: {auth_data['auth_url']}"
                }
            except Exception as auth_ex:
                print(f"Failed to generate re-auth URL: {auth_ex}")
                return {
                    "status": "error",
                    "message": f"Permission Error in {func_name}. Missing scope(s): {', '.join(matches)}. Your current scopes: {current_scopes or 'None'}"
                }
        else:
            return {
                "status": "error",
                "message": f"Permission Error in {func_name}. Please check if you have the required scope. Your current scopes: {current_scopes or 'None'}"
            }
            
    return {"status": "error", "message": error_msg}

async def create_document(title: str, folder_token: str, tool_context: ToolContext) -> dict:
    """Creates a new Feishu document.
    
    Args:
        title: The title of the new document.
        folder_token: The token of the folder to create the document in. Leave empty if no specific folder.
    """
    try:
        client = _get_client(tool_context)
        return client.create_document(title, folder_token)
    except Exception as e:
        return _handle_tool_error("create_document", e, tool_context)

async def search_documents_by_keyword(
    search_key: str,
    tool_context: ToolContext,
    search_type: str = "both",
    count: int = 10,
    offset: int = 0,
    wiki_page_token: str = ""
) -> dict:
    """
    Searches documents or knowledge base (wiki) nodes matching the search_key.
    
    Args:
        search_key: The keyword to search for.
        search_type: 'document' to search drive documents, 'wiki' for knowledge base, or 'both'. Defaults to 'both'.
        count: The number of results to fetch per page.
        offset: Paging offset for document searches. Provided in the 'paginationGuide' of previous results.
        wiki_page_token: Paging token for wiki searches. Provided in the 'paginationGuide' of previous results.
    """
    try:
        client = _get_client(tool_context)
        return {"status": "success", "results": client.search_document(search_key, search_type, count, offset, wiki_page_token)}
    except Exception as e:
        return _handle_tool_error("search_documents_by_keyword", e, tool_context)

async def get_document_image(media_id: str, tool_context: ToolContext) -> dict:
    """
    Downloads a Feishu Document image by media_id and saves it to Artifact Storage.
    Use this tool when you encounter an image block in a document's block structure to read/understand the picture.
    
    Args:
        media_id: The `token` or `media_id` of the image block.
    """
    try:
        client = _get_client(tool_context)
        image_bytes = client.get_image_resource(media_id)
        
        filename = f"{media_id}.png"
        try:
            # Try from_bytes first
            artifact_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")
        except AttributeError:
            # Fallback to standard constructor
            artifact_part = types.Part(inline_data=types.Blob(data=image_bytes, mime_type="image/png"))
            
        await tool_context.save_artifact(filename, artifact_part)
        return {"status": "success", "message": f"Image saved to Artifact Storage as '{filename}'"}
    except Exception as e:
        return _handle_tool_error("get_document_image", e, tool_context)

async def get_document_raw_content(document_id: str, tool_context: ToolContext) -> dict:
    """Reads the raw string content of a Feishu document. Useful for quick parsing when block details aren't needed.
    
    Args:
        document_id: The ID of the document to read.
    """
    try:
        client = _get_client(tool_context)
        content = client.get_raw_content(document_id)
        return {"status": "success", "content": content}
    except Exception as e:
        return _handle_tool_error("get_document_raw_content", e, tool_context)

async def list_document_blocks(document_id: str, tool_context: ToolContext) -> dict:
    """Lists all block structures within a Feishu document. Blocks contain the rich formatting structure (headings, tables, etc.).
    
    Args:
        document_id: The ID of the document to inspect.
    """
    try:
        client = _get_client(tool_context)
        blocks = client.get_all_blocks(document_id)
        return {"status": "success", "blocks": blocks}
    except Exception as e:
        return _handle_tool_error("list_document_blocks", e, tool_context)

async def create_document_blocks(document_id: str, block_id: str, children_json_string: str, index: int, tool_context: ToolContext) -> dict:
    """Creates new blocks inside an existing block (or inside the root document block).
    
    Args:
        document_id: The ID of the document.
        block_id: The parent block ID where new children will be inserted.
        children_json_string: A raw JSON string containing a list of block definition dicts structured to the Feishu OpenAPI schema (e.g. [{"block_type": 2, "text": {"elements":...}}]).
        index: The zero-based index for insertion. Use -1 to append at the end.
    """
    try:
        client = _get_client(tool_context)
        children_json = json.loads(children_json_string)
        created = client.create_blocks(document_id, block_id, children_json, index)
        return {"status": "success", "created_blocks": created}
    except Exception as e:
        return _handle_tool_error("create_document_blocks", e, tool_context)

async def update_document_block(document_id: str, block_id: str, update_content_json_string: str, tool_context: ToolContext) -> dict:
    """Updates an existing block.
    
    Args:
        document_id: The ID of the document.
        block_id: The ID of the block to update.
        update_content_json_string: A JSON string containing the payload properties for UpdateBlockRequest (e.g., {"update_text_elements": {...}}).
    """
    try:
        client = _get_client(tool_context)
        payload = json.loads(update_content_json_string)
        client.update_block(document_id, block_id, payload)
        return {"status": "success", "message": "Block updated successfully."}
    except Exception as e:
        return _handle_tool_error("update_document_block", e, tool_context)

async def delete_document_blocks(document_id: str, block_id: str, start_index: int, end_index: int, tool_context: ToolContext) -> dict:
    """Deletes child blocks within a given parent block, from start_index (inclusive) to end_index (exclusive).
    
    Args:
        document_id: The ID of the document.
        block_id: The parent block ID.
        start_index: Start index to delete from.
        end_index: End index to delete to (exclusive).
    """
    try:
        client = _get_client(tool_context)
        client.delete_blocks(document_id, block_id, start_index, end_index)
        return {"status": "success", "message": "Blocks deleted successfully."}
    except Exception as e:
        return _handle_tool_error("delete_document_blocks", e, tool_context)

def create_doc_agent():
    return Agent(
        name="doc_agent",
        model="gemini-3-flash-preview",
        instruction=(
            "You are the Feishu document operations sub-agent. You can search, read, create, update, and delete Feishu documents and blocks.\n"
            "All document reading and modifying tools (such as `get_document_raw_content` and `list_document_blocks`) transparently support Wiki tokens (e.g., `wik...`), so you do not need to call a separate tool to resolve Wiki nodes to Document IDs.\n"
            "If any tool returns an error stating 'Missing user_access_token. Please authenticate first.', you MUST inform the root "
            "agent immediately that the user needs to authenticate so it can dispatch to the auth_agent.\n"
            "When creating or updating blocks, construct standard valid JSON formats corresponding to the Feishu OpenAPI `Block` datatypes."
        ),
        description="Handles searching, reading, creating, and modifying Feishu documents via blocks and raw text.",
        tools=[
            search_documents_by_keyword,
            get_document_image,
            create_document, 
            get_document_raw_content, 
            list_document_blocks,
            create_document_blocks,
            update_document_block,
            delete_document_blocks
        ]
    )
