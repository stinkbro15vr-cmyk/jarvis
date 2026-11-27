"""Borderless windows, and spreading JARVIS across every monitor (Windows).

Modes:  one    - fills the main monitor with no border (the normal look)
        all    - main screen on the main monitor, a dashboard on each other monitor
        window - an ordinary window with its title bar back
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes

import mac
import pc_control

TITLE = "J.A.R.V.I.S."
APP_NAME = "JARVIS"  # what his window is called once he's installed as an app
_lock = threading.Lock()

if os.name == "nt":
    user = ctypes.WinDLL("user32")
    gdi = ctypes.WinDLL("gdi32")
    WindowProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    MonitorProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                     ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    user.EnumWindows.argtypes = [WindowProc, wintypes.LPARAM]
    user.EnumChildWindows.argtypes = [wintypes.HWND, WindowProc, wintypes.LPARAM]
    user.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, MonitorProc, wintypes.LPARAM]
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsIconic.argtypes = [wintypes.HWND]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
    user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    gdi.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    gdi.CreateRectRgn.restype = wintypes.HANDLE
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)  # real pixels, even with Windows scaling
    except OSError:
        pass


def monitors() -> list[tuple[int, int, int, int]]:
    """(left, top, width, height) of every monitor, the main one first."""
    found = []

    def look(handle, _dc, _rect, _extra):
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if user.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.monitor
            found.append((not info.flags & 1, r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    user.EnumDisplayMonitors(None, None, MonitorProc(look), 0)
    return [m[1:] for m in sorted(found)]


def ours(name: str) -> str | None:
    """The usual title for a window of his, whatever the browser calls it, or None if it isn't one."""
    name = name.removeprefix(f"{APP_NAME} - ")
    if name == APP_NAME:
        return TITLE
    if name == TITLE or (name.startswith(TITLE + " ") and name[len(TITLE) + 1:].isdigit()):
        return name
    return None


def is_jarvis(name: str) -> bool:
    return name.startswith(TITLE) or ours(name) is not None


def windows() -> dict[str, int]:
    """Every JARVIS window that's open, by title."""
    found: dict[str, int] = {}

    def look(handle, _):
        title, kind = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(handle, title, 256)
        user.GetClassNameW(handle, kind, 256)
        name = ours(title.value)
        if name and kind.value.startswith("Chrome_WidgetWin") and user.IsWindowVisible(handle):
            found[name] = handle
        return True

    user.EnumWindows(WindowProc(look), 0)
    return found


def raise_window() -> bool:
    """Bring JARVIS to the front, if he's open."""
    if sys.platform == "darwin":
        return not pc_control.DRY_RUN and mac.show_window(True)
    if os.name != "nt":
        return False
    found = windows()
    if TITLE not in found:
        return False
    user.keybd_event(0x12, 0, 0, 0)  # a tap of Alt lets Windows move the window forward
    for title in sorted(found, reverse=True):  # the main one last, so it ends up in front
        if user.IsIconic(found[title]):
            user.ShowWindow(found[title], 9)
        user.SetForegroundWindow(found[title])
    user.keybd_event(0x12, 0, 2, 0)
    return True


def _wait_for(title: str, seconds: float = 15) -> int | None:
    end = time.time() + seconds
    while time.time() < end:
        handle = windows().get(title)
        if handle:
            time.sleep(0.8)  # let it finish drawing itself
            return handle
        time.sleep(0.2)
    return None


def _edges(handle: int) -> tuple[int, int, int, int]:
    """How much frame surrounds the page inside this window: left, top, right, bottom."""
    pages: list[wintypes.RECT] = []

    def look(child, _):
        kind = ctypes.create_unicode_buffer(256)
        user.GetClassNameW(child, kind, 256)
        if kind.value == "Chrome_RenderWidgetHostHWND":
            rect = wintypes.RECT()
            user.GetWindowRect(child, ctypes.byref(rect))
            pages.append(rect)
        return True

    user.EnumChildWindows(handle, WindowProc(look), 0)
    outer = wintypes.RECT()
    user.GetWindowRect(handle, ctypes.byref(outer))
    if not pages:
        return 8, 40, 8, 8
    page = max(pages, key=lambda r: (r.right - r.left) * (r.bottom - r.top))
    return tuple(max(0, min(200, v)) for v in (page.left - outer.left, page.top - outer.top,
                                               outer.right - page.right, outer.bottom - page.bottom))


def _fill(handle: int, monitor: tuple[int, int, int, int]) -> None:
    """Make the page cover exactly one monitor, with the title bar and borders cut away."""
    x, y, width, height = monitor
    user.SetWindowRgn(handle, None, True)
    user.ShowWindow(handle, 9)  # out of maximised or minimised
    time.sleep(0.3)
    for _ in range(3):  # the frame can change size after a move, so settle it
        left, top, right, bottom = _edges(handle)
        user.SetWindowPos(handle, None, x - left, y - top, width + left + right, height + top + bottom, 0x0004 | 0x0020 | 0x0400)  # 0x400: let it be taller than the screen
        time.sleep(0.35)
    left, top, _, _ = _edges(handle)
    user.SetWindowRgn(handle, gdi.CreateRectRgn(left, top, left + width, top + height), True)


def apply(mode: str, open_page) -> None:
    """Arrange the windows. open_page(number) opens the dashboard for that monitor."""
    if sys.platform == "darwin" and not pc_control.DRY_RUN:
        if not mac.full_screen(mode != "window"):
            pc_control._log("Full screen needs Accessibility permission on the Mac")
        return
    if os.name != "nt":
        return
    if pc_control.DRY_RUN:
        pc_control._log(f"(would arrange screens) {mode}")
        return
    with _lock:
        main = _wait_for(TITLE)
        if not main:
            return
        if mode != "all":
            for title, handle in windows().items():
                if title != TITLE:
                    user.PostMessageW(handle, 0x0010, 0, 0)  # close the extra dashboards
        if mode == "window":
            user.SetWindowRgn(main, None, True)
            user.ShowWindow(main, 9)
            user.ShowWindow(main, 3)  # an ordinary maximised window
            return
        screens = monitors()
        _fill(main, screens[0])
        if mode == "all":
            for number, monitor in enumerate(screens[1:], start=2):
                title = f"{TITLE} {number}"
                handle = windows().get(title)
                if not handle:
                    open_page(number)
                    handle = _wait_for(title)
                if handle:
                    _fill(handle, monitor)
                else:
                    pc_control._log(f"The screen for monitor {number} didn't open")
            user.SetForegroundWindow(main)


def minimize() -> None:
    if sys.platform == "darwin" and not pc_control.DRY_RUN:
        mac.show_window(False)
    if os.name == "nt" and not pc_control.DRY_RUN:
        for handle in windows().values():
            user.ShowWindow(handle, 6)


def close() -> None:
    if os.name == "nt" and not pc_control.DRY_RUN:
        for handle in windows().values():
            user.PostMessageW(handle, 0x0010, 0, 0)
