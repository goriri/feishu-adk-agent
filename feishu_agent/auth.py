import urllib.parse
import secrets
import logging


import lark_oapi as lark
from lark_oapi.api.authen.v1 import CreateOidcAccessTokenRequest, CreateOidcAccessTokenRequestBody
from lark_oapi.api.authen.v1 import CreateRefreshAccessTokenRequest, CreateRefreshAccessTokenRequestBody

logger = logging.getLogger(__name__)

class FeishuAuthError(Exception):
    """Exception raised for errors in the Feishu authentication process."""
    pass

class FeishuAuth:
    def __init__(self, app_id: str, app_secret: str, base_url: str = "https://open.feishu.cn"):
        self.app_id = app_id
        self.app_secret = app_secret
        self.base_url = base_url
        self.client = lark.Client.builder().app_id(app_id).app_secret(app_secret).build()
        self.auth_endpoint = f"{self.base_url}/open-apis/authen/v1/authorize"

    def generate_auth_url(self, redirect_uri: str, scopes: str = "") -> dict:
        """
        Generates the OAuth authorization URL.
        Returns a dict containing: auth_url, state, redirect_uri
        """
        state = secrets.token_hex(16)
        
        params = {
            "client_id": self.app_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state
        }
        if scopes:
            params["scope"] = scopes

        query_string = urllib.parse.urlencode(params)
        auth_url = f"{self.auth_endpoint}?{query_string}"
        
        return {
            "auth_url": auth_url,
            "state": state,
            "redirect_uri": redirect_uri
        }

    def parse_callback_url(self, raw_url: str, expected_state: str) -> str:
        """
        Parses the callback URL, verifies state, and extracts the code.
        """
        parsed_url = urllib.parse.urlparse(raw_url)
        params = urllib.parse.parse_qs(parsed_url.query)
        
        if 'error' in params:
            error_desc = params.get('error_description', [''])[0]
            raise FeishuAuthError(f"Authorization failed: {params['error'][0]} - {error_desc}")
            
        got_state = params.get('state', [''])[0]
        if got_state != expected_state:
            raise FeishuAuthError("State mismatch: Possible CSRF attack or invalid callback URL.")
            
        code = params.get('code', [''])[0]
        if not code:
            raise FeishuAuthError("Missing code in callback URL.")
            
        return code

    def exchange_token(self, code: str) -> dict:
        """
        Exchanges the authorization code for a user access token using API V1 OIDC endpoint.
        """
        request: CreateOidcAccessTokenRequest = CreateOidcAccessTokenRequest.builder() \
            .request_body(CreateOidcAccessTokenRequestBody.builder()
                .grant_type("authorization_code")
                .code(code)
                .build()) \
            .build()
            
        response = self.client.authen.v1.oidc_access_token.create(request)
        
        if not response.success():
            raise FeishuAuthError(f"Failed to exchange token: {response.code}, {response.msg}, {response.log_id}")
            
        return {
            "access_token": response.data.access_token,
            "refresh_token": response.data.refresh_token,
            "expires_in": response.data.expires_in,
            "refresh_expires_in": response.data.refresh_expires_in,
            "token_type": response.data.token_type,
            "scope": getattr(response.data, "scope", getattr(response.data, "scopes", "")),
        }

    def refresh_access_token(self, refresh_token: str) -> dict:
        """
        Refreshes a user access token using the refresh_token using API V1 refresh endpoint.
        """
        request: CreateRefreshAccessTokenRequest = CreateRefreshAccessTokenRequest.builder() \
            .request_body(CreateRefreshAccessTokenRequestBody.builder()
                .grant_type("refresh_token")
                .refresh_token(refresh_token)
                .build()) \
            .build()

        response = self.client.authen.v1.refresh_access_token.create(request)
        
        if not response.success():
            raise FeishuAuthError(f"Failed to refresh token: {response.code}, {response.msg}, {response.log_id}")

        return {
            "access_token": response.data.access_token,
            "refresh_token": response.data.refresh_token,
            "expires_in": response.data.expires_in,
            "refresh_expires_in": response.data.refresh_expires_in,
            "token_type": response.data.token_type,
            "scope": getattr(response.data, "scope", getattr(response.data, "scopes", "")),
        }
