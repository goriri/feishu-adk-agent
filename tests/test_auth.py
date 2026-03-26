import pytest
from unittest.mock import MagicMock, patch
from feishu_agent.auth import FeishuAuth, FeishuAuthError

@pytest.fixture
def auth():
    return FeishuAuth(app_id="cli_test_app_id", app_secret="test_secret")

def test_generate_auth_url(auth):
    res = auth.generate_auth_url("http://localhost/callback")
    assert "http://localhost/callback" == res["redirect_uri"]
    assert len(res["state"]) > 0
    assert "cli_test_app_id" in res["auth_url"]
    assert res["state"] in res["auth_url"]
    assert "response_type=code" in res["auth_url"]

def test_parse_callback_url_success(auth):
    url = "http://localhost/callback?code=12345&state=valid_state"
    code = auth.parse_callback_url(url, "valid_state")
    assert code == "12345"

def test_parse_callback_url_state_mismatch(auth):
    url = "http://localhost/callback?code=12345&state=invalid_state"
    with pytest.raises(FeishuAuthError, match="State mismatch"):
        auth.parse_callback_url(url, "valid_state")

def test_parse_callback_url_error(auth):
    url = "http://localhost/callback?error=access_denied&error_description=user_rejected"
    with pytest.raises(FeishuAuthError, match="Authorization failed: access_denied - user_rejected"):
        auth.parse_callback_url(url, "state")

def test_parse_callback_url_no_code(auth):
    url = "http://localhost/callback?state=valid_state"
    with pytest.raises(FeishuAuthError, match="Missing code"):
        auth.parse_callback_url(url, "valid_state")

@patch("lark_oapi.Client.builder")
def test_exchange_token(mock_builder):
    mock_client = MagicMock()
    mock_builder.return_value.app_id.return_value.app_secret.return_value.build.return_value = mock_client
    
    mock_response = MagicMock()
    mock_response.success.return_value = True
    mock_response.data.access_token = "u-token-123"
    mock_response.data.refresh_token = "u-refresh-123"
    mock_response.data.expires_in = 7200
    mock_response.data.refresh_expires_in = 2592000
    mock_response.data.token_type = "Bearer"
    
    # We mock the entire `authen.v1.oidc_access_token.create` path
    mock_client.authen.v1.oidc_access_token.create.return_value = mock_response
    
    auth = FeishuAuth("id", "secret")
    # Ensure auth.client is replaced with our mock_client (it's built in __init__)
    auth.client = mock_client
    
    token = auth.exchange_token("my_code")
    assert token["access_token"] == "u-token-123"
    assert token["refresh_token"] == "u-refresh-123"

@patch("lark_oapi.Client.builder")
def test_refresh_access_token(mock_builder):
    mock_client = MagicMock()
    mock_builder.return_value.app_id.return_value.app_secret.return_value.build.return_value = mock_client
    
    mock_response = MagicMock()
    mock_response.success.return_value = True
    mock_response.data.access_token = "u-token-new"
    mock_response.data.refresh_token = "u-refresh-new"
    mock_response.data.expires_in = 7200
    mock_response.data.refresh_expires_in = 2592000
    mock_response.data.token_type = "Bearer"
    
    mock_client.authen.v1.refresh_access_token.create.return_value = mock_response
    
    auth = FeishuAuth("id", "secret")
    auth.client = mock_client
    
    token = auth.refresh_access_token("my_refresh_token")
    assert token["access_token"] == "u-token-new"
    assert token["refresh_token"] == "u-refresh-new"
