"""pc_capture.py - facade giữ import cũ; code thật ở tlapp.core.capture."""
from tlapp.core.capture import (  # noqa: F401
    PCCaptureAdapter,
    emu_id_for_hwnd,
)

__all__ = ['PCCaptureAdapter', 'emu_id_for_hwnd']
