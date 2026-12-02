"""pc_inject.py - facade giữ import cũ; code thật ở tlapp.core.inject."""
from tlapp.core.inject import (  # noqa: F401
    CursorHook,
)

__all__ = ['CursorHook']
