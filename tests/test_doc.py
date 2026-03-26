import pytest
from unittest.mock import MagicMock, patch
from feishu_agent.doc import FeishuDocClient, FeishuDocError
from lark_oapi.api.docx.v1 import (
    CreateDocumentResponse, CreateDocumentResponseBody, Document
)

@pytest.fixture
def doc_client():
    with patch("lark_oapi.Client.builder") as mock_builder:
        # Mock client initialization
        mock_builder.return_value.app_id.return_value.app_secret.return_value.build.return_value = MagicMock()
        with patch("os.getenv", side_effect=lambda k, d=None: "mock_val" if k in ["FEISHU_APP_ID", "FEISHU_APP_SECRET"] else d):
            client = FeishuDocClient(user_access_token="mock_token")
            return client

def test_create_document_success(doc_client):
    mock_resp = MagicMock()
    mock_resp.success.return_value = True
    
    # Mock Document object
    doc_mock = MagicMock()
    doc_mock.document_id = "test_doc_id"
    doc_mock.revision_id = 1
    doc_mock.title = "Test Title"
    
    # Needs to pretend it's JSON serializable easily for the mock
    doc_client._serialize = MagicMock(return_value={"document_id": "test_doc_id", "title": "Test Title"})
    
    doc_client.client.docx.v1.document.create.return_value = mock_resp
    
    result = doc_client.create_document(title="Test Title", folder_token="")
    
    assert result["document_id"] == "test_doc_id"
    assert result["title"] == "Test Title"
    doc_client.client.docx.v1.document.create.assert_called_once()

def test_get_raw_content_success(doc_client):
    mock_resp = MagicMock()
    mock_resp.success.return_value = True
    mock_resp.data.content = "Mock raw text content"
    
    doc_client.client.docx.v1.document.raw_content.return_value = mock_resp
    
    content = doc_client.get_raw_content(document_id="test_doc")
    
    assert content == "Mock raw text content"
    doc_client.client.docx.v1.document.raw_content.assert_called_once()

def test_api_failure(doc_client):
    mock_resp = MagicMock()
    mock_resp.success.return_value = False
    mock_resp.code = 400
    mock_resp.msg = "Bad Request"
    mock_resp.log_id = "12345"
    
    doc_client.client.docx.v1.document.raw_content.return_value = mock_resp
    
    with pytest.raises(FeishuDocError, match="GetRawContent failed: 400"):
        doc_client.get_raw_content(document_id="fail_doc")
