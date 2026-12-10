import ctypes
from ctypes import wintypes
from pathlib import Path
import threading
import time
import winsound

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# DPI awareness constants
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)

# Process access / key state constants
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
VK_CONTROL = 0x11
VK_MENU = 0x12

# System metrics
SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# SendInput constants
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def enable_dpi_awareness() -> None:
    try:
        user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def get_virtual_screen_rect() -> tuple[int, int, int, int]:
    vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
    vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
    vw = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
    vh = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
    if vw <= 0 or vh <= 0:
        vx, vy = 0, 0
        vw = max(1, int(user32.GetSystemMetrics(SM_CXSCREEN)))
        vh = max(1, int(user32.GetSystemMetrics(SM_CYSCREEN)))
    return vx, vy, vw, vh


def get_primary_screen_rect() -> tuple[int, int, int, int]:
    w = max(1, int(user32.GetSystemMetrics(SM_CXSCREEN)))
    h = max(1, int(user32.GetSystemMetrics(SM_CYSCREEN)))
    return 0, 0, w, h


def get_foreground_window_info() -> tuple[int, str]:
    hwnd = int(user32.GetForegroundWindow() or 0)
    if not hwnd:
        return 0, ""
    length = int(user32.GetWindowTextLengthW(hwnd))
    if length <= 0:
        return hwnd, ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return hwnd, buf.value


def get_window_process_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name
        return ""
    finally:
        kernel32.CloseHandle(hproc)


def match_target_window(
    title: str,
    proc_name: str,
    keywords: list[str],
    process_names: list[str] | None = None,
) -> bool:
    keywords_l = [kw.strip().lower() for kw in keywords if kw.strip()]
    procs_l = [p.strip().lower() for p in (process_names or []) if p.strip()]
    title_l = title.strip().lower()
    keyword_hit = any(kw in title_l for kw in keywords_l) if keywords_l else False

    if procs_l:
        if proc_name:
            proc_l = proc_name.strip().lower()
            if proc_l not in procs_l:
                return False
            if proc_l in ("applicationframehost.exe", "windows10universal.exe"):
                return keyword_hit
            return True
        # Process lookup may fail under UIPI if Roblox runs elevated: use exact title match
        return title_l in keywords_l if keywords_l else False

    return keyword_hit


def is_target_window_active(
    keywords: list[str],
    process_names: list[str] | None = None,
) -> bool:
    hwnd, title = get_foreground_window_info()
    if not hwnd or user32.IsIconic(hwnd):
        return False
    proc_name = get_window_process_name(hwnd) if process_names else ""
    return match_target_window(title, proc_name, keywords, process_names)


def is_key_physically_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(int(vk)) & 0x8000)


def is_ctrl_or_alt_held() -> bool:
    return is_key_physically_down(VK_CONTROL) or is_key_physically_down(VK_MENU)


def get_window_client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    if not hwnd or user32.IsIconic(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    width = int(rect.right - rect.left)
    height = int(rect.bottom - rect.top)
    if width <= 0 or height <= 0:
        return None
    pt = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(pt)):
        return None
    return int(pt.x), int(pt.y), width, height


def get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def _to_absolute_virtual(x: int, y: int) -> tuple[int, int]:
    vx, vy, vw, vh = get_virtual_screen_rect()
    clamped_x = max(vx, min(vx + vw - 1, int(x)))
    clamped_y = max(vy, min(vy + vh - 1, int(y)))
    nx = int(((clamped_x - vx) + 0.5) * 65536.0 / vw)
    ny = int(((clamped_y - vy) + 0.5) * 65536.0 / vh)
    nx = max(0, min(65535, nx))
    ny = max(0, min(65535, ny))
    return nx, ny


def _send_mouse_input(dx: int, dy: int, flags: int) -> bool:
    inp = INPUT(
        type=INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=MOUSEINPUT(
                dx=dx,
                dy=dy,
                mouseData=0,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    return sent == 1


def move_cursor_abs(x: int, y: int) -> bool:
    nx, ny = _to_absolute_virtual(x, y)
    return _send_mouse_input(nx, ny, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK)


def click_at(x: int, y: int, hold_ms: int = 25) -> bool:
    vx, vy, vw, _ = get_virtual_screen_rect()
    nudge_x = x - 1 if x > vx else min(vx + vw - 1, x + 1)
    ok = move_cursor_abs(nudge_x, y)
    time.sleep(0.005)
    ok = move_cursor_abs(x, y) and ok
    time.sleep(0.009)
    ok = _send_mouse_input(0, 0, MOUSEEVENTF_LEFTDOWN) and ok
    time.sleep(max(0.005, hold_ms / 1000.0))
    ok = _send_mouse_input(0, 0, MOUSEEVENTF_LEFTUP) and ok
    return ok


def beep_async(freq: int, duration_ms: int) -> None:
    def _worker() -> None:
        try:
            winsound.Beep(freq, duration_ms)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def beep_status(kind: str, enabled: bool = True) -> None:
    if not enabled:
        return
    if kind == "on":
        beep_async(880, 70)
    elif kind == "off":
        beep_async(520, 70)
    elif kind == "calibrate_ok":
        beep_async(1040, 80)
    elif kind == "calibrate_miss":
        beep_async(380, 90)
    elif kind == "quit":
        beep_async(400, 90)
