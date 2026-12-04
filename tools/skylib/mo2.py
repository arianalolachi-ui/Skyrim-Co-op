"""Read a Mod Organizer 2 instance and compute the merged (virtual) Data folder."""
from __future__ import annotations

import configparser
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR_NAMES = {
    "meshes", "textures", "scripts", "interface", "sound", "music", "seq", "skse", "strings",
    "grass", "lodsettings", "shadersfx", "video", "facegen", "dialogueviews", "calientetools",
    "netscriptframework", "source", "materials", "nemesis_engine", "pandora_engine", "lightplacer",
    "skyproc patchers", "tools", "distantlod", "lsdata", "shaders", "mcm", "platform", "dyndolod",
    "skyui", "fonts", "nvse", "sksevr", "seasons", "parallax", "kid", "spid",
}
PLUGIN_EXT = (".esp", ".esm", ".esl")
ARCHIVE_EXT = (".bsa",)


@dataclass
class Mod:
    name: str
    enabled: bool
    path: Path | None  # None for unmanaged/DLC entries
    separator: bool = False
    meta: dict = field(default_factory=dict)

    def files(self) -> list[Path]:
        if not self.path or not self.path.is_dir():
            return []
        return [p for p in self.path.rglob("*") if p.is_file() and p.name.lower() != "meta.ini"]


@dataclass
class Instance:
    root: Path
    game_path: Path
    profile: str
    mods_dir: Path
    overwrite_dir: Path
    downloads_dir: Path
    mods: list[Mod]                 # lowest priority first (MO2 left-pane order)
    plugins_enabled: list[str]      # load order of enabled plugins (excluding implicit base masters)
    plugins_all: list[str]          # loadorder.txt order

    @property
    def profile_dir(self) -> Path:
        return self.root / "profiles" / self.profile

    def enabled_mods(self) -> list[Mod]:
        return [m for m in self.mods if m.enabled and not m.separator and m.path]

    def vfs(self) -> dict[str, tuple[str, Path]]:
        """Map lowercase relative Data path -> (winning origin, real file)."""
        view: dict[str, tuple[str, Path]] = {}
        data = self.game_path / "Data"
        if data.is_dir():
            for p in data.rglob("*"):
                if p.is_file():
                    view[p.relative_to(data).as_posix().lower()] = ("<game Data>", p)
        for mod in self.enabled_mods():
            for p in mod.files():
                view[p.relative_to(mod.path).as_posix().lower()] = (mod.name, p)
        if self.overwrite_dir.is_dir():
            for p in self.overwrite_dir.rglob("*"):
                if p.is_file():
                    view[p.relative_to(self.overwrite_dir).as_posix().lower()] = ("<overwrite>", p)
        return view

    def file_conflicts(self) -> dict[str, list[str]]:
        """Relative path -> list of providers, lowest priority first (only paths with >1 provider)."""
        providers: dict[str, list[str]] = {}
        data = self.game_path / "Data"
        if data.is_dir():
            for p in data.rglob("*"):
                if p.is_file():
                    providers.setdefault(p.relative_to(data).as_posix().lower(), []).append("<game Data>")
        for mod in self.enabled_mods():
            for p in mod.files():
                providers.setdefault(p.relative_to(mod.path).as_posix().lower(), []).append(mod.name)
        return {k: v for k, v in providers.items() if len(v) > 1}


def _ini_value(raw: str) -> str:
    raw = raw.strip()
    m = re.fullmatch(r"@ByteArray\((.*)\)", raw)
    if m:
        raw = m.group(1)
    return raw.replace("\\\\", "\\")


def load_instance(root: Path, profile: str | None = None) -> Instance:
    root = Path(root)
    cfg = configparser.RawConfigParser(strict=False)
    cfg.optionxform = str
    cfg.read(root / "ModOrganizer.ini", encoding="utf-8")
    general = cfg["General"] if cfg.has_section("General") else {}
    game_path = Path(_ini_value(general.get("gamePath", "")))
    profile = profile or _ini_value(general.get("selected_profile", "Default"))
    settings = cfg["Settings"] if cfg.has_section("Settings") else {}
    base_dir = Path(_ini_value(settings.get("base_directory", str(root))))
    mods_dir = Path(_ini_value(settings.get("mod_directory", str(base_dir / "mods"))))
    overwrite_dir = Path(_ini_value(settings.get("overwrite_directory", str(base_dir / "overwrite"))))
    downloads_dir = Path(_ini_value(settings.get("download_directory", str(base_dir / "downloads"))))
    prof = root / "profiles" / profile

    mods: list[Mod] = []
    modlist = prof / "modlist.txt"
    if modlist.exists():
        lines = [l.rstrip("\r\n") for l in modlist.read_text(encoding="utf-8").splitlines()]
        # modlist.txt is stored highest priority first; reverse into left-pane order
        for line in reversed([l for l in lines if l and not l.startswith("#")]):
            flag, name = line[0], line[1:]
            if flag == "*":
                mods.append(Mod(name, True, None))
                continue
            path = mods_dir / name
            meta = {}
            mi = path / "meta.ini"
            if mi.exists():
                mc = configparser.RawConfigParser(strict=False)
                mc.optionxform = str
                try:
                    mc.read(mi, encoding="utf-8")
                    if mc.has_section("General"):
                        meta = dict(mc["General"])
                except configparser.Error:
                    pass
            mods.append(Mod(name, flag == "+", path, separator=name.endswith("_separator"), meta=meta))

    plugins_enabled, plugins_all = [], []
    pt = prof / "plugins.txt"
    if pt.exists():
        for line in pt.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and line.startswith("*"):
                plugins_enabled.append(line[1:])
    lo = prof / "loadorder.txt"
    if lo.exists():
        plugins_all = [l.strip() for l in lo.read_text(encoding="utf-8", errors="replace").splitlines()
                       if l.strip() and not l.startswith("#")]
    return Instance(root, game_path, profile, mods_dir, overwrite_dir, downloads_dir, mods,
                    plugins_enabled, plugins_all)


def find_data_root(folder: Path) -> Path:
    """Given an extracted archive, find the folder that corresponds to Skyrim's Data dir."""
    def looks_like_data(d: Path) -> bool:
        for child in d.iterdir():
            n = child.name.lower()
            if child.is_dir() and n in DATA_DIR_NAMES:
                return True
            if child.is_file() and n.endswith(PLUGIN_EXT + ARCHIVE_EXT):
                return True
        return False

    cur = folder
    for _ in range(4):
        if looks_like_data(cur):
            return cur
        subdirs = [c for c in cur.iterdir() if c.is_dir()]
        files = [c for c in cur.iterdir() if c.is_file()]
        data_sub = [c for c in subdirs if c.name.lower() == "data"]
        if data_sub:
            cur = data_sub[0]
            continue
        if len(subdirs) == 1 and not [f for f in files if f.suffix.lower() not in (".txt", ".md", ".pdf", ".url", ".jpg", ".png")]:
            cur = subdirs[0]
            continue
        break
    return cur
