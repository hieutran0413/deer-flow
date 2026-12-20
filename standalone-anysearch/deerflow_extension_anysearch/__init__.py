"""Opt-in AnySearch tools, selected only through config.yaml use entries."""

from deerflow_extension_api import extension


@extension(api="0.2.0", name="anysearch")
def install(registry, config):
    """Register nothing; the operator explicitly selects each tool."""
