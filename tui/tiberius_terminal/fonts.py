import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

FAMILY = "tiberius Mono"
FILES = {"tiberiusMono-Regular.ttf": f"{FAMILY} (TrueType)", "tiberiusMono-Bold.ttf": f"{FAMILY} Bold (TrueType)"}
SOURCE = Path(__file__).resolve().parent / "fonts"
REGISTRY = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"


def font_folder() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Microsoft" / "Windows" / "Fonts"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Fonts"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "fonts"


def fragment_file() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / "Microsoft" / "Windows Terminal" / "Fragments" / "tiberius" / "tiberius.json"


def fragment() -> dict:
    return {
        "profiles": [{
            "name": "tiberius", "commandline": f'"{sys.executable}" -m tiberius_terminal', "startingDirectory": "%USERPROFILE%",
            "font": {"face": FAMILY, "size": 11}, "colorScheme": "tiberius", "cursorShape": "filledBox", "padding": "4",
            "scrollbarState": "hidden", "antialiasingMode": "cleartype", "suppressApplicationTitle": True, "tabTitle": "tiberius",
        }],
        "schemes": [{
            "name": "tiberius", "background": "#000000", "foreground": "#FFB340", "cursorColor": "#FFCF6E", "selectionBackground": "#FFB340",
            "black": "#000000", "red": "#FF4D4D", "green": "#2EE07A", "yellow": "#FFA028", "blue": "#5AB4FF", "purple": "#E08CFF",
            "cyan": "#5CCFE6", "white": "#E8E8E8", "brightBlack": "#5A4520", "brightRed": "#FF6B5C", "brightGreen": "#4FD47A",
            "brightYellow": "#FFCF6E", "brightBlue": "#82B2CF", "brightPurple": "#C39AC7", "brightCyan": "#8FE3F2", "brightWhite": "#FFFFFF",
        }],
    }


def _announce_windows(paths: list[Path], add: bool) -> None:
    import ctypes
    import winreg

    gdi = ctypes.windll.gdi32
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY) as key:
        for path in paths:
            if add:
                winreg.SetValueEx(key, FILES[path.name], 0, winreg.REG_SZ, str(path))
                gdi.AddFontResourceW(str(path))
            else:
                try:
                    winreg.DeleteValue(key, FILES[path.name])
                except FileNotFoundError:
                    pass
                gdi.RemoveFontResourceW(str(path))
    result = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 2, 1000, ctypes.byref(result))


def install() -> list[str]:
    folder = font_folder()
    folder.mkdir(parents=True, exist_ok=True)
    placed = []
    for name in FILES:
        target = folder / name
        if not target.exists() or target.read_bytes() != (SOURCE / name).read_bytes():
            shutil.copy2(SOURCE / name, target)
        placed.append(target)
    lines = [f"Installed {FAMILY} for your user account in {folder}"]
    if sys.platform == "win32":
        _announce_windows(placed, True)
        path = fragment_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fragment(), indent=2), encoding="utf-8")
        lines += ["Added a \"tiberius\" profile to Windows Terminal with the font, colours and block cursor already set.",
                  "Close every Windows Terminal window, open it again, and pick tiberius from the arrow next to the + tab.",
                  f"Using the older console window? Right-click its title bar, choose Properties, then Font, and pick {FAMILY}."]
    else:
        if sys.platform != "darwin" and shutil.which("fc-cache"):
            subprocess.run(["fc-cache", "-f", str(folder)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        lines.append(f"Choose {FAMILY} in your terminal's font settings, then run tiberius again.")
    lines.append("Undo it any time with the same command and --remove.")
    return lines


def remove() -> list[str]:
    folder = font_folder()
    paths = [folder / name for name in FILES]
    if sys.platform == "win32":
        _announce_windows(paths, False)
        path = fragment_file()
        path.unlink(missing_ok=True)
        try:
            path.parent.rmdir()
        except OSError:
            pass
    left = []
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            left.append(path.name)
    if left:
        return [f"{FAMILY} is unregistered, but {', '.join(left)} is still in use. Close your terminals and delete it from {folder}."]
    return [f"Removed {FAMILY} and the tiberius terminal profile."]
