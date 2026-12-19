"""
Eyes - Crimson Hunter :: Twin 3D Spherical Ink ASCII
====================================================
GPU (OpenGL 3.3 / moderngl) twin crimson-black-white ASCII hunter eyes with positive
canthal tilt, hooded lids, angry brows, and darker gothic contrast.

Pipeline (all on the GPU, every frame):
  1. SCENE pass  - twin ray-traced 3D eyeballs (sphere + cornea), procedural iris / sclera /
                   veins / hooded eyelids / winged lashes / brows / skin, rendered at full resolution.
  2. CELL pass   - every ASCII cell samples its 2x3 sub-cell luminance and picks the glyph
                   whose real font coverage matches best (shape-aware ASCII), then maps the
                   colour onto the Gothic 3-tone Xerox ramp (black / crimson / white).
  3. FINAL pass  - draws the glyphs from a font atlas, adds crimson glow, chromatic split,
                   row-tear glitches and cyan glitch sparks in OVERDRIVE.

Both eyes track the global mouse cursor anywhere on the screen (Cursor Hook), do
saccades + micro-saccades, blink, breathe their pupils, and enter OVERDRIVE when the
cursor approaches either pupil.

Controls (window mode):
  Esc          quit
  Space / LMB  blink
  H / RMB      hunt sweep: left -> right -> lock on you (3 s)
  O            toggle subtle face sketch outline
  F11 / F      borderless fullscreen
  [  ]         smaller / bigger glyphs (more / fewer cells)
  Q            render quality (scene supersampling 0.75x / 1x / 1.5x / 2x)
  G            glitch burst

Live Desktop Wallpaper mode (--wallpaper):
  Ctrl+Alt+H   hunt sweep (3 s)
  Ctrl+Alt+B   blink
  Ctrl+Alt+O   toggle face sketch outline
  Ctrl+Alt+G   glitch burst
  Ctrl+Alt+P   pause / resume
  Ctrl+Alt+Q   exit wallpaper cleanly (or use system tray icon / --stop)
"""
import argparse
import ctypes
import math
import os
import queue
import random
import sys
import threading
import time

import numpy as np
import pygame
import moderngl

# --------------------------------------------------------------------------------------
# Win32 helpers (DPI awareness, global cursor, window rect, fullscreen, live wallpaper)
# --------------------------------------------------------------------------------------
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_ulong),
        ("pt", POINT),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.c_void_p),
        ("hIcon", ctypes.c_void_p),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", ctypes.c_void_p),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
    ]

user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(RECT)]
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(RECT)]
user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(POINT)]
user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowW.restype = ctypes.c_void_p
user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowExW.restype = ctypes.c_void_p
user32.SetParent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.SetParent.restype = ctypes.c_void_p
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_ubyte, ctypes.c_uint32]
user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
user32.CreateWindowExW.restype = ctypes.c_void_p
user32.DestroyWindow.argtypes = [ctypes.c_void_p]
user32.GetDC.argtypes = [ctypes.c_void_p]
user32.GetDC.restype = ctypes.c_void_p
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
gdi32 = ctypes.windll.gdi32
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.POINTER(BITMAPINFOHEADER), ctypes.c_uint,
                                   ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_uint]
gdi32.CreateDIBSection.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel32.GetModuleHandleW.restype = ctypes.c_void_p
user32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                                       ctypes.c_ssize_t, ctypes.c_uint, ctypes.c_uint,
                                       ctypes.POINTER(ctypes.c_ulong)]
user32.EnumWindows.argtypes = [WNDENUMPROC, ctypes.c_ssize_t]
user32.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint]
user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
user32.PostThreadMessageW.argtypes = [ctypes.c_ulong, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool, ctypes.c_wchar_p]
kernel32.CreateEventW.restype = ctypes.c_void_p
kernel32.OpenEventW.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_wchar_p]
kernel32.OpenEventW.restype = ctypes.c_void_p
kernel32.SetEvent.argtypes = [ctypes.c_void_p]
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.GetLastError.restype = ctypes.c_ulong
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.GetCurrentThreadId.restype = ctypes.c_ulong

STOP_EVENT_NAME = "Local\\CrimsonEyesHunterStopEvent"
MUTEX_NAME = "Local\\CrimsonEyesHunterMutex"


def signal_stop_wallpaper():
    ev = kernel32.OpenEventW(0x0002, False, STOP_EVENT_NAME)  # EVENT_MODIFY_STATE
    if ev:
        kernel32.SetEvent(ev)
        kernel32.CloseHandle(ev)
        return True
    return False


def cursor_pos():
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def client_rect(hwnd):
    r = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def s32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= (1 << 31) else v


class Fullscreen:
    GWL_STYLE = -16
    WS_OVERLAPPEDWINDOW = 0x00CF0000
    WS_POPUP = 0x80000000
    SWP_FRAMECHANGED = 0x0020
    SWP_SHOWWINDOW = 0x0040
    SWP_NOZORDER = 0x0004

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.on = False
        self.saved = None

    def toggle(self):
        h = self.hwnd
        if not self.on:
            r = RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            style = user32.GetWindowLongW(h, self.GWL_STYLE) & 0xFFFFFFFF
            self.saved = (style, r.left, r.top, r.right - r.left, r.bottom - r.top)
            new = (style & ~self.WS_OVERLAPPEDWINDOW) | self.WS_POPUP
            user32.SetWindowLongW(h, self.GWL_STYLE, s32(new))
            sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
            user32.SetWindowPos(h, None, 0, 0, sw, sh,
                                self.SWP_FRAMECHANGED | self.SWP_SHOWWINDOW | self.SWP_NOZORDER)
            self.on = True
        else:
            style, x, y, w, hh = self.saved
            user32.SetWindowLongW(h, self.GWL_STYLE, s32(style))
            user32.SetWindowPos(h, None, x, y, w, hh,
                                self.SWP_FRAMECHANGED | self.SWP_SHOWWINDOW | self.SWP_NOZORDER)
            self.on = False


class DesktopWallpaper:
    """Native Win32 WS_EX_LAYERED desktop surface driven by SetLayeredWindowAttributes + BitBlt.
    Works on both Windows 10 / Win11 <=23H2 (WorkerW) and Windows 11 24H2/25H2 (raised Progman).
    Uses an offscreen OpenGL context so DWM compositing is rock-solid and NVIDIA overlay never pops up.
    """
    CLASS_NAME = "CrimsonHunterWallpaperClass"
    WS_CHILD = 0x40000000
    WS_VISIBLE = 0x10000000
    WS_CLIPSIBLINGS = 0x04000000
    WS_EX_LAYERED = 0x00080000
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    LWA_ALPHA = 0x00000002
    SRCCOPY = 0x00CC0020
    SWP_FRAMECHANGED = 0x0020
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040
    SWP_NOZORDER = 0x0004
    WM_ERASEBKGND = 0x0014
    PM_REMOVE = 0x0001
    SPI_GETDESKWALLPAPER = 0x0073
    SPI_SETDESKWALLPAPER = 0x0014
    SPIF_SENDCHANGE = 0x0002

    _class_registered = False
    _wndproc_ref = None

    def __init__(self, all_monitors=False):
        self.all_monitors = all_monitors
        self.hwnd = None
        self.parent = None
        self.insert_after = None
        self.attached = False
        self.win_dc = None
        self.mem_dc = None
        self.dib = None
        self.bits = ctypes.c_void_p()
        self.dib_view = None
        self.size = (0, 0)
        self._msg = MSG()
        self.orig_wallpaper = self._get_wallpaper()

    @classmethod
    def _ensure_class(cls):
        if cls._class_registered:
            return
        def wndproc(hwnd, msg, wp, lp):
            if msg == cls.WM_ERASEBKGND:
                return 1
            return user32.DefWindowProcW(hwnd, msg, wp, lp)
        cls._wndproc_ref = WNDPROC(wndproc)
        wc = WNDCLASSW(
            lpfnWndProc=cls._wndproc_ref,
            hInstance=kernel32.GetModuleHandleW(None),
            hbrBackground=None,
            lpszClassName=cls.CLASS_NAME,
        )
        user32.RegisterClassW(ctypes.byref(wc))
        cls._class_registered = True

    def _get_wallpaper(self):
        buf = ctypes.create_unicode_buffer(520)
        if user32.SystemParametersInfoW(self.SPI_GETDESKWALLPAPER, 520, buf, 0):
            return buf.value
        return ""

    def _find_host(self):
        progman = user32.FindWindowW("Progman", None)
        if not progman:
            return None, None
        res = ctypes.c_ulong()
        user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0, 1000, ctypes.byref(res))
        user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0x0, 1000, ctypes.byref(res))

        defview_host = ctypes.c_void_p(0)
        defview = ctypes.c_void_p(0)

        def cb(hwnd, _):
            sdv = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
            if sdv:
                defview_host.value = hwnd
                defview.value = sdv
                return False
            return True

        user32.EnumWindows(WNDENUMPROC(cb), 0)

        # Classic Win10 / Win11 <=23H2: sibling top-level WorkerW right after DefView host
        if defview_host.value:
            sibling = user32.FindWindowExW(None, defview_host.value, "WorkerW", None)
            if sibling:
                return sibling, None

        # Win11 24H2/25H2 raised desktop: SHELLDLL_DefView & WorkerW are children of Progman
        if defview_host.value == progman and defview.value:
            return progman, defview.value

        child_w = user32.FindWindowExW(progman, None, "WorkerW", None)
        if child_w:
            return child_w, None
        return progman, None

    def _target_rect(self):
        if self.all_monitors:
            return 0, 0, user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        vx = user32.GetSystemMetrics(76)
        vy = user32.GetSystemMetrics(77)
        return -vx, -vy, sw, sh

    def create_and_attach(self):
        self._ensure_class()
        parent, insert_after = self._find_host()
        if not parent:
            return None
        self.parent = parent
        self.insert_after = insert_after
        x, y, w, h = self._target_rect()
        self.size = (w, h)

        ex = self.WS_EX_LAYERED | self.WS_EX_TOOLWINDOW | self.WS_EX_NOACTIVATE
        st = self.WS_CHILD | self.WS_VISIBLE | self.WS_CLIPSIBLINGS
        hinst = kernel32.GetModuleHandleW(None)
        self.hwnd = user32.CreateWindowExW(
            ex, self.CLASS_NAME, "CrimsonHunterWallpaper", st, x, y, w, h, parent, None, hinst, None
        )
        if not self.hwnd:
            return None

        user32.SetLayeredWindowAttributes(self.hwnd, 0, 255, self.LWA_ALPHA)
        flags = self.SWP_FRAMECHANGED | self.SWP_NOACTIVATE | self.SWP_SHOWWINDOW
        if insert_after:
            user32.SetWindowPos(self.hwnd, insert_after, x, y, w, h, flags)
        else:
            user32.SetWindowPos(self.hwnd, None, x, y, w, h, flags | self.SWP_NOZORDER)

        # Allocate bottom-up 32-bit BGRA DIB (matches OpenGL bottom-up origin with zero flip)
        self.win_dc = user32.GetDC(self.hwnd)
        self.mem_dc = gdi32.CreateCompatibleDC(self.win_dc)
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = h  # positive = bottom-up
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        self.dib = gdi32.CreateDIBSection(
            self.mem_dc, ctypes.byref(bmi), 0, ctypes.byref(self.bits), None, 0
        )
        gdi32.SelectObject(self.mem_dc, self.dib)
        self.dib_view = (ctypes.c_char * (w * h * 4)).from_address(self.bits.value)
        self.attached = True
        return self.hwnd

    def pump_messages(self):
        while user32.PeekMessageW(ctypes.byref(self._msg), self.hwnd, 0, 0, self.PM_REMOVE):
            user32.TranslateMessage(ctypes.byref(self._msg))
            user32.DispatchMessageW(ctypes.byref(self._msg))

    def present_from_fbo(self, fbo):
        if not self.attached:
            return
        self.pump_messages()
        fbo.read_into(self.dib_view, components=4)
        gdi32.BitBlt(self.win_dc, 0, 0, self.size[0], self.size[1], self.mem_dc, 0, 0, self.SRCCOPY)

    def detach(self):
        if self.dib:
            gdi32.DeleteObject(self.dib)
            self.dib = None
        if self.mem_dc:
            gdi32.DeleteDC(self.mem_dc)
            self.mem_dc = None
        if self.win_dc and self.hwnd:
            user32.ReleaseDC(self.hwnd, self.win_dc)
            self.win_dc = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        if self.attached:
            self.attached = False
            if self.orig_wallpaper:
                user32.SystemParametersInfoW(
                    self.SPI_SETDESKWALLPAPER, 0, self.orig_wallpaper, self.SPIF_SENDCHANGE
                )


class GlobalHotkeys:
    """Official Win32 RegisterHotKey listener for wallpaper mode (no keyboard hooks)."""
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012

    BINDINGS = [
        (1, ord("H"), "hunt"),
        (2, ord("B"), "blink"),
        (3, ord("G"), "glitch"),
        (4, ord("O"), "outline"),
        (5, ord("P"), "pause"),
        (6, ord("Q"), "quit"),
    ]

    def __init__(self, cmd_queue):
        self.q = cmd_queue
        self.tid = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, self.WM_QUIT, 0, 0)

    def _run(self):
        self.tid = kernel32.GetCurrentThreadId()
        mods = self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT
        id_map = {}
        for hid, vk, name in self.BINDINGS:
            if user32.RegisterHotKey(None, hid, mods, vk):
                id_map[hid] = name
        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY:
                act = id_map.get(int(msg.wParam))
                if act:
                    self.q.put(act)
        for hid in id_map:
            user32.UnregisterHotKey(None, hid)


def make_tray_icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (10, 0, 4, 255))
    d = ImageDraw.Draw(img)
    # Minimal crimson hunter eye emblem
    d.polygon([(4, 24), (32, 16), (60, 26), (32, 48)], fill=(205, 16, 36, 255))
    d.ellipse((21, 21, 43, 43), fill=(250, 235, 235, 255), outline=(140, 8, 22, 255), width=2)
    d.ellipse((27, 25, 37, 39), fill=(8, 0, 2, 255))
    d.ellipse((28, 26, 32, 30), fill=(255, 255, 255, 255))
    return img


def start_tray(cmd_queue, state):
    try:
        import pystray
    except Exception:
        return None
    try:
        icon_img = make_tray_icon_image()
    except Exception:
        return None

    menu = pystray.Menu(
        pystray.MenuItem("Hunt Animation (3s)  [Ctrl+Alt+H]", lambda ic, it: cmd_queue.put("hunt")),
        pystray.MenuItem("Blink  [Ctrl+Alt+B]", lambda ic, it: cmd_queue.put("blink")),
        pystray.MenuItem("Glitch Burst  [Ctrl+Alt+G]", lambda ic, it: cmd_queue.put("glitch")),
        pystray.MenuItem(
            "Face Sketch Outline  [Ctrl+Alt+O]",
            lambda ic, it: cmd_queue.put("outline"),
            checked=lambda it: state["outline"],
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Pause Rendering  [Ctrl+Alt+P]",
            lambda ic, it: cmd_queue.put("pause"),
            checked=lambda it: state["paused"],
        ),
        pystray.MenuItem("Exit Wallpaper  [Ctrl+Alt+Q]", lambda ic, it: cmd_queue.put("quit")),
    )
    icon = pystray.Icon("crimson_eyes_hunter", icon_img, "Eyes - Crimson Hunter (Live Wallpaper)", menu)
    threading.Thread(target=icon.run, daemon=True).start()
    return icon


# --------------------------------------------------------------------------------------
# Shaders
# --------------------------------------------------------------------------------------
VERT = """
#version 330
in vec2 in_pos;
void main(){ gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

NOISE = """
float hash13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
float vnoise(vec3 p){
    vec3 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
    return mix(mix(mix(hash13(i),               hash13(i+vec3(1,0,0)), f.x),
                   mix(hash13(i+vec3(0,1,0)),   hash13(i+vec3(1,1,0)), f.x), f.y),
               mix(mix(hash13(i+vec3(0,0,1)),   hash13(i+vec3(1,0,1)), f.x),
                   mix(hash13(i+vec3(0,1,1)),   hash13(i+vec3(1,1,1)), f.x), f.y), f.z);
}
float fbm(vec3 p){ float a = 0.5, s = 0.0; for(int i=0;i<5;i++){ s += a*vnoise(p); p = p*2.03 + vec3(1.7,9.2,3.1); a *= 0.5; } return s / 0.96875; }
float fbm3(vec3 p){ float a = 0.5, s = 0.0; for(int i=0;i<3;i++){ s += a*vnoise(p); p = p*2.07 + vec3(4.1,1.3,7.7); a *= 0.5; } return s / 0.875; }
"""

SCENE_FRAG = """
#version 330
uniform vec2  uRes;
uniform float uTime, uYawL, uYawR, uPitch, uPupil, uLid, uThreat, uGlitch, uHunt, uOutline;
out vec4 frag;
""" + NOISE + """
const float R    = 1.55;     // eyeball radius (eye-local units)
const float IRIS = 0.435;    // angular radius of the iris (rad)
const vec3  LDIR_W = normalize(vec3(-0.45, 0.55, 0.75));   // world light (upper-left)
const vec3  CRIM = vec3(0.78, 0.03, 0.09);
const vec3  INK  = vec3(0.02, 0.0, 0.005);
const float EYE_X = 0.88, EYE_Y = -0.16, EYE_S = 0.62;     // eye centres & scale
const float TILT  = 0.44;    // steep positive hunter V-tilt (rad, ~25 deg)

mat3 eyeRot(float yaw, float pitch){
    float cy = cos(yaw), sy = sin(yaw), cp = cos(pitch), sp = sin(pitch);
    mat3 ry = mat3(cy,0.0,-sy,  0.0,1.0,0.0,  sy,0.0,cy);
    mat3 rx = mat3(1.0,0.0,0.0, 0.0,cp,-sp,   0.0,sp,cp);
    return ry * rx;   // local +Z -> gaze direction (yaw + = right, pitch + = up)
}

vec3 irisTex(float s, float phi, float r){
    vec2 cs = vec2(cos(phi), sin(phi));
    vec3 white = vec3(0.80, 0.70, 0.70);
    float fib    = vnoise(vec3(cs*42.0, s*3.5));                // fine radial fibres
    float fib2   = vnoise(vec3(cs*90.0, s*1.5 + 4.0));
    float streak = fbm(vec3(cs*13.0, s*1.4 + 3.0));             // crimson streaks
    float spokes = fbm3(vec3(cs*5.5,  s*0.6 + 11.0));           // big crimson wedges
    float red = smoothstep(0.50, 0.63, streak) * smoothstep(0.04, 0.22, s) * smoothstep(1.0, 0.62, s);
    red = max(red, smoothstep(0.54, 0.60, spokes) * smoothstep(0.10, 0.45, s) * smoothstep(0.97, 0.70, s));
    red = max(red, 0.85*smoothstep(0.70, 0.78, fib2) * smoothstep(0.15,0.4,s) * smoothstep(0.9,0.6,s));
    red = clamp(red * (0.95 + 0.35*uThreat), 0.0, 1.0);
    vec3 c = mix(white, CRIM, red);
    c *= 0.78 + 0.34*fib;
    // collarette (zig-zag ring)
    float zz = 0.30 + 0.035*sin(phi*17.0 + 2.0*fbm3(vec3(cs*3.0, 1.0)));
    c = mix(c, CRIM*0.55, 0.75*smoothstep(0.03, 0.0, abs(s - zz)));
    // crypts
    float cr = vnoise(vec3(cs*10.0, s*6.0 + 7.0));
    c *= 1.0 - 0.30*smoothstep(0.78, 0.86, cr)*step(s, 0.85)*step(0.12, s);
    // pupillary ruff
    c *= mix(0.18, 1.0, smoothstep(0.0, 0.07, s));
    // outer iris darkening towards limbus
    c *= mix(1.0, 0.55, smoothstep(0.75, 0.92, s));
    return c;
}

vec3 scleraTex(vec3 l, float theta){
    vec3 w = vec3(0.70, 0.62, 0.61);
    float v1 = fbm(l*3.2 + vec3(2.0, 0.0, 1.0));
    float v2 = fbm(l*6.5 + vec3(5.0, 3.0, 0.0));
    float v3 = fbm3(l*13.0 + vec3(1.0, 8.0, 2.0));
    float r1 = 1.0 - abs(v1 - 0.5)*2.0;
    float r2 = 1.0 - abs(v2 - 0.5)*2.0;
    float r3 = 1.0 - abs(v3 - 0.5)*2.0;
    float edge = smoothstep(0.42, 1.05, theta);
    float veins = smoothstep(0.935, 0.985, r1)*(0.35 + 0.9*edge)
                + smoothstep(0.950, 0.990, r2)*edge*0.85
                + smoothstep(0.960, 0.995, r3)*edge*edge*0.6;
    veins *= 0.65 + 0.9*uThreat;
    float blush = smoothstep(0.55, 1.25, theta)*0.55 + (fbm3(l*2.0) - 0.5)*0.3;
    vec3 c = mix(w, vec3(0.70, 0.30, 0.32), clamp(blush*(0.70 + 0.6*uThreat), 0.0, 1.0));
    return mix(c, vec3(0.72, 0.02, 0.07), clamp(veins, 0.0, 1.0));
}

// p   : eye-LOCAL coords, +x = outer corner (temple), -x = inner corner (nose)
// yaw : gaze yaw in local frame, m : +1 screen-right eye / -1 mirrored screen-left eye
vec4 eyeScene(vec2 p, float yaw, float m){
    float t = uTime;
    vec3 L  = normalize(vec3(LDIR_W.x*m, LDIR_W.y, LDIR_W.z));
    vec3 L2 = normalize(vec3(0.55*m, 0.25, 0.8));

    // ---------------- eyelid geometry (steep V-slashed hunter eyes, centered on eyeball) ----------------
    float ca = cos(TILT), sa = sin(TILT);
    vec2 ps = p - vec2(0.0, 0.34);
    vec2 q = vec2(ca*ps.x + sa*ps.y, -sa*ps.x + ca*ps.y);
    float W  = 1.30;
    float xn = q.x / W;
    float f  = clamp(1.0 - xn*xn, 0.0, 1.0);
    float look = uPitch / 0.27;
    float yUo = 0.10*f*(1.0 - 0.08*xn) + 0.08*look*f;              // razor-straight slashing upper lid
    float yL  = -0.88*pow(f, 0.85)*(1.0 - 0.14*xn) + 0.03*look*f;  // deep curved lower lid with sharp tips
    float yU  = mix(yL + 0.008, yUo, uLid);
    float dU = q.y - yU;
    float dL = yL - q.y;
    bool  open = (dU < 0.0) && (dL < 0.0) && (f > 0.0);
    bool  upperSide = q.y > 0.5*(yU + yL);
    float edgeD = upperSide ? dU : dL;
    edgeD = max(edgeD, (abs(xn) - 1.0)*W);

    vec3 col;
    if (open) {
        // ---------------- 3D eyeball ----------------
        float z = sqrt(max(R*R - dot(p, p), 0.0));
        vec3 n  = normalize(vec3(p, z));
        mat3 M  = eyeRot(yaw, uPitch);
        vec3 l  = transpose(M) * n;           // inverse-rotate the sphere normal
        float theta = acos(clamp(l.z, -1.0, 1.0));
        float phi   = atan(l.y, l.x);
        float r     = theta / IRIS;

        // cornea refraction: iris seen slightly magnified
        float rI = r * (1.0 - 0.06*smoothstep(1.1, 0.0, r));
        float rp = min(0.32 * uPupil, 0.40);
        float pe = rp * (1.0 + 0.06*(vnoise(vec3(cos(phi)*5.0, sin(phi)*5.0, t*0.3)) - 0.5));
        // predatory vertical oval pupil in OVERDRIVE
        pe *= 1.0 + uThreat*(0.24*sin(phi)*sin(phi) - 0.22*cos(phi)*cos(phi));
        // radial warp: iris pattern compresses / stretches with the pupil
        float s = clamp((rI - pe) / (1.0 - pe), 0.0, 1.0);
        vec3 ic = irisTex(s, phi, rI);
        vec3 sc = scleraTex(l, theta);
        col = mix(ic, sc, smoothstep(0.985, 1.06, r));
        float ring = smoothstep(0.86, 0.97, r) * (1.0 - smoothstep(1.00, 1.11, r));
        col = mix(col, INK*2.0, ring*0.96);
        float pm = 1.0 - smoothstep(pe - 0.012, pe + 0.012, rI);
        col = mix(col, vec3(0.012, 0.0, 0.004), pm);

        // darker lighting + heavy upper hood shadow
        float ndl = max(dot(n, L), 0.0);
        col *= 0.42 + 0.55*ndl;
        col *= mix(0.55, 1.0, smoothstep(R*0.98, R*0.6, length(p)));
        float occU = smoothstep(0.0, 0.16, -dU);
        float occL = smoothstep(0.0, 0.09, -dL);
        col *= mix(0.22, 1.0, occU) * mix(0.45, 1.0, occL);
        // inner corner (caruncle)
        float car = smoothstep(-0.80, -0.96, xn);
        col = mix(col, vec3(0.55, 0.08, 0.12)*(0.55 + 0.6*fbm3(vec3(q*18.0, 3.0))), car);

        // glowing iris
        float irisM = smoothstep(1.0, 0.9, r) * smoothstep(pe, pe + 0.08, rI);
        col += CRIM * 0.26 * (0.4 + 0.6*max(uThreat, uHunt)) * irisM * mix(0.30, 1.0, occU);

        // cornea specular
        if (r < 1.2) {
            vec3 nc = normalize(M * normalize(vec3(l.xy*2.1, l.z)));
            vec3 rf = reflect(vec3(0.0, 0.0, -1.0), nc);
            float sp = pow(max(dot(rf, L), 0.0), 160.0);
            float sp2 = pow(max(dot(rf, L2), 0.0), 900.0);
            col += vec3(1.0, 0.97, 0.96) * (1.8*sp + 0.9*sp2) * smoothstep(1.2, 0.9, r) * mix(0.35, 1.0, occU);
        }
        // wet sheen on sclera
        vec3 rs = reflect(vec3(0.0, 0.0, -1.0), n);
        col += vec3(0.20) * pow(max(dot(rs, L), 0.0), 45.0) * occU;
    } else {
        // ---------------- eyelids / skin (gothic xerox ink) ----------------
        float warpN = fbm3(vec3(q*2.2, 1.0));
        float wr  = fbm(vec3(q.x*2.6, edgeD*13.0 + warpN*2.4, 0.5));
        float wr2 = fbm3(vec3(q.x*7.0, edgeD*30.0 + warpN*3.0, 4.0));
        float pores = vnoise(vec3(q*60.0, 2.0));
        float folds = smoothstep(0.60, 0.72, wr) * 0.9 + smoothstep(0.68, 0.76, wr2) * 0.5;
        float near = smoothstep(1.0, 0.05, edgeD);
        float lowerLit = upperSide ? 0.75 : 1.25;
        float side = 0.75 + 0.45*smoothstep(0.4, -1.2, q.x);
        float lum = clamp(1.25 * folds * (0.55 + 0.7*pores) * near * lowerLit * side, 0.0, 1.2) * 0.8;
        vec3 skinDark = vec3(0.07, 0.004, 0.012);
        vec3 skinLit  = mix(vec3(0.85, 0.70, 0.68), CRIM, smoothstep(0.35, 0.75, fbm3(vec3(q*4.0, 9.0))));
        col = mix(skinDark * (0.4 + 0.8*near), skinLit, clamp(lum, 0.0, 1.0));

        // hooded upper crease & far darkness
        float crease = abs(edgeD - (0.20 + 0.04*sin(q.x*3.0)));
        col *= mix(0.15, 1.0, smoothstep(0.0, 0.05, crease));
        col *= smoothstep(1.25, 0.25, edgeD);

        if (upperSide) {
            // lash line + winged outer eyelashes
            col *= smoothstep(0.012, 0.06, edgeD);
            float u = xn;
            float a = u*70.0 - edgeD*(70.0*u + 10.0) - edgeD*edgeD*40.0*sign(u) + 0.3*sin(u*40.0);
            float len = 0.23 * (0.6 + 0.4*hash12(vec2(floor(a), 3.0))) * f;
            len *= 1.0 + 0.5*smoothstep(0.2, 0.9, xn);
            float strand = smoothstep(0.30, 0.08, abs(fract(a) - 0.5)) * smoothstep(len, 0.0, edgeD);
            col = mix(col, vec3(0.0), clamp(strand*1.2, 0.0, 1.0));
        } else {
            // wet waterline + lower lashes
            float wl = smoothstep(0.035, 0.0, edgeD) * smoothstep(0.0, 0.25, f);
            col = mix(col, vec3(0.70, 0.24, 0.28)*(0.6 + 0.6*vnoise(vec3(q*40.0, 1.0))), wl*0.9);
            col += vec3(0.85) * smoothstep(0.012, 0.0, abs(edgeD - 0.012)) * 0.55 * smoothstep(0.5, -0.6, q.x) * smoothstep(0.0, 0.25, f);
            float a = xn*60.0 + edgeD*(18.0*xn);
            float strand = smoothstep(0.25, 0.05, abs(fract(a) - 0.5)) * smoothstep(0.09, 0.035, edgeD) * step(0.035, edgeD);
            col = mix(col, vec3(0.0), strand*0.9);
        }

        // outer liner flick (dark wing beyond outer corner + thin crimson rim above)
        float lx = q.x - W*0.92;
        float wing = step(0.0, lx) * smoothstep(0.42, 0.0, lx)
                   * smoothstep(0.05*(1.0 - lx/0.42) + 0.005, 0.0, abs(q.y - 0.22*lx));
        col = mix(col, vec3(0.0), wing);
        float rim = smoothstep(0.012, 0.0, abs(q.y - 0.22*lx - 0.05*(1.0 - lx/0.42)))
                  * step(0.0, lx) * smoothstep(0.42, 0.0, lx);
        col += CRIM * 0.6 * rim;
    }
    return vec4(col, edgeD);
}

vec3 faceSketch(vec2 p, float eyeEdge){
    // subtle dark-manga / gothic ink face contours around the eyes (never inside the eyes)
    float mask = smoothstep(0.06, 0.24, eyeEdge);
    if (mask <= 0.001) return vec3(0.0);

    // gentle organic hand-drawn warp + broken ink pen pressure
    vec2 w = (vec2(fbm3(vec3(p*3.2, 1.3)), fbm3(vec3(p*3.2, 7.1))) - 0.5) * 0.045;
    vec2 q = p + w;
    float ax = abs(q.x);
    float pen = smoothstep(0.24, 0.76, fbm3(vec3(p*8.5, 4.2)));
    float hatch = 0.65 + 0.35*smoothstep(0.30, 0.70, sin((p.x*sign(p.x) + p.y*1.4)*46.0));
    float litSide = smoothstep(0.35, -0.55, p.x);   // upper-left key light

    // 1. Nose bridge & subtle tip/nostril wings
    float ny = clamp((-q.y - 0.30) / 0.58, 0.0, 1.0);
    float noseX = 0.105 - 0.015*sin(ny*3.14159) + 0.075*pow(ny, 2.1);
    float nose = smoothstep(0.030, 0.004, abs(ax - noseX))
               * smoothstep(-0.26, -0.38, q.y) * smoothstep(-0.95, -0.76, q.y);
    float tipY = -0.89 + 0.045*smoothstep(0.0, 0.18, ax);
    float noseTip = smoothstep(0.024, 0.004, abs(q.y - tipY))
                  * smoothstep(0.24, 0.14, ax) * smoothstep(0.02, 0.07, ax);

    // 2. Supraorbital brow-ridge bone contour + glabella frown lines
    float ridgeY = -0.06 + 0.50*ax - 0.07*max(0.0, ax - 1.05)*max(0.0, ax - 1.05);
    float browRidge = smoothstep(0.042, 0.006, abs(q.y - ridgeY))
                    * smoothstep(0.11, 0.26, ax) * smoothstep(1.66, 1.34, ax);
    float frownX = 0.075 + 0.055*(q.y + 0.06);
    float frown = smoothstep(0.024, 0.004, abs(ax - frownX))
                * smoothstep(-0.14, 0.0, q.y) * smoothstep(0.32, 0.14, q.y);

    // 3. Sharp sculpted hunter cheekbones sweeping down-inward under outer eyes
    float cy = clamp((-q.y - 0.14) / 0.72, 0.0, 1.0);
    float cheekX = 1.56 - 0.56*pow(cy, 0.88);
    float cheek = smoothstep(0.042, 0.006, abs(ax - cheekX))
                * smoothstep(-0.12, -0.28, q.y) * smoothstep(-0.90, -0.68, q.y);

    // 4. Outer temple / cheek / angular jawline silhouette
    float jawX = 1.71 - 0.16*smoothstep(0.18, 0.90, q.y)
               - 0.34*pow(clamp((-q.y - 0.05)/0.95, 0.0, 1.0), 1.45);
    float jaw = smoothstep(0.045, 0.007, abs(ax - jawX))
              * smoothstep(0.92, 0.62, q.y) * smoothstep(-0.97, -0.68, q.y);

    float stroke = max(max(nose*0.85, noseTip*0.75), max(browRidge*0.90, frown*0.75));
    stroke = max(stroke, max(cheek*0.70, jaw*0.78));
    stroke *= (0.45 + 0.65*pen) * hatch * mask;

    vec3 inkCol = mix(CRIM * 0.72, vec3(0.76, 0.56, 0.56), 0.35*litSide + 0.20*browRidge);
    // slight extra crispness on the nose bridge & brow ridge
    float boost = 0.58 + 0.18*uThreat;
    return inkCol * stroke * boost;
}

vec3 scene(vec2 p){
    float m = p.x >= 0.0 ? 1.0 : -1.0;
    vec2 lp = vec2((p.x - m*EYE_X)*m, p.y - EYE_Y) / EYE_S;
    float yaw = (m > 0.0) ? uYawR : uYawL;
    vec4 res = eyeScene(lp, m*yaw, m);
    vec3 col = res.rgb;
    // keep the centre nose-bridge seam clean & dark on skin
    if (res.a > 0.0) col *= mix(0.18, 1.0, smoothstep(0.0, 0.16, abs(p.x)));
    if (uOutline > 0.5) col += faceSketch(p, res.a);
    col *= smoothstep(2.45, 0.55, length(p*vec2(0.42, 0.88)));   // darker vignette, preserves outer face sketch
    return col;
}

void main(){
    vec2 uv = gl_FragCoord.xy / uRes;
    float aspect = uRes.x / uRes.y;
    vec2 p = (uv*2.0 - 1.0) * vec2(aspect, 1.0);
    // slice glitch
    if (uGlitch > 0.01) {
        float band = floor(p.y*22.0);
        float gt = floor(uTime*18.0);
        float h = hash12(vec2(band, gt));
        if (h < uGlitch*0.22) p.x += (hash12(vec2(band, gt + 5.0)) - 0.5) * 0.35 * uGlitch;
    }
    frag = vec4(scene(p), 1.0);
}
"""

CELL_FRAG = """
#version 330
uniform sampler2D uScene;
uniform sampler2D uCov;
uniform vec2  uGrid;
uniform int   uN;
uniform float uTime, uThreat;
out vec4 frag;
""" + NOISE + """
const float BAYER[16] = float[16](0.,8.,2.,10.,12.,4.,14.,6.,3.,11.,1.,9.,15.,7.,13.,5.);
void main(){
    ivec2 cell = ivec2(gl_FragCoord.xy);
    vec2 cs = 1.0 / uGrid;
    float L[6];
    vec3 csum = vec3(0.0);
    for (int sy = 0; sy < 3; sy++)
    for (int sx = 0; sx < 2; sx++) {
        float acc = 0.0;
        for (int j = 0; j < 3; j++)
        for (int i = 0; i < 3; i++) {
            vec2 o = vec2((float(sx) + (float(i) + 0.5)/3.0) / 2.0,
                          (float(sy) + (float(j) + 0.5)/3.0) / 3.0);
            vec3 c = texture(uScene, (vec2(cell) + o) * cs).rgb;
            csum += c;
            float lum = dot(c, vec3(0.30, 0.59, 0.11));
            float mx  = max(c.r, max(c.g, c.b));
            acc += mix(lum, mx, 0.22);
        }
        L[(2 - sy)*2 + sx] = acc / 9.0;
    }
    // Gothic xerox contrast curve + ordered dither + paper grain
    float d = (BAYER[(cell.x & 3) + (cell.y & 3)*4] / 16.0 - 0.47) * 0.07;
    float grain = (hash12(vec2(cell) + floor(uTime*30.0)) - 0.5) * 0.035;
    float meanL = 0.0;
    for (int k = 0; k < 6; k++) {
        float v = clamp((L[k] - 0.05) / 0.90 + d + grain, 0.0, 1.0);
        L[k] = pow(v, 1.05);
        meanL += L[k];
    }
    meanL /= 6.0;

    // shape-aware glyph match
    int best = 0; float bestE = 1e9;
    for (int g = 0; g < uN; g++) {
        vec3 a = texelFetch(uCov, ivec2(g, 0), 0).rgb;
        vec3 b = texelFetch(uCov, ivec2(g, 1), 0).rgb;
        float e = 0.0, m = (a.x+a.y+a.z+b.x+b.y+b.z)/6.0;
        e += (a.x-L[0])*(a.x-L[0]) + (a.y-L[1])*(a.y-L[1]) + (a.z-L[2])*(a.z-L[2]);
        e += (b.x-L[3])*(b.x-L[3]) + (b.y-L[4])*(b.y-L[4]) + (b.z-L[5])*(b.z-L[5]);
        e += 3.0*(m - meanL)*(m - meanL);
        if (e < bestE) { bestE = e; best = g; }
    }

    // 3-tone ramp: black / crimson / white
    vec3 avg = csum / 54.0;
    float mx = max(avg.r, max(avg.g, avg.b));
    float mn = min(avg.r, min(avg.g, avg.b));
    float sat = (mx - mn) / (mx + 1e-4);
    vec3 CRIM  = vec3(0.90, 0.07, 0.16);
    vec3 WHITE = vec3(0.97, 0.94, 0.93);
    vec3 tone = mix(WHITE, CRIM, smoothstep(0.16, 0.42, sat));
    tone = mix(tone, vec3(0.45, 0.02, 0.06), smoothstep(0.12, 0.0, mx));   // ink-dark crimson
    float br = 0.28 + 0.80*smoothstep(0.03, 0.66, mx);
    frag = vec4(tone * br, float(best));
}
"""

FINAL_FRAG = """
#version 330
uniform sampler2D uCells;
uniform sampler2D uAtlas;
uniform vec2  uGrid, uRes;
uniform int   uN;
uniform float uTime, uGlitch, uThreat, uBGRA;
out vec4 frag;
""" + NOISE + """
float glyph(float gi, vec2 local, float dx){
    vec2 a = vec2((gi + clamp(local.x + dx, 0.0, 1.0)) / float(uN), 1.0 - local.y);
    return texture(uAtlas, a).r;
}
void main(){
    vec2 fc = gl_FragCoord.xy;
    vec2 cellPx = uRes / uGrid;
    vec2 cf = fc / cellPx;
    ivec2 cell = ivec2(floor(cf));
    vec2 local = fract(cf);

    // row-tear glitch
    float gt = floor(uTime*24.0);
    float row = float(cell.y);
    int shift = 0;
    float hb = hash12(vec2(floor(row/3.0)*1.37, gt));
    if (hb < uGlitch*0.16) shift = int(floor((hash12(vec2(row, gt + 7.0)) - 0.5) * 14.0 * uGlitch));
    ivec2 c = clamp(cell + ivec2(shift, 0), ivec2(0), ivec2(uGrid) - 1);
    vec4 cd = texelFetch(uCells, c, 0);

    // chromatic split (stronger in OVERDRIVE)
    float ca = (0.06 + 0.22*uGlitch) * (1.0 / max(cellPx.x/8.0, 0.5));
    float mR = glyph(cd.a, local, ca);
    float mG = glyph(cd.a, local, 0.0);
    float mB = glyph(cd.a, local, -ca);
    vec3 col = vec3(cd.r*mR, cd.g*mG, cd.b*mB) * 1.12;

    // cyan / green glitch sparks
    float hs = hash12(vec2(c) + gt*0.731);
    if (hs < 0.0015 + 0.03*uGlitch && mG > 0.05)
        col = mix(vec3(0.15, 0.95, 0.80), vec3(0.35, 1.0, 0.45), hash12(vec2(c)+3.0)) * mG;

    // crimson glow (blurred cell colours)
    vec2 uv = fc / uRes;
    vec2 px = 1.0 / uGrid;
    vec3 glow = vec3(0.0);
    for (int j = -2; j <= 2; j++)
    for (int i = -2; i <= 2; i++) {
        float w = exp(-float(i*i + j*j) * 0.35);
        glow += texture(uCells, uv + vec2(i, j)*px*1.2).rgb * w;
    }
    glow /= 10.0;
    vec3 bg = vec3(0.008, 0.0, 0.002);
    col = bg + col + glow * vec3(0.55, 0.06, 0.10) * 0.60;

    // subtle scanline + vignette + flicker
    col *= 0.94 + 0.06*sin(fc.y*3.14159);
    vec2 v = uv - 0.5;
    col *= 1.0 - 0.48*dot(v, v)*1.6;
    col *= 0.985 + 0.015*sin(uTime*60.0);
    vec3 outc = clamp(col, 0.0, 1.0);
    frag = uBGRA > 0.5 ? vec4(outc.b, outc.g, outc.r, 1.0) : vec4(outc, 1.0);
}
"""

# --------------------------------------------------------------------------------------
# Glyph atlas (real font coverage -> shape matching)
# --------------------------------------------------------------------------------------
CHARSET = (" .'`,:;-_~^\"!i|l/\\()[]{}<>+=*?rtfjcvxzunsoeaIJ1L7TYCVXZ"
           "kyhdbqpgwmUQO0AHKNEFGPRSD#%&MW8B@$")


def build_atlas(cw, ch):
    font = None
    for name in ("consolas", "cascadiamono", "lucidaconsole", "couriernew"):
        path = pygame.font.match_font(name, bold=True)
        if path:
            size = int(ch * 1.25)
            while size > 4:
                f = pygame.font.Font(path, size)
                f.set_bold(False)
                gw, gh = f.size("@")
                if gw <= cw and f.get_ascent() + f.get_descent() * 0 <= ch * 1.02:
                    font = f
                    break
                size -= 1
            if font:
                break
    if font is None:
        font = pygame.font.Font(None, ch)

    chars = list(dict.fromkeys(CHARSET))
    n = len(chars)
    atlas = np.zeros((ch, n * cw), np.float32)
    cov = np.zeros((n, 6), np.float32)
    for i, chx in enumerate(chars):
        surf = pygame.Surface((cw, ch))
        surf.fill((0, 0, 0))
        g = font.render(chx, True, (255, 255, 255), (0, 0, 0))
        gx = (cw - g.get_width()) // 2
        gy = (ch - font.get_height()) // 2 + max(0, (font.get_height() - ch) // 4)
        surf.blit(g, (gx, gy))
        arr = pygame.surfarray.array3d(surf)[:, :, 0].T.astype(np.float32) / 255.0  # (ch, cw)
        atlas[:, i * cw:(i + 1) * cw] = arr
        for r in range(3):
            for c in range(2):
                y0, y1 = int(round(r * ch / 3)), int(round((r + 1) * ch / 3))
                x0, x1 = int(round(c * cw / 2)), int(round((c + 1) * cw / 2))
                cov[i, r * 2 + c] = arr[y0:y1, x0:x1].mean()
    cov /= max(cov.max(), 1e-4)
    cov = np.clip(cov * 1.05, 0, 1)
    return atlas, cov, n


# --------------------------------------------------------------------------------------
# Eye behaviour (gaze, saccades, pupil, blink, threat, glitch)
# --------------------------------------------------------------------------------------
def spring(x, v, target, omega, dt):
    f = 1.0 + 2.0 * dt * omega
    oo = omega * omega
    hoo = dt * oo
    hhoo = dt * hoo
    inv = 1.0 / (f + hhoo)
    return (f * x + dt * v + hhoo * target) * inv, (v + hoo * (target - x)) * inv


EYE_X, EYE_Y, EYE_S, EYE_R = 0.88, -0.16, 0.62, 1.55   # must match SCENE_FRAG
VERGENCE = 0.00       # parallel straight gaze (no strabismus)
HUNT_DUR = 3.0


class EyeBrain:
    YAW_MAX, PITCH_MAX = 0.32, 0.24

    def __init__(self):
        self.yaw = self.pitch = 0.0
        self.vy = self.vp = 0.0
        self.goal_y = self.goal_p = 0.0
        self.micro = [0.0, 0.0]
        self.next_micro = 0.0
        self.pupil_scale = 1.0
        self.threat = 0.0
        self.blink = 0.0
        self.blink_t = -1.0
        self.next_blink = time.perf_counter() + random.uniform(1.5, 4.0)
        self.double = False
        self.glitch = 0.0
        self.burst_end = 0.0
        self.burst_amp = 0.0
        self.last_cursor = None
        self.last_move = time.perf_counter()
        self.wander = (0.0, 0.0)
        self.next_wander = 0.0
        self.speed = 0.0
        self.hunt_t = -1.0
        self.hunt_phase = ""
        self.hunt_locked = False
        self.squint = 0.0
        self.hunt_glow = 0.0

    def trigger_blink(self, now):
        if self.blink_t < 0:
            self.blink_t = now

    def trigger_glitch(self, now, dur=0.35, amp=0.8):
        self.burst_end = now + dur
        self.burst_amp = amp

    def trigger_hunt(self, now):
        self.hunt_t = now
        self.hunt_locked = False
        self.blink = 0.0
        self.blink_t = -1.0

    def update(self, now, dt, cur, win, screen_h, pupils_px):
        cx, cy = cur
        wx, wy, ww, wh = win
        fake = os.environ.get("CRIMSON_FAKE_CURSOR")
        if fake:
            fx, fy = (float(v) for v in fake.split(","))
            cx, cy = int(wx + fx * ww), int(wy + fy * wh)
            cur = (cx, cy)
        # --- cursor activity
        if self.last_cursor is not None:
            d = math.hypot(cx - self.last_cursor[0], cy - self.last_cursor[1])
            self.speed = self.speed * 0.85 + (d / max(dt, 1e-4)) * 0.15
            if d > 0.5:
                self.last_move = now
        self.last_cursor = (cx, cy)

        # --- hunt animation (left -> right -> lock on viewer, 3.0 s)
        hunting = self.hunt_t >= 0.0 and (now - self.hunt_t) < HUNT_DUR
        if self.hunt_t >= 0.0 and not hunting:
            self.hunt_t = -1.0
            self.hunt_phase = ""
            self.next_blink = now + random.uniform(0.8, 1.6)
            self.last_move = now

        ht = 0.0
        sq_target = 0.0
        if hunting:
            e = now - self.hunt_t
            if e < 0.95:
                ty, tp = -0.30, 0.02
                self.hunt_phase = "LEFT"
                ht = 0.45
                sq_target = 0.05
            elif e < 1.90:
                ty, tp = +0.30, 0.02
                self.hunt_phase = "RIGHT"
                ht = 0.45
                sq_target = 0.05
            else:
                ty, tp = 0.0, 0.0
                self.hunt_phase = "LOCK"
                ht = 1.0
                sq_target = 0.06
                if not self.hunt_locked:
                    self.trigger_glitch(now, 0.28, 1.0)
                    self.hunt_locked = True
            self.goal_y, self.goal_p = ty, tp
            if self.hunt_phase == "LOCK":
                if now > self.next_micro:
                    self.micro = [random.uniform(-0.004, 0.004), random.uniform(-0.004, 0.004)]
                    self.next_micro = now + random.uniform(0.15, 0.45)
            else:
                self.micro = [0.0, 0.0]
            self.yaw, self.vy = spring(self.yaw, self.vy, self.goal_y + self.micro[0], 20.0, dt)
            self.pitch, self.vp = spring(self.pitch, self.vp, self.goal_p + self.micro[1], 20.0, dt)
        else:
            # --- gaze target (look EXACTLY at the cursor)
            ex, ey = wx + ww * 0.5, wy + wh * 0.5
            D = 0.80 * screen_h
            ty = max(-self.YAW_MAX, min(self.YAW_MAX, math.atan2(cx - ex, D)))
            tp = max(-self.PITCH_MAX, min(self.PITCH_MAX, -math.atan2(cy - ey, D)))
            if now - self.last_move > 3.5:                                  # idle wander
                if now > self.next_wander:
                    self.wander = (random.uniform(-0.25, 0.25), random.uniform(-0.15, 0.15))
                    self.next_wander = now + random.uniform(1.2, 3.0)
                ty, tp = self.wander
            # saccade vs pursuit
            err = math.hypot(ty - self.goal_y, tp - self.goal_p)
            if err > 0.045:
                self.goal_y, self.goal_p = ty, tp
            else:
                k = min(1.0, dt * 4.0)
                self.goal_y += (ty - self.goal_y) * k
                self.goal_p += (tp - self.goal_p) * k
            if now > self.next_micro:                                       # micro-saccades
                a = 0.006 + 0.01 * self.threat
                self.micro = [random.uniform(-a, a), random.uniform(-a, a)]
                self.next_micro = now + random.uniform(0.25, 0.9) * (0.5 if self.threat > 0.5 else 1.0)
            self.yaw, self.vy = spring(self.yaw, self.vy, self.goal_y + self.micro[0], 32.0, dt)
            self.pitch, self.vp = spring(self.pitch, self.vp, self.goal_p + self.micro[1], 32.0, dt)

        # --- threat (cursor near either pupil or hunt boost)
        inside = wx <= cx < wx + ww and wy <= cy < wy + wh
        tt = 0.0
        if inside:
            dpx = min(math.hypot(cx - (wx + px), cy - (wy + py)) for px, py in pupils_px)
            tt = max(0.0, 1.0 - dpx / (0.36 * wh)) ** 0.6
        tt = min(1.0, tt + min(0.35, self.speed / 12000.0) * (1.0 if inside else 0.3))
        if hunting:
            tt = max(tt, ht)
        rate = 7.0 if tt > self.threat else 1.6
        self.threat += (tt - self.threat) * min(1.0, dt * rate)

        # --- squint & hunt glow
        self.squint += (sq_target - self.squint) * min(1.0, dt * 6.0)
        if hunting and self.hunt_phase == "LOCK":
            self.hunt_glow += (1.0 - self.hunt_glow) * min(1.0, dt * 8.0)
        else:
            self.hunt_glow += (0.0 - self.hunt_glow) * min(1.0, dt * 1.5)

        # --- pupil (subtle hippus + threat constriction)
        hip = 0.025 * math.sin(now * 1.3) + 0.015 * math.sin(now * 2.9 + 1.0) + 0.008 * math.sin(now * 7.1)
        pt = 1.02 - 0.48 * self.threat + hip
        if self.blink > 0.6:
            pt += 0.05
        prate = 9.0 if pt < self.pupil_scale else 3.0
        self.pupil_scale += (pt - self.pupil_scale) * min(1.0, dt * prate)

        # --- blink (auto-blink suppressed while hunting)
        if not hunting and self.blink_t < 0 and now > self.next_blink:
            self.blink_t = now
        if self.blink_t >= 0:
            e = now - self.blink_t
            close, hold, opn = 0.075, 0.045, 0.17
            if e < close:
                self.blink = (e / close) ** 1.5
            elif e < close + hold:
                self.blink = 1.0
            elif e < close + hold + opn:
                x = (e - close - hold) / opn
                self.blink = 1.0 - (1 - (1 - x) ** 3)
            else:
                self.blink = 0.0
                self.blink_t = -1.0
                if not self.double and random.random() < 0.18:
                    self.double = True
                    self.next_blink = now + 0.12
                else:
                    self.double = False
                    self.next_blink = now + random.uniform(2.2, 6.0) * (0.6 if self.threat > 0.5 else 1.0)
        base_open = 1.0 - 0.12 * self.threat - self.squint
        lid_open = max(0.0, min(1.0, base_open * (1.0 - self.blink)))

        # --- glitch
        if now > self.burst_end and random.random() < dt * (0.12 + 1.6 * self.threat):
            self.trigger_glitch(now, random.uniform(0.08, 0.35), random.uniform(0.25, 0.75) + 0.3 * self.threat)
        burst = self.burst_amp if now < self.burst_end else 0.0
        gt = max(burst, 0.25 * self.threat * (0.5 + 0.5 * math.sin(now * 37.0)))
        self.glitch += (gt - self.glitch) * min(1.0, dt * 25.0)

        return self.yaw, self.pitch, self.pupil_scale, lid_open, self.threat, self.glitch, self.hunt_glow


# --------------------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------------------
CELL_SIZES = [(5, 8), (6, 9), (7, 11), (8, 12), (10, 15), (12, 18)]
QUALITY = [0.75, 1.0, 1.5, 2.0]

RED, DIM, RST = "\x1b[38;5;196m", "\x1b[38;5;250m", "\x1b[0m"


def set_u(prog, name, val):
    if name in prog:
        prog[name].value = val


class App:
    def __init__(self, wallpaper=False, all_monitors=False, start_fullscreen=False,
                 outline=True, target_fps=60, quality_idx=1):
        self.has_console = sys.stdout is not None and hasattr(sys.stdout, "write")
        if self.has_console and not wallpaper:
            os.system("")  # enable ANSI on Windows consoles
        self.wallpaper_mode = wallpaper
        self.target_fps = max(15, int(target_fps))
        self.cmd_q = queue.Queue()
        self.stop_event = None
        self.mutex = None
        self.hotkeys = None
        self.tray = None
        self.state = {"outline": outline, "paused": False}

        if wallpaper:
            self.mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
            if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                if self.has_console:
                    print("[WALLPAPER] Already running. Use --stop to stop the active wallpaper.")
                sys.exit(0)
            self.stop_event = kernel32.CreateEventW(None, True, False, STOP_EVENT_NAME)

        self.cell_idx = 3
        cw, ch = CELL_SIZES[self.cell_idx]
        self.wp = None
        if wallpaper:
            pygame.font.init()
            self.wp = DesktopWallpaper(all_monitors=all_monitors)
            self.hwnd = self.wp.create_and_attach()
            if not self.hwnd:
                if self.has_console:
                    print("[WALLPAPER] ERROR: could not attach to Windows desktop host.")
                sys.exit(1)
            self.size = self.wp.size
            self.fs = None
            self.ctx = moderngl.create_standalone_context()
            self.hotkeys = GlobalHotkeys(self.cmd_q)
            self.hotkeys.start()
            self.tray = start_tray(self.cmd_q, self.state)
        else:
            pygame.init()
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
            self.size = (192 * cw, 72 * ch)
            flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.RESIZABLE
            pygame.display.set_caption("Eyes - Crimson Hunter")
            try:
                pygame.display.set_mode(self.size, flags, vsync=1)
            except Exception:
                pygame.display.set_mode(self.size, flags)
            self.hwnd = pygame.display.get_wm_info()["window"]
            self.fs = Fullscreen(self.hwnd)
            if start_fullscreen:
                self.fs.toggle()
            self.ctx = moderngl.create_context()

        self.screen_h = user32.GetSystemMetrics(1)
        self.final_tex = None
        self.final_fbo = None

        quad = self.ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.p_scene = self.ctx.program(vertex_shader=VERT, fragment_shader=SCENE_FRAG)
        self.p_cell = self.ctx.program(vertex_shader=VERT, fragment_shader=CELL_FRAG)
        self.p_final = self.ctx.program(vertex_shader=VERT, fragment_shader=FINAL_FRAG)
        self.v_scene = self.ctx.vertex_array(self.p_scene, [(quad, "2f", "in_pos")])
        self.v_cell = self.ctx.vertex_array(self.p_cell, [(quad, "2f", "in_pos")])
        self.v_final = self.ctx.vertex_array(self.p_final, [(quad, "2f", "in_pos")])

        self.q_idx = max(0, min(len(QUALITY) - 1, quality_idx))
        self.res_key = None
        self.atlas_key = None
        self.brain = EyeBrain()
        self.start = time.perf_counter()
        self.autohunt_done = False
        self.outline = outline
        self.paused = False

    # ---------------------------------------------------------------- resources
    def ensure_atlas(self):
        cw, ch = CELL_SIZES[self.cell_idx]
        if self.atlas_key == (cw, ch):
            return
        atlas, cov, n = build_atlas(cw, ch)
        self.n_glyphs = n
        if getattr(self, "atlas_tex", None):
            self.atlas_tex.release()
            self.cov_tex.release()
        self.atlas_tex = self.ctx.texture((atlas.shape[1], atlas.shape[0]), 1, atlas.astype("f4").tobytes(), dtype="f4")
        self.atlas_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.atlas_tex.repeat_x = self.atlas_tex.repeat_y = False
        covtex = np.zeros((2, n, 3), np.float32)
        covtex[0] = cov[:, 0:3]
        covtex[1] = cov[:, 3:6]
        self.cov_tex = self.ctx.texture((n, 2), 3, covtex.tobytes(), dtype="f4")
        self.cov_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.atlas_key = (cw, ch)
        self.res_key = None

    def ensure_targets(self, w, h):
        cw, ch = CELL_SIZES[self.cell_idx]
        cols, rows = max(32, round(w / cw)), max(16, round(h / ch))
        q = QUALITY[self.q_idx]
        sw, sh = max(64, int(w * q)), max(64, int(h * q))
        key = (w, h, cols, rows, sw, sh)
        if key == self.res_key:
            return
        for name in ("scene_tex", "scene_fbo", "cell_tex", "cell_fbo", "final_tex", "final_fbo"):
            o = getattr(self, name, None)
            if o:
                o.release()
        self.scene_tex = self.ctx.texture((sw, sh), 4, dtype="f2")
        self.scene_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.scene_tex.repeat_x = self.scene_tex.repeat_y = False
        self.scene_fbo = self.ctx.framebuffer([self.scene_tex])
        self.cell_tex = self.ctx.texture((cols, rows), 4, dtype="f4")
        self.cell_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.cell_tex.repeat_x = self.cell_tex.repeat_y = False
        self.cell_fbo = self.ctx.framebuffer([self.cell_tex])
        if self.wallpaper_mode:
            self.final_tex = self.ctx.texture((w, h), 4)
            self.final_fbo = self.ctx.framebuffer([self.final_tex])
        else:
            self.final_tex = None
            self.final_fbo = None
        self.grid = (cols, rows)
        self.scene_size = (sw, sh)
        self.res_key = key
        self.print_header()

    def print_header(self):
        if not self.has_console:
            return
        cols, rows = self.grid
        mode = "Live Desktop Wallpaper" if self.wallpaper_mode else "Window"
        sys.stdout.write("\r\x1b[2K")
        print(f"{RED}[ENGINE]{RST} Eyes - Crimson Hunter :: Twin 3D Spherical Ink ASCII ({cols * rows:,} glyphs)  "
              f"{DIM}[{cols}x{rows}, scene {self.scene_size[0]}x{self.scene_size[1]}, {mode}]{RST}")
        print(f"[SHADER] Gothic 3-Tone Xerox Ramp  |  {self.refresh:.1f} FPS  |  Cursor Hook: ON  "
              f"{DIM}| GPU: {self.ctx.info.get('GL_RENDERER', '?')}{RST}")

    # ---------------------------------------------------------------- helpers
    def pupil_screen_px(self, w, h):
        aspect = w / h
        pts = []
        for cx_s, yw in ((-EYE_X, self.brain.yaw + VERGENCE), (EYE_X, self.brain.yaw - VERGENCE)):
            px = cx_s + EYE_S * EYE_R * math.sin(yw) * math.cos(self.brain.pitch)
            py = EYE_Y + EYE_S * EYE_R * math.sin(self.brain.pitch)
            u = (px / aspect + 1.0) * 0.5
            v = (py + 1.0) * 0.5
            pts.append((u * w, (1.0 - v) * h))
        return pts

    # ---------------------------------------------------------------- main loop
    def run(self):
        try:
            self.refresh = float(pygame.display.get_current_refresh_rate() or 60) if hasattr(pygame.display, "get_current_refresh_rate") else 60.0
        except Exception:
            self.refresh = 60.0
        self.ensure_atlas()
        clock = pygame.time.Clock()
        last = time.perf_counter()
        hud_t = 0.0
        fps_acc, fps_n, fps = 0.0, 0, 60.0
        running = True
        try:
            while running:
                now = time.perf_counter()
                dt = min(0.05, max(1e-4, now - last))
                last = now

                if self.stop_event and kernel32.WaitForSingleObject(self.stop_event, 0) == 0:
                    running = False
                    break

                while not self.cmd_q.empty():
                    act = self.cmd_q.get_nowait()
                    if act == "hunt":
                        self.brain.trigger_hunt(now)
                    elif act == "blink":
                        self.brain.trigger_blink(now)
                    elif act == "glitch":
                        self.brain.trigger_glitch(now, 0.5, 1.0)
                    elif act == "outline":
                        self.outline = not self.outline
                        self.state["outline"] = self.outline
                    elif act == "pause":
                        self.paused = not self.paused
                        self.state["paused"] = self.paused
                    elif act == "quit":
                        running = False

                if not self.wallpaper_mode:
                    for e in pygame.event.get():
                        if e.type == pygame.QUIT:
                            running = False
                        elif e.type == pygame.KEYDOWN:
                            if e.key == pygame.K_ESCAPE:
                                if self.fs.on:
                                    self.fs.toggle()
                                else:
                                    running = False
                            elif e.key in (pygame.K_F11, pygame.K_f):
                                self.fs.toggle()
                            elif e.key == pygame.K_SPACE:
                                self.brain.trigger_blink(now)
                            elif e.key == pygame.K_h:
                                self.brain.trigger_hunt(now)
                            elif e.key == pygame.K_o:
                                self.outline = not self.outline
                                self.state["outline"] = self.outline
                            elif e.key == pygame.K_g:
                                self.brain.trigger_glitch(now, 0.5, 1.0)
                            elif e.key == pygame.K_LEFTBRACKET:
                                self.cell_idx = max(0, self.cell_idx - 1)
                            elif e.key == pygame.K_RIGHTBRACKET:
                                self.cell_idx = min(len(CELL_SIZES) - 1, self.cell_idx + 1)
                            elif e.key == pygame.K_q:
                                self.q_idx = (self.q_idx + 1) % len(QUALITY)
                        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                            self.brain.trigger_blink(now)
                        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:
                            self.brain.trigger_hunt(now)

                if not running:
                    break

                if self.paused:
                    time.sleep(0.08)
                    continue

                if self.wallpaper_mode:
                    wx, wy, w, h = client_rect(self.hwnd)
                else:
                    wx, wy, w, h = client_rect(self.hwnd)
                if w < 16 or h < 16:
                    time.sleep(0.03)
                    continue
                self.ensure_atlas()
                self.ensure_targets(w, h)

                t = now - self.start
                if os.environ.get("CRIMSON_AUTOHUNT") and not self.autohunt_done and t > 0.3:
                    self.brain.trigger_hunt(now)
                    self.autohunt_done = True

                cur = cursor_pos()
                pup = self.pupil_screen_px(w, h)
                yaw, pitch, pupil, lid, threat, glitch, hunt_glow = self.brain.update(
                    now, dt, cur, (wx, wy, w, h), self.screen_h, pup)

                # 1) scene
                self.scene_fbo.use()
                self.ctx.viewport = (0, 0, *self.scene_size)
                ps = self.p_scene
                set_u(ps, "uRes", self.scene_size)
                set_u(ps, "uTime", t)
                set_u(ps, "uYawL", yaw + VERGENCE)
                set_u(ps, "uYawR", yaw - VERGENCE)
                set_u(ps, "uPitch", pitch)
                set_u(ps, "uPupil", pupil)
                set_u(ps, "uLid", lid)
                set_u(ps, "uThreat", threat)
                set_u(ps, "uGlitch", glitch)
                set_u(ps, "uHunt", hunt_glow)
                set_u(ps, "uOutline", 1.0 if self.outline else 0.0)
                self.v_scene.render(moderngl.TRIANGLE_STRIP)

                # 2) cells
                self.cell_fbo.use()
                self.ctx.viewport = (0, 0, *self.grid)
                self.scene_tex.use(0)
                self.cov_tex.use(1)
                pc = self.p_cell
                pc["uScene"].value = 0
                pc["uCov"].value = 1
                pc["uGrid"].value = self.grid
                pc["uN"].value = self.n_glyphs
                pc["uTime"].value = t
                if "uThreat" in pc:
                    pc["uThreat"].value = threat
                self.v_cell.render(moderngl.TRIANGLE_STRIP)

                # 3) final
                out_fbo = self.final_fbo if self.wallpaper_mode else self.ctx.screen
                out_fbo.use()
                self.ctx.viewport = (0, 0, w, h)
                self.cell_tex.use(0)
                self.atlas_tex.use(1)
                pf = self.p_final
                pf["uCells"].value = 0
                pf["uAtlas"].value = 1
                pf["uGrid"].value = self.grid
                pf["uRes"].value = (w, h)
                pf["uN"].value = self.n_glyphs
                pf["uTime"].value = t
                pf["uGlitch"].value = glitch
                set_u(pf, "uBGRA", 1.0 if self.wallpaper_mode else 0.0)
                if "uThreat" in pf:
                    pf["uThreat"].value = threat
                self.v_final.render(moderngl.TRIANGLE_STRIP)
                snap = os.environ.get("CRIMSON_SNAPSHOT")
                if snap and t > float(os.environ.get("CRIMSON_SNAP_T", "2.0")):
                    data = out_fbo.read(viewport=(0, 0, w, h), components=3)
                    img = pygame.image.frombuffer(data, (w, h), "RGB")
                    if self.wallpaper_mode:
                        arr = np.frombuffer(data, dtype=np.uint8).reshape((h, w, 3))[:, :, [2, 1, 0]]
                        img = pygame.image.frombuffer(arr.tobytes(), (w, h), "RGB")
                    pygame.image.save(pygame.transform.flip(img, False, True), snap)
                    self.scene_fbo.use()
                    sd = self.scene_fbo.read(components=3)
                    simg = pygame.image.frombuffer(sd, self.scene_size, "RGB")
                    pygame.image.save(pygame.transform.flip(simg, False, True), snap.replace(".png", "_scene.png"))
                    running = False
                if self.wallpaper_mode:
                    self.wp.present_from_fbo(out_fbo)
                    frame_sleep = (1.0 / self.target_fps) - (time.perf_counter() - now)
                    if frame_sleep > 0.001:
                        time.sleep(frame_sleep)
                else:
                    pygame.display.flip()
                    clock.tick(self.target_fps)

                # HUD
                fps_acc += dt
                fps_n += 1
                if fps_acc > 0.5:
                    fps = fps_n / fps_acc
                    fps_acc, fps_n = 0.0, 0
                    if not self.wallpaper_mode:
                        pygame.display.set_caption(f"Eyes - Crimson Hunter   |   {fps:.0f} FPS")
                hud_t += dt
                if self.has_console and not self.wallpaper_mode and hud_t > 0.08:
                    hud_t = 0.0
                    od = f"  {RED}[OVERDRIVE]{RST}" if threat > 0.45 else ""
                    hp = f"  {RED}[HUNT:{self.brain.hunt_phase}]{RST}" if self.brain.hunt_phase else ""
                    tag = f"{RED}[MOUSE]{RST}" if threat > 0.45 else "[MOUSE]"
                    sys.stdout.write(
                        f"\r\x1b[2K{tag}  x={cur[0]:04d} y={cur[1]:04d}  |  yaw={yaw:+.2f}  pitch={-pitch:+.2f}"
                        f"  |  pupil={pupil:.2f}{od}{hp}")
                    sys.stdout.flush()
        finally:
            if self.hotkeys:
                self.hotkeys.stop()
            if self.tray:
                try:
                    self.tray.stop()
                except Exception:
                    pass
            if self.wp:
                self.wp.detach()
            if self.stop_event:
                kernel32.CloseHandle(self.stop_event)
            if self.mutex:
                kernel32.CloseHandle(self.mutex)
            if self.has_console and not self.wallpaper_mode:
                print()
            pygame.quit()


def parse_args():
    p = argparse.ArgumentParser(description="Eyes - Crimson Hunter :: Interactive 3D Ink ASCII Eyes & Live Wallpaper")
    p.add_argument("--wallpaper", action="store_true", help="Run embedded behind Windows desktop icons as live wallpaper")
    p.add_argument("--all-monitors", action="store_true", help="Span wallpaper across the full virtual desktop")
    p.add_argument("--stop", action="store_true", help="Cleanly stop a running live wallpaper instance")
    p.add_argument("--fullscreen", action="store_true", help="Start in borderless fullscreen (window mode)")
    p.add_argument("--no-outline", action="store_true", help="Start with the subtle face sketch outline disabled")
    p.add_argument("--fps", type=int, default=60, help="Target frame rate cap (default: 60)")
    p.add_argument("--quality", type=float, default=1.0, choices=QUALITY, help="Scene supersampling factor")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.stop:
        ok = signal_stop_wallpaper()
        if sys.stdout:
            print("[WALLPAPER] Stop signal sent." if ok else "[WALLPAPER] No running wallpaper found.")
        sys.exit(0)
    q_idx = QUALITY.index(args.quality)
    App(
        wallpaper=args.wallpaper,
        all_monitors=args.all_monitors,
        start_fullscreen=args.fullscreen,
        outline=not args.no_outline,
        target_fps=args.fps,
        quality_idx=q_idx,
    ).run()
