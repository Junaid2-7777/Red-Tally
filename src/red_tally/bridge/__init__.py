"""Public entry points for the bridge and independent OBS state observer."""

from __future__ import annotations

import os
from collections.abc import Mapping

from .config import BridgeError, OBSConfig
from .obs import OBSObserver


def make_observer(env: Mapping[str, str] | None = None) -> OBSObserver:
    return OBSObserver(OBSConfig.from_env(os.environ if env is None else env))


def run_bridge() -> None:
    from .server import run_bridge as serve

    serve()


__all__ = ["BridgeError", "make_observer", "run_bridge"]
