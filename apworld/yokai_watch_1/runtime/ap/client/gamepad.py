"""Drive the game by synthesising keyboard input into the Azahar window.

Azahar's RPC has no input channel, so control goes through Win32 SendInput.
The key mapping is read from Azahar's own config: A=A, B=S, X=Z, Y=X,
d-pad=T/G/F/H, L=Q, R=W, Start=M, Select=N, circle pad=arrow keys.
"""

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

BUTTONS = {
    "a": 0x41, "b": 0x53, "x": 0x5A, "y": 0x58,
    "dup": 0x54, "ddown": 0x47, "dleft": 0x46, "dright": 0x48,
    "l": 0x51, "r": 0x57, "start": 0x4D, "select": 0x4E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
}

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001
EXTENDED = {0x25, 0x26, 0x27, 0x28}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", wintypes.WPARAM)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", wintypes.WPARAM)]


class _UNION(ctypes.Union):
    # Sized on MOUSEINPUT, the largest member: INPUT must be 40 bytes on x64,
    # or SendInput rejects it with ERROR_INVALID_PARAMETER.
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT),
                ("padding", ctypes.c_ubyte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


def _send(vk, keyup):
    flags = KEYEVENTF_KEYUP if keyup else 0
    if vk in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    scan = user32.MapVirtualKeyW(vk, 0)
    event = INPUT(type=INPUT_KEYBOARD,
                  u=_UNION(ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags,
                                         time=0, dwExtraInfo=0)))
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError(f"SendInput failed: {ctypes.get_last_error()}")


def find_window(fragment="YO-KAI WATCH"):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _param):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if fragment in buffer.value:
                found.append((hwnd, buffer.value))
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else (None, None)


def focus(fragment="YO-KAI WATCH"):
    """Bring the emulator window forward. Windows refuses SetForegroundWindow to
    a process that is not already foreground, so borrow the current foreground
    thread's input queue first."""
    hwnd, title = find_window(fragment)
    if not hwnd:
        raise RuntimeError(f"no window matching {fragment!r}")
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    current = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    target = user32.GetWindowThreadProcessId(hwnd, None)
    if current != target:
        user32.AttachThreadInput(current, target, True)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(current, target, False)
    else:
        user32.SetForegroundWindow(hwnd)
    time.sleep(0.15)
    return hwnd, title


def is_focused(fragment="YO-KAI WATCH"):
    hwnd, _ = find_window(fragment)
    return bool(hwnd) and user32.GetForegroundWindow() == hwnd


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


# The emulator renders both screens stacked in a 400x480 frame: the top screen
# fills 400x240, the 320x240 touch screen sits below it, centred.
FRAME_W, FRAME_H = 400, 480
TOUCH_X, TOUCH_Y, TOUCH_W, TOUCH_H = 40, 240, 320, 240


def _render_widget(hwnd):
    """The GL surface, not the top-level client area: the client area also holds
    the menu bar and status bar, which would skew touch coordinates."""
    best = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(child, _param):
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(child, name, 256)
        rect = RECT()
        user32.GetClientRect(child, ctypes.byref(rect))
        if "OwnDC" in name.value:
            best.append((rect.right * rect.bottom, child))
        return True

    user32.EnumChildWindows(hwnd, visit, 0)
    return max(best)[1] if best else hwnd


def _client_geometry(hwnd):
    target = _render_widget(hwnd)
    rect = RECT()
    user32.GetClientRect(target, ctypes.byref(rect))
    width, height = rect.right, rect.bottom
    origin = POINT(0, 0)
    user32.ClientToScreen(target, ctypes.byref(origin))
    scale = min(width / FRAME_W, height / FRAME_H)
    offset_x = origin.x + (width - FRAME_W * scale) / 2
    offset_y = origin.y + (height - FRAME_H * scale) / 2
    return scale, offset_x, offset_y


MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79


def _mouse(screen_x, screen_y, flags):
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    dx = int((screen_x - left) * 65535 / (width - 1))
    dy = int((screen_y - top) * 65535 / (height - 1))
    event = INPUT(type=0, u=_UNION(mi=MOUSEINPUT(
        dx=dx, dy=dy, mouseData=0,
        dwFlags=flags | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
        time=0, dwExtraInfo=0)))
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError(f"SendInput (mouse) failed: {ctypes.get_last_error()}")


user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = wintypes.HWND


def _owned_by(hwnd, child):
    """True if child is hwnd or one of its descendants."""
    while child:
        if child == hwnd:
            return True
        child = user32.GetParent(child)
    return False


def touch(x, y, hold=0.25, fragment="YO-KAI WATCH"):
    """Tap the lower screen at 3DS touch coordinates (0-319, 0-239).

    Clicks are absolute screen events, so if the emulator is minimised, hidden
    behind another window or off-screen, they would land on whatever is actually
    there. Refuse instead of clicking blind.
    """
    if not (0 <= x < TOUCH_W and 0 <= y < TOUCH_H):
        raise ValueError(f"({x}, {y}) is outside the {TOUCH_W}x{TOUCH_H} touch screen")
    hwnd, _ = find_window(fragment)
    if not hwnd:
        raise RuntimeError("emulator window not found")
    if user32.IsIconic(hwnd):
        raise RuntimeError("the emulator is minimised - it must be visible to click")
    scale, offset_x, offset_y = _client_geometry(hwnd)
    screen_x = int(offset_x + (TOUCH_X + x) * scale)
    screen_y = int(offset_y + (TOUCH_Y + y) * scale)
    under = user32.WindowFromPoint(POINT(screen_x, screen_y))
    if not _owned_by(hwnd, under):
        raise RuntimeError(
            f"({screen_x}, {screen_y}) is not over the emulator — it is covered or "
            "off-screen. Bring the game into view before clicking.")
    _mouse(screen_x, screen_y, MOUSEEVENTF_MOVE)
    time.sleep(0.06)
    _mouse(screen_x, screen_y, MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    _mouse(screen_x, screen_y, MOUSEEVENTF_LEFTUP)
    time.sleep(0.2)
    return screen_x, screen_y


def press(button, hold=0.08, after=0.12):
    vk = BUTTONS[button]
    _send(vk, False)
    time.sleep(hold)
    _send(vk, True)
    time.sleep(after)


def hold(button, seconds):
    vk = BUTTONS[button]
    _send(vk, False)
    time.sleep(seconds)
    _send(vk, True)
    time.sleep(0.1)


def run(script, fragment="YO-KAI WATCH"):
    """Run a comma-separated script: 'a', 'up:1.5' to hold, 'wait:0.5' to pause."""
    focus(fragment)
    for step in (s.strip() for s in script.split(",") if s.strip()):
        name, _, argument = step.partition(":")
        if name == "wait":
            time.sleep(float(argument))
        elif name == "touch":
            x, y = (int(v) for v in argument.split("x"))
            touch(x, y, fragment=fragment)
        elif argument:
            hold(name, float(argument))
        else:
            press(name)
