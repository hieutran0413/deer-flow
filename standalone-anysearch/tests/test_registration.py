"""Exercise the installed entry point, real host registry and provider selection."""

import json
from importlib.metadata import entry_points

import httpx
import pytest
from deerflow.config.app_config import AppConfig, pop_current_app_config, push_current_app_config
from deerflow.config.tool_config import ToolConfig
from deerflow.extensions import ExtensionSpec, load_extensions
from deerflow.extensions.registry import ExtensionRegistry
from deerflow.tools.tools import get_available_tools
from jsonschema import Draft202012Validator
from langchain_core.utils.function_calling import convert_to_openai_tool

from deerflow_extension_anysearch import install, tools
from deerflow_extension_anysearch.advanced import anysearch_batch_search_tool, anysearch_capabilities_tool

_DEFAULT = {
    "web_search": "deerflow.community.ddg_search.tools:web_search_tool",
    "web_fetch": "deerflow.community.jina_ai.tools:web_fetch_tool",
}
_ADVANCED = {
    "anysearch_capabilities": "deerflow_extension_anysearch.advanced:anysearch_capabilities_tool",
    "anysearch_batch_search": "deerflow_extension_anysearch.advanced:anysearch_batch_search_tool",
}
_GENERIC = {
    "web_search": "deerflow_extension_anysearch.tools:web_search_tool",
    "web_fetch": "deerflow_extension_anysearch.tools:web_fetch_tool",
}


def _entry():
    (entry,) = [e for e in entry_points(group="deerflow.extensions") if e.name == "anysearch"]
    assert entry.value == "deerflow_extension_anysearch:install"
    assert entry.load() is install
    assert install.__deerflow_api__ == "0.2.0"
    return entry


def _config(uses, *, secrets=None):
    return AppConfig(sandbox={"use": "deerflow.sandbox.local:LocalSandboxProvider"}, tools=[ToolConfig(name=name, group="web", use=use, **(secrets or {}).get(name, {})) for name, use in uses.items()])


def _available(config, extensions):
    registered = get_available_tools(groups=["web"], include_mcp=False, app_config=config, extensions=extensions)
    names = [tool.name for tool in registered]
    for name in _DEFAULT:
        assert names.count(name) == 1
    assert len(names) == len(set(names))
    return {t.name: t for t in registered}


def _signature(tool):
    schema = tool.tool_call_schema
    return (tool.name, tool.description, schema if isinstance(schema, dict) else schema.model_json_schema())


def _installed(enabled=True):
    entry = _entry()
    loaded, diagnostics = load_extensions([ExtensionSpec(name="anysearch", package="deerflow-extension-anysearch", use=entry.value, enabled=enabled, required=True)])
    assert not [item for item in diagnostics if item.level == "error"]
    return loaded


def test_install_registers_nothing_and_existing_tools_are_unchanged():
    class NoRegistration:
        def __getattr__(self, name):
            raise AssertionError(f"Unexpected registration: {name}")

    assert _entry().load()(NoRegistration(), {}) is None
    config = _config(_DEFAULT)
    before = _available(config, ExtensionRegistry().build())
    for enabled in (False, True):
        after = _available(config, _installed(enabled))
        assert set(before) == set(after)
        assert {n: _signature(t) for n, t in before.items()} == {n: _signature(t) for n, t in after.items()}
        assert not (set(_ADVANCED) & set(after))


@pytest.mark.asyncio
async def test_advanced_only_coexists_and_does_not_inherit_other_provider_keys(monkeypatch):
    baseline = _available(_config(_DEFAULT), ExtensionRegistry().build())
    config = _config({**_DEFAULT, **_ADVANCED}, secrets={"web_search": {"api_key": "other-search-secret"}, "web_fetch": {"api_key": "other-fetch-secret"}})
    selected = _available(config, _installed())
    assert set(selected) == set(baseline) | set(_ADVANCED)
    assert all(_signature(selected[n]) == _signature(baseline[n]) for n in _DEFAULT)
    monkeypatch.setenv("ANYSEARCH_API_KEY", "anysearch-test-key")
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"code": 0, "data": {"domains": [], "results": []}})

    original = httpx.AsyncClient
    monkeypatch.setattr(tools.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    push_current_app_config(config)
    try:
        assert json.loads(await selected["anysearch_capabilities"].ainvoke({})) == {"domains": []}
        result = await selected["anysearch_batch_search"].ainvoke({"queries": ['{"query":"example"}']})
    finally:
        pop_current_app_config()
    assert json.loads(result) == [{"index": 0, "query": "example", "results": []}]
    assert [r.url.path for r in requests] == ["/v1/domains", "/v1/search"]
    assert all(r.headers["Authorization"] == "Bearer anysearch-test-key" for r in requests)


def test_each_generic_provider_is_replaced_independently():
    baseline = _available(_config(_DEFAULT), ExtensionRegistry().build())
    for replacements in ({"web_search"}, {"web_fetch"}, set(_GENERIC)):
        uses = {name: _GENERIC[name] if name in replacements else provider for name, provider in _DEFAULT.items()}
        actual = _available(_config(uses), _installed())
        assert set(actual) == set(baseline)
        for name in _DEFAULT:
            expected = getattr(tools, f"{name}_tool") if name in replacements else baseline[name]
            assert _signature(actual[name]) == _signature(expected)
            assert actual[name].coroutine is expected.coroutine


def test_batch_schema_has_no_nested_object_or_nullable_union():
    schema = convert_to_openai_tool(anysearch_batch_search_tool, strict=True)["function"]["parameters"]
    assert schema["required"] == ["queries"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["queries"]["items"]["type"] == "string"
    Draft202012Validator(schema).validate({"queries": ['{"query":"plain"}', '{"query":"tagged","tag":"code.doc","params":{"topic":"test"}}']})
    assert anysearch_capabilities_tool.name == "anysearch_capabilities"
