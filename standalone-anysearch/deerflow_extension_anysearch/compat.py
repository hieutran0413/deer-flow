"""Small hosted-fetch helpers for DeerFlow 2.2.0 and newer hosts."""

import logging

from deerflow.community.url_safety import safe_public_result_url
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

_DEFAULT_MAX_CHARS = 4096
_HTTP_URL = TypeAdapter(AnyHttpUrl)


def coerce_max_chars(value: object, *, provider_name: str, log: logging.Logger) -> int:
    if value is None:
        return _DEFAULT_MAX_CHARS
    if isinstance(value, str) and (digits := value.strip()).isdecimal():
        try:
            value = int(digits)
        except ValueError:
            value = None
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    log.warning("%s web_fetch: invalid max_chars; using %s", provider_name, _DEFAULT_MAX_CHARS)
    return _DEFAULT_MAX_CHARS


def truncate_markdown(markdown: str, max_chars: int) -> str:
    if len(markdown) <= max_chars:
        return markdown
    return f"{markdown[:max_chars]}\n\n[web_fetch: truncated to the first {max_chars} of {len(markdown)} characters]"


def validate_hosted_fetch_url(url: str) -> str | None:
    # Canonicalize for screening, but send the caller's original URL to the
    # hosted reader. Unlike local fetch, DNS is resolved by the remote service.
    if isinstance(url, str) and ("[" in url or "]" in url):
        before_fragment, hash_mark, fragment = url.partition("#")
        base, question_mark, query = before_fragment.partition("?")
        escaped_query = query.replace("[", "%5B").replace("]", "%5D")
        url = f"{base}{question_mark}{escaped_query}{hash_mark}{fragment}"
    try:
        parsed = _HTTP_URL.validate_python(url, strict=True)
    except ValidationError:
        return "Error: Expected an absolute HTTP(S) URL"
    if parsed.username is not None or parsed.password is not None:
        return "Error: Hosted readers require a URL without embedded credentials"
    if not safe_public_result_url(str(parsed)):
        return "Error: Hosted readers require a public URL"
    return None
