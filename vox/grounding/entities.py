"""Index of this machine's apps and files, used only at runtime for argument snapping."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData", "site-packages", ".cache"}
BUILTIN_APPS = {
    "Notepad": "notepad.exe", "Calculator": "calc.exe", "Paint": "mspaint.exe", "File Explorer": "explorer.exe",
    "Settings": "ms-settings:", "Task Manager": "taskmgr.exe", "Command Prompt": "cmd.exe",
}


def _start_menu_dirs() -> list[Path]:
    dirs = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs"]
    if os.environ.get("APPDATA"):
        dirs.append(Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs")
    return dirs


@dataclass
class EntityIndex:
    apps: dict[str, str] = field(default_factory=dict)
    files: list[Path] = field(default_factory=list)

    @property
    def folders(self) -> list[Path]:
        return [p for p in self.files if p.is_dir()]

    @staticmethod
    def build(roots: list[Path] | None = None, max_depth: int = 5, max_files: int = 50_000,
              scan_start_menu: bool = True) -> "EntityIndex":
        idx = EntityIndex(apps=dict(BUILTIN_APPS))
        if scan_start_menu:
            for d in _start_menu_dirs():
                if d.exists():
                    for lnk in d.rglob("*.lnk"):
                        name = lnk.stem
                        if "uninstall" in name.lower() or "readme" in name.lower():
                            continue
                        idx.apps.setdefault(name, str(lnk))
        if roots is None:
            home = Path.home()
            roots = [home / "Desktop", home / "Documents", home / "Downloads"]
        for root in roots:
            if not root.exists():
                continue
            idx.files.append(root)
            base = len(root.parts)
            for dirpath, dirnames, filenames in os.walk(root):
                depth = len(Path(dirpath).parts) - base
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
                if depth >= max_depth:
                    dirnames[:] = []
                for d in dirnames:
                    idx.files.append(Path(dirpath) / d)
                for f in filenames:
                    idx.files.append(Path(dirpath) / f)
                if len(idx.files) >= max_files:
                    return idx
        return idx
