"""pc_controller.py - facade giữ import cũ; code thật ở tlapp.core.controller."""
from tlapp.core.controller import (  # noqa: F401
    PCController,
    char_name_from_hwnd,
    char_name_from_title,
    controller_for_hwnd,
    get_controller,
    set_controller,
)

__all__ = ['PCController', 'char_name_from_hwnd', 'char_name_from_title',
           'controller_for_hwnd', 'get_controller', 'set_controller']
