import os
import json
import base64
import logging
import lark_oapi as lark
from lark_oapi.core.json import JSON
from lark_oapi.api.docx.v1 import (
    CreateDocumentRequest, CreateDocumentRequestBody,
    GetDocumentRequest,
    RawContentDocumentRequest,
    ListDocumentBlockRequest,
    GetDocumentBlockRequest,
    CreateDocumentBlockChildrenRequest, CreateDocumentBlockChildrenRequestBody,
    PatchDocumentBlockRequest, UpdateBlockRequest,
    BatchDeleteDocumentBlockChildrenRequest, BatchDeleteDocumentBlockChildrenRequestBody,
    GetDocumentBlockChildrenRequest,
    Block
)

logger = logging.getLogger(__name__)

class FeishuDocError(Exception):
    """Exception raised for errors in the Feishu document process."""
    pass

class FeishuDocClient:
    def __init__(self, user_access_token: str):
        self.user_access_token = user_access_token
        app_id = os.getenv("FEISHU_APP_ID")
        app_secret = os.getenv("FEISHU_APP_SECRET")
        if not app_id or not app_secret:
            raise FeishuDocError("FEISHU_APP_ID and FEISHU_APP_SECRET must be set in environment variables.")
        self.client = lark.Client.builder().app_id(app_id).app_secret(app_secret).build()
        
    def _opt(self):
        """Builds request options to use the user access token."""
        return lark.RequestOption.builder().user_access_token(self.user_access_token).build()

    def _serialize(self, obj) -> dict:
        """Helper to serialize lark_oapi models into plain Python dictionaries."""
        if not obj:
            return {}
        try:
            return json.loads(JSON.marshal(obj))
        except Exception:
            # Fallback for simple structures
            return getattr(obj, "__dict__", str(obj))

    def _resolve_to_doc_id(self, document_id: str) -> str:
        """Converts a wiki token into a real document obj_token if it is a wiki node."""
        if document_id.startswith("wik") or "/wiki/" in document_id:
            token = document_id
            if "/wiki/" in document_id:
                token = document_id.split("/wiki/")[-1].split("?")[0].strip("/")
            
            req = lark.BaseRequest.builder() \
                .http_method(lark.HttpMethod.GET) \
                .uri(f"/open-apis/wiki/v2/spaces/get_node?token={token}") \
                .token_types({lark.AccessTokenType.USER}) \
                .build()
                
            resp = self.client.request(req, self._opt())
            if not resp.success():
                raise FeishuDocError(f"WikiResolve failed for token {token}: {resp.code}, {resp.msg}, log_id: {getattr(resp, 'log_id', '')}")
                
            raw_json = json.loads(resp.raw.content.decode("utf-8"))
            node = raw_json.get("data", {}).get("node", {})
            obj_token = node.get("obj_token")
            if not obj_token:
                raise FeishuDocError(f"Could not extract obj_token from wiki node response for {token}.")
            return obj_token
            
        return document_id

    def _search_wiki_nodes(self, query: str, page_size: int = 20, page_token: str = "") -> dict:
        """Helper to search knowledge base (wiki) nodes."""
        uri = f"/open-apis/wiki/v1/nodes/search?page_size={page_size}"
        if page_token:
            uri += f"&page_token={page_token}"
            
        req = lark.BaseRequest.builder() \
            .http_method(lark.HttpMethod.POST) \
            .uri(uri) \
            .token_types({lark.AccessTokenType.USER}) \
            .body({"query": query}) \
            .build()
            
        resp = self.client.request(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"SearchWikiNodes failed: {resp.code}, {resp.msg}, log_id: {getattr(resp, 'log_id', '')}")
            
        raw_json = json.loads(resp.raw.content.decode("utf-8"))
        return raw_json.get("data", {})

    def search_document(self, search_key: str, search_type: str = "both", count: int = 10, offset: int = 0, wiki_page_token: str = "") -> dict:
        """Searches documents matching the search_key.
        
        search_type can be 'document', 'wiki', or 'both'.
        Returns combined results and pagination hints.
        """
        results = {"documents": [], "wikis": []}
        next_offset = offset
        next_wiki_token = wiki_page_token
        
        doc_has_more = False
        wiki_has_more = False

        if search_type in ("document", "both"):
            body = {"search_key": search_key, "count": count, "offset": offset, "docs_types": ["doc", "docx"]}
            req = lark.BaseRequest.builder() \
                .http_method(lark.HttpMethod.POST) \
                .uri("/open-apis/suite/docs-api/search/object") \
                .token_types({lark.AccessTokenType.USER}) \
                .body(body) \
                .build()
                
            resp = self.client.request(req, self._opt())
            if not resp.success():
                raise FeishuDocError(f"SearchDocument failed: {resp.code}, {resp.msg}, log_id: {getattr(resp, 'log_id', '')}")
                
            raw_json = json.loads(resp.raw.content.decode("utf-8"))
            data = raw_json.get("data", {})
            docs = data.get("docs_entities", [])
            results["documents"] = docs
            doc_has_more = data.get("has_more", False)
            if docs:
                next_offset += len(docs)
                
        if search_type in ("wiki", "both"):
            wiki_data = self._search_wiki_nodes(search_key, count, wiki_page_token)
            results["wikis"] = wiki_data.get("items", [])
            wiki_has_more = wiki_data.get("has_more", False)
            next_wiki_token = wiki_data.get("page_token", "")
            
        # Pagination Guide
        guide = {
            "has_more": doc_has_more or wiki_has_more,
            "description": "No more results."
        }
        
        if guide["has_more"]:
            guide["description"] = f"Call search_documents again with offset={next_offset} and wiki_page_token='{next_wiki_token}' to get more results."
            guide["nextParams"] = {"offset": next_offset, "wiki_page_token": next_wiki_token}
            
        results["paginationGuide"] = guide
        return results

    def get_image_resource(self, media_id: str) -> bytes:
        """Downloads an image from a Feishu document block and returns its raw bytes."""
        if not media_id:
            raise ValueError("media_id cannot be empty.")
            
        req = lark.BaseRequest.builder() \
            .http_method(lark.HttpMethod.GET) \
            .uri(f"/open-apis/drive/v1/medias/{media_id}/download") \
            .token_types({lark.AccessTokenType.USER}) \
            .build()
            
        resp = self.client.request(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"GetImageResource failed: {resp.code}, {resp.msg}, log_id: {getattr(resp, 'log_id', '')}")
            
        return resp.raw.content

    def create_document(self, title: str, folder_token: str = "") -> dict:
        """Creates a new Feishu document."""
        body_builder = CreateDocumentRequestBody.builder().title(title)
        if folder_token:
            body_builder.folder_token(folder_token)
            
        req = CreateDocumentRequest.builder() \
            .request_body(body_builder.build()) \
            .build()
        
        resp = self.client.docx.v1.document.create(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"CreateDocument failed: {resp.code}, {resp.msg}, log_id: {resp.log_id}")
            
        return self._serialize(resp.data.document)

    def get_document(self, document_id: str) -> dict:
        """Retrieves metadata of a document."""
        document_id = self._resolve_to_doc_id(document_id)
        req = GetDocumentRequest.builder().document_id(document_id).build()
        resp = self.client.docx.v1.document.get(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"GetDocument failed: {resp.code}, {resp.msg}")
            
        return self._serialize(resp.data.document)

    def get_raw_content(self, document_id: str) -> str:
        """Retrieves raw string content of a document."""
        document_id = self._resolve_to_doc_id(document_id)
        req = RawContentDocumentRequest.builder().document_id(document_id).build()
        resp = self.client.docx.v1.document.raw_content(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"GetRawContent failed: {resp.code}, {resp.msg}")
            
        return resp.data.content or ""

    def get_all_blocks(self, document_id: str) -> list:
        """Retrieves all blocks from a document by paging through the API."""
        document_id = self._resolve_to_doc_id(document_id)
        all_blocks = []
        page_token = ""
        while True:
            req = ListDocumentBlockRequest.builder() \
                .document_id(document_id).page_size(500).page_token(page_token).build()
                
            resp = self.client.docx.v1.document_block.list(req, self._opt())
            if not resp.success():
                raise FeishuDocError(f"ListDocumentBlock failed: {resp.code}, {resp.msg}")
                
            if resp.data.items:
                all_blocks.extend([self._serialize(b) for b in resp.data.items])
            
            if not resp.data.has_more or not resp.data.page_token:
                break
            page_token = resp.data.page_token
            
        return all_blocks

    def get_block(self, document_id: str, block_id: str) -> dict:
        """Retrieves a single specific block in a document."""
        document_id = self._resolve_to_doc_id(document_id)
        req = GetDocumentBlockRequest.builder().document_id(document_id).block_id(block_id).build()
        resp = self.client.docx.v1.document_block.get(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"GetDocumentBlock failed: {resp.code}, {resp.msg}")
        return self._serialize(resp.data.block)

    def get_block_children(self, document_id: str, block_id: str) -> list:
        """Retrieves all children blocks of a given block (with pagination combined)."""
        document_id = self._resolve_to_doc_id(document_id)
        all_children = []
        page_token = ""
        while True:
            req = GetDocumentBlockChildrenRequest.builder() \
                .document_id(document_id).block_id(block_id) \
                .page_size(500).page_token(page_token).document_revision_id(-1).build()
                
            resp = self.client.docx.v1.document_block_children.get(req, self._opt())
            if not resp.success():
                raise FeishuDocError(f"GetDocumentBlockChildren failed: {resp.code}, {resp.msg}")
                
            if resp.data.items:
                all_children.extend([self._serialize(b) for b in resp.data.items])
                
            if not resp.data.has_more or not resp.data.page_token:
                break
            page_token = resp.data.page_token
            
        return all_children

    def create_blocks(self, document_id: str, block_id: str, children_json: list, index: int = -1) -> list:
        """Creates child blocks within a parent block.
        
        Args:
            children_json: A Python list of dictionaries accurately describing the structural JSON of Feishu Blocks.
                           (e.g., `[{"block_type": 2, "text": {"elements": [{"text_run": {"content": "Hello"}}]}}]`)
        """
        document_id = self._resolve_to_doc_id(document_id)
        # Deserialize dicts back into lark_oapi Block constructs
        blocks = []
        for c in children_json:
            # We convert our dictionary into a JSON string and use the SDK's internal unmarshal capability
            block_obj = JSON.unmarshal(json.dumps(c), Block)
            blocks.append(block_obj)
            
        req = CreateDocumentBlockChildrenRequest.builder() \
            .document_id(document_id).block_id(block_id).document_revision_id(-1) \
            .request_body(CreateDocumentBlockChildrenRequestBody.builder()
                .children(blocks)
                .index(index)
                .build()) \
            .build()

        resp = self.client.docx.v1.document_block_children.create(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"CreateDocumentBlockChildren failed: {resp.code}, {resp.msg}")
            
        return [self._serialize(b) for b in (resp.data.children or [])]

    def update_block(self, document_id: str, block_id: str, update_content: dict) -> bool:
        """Updates the content of an existing block.
        
        Args:
            update_content: The payload representing `UpdateBlockRequest` properties such as `update_text_elements`.
        """
        document_id = self._resolve_to_doc_id(document_id)
        update_req_obj = JSON.unmarshal(json.dumps(update_content), UpdateBlockRequest)
        
        req = PatchDocumentBlockRequest.builder() \
            .document_id(document_id).block_id(block_id).document_revision_id(-1) \
            .update_block_request(update_req_obj) \
            .build()

        resp = self.client.docx.v1.document_block.patch(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"PatchDocumentBlock failed: {resp.code}, {resp.msg}")
            
        return True

    def delete_blocks(self, document_id: str, block_id: str, start_index: int, end_index: int) -> bool:
        """Deletes a range of children blocks from a parent block."""
        document_id = self._resolve_to_doc_id(document_id)
        req = BatchDeleteDocumentBlockChildrenRequest.builder() \
            .document_id(document_id).block_id(block_id).document_revision_id(-1) \
            .request_body(BatchDeleteDocumentBlockChildrenRequestBody.builder()
                .start_index(start_index).end_index(end_index).build()) \
            .build()

        resp = self.client.docx.v1.document_block_children.batch_delete(req, self._opt())
        if not resp.success():
            raise FeishuDocError(f"BatchDeleteDocumentBlockChildren failed: {resp.code}, {resp.msg}")
            
        return True
