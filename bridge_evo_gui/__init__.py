"""Interactive Web GUI backend and live streaming engine for bridge_evo."""

from __future__ import annotations

from typing import Sequence

from .server import BridgeEvoHTTPServer, create_server

__version__ = "0.1.0"


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint delegating to bridge_evo_gui.__main__.main."""
    from .__main__ import main as _cli_main

    return _cli_main(argv)

__all__ = [
    "BridgeEvoHTTPServer",
    "__version__",
    "create_server",
    "main",
]
