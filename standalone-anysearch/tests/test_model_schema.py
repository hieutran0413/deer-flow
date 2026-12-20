"""Inspect provider requests after real adapter and SDK serialization, without network access."""

import json

import httpx
import pytest
from deerflow.models import openai_codex_provider
from deerflow.models.claude_provider import ClaudeChatModel
from deerflow.models.credential_loader import CodexCliCredential
from deerflow.sandbox.tools import str_replace_tool
from google.genai.types import FunctionDeclaration, GoogleSearch, Tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from deerflow_extension_anysearch.advanced import anysearch_batch_search_tool
from deerflow_extension_anysearch.tools import web_search_tool


@pytest.fixture
def capture_requests(monkeypatch):
    def mock_transport(response):
        requests = []

        def respond(_transport, request):
            requests.append(request)
            return response()

        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
        return requests

    return mock_transport


def assert_batch_schema(schema):
    assert schema["type"].lower() == "object"
    assert set(schema["required"]) == {"queries"}
    assert set(schema["properties"]) == {"queries"}
    queries = schema["properties"]["queries"]
    assert queries["type"].lower() == "array"
    assert set(queries["items"]) == {"type"}
    assert queries["items"]["type"].lower() == "string"


def assert_strict_tools(functions):
    for function in functions.values():
        assert function["strict"] is True
        schema = function["parameters"]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
    assert_batch_schema(functions["anysearch_batch_search"]["parameters"])
    search_properties = functions["web_search"]["parameters"]["properties"]
    assert {item["type"] for item in search_properties["params"]["anyOf"]} == {"string", "null"}


def _gemini_adapter(model_name):
    try:
        from deerflow.models.gemini import Gemini38FlashChatModel, GeminiChatModel
    except ModuleNotFoundError as exc:
        if exc.name != "deerflow.models.gemini":
            raise
        if model_name == "gemini-3.8-flash":
            pytest.skip("This host revision has no Gemini 3.8 adapter")
        return ChatGoogleGenerativeAI
    if model_name == "gemini-3.8-flash":
        return Gemini38FlashChatModel
    return GeminiChatModel


@pytest.mark.parametrize("model_name", ["gemini-2.5-pro", "gemini-3.8-flash"])
@pytest.mark.parametrize("binding", ["bound", "direct"])
def test_gemini_mixed_native_batch_schema(capture_requests, model_name, binding):
    adapter = _gemini_adapter(model_name)
    requests = capture_requests(lambda: httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": "ok"}]}, "finishReason": "STOP"}]}))
    model = adapter(model=model_name, google_api_key="unused-offline", vertexai=False, max_retries=0)
    native = Tool(function_declarations=[FunctionDeclaration(name="ordinary", parameters={"type": "OBJECT", "properties": {"value": {"type": "STRING"}}})])
    selected = [anysearch_batch_search_tool, web_search_tool, native, Tool(google_search=GoogleSearch())]
    # v2.2's stock SDK adapter cannot serialize the host tool's injected runtime.
    if adapter is not ChatGoogleGenerativeAI:
        selected.append(str_replace_tool)
    if binding == "bound":
        model.bind_tools(selected, tool_choice="any").invoke("offline")
    else:
        model.invoke("offline", tools=selected)
    (request,) = requests
    assert request.url.path.endswith(f"/{model_name}:generateContent")
    payload = json.loads(request.content)
    assert any("googleSearch" in group for group in payload["tools"])
    declarations = [function for group in payload["tools"] for function in group.get("functionDeclarations", [])]
    functions = {function["name"]: function for function in declarations}
    assert len(declarations) == len(functions) == len(selected) - 1
    assert functions["ordinary"]["parameters"]["properties"]["value"]["type"] == "STRING"
    batch = functions["anysearch_batch_search"]
    assert_batch_schema(batch.get("parametersJsonSchema") or batch["parameters"])
    search = functions["web_search"]["parameters"]
    assert search["required"] == ["query"]
    assert search["properties"]["params"]["type"] == "STRING"
    if adapter is not ChatGoogleGenerativeAI:
        replacement = functions["str_replace"]
        assert (replacement.get("parametersJsonSchema") or replacement["parameters_json_schema"]) == str_replace_tool.tool_call_schema.model_json_schema()
    if binding == "bound":
        assert payload["toolConfig"]["functionCallingConfig"]["mode"] == "ANY"


@pytest.mark.parametrize("use_responses_api", [False, True], ids=["chat", "responses"])
def test_openai_strict_tool_schema(capture_requests, use_responses_api):
    def respond():
        if use_responses_api:
            return httpx.Response(200, json={"id": "resp_offline", "object": "response", "model": "gpt-4o", "status": "completed", "output": []})
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl_offline",
                "object": "chat.completion",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
            },
        )

    requests = capture_requests(respond)
    model = ChatOpenAI(model="gpt-4o", api_key="unused-offline", base_url="https://openai.example.invalid/v1", max_retries=0, use_responses_api=use_responses_api)
    model.bind_tools([anysearch_batch_search_tool, web_search_tool], strict=True).invoke("offline")
    (request,) = requests
    assert request.url.path == ("/v1/responses" if use_responses_api else "/v1/chat/completions")
    tools = json.loads(request.content)["tools"]
    functions = tools if use_responses_api else [tool["function"] for tool in tools]
    assert len(functions) == 2
    assert_strict_tools({function["name"]: function for function in functions})


def test_claude_tool_schema(capture_requests):
    requests = capture_requests(
        lambda: httpx.Response(
            200,
            json={
                "id": "msg_offline",
                "type": "message",
                "model": "claude-sonnet-5-5",
                "role": "assistant",
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )
    )
    model = ClaudeChatModel(model="claude-sonnet-5-5", api_key="unused-offline", base_url="https://anthropic.example.invalid", max_retries=0, max_tokens=128)
    model.bind_tools([anysearch_batch_search_tool, web_search_tool]).invoke("offline")
    (request,) = requests
    assert request.url.path == "/v1/messages"
    tools = json.loads(request.content)["tools"]
    assert len(tools) == 2
    schemas = {tool["name"]: tool["input_schema"] for tool in tools}
    assert_batch_schema(schemas["anysearch_batch_search"])
    assert {item["type"] for item in schemas["web_search"]["properties"]["params"]["anyOf"]} == {"string", "null"}


def test_codex_tool_schema(capture_requests, monkeypatch):
    output = [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "ok"}]}]
    event = {"type": "response.completed", "response": {"id": "resp_offline", "status": "completed", "output": output, "usage": None}}
    requests = capture_requests(lambda: httpx.Response(200, headers={"content-type": "text/event-stream"}, text=f"data: {json.dumps(event)}\n\n"))
    monkeypatch.setattr(openai_codex_provider, "load_codex_cli_credential", lambda: CodexCliCredential("fake-token", "fake-account"))
    model = openai_codex_provider.CodexChatModel()
    assert model.bind_tools([anysearch_batch_search_tool, web_search_tool]).invoke("offline").content == "ok"
    (request,) = requests
    assert request.url.path.endswith("/responses")
    tools = json.loads(request.content)["tools"]
    assert len(tools) == 2
    schemas = {tool["name"]: tool["parameters"] for tool in tools}
    assert_batch_schema(schemas["anysearch_batch_search"])
    assert {item["type"] for item in schemas["web_search"]["properties"]["params"]["anyOf"]} == {"string", "null"}
