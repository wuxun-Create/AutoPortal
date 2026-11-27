"""字体支持：系统字体清单 + 自定义字体文件（私有注册，不安装进系统）。

原理：
  * `AddFontResourceExW(path, FR_PRIVATE, 0)` 把字体文件注册给**当前进程**（不写注册表、
    不装到系统、不需要管理员），注册后 GDI/Tk 就能按字体族名使用它；
  * 用 `PIL.ImageFont` 读出文件里的字体族名（family）；
  * 用 FreeType 渲染一个"必然缺失"的私用区字符（U+E123）当作 .notdef 样板，
    再拿几个常用汉字跟它逐字节比对 —— 不一样就说明字体里真有中文字形，
    避免用户上传纯英文字体后中文全变方块。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import shutil

# 只用 tkinter 枚举系统字体（不建窗口、不涉及界面）；界面本身在 React 那边
import tkinter.font as tkfont
from pathlib import Path

FR_PRIVATE = 0x10
WM_FONTCHANGE = 0x001D
HWND_BROADCAST = 0xFFFF
DEFAULT_FAMILY = "Microsoft YaHei UI"
FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc"}
CJK_PROBE = "\u767b\u5f55\u7f51\u7edc"  # 登录网络
NOTDEF_PROBE = "\ue123"  # 私用区，任何正常字体都不会有字形

_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

_gdi32.AddFontResourceExW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p]
_gdi32.AddFontResourceExW.restype = ctypes.c_int
_gdi32.RemoveFontResourceExW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p]
_gdi32.RemoveFontResourceExW.restype = wt.BOOL

# GDI 字体枚举（不走 Tk：打包成 exe 后没有 Tk 根窗口，tkfont.families() 会直接抛异常，
# 字体清单就变成空的，界面只能退回硬编码的英文名，用户选了半天发现没反应）
LF_FACESIZE = 32


class _LOGFONTW(ctypes.Structure):
    _fields_ = [
        ("lfHeight", wt.LONG),
        ("lfWidth", wt.LONG),
        ("lfEscapement", wt.LONG),
        ("lfOrientation", wt.LONG),
        ("lfWeight", wt.LONG),
        ("lfItalic", wt.BYTE),
        ("lfUnderline", wt.BYTE),
        ("lfStrikeOut", wt.BYTE),
        ("lfCharSet", wt.BYTE),
        ("lfOutPrecision", wt.BYTE),
        ("lfClipPrecision", wt.BYTE),
        ("lfQuality", wt.BYTE),
        ("lfPitchAndFamily", wt.BYTE),
        ("lfFaceName", wt.WCHAR * LF_FACESIZE),
    ]


class _ENUMLOGFONTEXW(ctypes.Structure):
    _fields_ = [
        ("elfLogFont", _LOGFONTW),
        ("elfFullName", wt.WCHAR * 64),
        ("elfStyle", wt.WCHAR * 32),
        ("elfScript", wt.WCHAR * 32),
    ]


_FONT_ENUM_PROC = ctypes.WINFUNCTYPE(
    ctypes.c_int, ctypes.POINTER(_ENUMLOGFONTEXW), ctypes.c_void_p, wt.DWORD, wt.LPARAM
)

_gdi32.EnumFontFamiliesExW.argtypes = [
    wt.HDC, ctypes.POINTER(_LOGFONTW), _FONT_ENUM_PROC, wt.LPARAM, wt.DWORD,
]
_gdi32.EnumFontFamiliesExW.restype = ctypes.c_int
_user32.GetDC.argtypes = [wt.HWND]
_user32.GetDC.restype = wt.HDC
_user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
_user32.ReleaseDC.restype = ctypes.c_int

_registered: list[str] = []


# ------------------------------------------------------------------ 注册 / 注销
def register_font_file(path: Path | str) -> int:
    """把字体文件注册给当前进程，返回新增的字体数量（0 表示失败）。"""
    text = str(path)
    try:
        added = int(_gdi32.AddFontResourceExW(text, FR_PRIVATE, None))
    except OSError:
        added = 0
    if added > 0:
        _registered.append(text)
        try:  # 通知其它窗口字体有变化（对 Tk 的字体枚举也有效）
            _user32.SendMessageTimeoutW(HWND_BROADCAST, WM_FONTCHANGE, 0, 0, 0x0002, 1000, None)
        except Exception:
            pass
    return added


def unregister_all() -> None:
    for text in _registered:
        try:
            _gdi32.RemoveFontResourceExW(text, FR_PRIVATE, None)
        except OSError:
            pass
    _registered.clear()


# ------------------------------------------------------------------ 读字体信息
_FAMILY_CACHE: dict[tuple[str, int, int], str | None] = {}


def family_from_file(path: Path | str) -> str | None:
    """读出字体文件里的字体族名（family）。

    结果按 (路径, 大小, 修改时间) 缓存：界面每次刷状态都会列一遍字体，
    每次都重新用 PIL 打开字体文件是白费劲（一个字体几十毫秒）。
    """
    try:
        info = Path(path).stat()
        key = (str(path).lower(), int(info.st_size), int(info.st_mtime_ns))
    except OSError:
        return None
    if key in _FAMILY_CACHE:
        return _FAMILY_CACHE[key]
    try:
        from PIL import ImageFont

        font = ImageFont.truetype(str(path), 20)
        name = font.getname()
        family = (name[0] or "").strip() if name else ""
        result: str | None = family or None
    except Exception:
        result = None
    _FAMILY_CACHE[key] = result
    return result


def _mask_bytes(font, char: str) -> bytes:
    mask = font.getmask(char)
    try:
        return bytes(mask)
    except TypeError:
        return mask.tobytes() if hasattr(mask, "tobytes") else b""


def has_cjk_in_file(path: Path | str) -> bool:
    """字体文件里有没有中文字形（直接读文件，不受系统"字体链接"干扰）。"""
    try:
        from PIL import ImageFont

        font = ImageFont.truetype(str(path), 24)
    except Exception:
        return False
    try:
        notdef = _mask_bytes(font, NOTDEF_PROBE)
        for char in CJK_PROBE:
            data = _mask_bytes(font, char)
            if not data or data == notdef:
                return False
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ 字体清单
_SYSTEM_FAMILIES: list[str] | None = None


def _enum_gdi_families() -> list[str]:
    """用 GDI EnumFontFamiliesEx 枚举本机字体族名（拿到的是系统里的本地化名，如「宋体」）。

    不依赖 Tk：打包成 --windowed 的 exe 之后没有 Tk 根窗口，tkfont.families() 会抛
    "Too early to use font"，字体清单变成空表，界面只能退回硬编码的英文名，
    用户选了「宋体」这类名字却发现界面没反应。
    """
    names: set[str] = set()

    @_FONT_ENUM_PROC
    def _collect(lpelfe, _lpntme, _fonttype, _lparam):  # noqa: ANN001
        try:
            face = lpelfe.contents.elfLogFont.lfFaceName
        except Exception:  # noqa: BLE001
            return 1
        if face:
            names.add(face)
        return 1  # 返回非 0 表示继续枚举

    hdc = _user32.GetDC(None)
    try:
        lf = _LOGFONTW()
        lf.lfCharSet = 1  # DEFAULT_CHARSET：每个字符集都走一遍，中英文都在
        lf.lfFaceName = ""
        _gdi32.EnumFontFamiliesExW(hdc, ctypes.byref(lf), _collect, 0, 0)
    except Exception:  # noqa: BLE001
        return []
    finally:
        if hdc:
            _user32.ReleaseDC(None, hdc)
    return sorted(name for name in names if name and not name.startswith("@"))


def _tk_families() -> list[str]:
    """Tk 兜底：没有默认根窗口时临时建一个隐藏的，用完销毁。"""
    root = None
    try:
        import tkinter as tk

        if getattr(tk, "_default_root", None) is None:
            root = tk.Tk()
            root.withdraw()
        return sorted({n for n in tkfont.families() if n and not n.startswith("@")})
    except Exception:  # noqa: BLE001
        return []
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:  # noqa: BLE001
                pass


def system_families(force: bool = False) -> list[str]:
    """系统里可用的字体族。

    枚举一次要遍历整个字体库，结果在一个进程里不会变，缓存起来即可。
    优先用 GDI 枚举（不需要 Tk 窗口，exe 里也能用），失败才退回 Tk。
    """
    global _SYSTEM_FAMILIES
    if _SYSTEM_FAMILIES is not None and not force:
        return _SYSTEM_FAMILIES
    names = _enum_gdi_families() or _tk_families()
    if names:
        _SYSTEM_FAMILIES = names
    return names


# 常见中文字体（显示名, 实际族名候选），按顺序挑系统里有的
CURATED: list[tuple[str, tuple[str, ...]]] = [
    # 中文 Windows 上 GDI 回报的是本地化族名（宋体 / 楷体 …），英文版才是 SimSun / KaiTi，
    # 所以每个都给两个候选，谁在系统里就用谁。
    ("微软雅黑 UI", ("Microsoft YaHei UI", "微软雅黑 UI")),
    ("微软雅黑", ("Microsoft YaHei", "微软雅黑")),
    ("等线", ("DengXian", "等线")),
    ("宋体", ("SimSun", "宋体")),
    ("新宋体", ("NSimSun", "新宋体")),
    ("黑体", ("SimHei", "黑体")),
    ("楷体", ("KaiTi", "楷体")),
    ("仿宋", ("FangSong", "仿宋")),
    ("华文楷体", ("STKaiti", "华文楷体")),
    ("华文宋体", ("STSong", "华文宋体")),
    ("隶书", ("LiSu", "隶书")),
    ("幼圆", ("YouYuan", "幼圆")),
    ("微软正黑体", ("Microsoft JhengHei", "微软正黑體", "微軟正黑體")),
    ("思源黑体", ("Source Han Sans SC", "Source Han Sans CN", "Noto Sans CJK SC")),
    ("思源宋体", ("Source Han Serif SC", "Noto Serif CJK SC")),
    ("苹方", ("PingFang SC",)),
    ("HarmonyOS Sans", ("HarmonyOS Sans SC", "HarmonyOS Sans")),
    ("MiSans", ("MiSans",)),
    ("OPPO Sans", ("OPPO Sans",)),
    ("霞鹜文楷", ("LXGW WenKai", "LXGW WenKai GB")),
]


def curated_families(available: list[str] | None = None) -> list[tuple[str, str]]:
    """返回 [(显示名, 实际族名)]，只保留系统里真正存在的。"""
    available = available if available is not None else system_families()
    lower_map = {name.lower(): name for name in available}
    result: list[tuple[str, str]] = []
    for label, candidates in CURATED:
        for candidate in candidates:
            real = lower_map.get(candidate.lower()) or (candidate if candidate in available else None)
            if real:
                result.append((label, real))
                break
    return result


# ------------------------------------------------------------------ 文件落盘
def store_font(source: Path, dest_dir: Path) -> Path:
    """把用户上传的字体复制到 data/fonts/ 下（用内容哈希命名，避免重名）。"""
    dest_dir.mkdir(parents=True, exist_ok=True)
    suffix = source.suffix.lower()
    if suffix not in FONT_SUFFIXES:
        suffix = ".ttf"
    digest = hashlib.sha1(source.read_bytes()).hexdigest()[:10]
    target = dest_dir / f"custom-{digest}{suffix}"
    if not target.is_file():
        shutil.copy2(source, target)
    return target


def default_family() -> str:
    return DEFAULT_FAMILY


def bootstrap_family(paths, settings: dict) -> str:
    """启动时决定用哪个字体族：优先注册 settings 里记录的自定义字体文件。"""
    family = str(settings.get("fontFamily") or "").strip()
    file_rel = str(settings.get("fontFile") or "").strip()
    if file_rel:
        candidate = Path(paths.root) / file_rel
        if candidate.is_file() and register_font_file(candidate) > 0:
            return family_from_file(candidate) or family or DEFAULT_FAMILY
    return family or DEFAULT_FAMILY
