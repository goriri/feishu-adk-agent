import os
import sys
import webbrowser
from dotenv import load_dotenv

# Add parent directory to path so we can import src
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from feishu_agent.auth import FeishuAuth, FeishuAuthError

STATE_FILE = ".auth_state"

def main():
    # Load environment variables
    load_dotenv()
    
    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    redirect_uri = os.getenv("FEISHU_CALLBACK_URL", "http://127.0.0.1:8080/callback")
    
    if not app_id or not app_secret:
        print("Error: Missing FEISHU_APP_ID or FEISHU_APP_SECRET in .env file.")
        sys.exit(1)
        
    auth = FeishuAuth(app_id=app_id, app_secret=app_secret)
    
    # Check if a URL was passed as an argument (Two-step execution)
    if len(sys.argv) > 1:
        raw_url = sys.argv[1]
        print(f"Using provided callback URL: {raw_url}")
        
        expected_state = ""
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, "r") as f:
                expected_state = f.read().strip()
                
        if not expected_state:
            print("Warning: Could not find saved state in .auth_state file. State verification will likely fail.")
            
        _process_callback(auth, raw_url, expected_state)
        # Clean up state file
        if os.path.exists(STATE_FILE):
            os.remove(STATE_FILE)
        sys.exit(0)
    
    # Interactive / Step 1: Generate URL
    print("Generating Auth URL...")
    auth_data = auth.generate_auth_url(redirect_uri)
    auth_url = auth_data["auth_url"]
    expected_state = auth_data["state"]
    
    # Save state to file for potential two-step execution
    with open(STATE_FILE, "w") as f:
        f.write(expected_state)
    
    print(f"\nAuthorization URL:\n{auth_url}\n")
    print("Opening default browser for authorization...")
    
    # Open default browser profile
    webbrowser.open(auth_url)
    
    print("\nPlease log in, authorize the application, and wait for the redirect.")
    print("If you get a 'Site can't be reached' or an empty callback page, that's expected.")
    print("Copy the entire URL from your browser's address bar and paste it below:")
    print("(Or if your environment does not support input, run: python tests/e2e_auth_test.py \"YOUR_COPIED_URL\")\n")
    
    raw_url = ""
    if sys.stdin.isatty():
        try:
            raw_url = input("> ").strip()
        except EOFError:
            pass
    
    if not raw_url:
        print("No URL provided interactively. Please run this script again with the URL as an argument:")
        print("  python tests/e2e_auth_test.py \"<callback_url>\"")
        sys.exit(1)
        
    _process_callback(auth, raw_url, expected_state)
    
    # Clean up state file
    if os.path.exists(STATE_FILE):
        os.remove(STATE_FILE)

def _process_callback(auth, raw_url, expected_state):
    print("\nParsing callback URL...")
    try:
        code = auth.parse_callback_url(raw_url, expected_state)
        print(f"Successfully extracted code: {code}")
    except FeishuAuthError as e:
        print(f"Failed to parse callback: {e}")
        sys.exit(1)
        
    print("\nExchanging code for user token...")
    try:
        token_info = auth.exchange_token(code)
        
        print("\n--- Token Exchange Success ---")
        print(f"Access Token: {token_info['access_token'][:10]}... (truncated)")
        print(f"Refresh Token: {token_info['refresh_token'][:10]}... (truncated)")
        print(f"Expires In: {token_info['expires_in']} seconds")
        print("------------------------------")
    except FeishuAuthError as e:
        print(f"Token exchange failed: {e}")
        sys.exit(1)
        
    print("\nVerifying Refresh Token functionality...")
    refresh_token = token_info['refresh_token']
    
    try:
        new_token_info = auth.refresh_access_token(refresh_token)
        print("\n--- Token Refresh Success ---")
        print(f"New Access Token: {new_token_info['access_token'][:10]}... (truncated)")
        print(f"New Refresh Token: {new_token_info['refresh_token'][:10]}... (truncated)")
        print(f"Expires In: {new_token_info['expires_in']} seconds")
        print("-----------------------------")
    except FeishuAuthError as e:
        print(f"Token refresh failed: {e}")
        sys.exit(1)
        
    print("\nE2E Test Completed Successfully!")

if __name__ == "__main__":
    main()
