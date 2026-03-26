from google.adk.agents import Agent
from google.adk.tools import AgentTool
from .agents.auth_agent import create_auth_agent
from .agents.doc_agent import create_doc_agent

# Use factory functions to ensure unique instantiation without parent conflicts
auth_agent = create_auth_agent()
doc_agent = create_doc_agent()

feishu_agent = Agent(
    name="feishu_agent",
    model="gemini-3-flash-preview",
    instruction=(
        "You are the Feishu root agent, responsible for all interactions with Feishu. "
        "You have access to two sub-agents packaged as tools: `auth_agent` and `doc_agent`.\n\n"
        "RULES:\n"
        "1. Every time a user requests to operate on Feishu documents, you MUST verify if they are authenticated. "
        "If you do not know if they are authenticated, or if `doc_agent` complains about a missing token, "
        "call `auth_agent` immediately to login or refresh the token.\n"
        "2. To perform actual document interactions (read/write), delegate to `doc_agent`.\n"
        "3. Remember that `auth_agent` will cache the resulting token into `ToolContext.state` in the session, "
        "so `doc_agent` will automatically have access to it."
    ),
    description="The main entry point for feishu commands.",
    tools=[AgentTool(auth_agent), AgentTool(doc_agent)]
)

root_agent = feishu_agent