"""Register this checkout in the current user's Linux application launcher."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path


def desktop_entry(root: Path) -> str:
    def value(path: Path) -> str:
        return str(path).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")

    # Exec has its own quoting, followed by desktop-entry string unescaping.
    executable = str(root / "run_gui.sh").replace("%", "%%")
    for character in ("\\", '"', "`", "$"):
        executable = executable.replace(character, "\\" + character)
    executable = executable.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Boost Macro (Roblox)\n"
        "GenericName=Roblox boost macro\n"
        "Comment=Throw for Baddies controller for Sober on Wayland\n"
        f'Exec="{executable}"\n'
        f"Path={value(root)}\n"
        f"Icon={value(root / 'gui/icons/boost.svg')}\n"
        "Terminal=false\n"
        "Categories=Game;\n"
        "Keywords=Roblox;Boost;Macro;Sober;Throw for Baddies;\n"
        "StartupNotify=true\n"
        "StartupWMClass=roblox-2x-macro\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print the entry without installing")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    entry = desktop_entry(root)
    if args.dry_run:
        print(entry, end="")
        return 0
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    directory = data / "applications"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "roblox-2x-macro.desktop"
    destination.write_text(entry, encoding="utf-8")
    updater = shutil.which("update-desktop-database")
    if updater:
        subprocess.run([updater, str(directory)], check=False)
    print(f"Installed {destination}\nPress Super and search for Boost Macro or Roblox.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
