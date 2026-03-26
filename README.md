# Feishu ADK Agent

This project is a modular Feishu (Lark) Assistant Agent built on top of the [Google Agent Development Kit (ADK)](https://google.github.io/adk-docs/). It heavily utilizes Google's Gemini models (e.g., `gemini-3-flash-preview`) to orchestrate Feishu OpenAPI capabilities.

## 🚀 Features

- **Multi-Agent Architecture**: Uses an orchestrating `feishu_agent` that delegates specialized tasks to sub-agents.
- **Feishu OAuth2 Support (`auth_agent`)**: Seamlessly handles Feishu user OAuth2 authentication, URL callback parsing, and token storage directly in the ADK Session context. 
- **Document Operations (`doc_agent`)**: Supports reading, searching, creating, and modifying Feishu rich-text documents and blocks via `lark_oapi`.

## 📋 Prerequisites

1. **Python 3.10+** (Python 3.13 is recommended for the best experience).
2. **Google Cloud Project** with Vertex AI APIs enabled and billing turned on.
3. **Feishu Developer App**:
   - Create an app at [Feishu Open Platform](https://open.feishu.cn/app).
   - Ensure the app has the following permissions enabled:
     - `drive:drive` (View, comment, edit, manage all files in Drive)
     - `search:docs:read` (Search Docs)
   - Add your redirect URL (`http://localhost...` or your valid callback endpoint) to the Feishu App's Security Settings.

## 💻 Local Development

1. **Set up the virtual environment:**
   ```bash
   python3.13 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure Environment Variables:**
   Create a `.env` file in the root directory and add your Feishu credentials:
   ```env
   FEISHU_APP_ID=cli_axxxxxxxxxx
   FEISHU_APP_SECRET=xxxxxxxxxxxxxxxxxxx
   FEISHU_CALLBACK_URL=http://localhost:8080/callback
   ```

3. **Authenticate with Google Cloud:**
   ```bash
   gcloud auth application-default login
   ```

4. **Run the ADK Web UI locally:**
   ```bash
   adk web
   ```
   *Open `http://localhost:8000` in your browser to interact with the agent UI.*

---

## ☁️ Deploying to Google Agent Engine

[Agent Engine](https://cloud.google.com/vertex-ai/docs/agent-engine) is a fully managed service native to Vertex AI specifically designed for running Python ADK Agents. It automatically scales based on traffic and securely manages session states.

Because this project relies on ADK, deploying to Agent Engine is extremely straightforward and doesn't require a Dockerfile.

### Deployment Steps:

1. **Verify your ADK CLI installation**:
   Ensure you are in your activated `venv` and `google-adk` is installed.

2. **Run the deployment command**:
   Use the ADK CLI to deploy the agent directly to Agent Engine. Make sure you execute this from the project root (where `.env` and `requirements.txt` are located).
   ```bash
   PROJECT_ID=my-project-id
   LOCATION_ID=us-central1

   adk deploy agent_engine \
         --project=$PROJECT_ID \
         --region=$LOCATION_ID \
         --display_name="Feishu Agent v1" \
         --env_file=.env \
         --requirements_file=requirements.txt \
         --trace_to_cloud \
         --otel_to_cloud \
         feishu_agent
   ```
   *(Be sure to replace `my-project-id` with your actual GCP Project ID).*

   > **Note on Telemetry**: The `--trace_to_cloud` and `--otel_to_cloud` flags enable Google Cloud Trace and OpenTelemetry metrics natively within Vertex AI, giving you immediate observability into sub-agent routing and LLM latencies.

3. **Provide Secrets to the Environment (Optional but Recommended)**:
   For production, it is recommended to store your `FEISHU_APP_ID` and `FEISHU_APP_SECRET` in **Google Cloud Secret Manager** instead of passing them as plain text. Wait until the deployment completes, and link your secrets to the runtime identity, or supply them during the deploy command.

4. **Test the Deployed Agent**:
   Once the deployment successfully completes, it will output your **Remote Agent Engine ID**. You can test the deployed agent using the ADK SDK:
   
   ```python
   import vertexai
   
   client = vertexai.Client(project="YOUR_GOOGLE_CLOUD_PROJECT_ID", location="us-central1")
   agent_engine = client.agent_engines.get(name="YOUR_REMOTE_AGENT_ENGINE_ID")
   
   # Query the deployed Feishu agent
   async for event in agent_engine.async_stream_query(
       message="帮我创建一个标题为 'Q3 计划' 的飞书文档", 
       user_id="test_user"
   ):
       print(event)
   ```

### Note on Authentication Flow in Production
When testing via the frontend, the `auth_agent` will provide you with a Feishu Authorization URL. Ensure that the redirect URL registered in your Feishu App matches the hostname or UI you are interacting from, otherwise Feishu will block the OAuth handshake.
