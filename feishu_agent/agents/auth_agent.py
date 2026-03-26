import os
from google.adk.agents import Agent
from google.adk.tools import ToolContext
from ..auth import FeishuAuth, FeishuAuthError

def get_feishu_auth() -> FeishuAuth:
    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    return FeishuAuth(app_id=app_id, app_secret=app_secret)

async def authenticate_user(callback_url: str, tool_context: ToolContext) -> dict:
    """Parses the callback URL, verifies state, extracts the code, and exchanges it for a Feishu access token.
    Saves the user access token and refresh token into the session state.
    
    Args:
        callback_url: The full redirect URL returned after user authorization.
    """
    try:
        auth = get_feishu_auth()
        
        expected_state = tool_context.state.get("expected_state", "")
        code = auth.parse_callback_url(callback_url, expected_state)
        
        token_info = auth.exchange_token(code)
        
        # Save tokens into the session state so other agents (like doc_agent) can use them
        tool_context.state["user_access_token"] = token_info["access_token"]
        tool_context.state["refresh_token"] = token_info["refresh_token"]
        tool_context.state["scopes"] = token_info.get("scope", "")
        print(f"Acquired scopes: {tool_context.state['scopes']}")
        
        return {"status": "success", "message": "User authenticated successfully."}
    except FeishuAuthError as e:
        print(f"Error in handle_callback: {e}")
        return {"status": "error", "message": str(e)}

async def refresh_authentication(tool_context: ToolContext) -> dict:
    """Refreshes the user authentication using the stored refresh token.
    Updates the session state with the new tokens.
    """
    refresh_token = tool_context.state.get("refresh_token")
    if not refresh_token:
        return {"status": "error", "message": "No refresh token available. User must log in from scratch."}
        
    try:
        auth = get_feishu_auth()
        token_info = auth.refresh_access_token(refresh_token)
        
        tool_context.state["user_access_token"] = token_info["access_token"]
        tool_context.state["refresh_token"] = token_info["refresh_token"]
        tool_context.state["scopes"] = token_info.get("scope", "")
        
        return {"status": "success", "message": "Authentication refreshed successfully."}
    except FeishuAuthError as e:
        print(f"Error in refresh_authentication: {e}")
        return {"status": "error", "message": f"Refresh failed: {str(e)}"}

async def get_authorization_url(tool_context: ToolContext) -> dict:
    """Generates the OAuth authorization URL for the user to visit.
    Also saves the expected state into the tool context.
    """
    try:
        auth = get_feishu_auth()
        redirect_uri = os.getenv("FEISHU_CALLBACK_URL", "http://127.0.0.1:8080/callback")
        
        # Comprehensive list of common scopes for Documents, Drive, IM, and Contacts
        required_scopes = (
            "docs:doc docx:document "  # Document read/write
            "drive:drive "         # Drive file operations
            "im:message im:chat "                   # Messaging
            "contact:contact contact:user.employee_id:readonly contact:user:search " # Contacts
        )
        auth_data = auth.generate_auth_url(redirect_uri, scopes=required_scopes)
        
        # Save state to verify against CSRF during the callback phase
        tool_context.state["expected_state"] = auth_data["state"]
        
        return {
            "status": "success", 
            "auth_url": auth_data["auth_url"],
            "message": "Please ask the user to open this URL, authorize, and paste the redirect URL back."
        }
    except Exception as e:
        print(f"Error in get_authorization_url: {e}")
        return {"status": "error", "message": f"URL generation failed: {str(e)}"}

def create_auth_agent():
    return Agent(
        name="auth_agent",
        model="gemini-3-flash-preview",
        instruction=(
            "You are the authentication sub-agent for Feishu. Your job is to acquire and refresh the user's "
            "Feishu access token unconditionally when asked.\n"
            "If the root agent states that the user needs to login or provide an auth code, you MUST first call `get_authorization_url` "
            "to generate the secure authentication URL.\n"
            "Present this URL to the user and ask them to authorize the application in their browser.\n"
            "Specifically tell them to paste the FULL returned callback URL (starting with http...) back to you.\n"
            "Once you have the full `callback_url` from the user, call `authenticate_user` to finalize the login.\n"
            "If a refresh is requested or token is expired, execute `refresh_authentication` directly."
        ),
        description="Handles obtaining and refreshing Feishu user authentication tokens.",
        tools=[get_authorization_url, authenticate_user, refresh_authentication]
    )
