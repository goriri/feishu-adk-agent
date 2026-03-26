import asyncio
import os
from dotenv import load_dotenv

from google.adk.runners import InMemoryRunner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from feishu_agent import feishu_agent

load_dotenv()

async def interactive_chat():
    session_service = InMemorySessionService()
    runner = InMemoryRunner(agent=feishu_agent, app_name="feishu_app", session_service=session_service)
    
    print("Welcome to Feishu Agent! Type 'exit' to quit.")
    print("-" * 50)
    
    session_id = "test_session_1"
    
    while True:
        user_input = input("You: ")
        if user_input.lower() in ("exit", "quit"):
            break
            
        print("Agent (Thinking...):")
        async for event in runner.run_async(
            user_id="default_user",
            session_id=session_id,
            new_message=types.Content(role="user", parts=[types.Part.from_text(text=user_input)])
        ):
            if event.is_final_response():
                print(f"Feishu Agent:\n{event.content.parts[0].text}\n")
            elif event.tool_called:
                print(f"  [Tool called: {event.tool_called.name}]")

if __name__ == "__main__":
    asyncio.run(interactive_chat())
