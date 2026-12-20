"""Inspect SDK-serialized schemas; no model server or credentials required."""

import json

import httpx
from google.genai.types import FunctionDeclaration, Tool
from langchain_google_genai import ChatGoogleGenerativeAI

from deerflow_extension_anysearch.advanced import anysearch_batch_search_tool
from deerflow_extension_anysearch.tools import web_search_tool


def test_gemini_mixed_native_batch_schema(monkeypatch):
    payloads = []

    def respond(self, request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": "ok"}]}, "finishReason": "STOP"}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    model = ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key="unused-offline", vertexai=False)
    native = Tool(function_declarations=[FunctionDeclaration(name="ordinary", parameters={"type": "OBJECT", "properties": {"value": {"type": "STRING"}}})])
    selected = [anysearch_batch_search_tool, web_search_tool, native]
    model.bind_tools(selected, tool_choice="any").invoke("offline")
    model.invoke("offline", tools=selected)
    assert len(payloads) == 2
    for payload in payloads:
        functions = {f["name"]: f for group in payload["tools"] for f in group["functionDeclarations"]}
        assert functions["ordinary"]["parameters"]["properties"]["value"]["type"] == "STRING"
        batch = functions["anysearch_batch_search"]
        schema = batch.get("parametersJsonSchema", batch.get("parameters"))
        assert set(schema["required"]) == {"queries"}
        assert schema["properties"]["queries"]["items"]["type"].lower() == "string"
        assert "web_search" in functions
