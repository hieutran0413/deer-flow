# deerflow-extension-anysearch

Standalone, opt-in AnySearch API Full tools for DeerFlow, following the
[TinyFish package pattern](https://github.com/deer-flow/deerflow-extension-tinyfish).
The package does not register tools or change DeerFlow defaults on installation.
Every tool is selected explicitly with `use:` in `config.yaml`.

## Install and configure

This is a pre-release source package for review. From a configured DeerFlow
checkout with an existing config.yaml, run the official installer and confirm
the trusted source prompt. This step installs and enables the package, but
does not add tool entries.

```bash
make extension-install SOURCE="/absolute/path/to/standalone-anysearch"
```

Use an existing DeerFlow 2.2+ environment. Restart Gateway after installing
or changing configuration. The extension entry point is `anysearch`; enabling
it alone registers nothing. A PyPI release is not yet available.

Set `ANYSEARCH_API_KEY` in the Gateway process or container environment if you
have a key. Anonymous requests omit the Authorization header. Use `$ANYSEARCH_API_KEY`
for config references, never a literal credential. A tool's own configured key
wins, then the configured AnySearch search key (advanced tools only), then the
AnySearch environment key. Other providers' credentials are never inherited.
Search queries, selected parameters and extraction URLs are sent to AnySearch's
hosted API only when an AnySearch tool is invoked.

### Add just the AnySearch-specific tools

Append these entries to the existing `tools:` list. Leave the active search
and fetch providers untouched. Either entry can be enabled independently.

```yaml
  - name: anysearch_capabilities
    group: web
    use: deerflow_extension_anysearch.advanced:anysearch_capabilities_tool
  - name: anysearch_batch_search
    group: web
    use: deerflow_extension_anysearch.advanced:anysearch_batch_search_tool
    max_results: 5
```

### Use AnySearch as the generic provider (optional)

Replace the active `web_search` and/or `web_fetch` entry in the same list with
one of the following. Remove the old entry for each name you replace; keeping
both does not provide fallback (DeerFlow keeps the first tool with each name).
The two advanced entries remain independent of this choice.

```yaml
  - name: web_search
    group: web
    use: deerflow_extension_anysearch.tools:web_search_tool
    max_results: 5
  - name: web_fetch
    group: web
    use: deerflow_extension_anysearch.tools:web_fetch_tool
    max_chars: 4096
```

## Tool behavior

- `web_search(query, max_results=None, tag=None, params=None)` uses `POST /v1/search`.
  General search returns normalized public web results. Discover tags before
  targeted searches; pass `params` as a JSON object string. Known required
  parameters must be present (an empty string can represent a known inapplicable
  value). Result count is capped at 10. Vertical provider data without a URL
  is marked `source_type: provider_data`, not promoted to a citation.
- `web_fetch(url)` uses `POST /v1/extract`. `max_chars` limits retained body
  characters after download and decoding, not response bytes, title or notice.
  The client screens URL syntax and literal/private addresses; the service
  resolves and fetches the destination. It cannot read authenticated pages.
- `anysearch_capabilities(domains=None)` lists `GET /v1/domains` or discovers
  up to five domains via `GET /v1/sub-domains`, including current tag parameters.
- `anysearch_batch_search(queries)` runs one to five independent searches in
  parallel, returns indexed results/errors in input order, and shares discovery
  requests for tags in the same domain. Model-facing items are JSON object
  strings, for example:

  ```json
  {"queries":["{\"query\":\"DeerFlow\"}","{\"query\":\"AnySearch\",\"max_results\":2}"]}
  ```

  Optional item fields are `max_results`, `tag`, `params` (object or JSON object
  string). Python callers may still pass dictionaries through `ainvoke`.
  The flat string-item schema intentionally avoids nested nullable/object
  conversion problems without a DeerFlow model adapter patch. Validation and
  decoding occur per item, preserving valid siblings. Malformed UTF-8 output is
  normalized and remote control markers are neutralized through the host helper.

## Develop and test

From the DeerFlow checkout (with backend dev dependencies installed):

```bash
PACKAGE=/absolute/path/to/standalone-anysearch
uv build "$PACKAGE" --wheel --out-dir /tmp/anysearch-wheel
uv pip install --python backend/.venv/bin/python --no-deps /tmp/anysearch-wheel/deerflow_extension_anysearch-0.1.0-py3-none-any.whl
uv run --project backend --no-sync python -m pytest -q "$PACKAGE/tests"
uv run --project backend --no-sync ruff check "$PACKAGE"
uv run --project backend --no-sync ruff format --check "$PACKAGE"
```

Use a disposable host environment. The tests include the installed entry point,
real host registry (disabled, advanced-only, independent replacements), mock
HTTPX transports, validation and cancellation regressions, and SDK schema
checks. They require no provider key or live model calls. Repeat on v2.2.0 and
current main before release. Do not publish a release until maintainer review.

Ported from the audited integration at `72316cbe79c010fb5b1ac63a9faff2bbfcc3392e`
for issue [#9328](https://github.com/bytedance/deer-flow/issues/9328). The original
[Draft PR #9451](https://github.com/bytedance/deer-flow/pull/9451) is preserved
for discussion. This directory is a staging package in the contributor's fork;
copy its contents to a dedicated extension repository for upstream submission.
No change to core defaults, setup wizard, model adapters or middleware is needed.
