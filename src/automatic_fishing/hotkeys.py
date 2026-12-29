"""Windows 全局暂停/停止热键；注册失败时安全降级。"""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_F9 = 0x78
VK_F10 = 0x79


@dataclass(frozen=True, slots=True)
class HotkeyRegistration:
    ok: bool
    detail: str


class GlobalHotkeys:
    def __init__(self) -> None:
        self.registered: list[int] = []
        self._hwnd = 0

    def register(self, hwnd: int) -> HotkeyRegistration:
        if sys.platform != "win32":
            return HotkeyRegistration(False, "仅 Windows 支持全局热键")
        self._hwnd = hwnd
        user32 = ctypes.windll.user32
        definitions = ((1, MOD_CONTROL | MOD_ALT, VK_F9), (2, MOD_CONTROL | MOD_ALT, VK_F10))
        failed: list[int] = []
        for identifier, modifiers, key in definitions:
            if user32.RegisterHotKey(hwnd, identifier, modifiers, key):
                self.registered.append(identifier)
            else:
                failed.append(identifier)
        if failed:
            self.unregister()
            return HotkeyRegistration(False, "Ctrl+Alt+F9/F10 已被其他程序占用")
        return HotkeyRegistration(True, "Ctrl+Alt+F9 暂停/继续，Ctrl+Alt+F10 停止")

    def unregister(self) -> None:
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        for identifier in self.registered:
            user32.UnregisterHotKey(self._hwnd, identifier)
        self.registered.clear()


def hotkey_id_from_native_message(message: int) -> int | None:
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    msg = wintypes.MSG.from_address(int(message))
    if msg.message == WM_HOTKEY:
        return int(msg.wParam)
    return None
