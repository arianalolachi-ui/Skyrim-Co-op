"""Headless FOMOD (ModuleConfig.xml) resolver.

Given an extracted archive and a selection recipe, compute the exact list of
(source, destination, priority) copy operations a mod manager would perform,
without any GUI. Selections are matched by group name (or "Step/Group") and
option name, case-insensitively. Unspecified groups fall back to the defaults a
user would see pre-selected (Required/Recommended options, else the first
option for SelectExactlyOne/SelectAtLeastOne groups).
"""
from __future__ import annotations

import fnmatch
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CopyOp:
    source: Path        # absolute path inside the extracted archive
    dest: str           # relative to Data, '' = root
    is_folder: bool
    priority: int
    origin: str         # which option/pattern produced it


class FomodError(Exception):
    pass


def find_module_config(root: Path) -> Path | None:
    for cand in root.rglob("*"):
        if cand.is_file() and cand.name.lower() == "moduleconfig.xml" and cand.parent.name.lower() == "fomod":
            return cand
    return None


def _parse_xml(path: Path) -> ET.Element:
    import re
    raw = path.read_bytes()
    encs = ("utf-16", "utf-8-sig", "cp1252") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "utf-16", "cp1252")
    for enc in encs:
        try:
            text = raw.decode(enc)
            if "<" not in text[:400]:
                continue
            text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
            root = ET.fromstring(text)
            for el in root.iter():  # strip namespaces for simpler matching
                if isinstance(el.tag, str) and "}" in el.tag:
                    el.tag = el.tag.split("}", 1)[1]
            return root
        except (UnicodeDecodeError, ET.ParseError):
            continue
    raise FomodError(f"could not parse {path}")


def _ci(a: str | None) -> str:
    return (a or "").strip().lower()


def _order(elements, parent: ET.Element | None):
    order = (parent.get("order") if parent is not None else None) or "Ascending"
    items = list(elements)
    if order == "Explicit":
        return items
    key = lambda e: (e.get("name") or "").lower()
    return sorted(items, key=key, reverse=(order == "Descending"))


class Resolver:
    def __init__(self, archive_root: Path, selections: dict | None = None,
                 active_plugins: set[str] | None = None, game_version: str = "1.6.1170.0"):
        self.config_path = find_module_config(archive_root)
        if not self.config_path:
            raise FomodError("no fomod/ModuleConfig.xml")
        self.base = self.config_path.parent.parent  # paths in the XML are relative to the folder holding 'fomod'
        self.xml = _parse_xml(self.config_path)
        self.selections = {_ci(k): v for k, v in (selections or {}).items()}
        self.active = {p.lower() for p in (active_plugins or set())}
        self.flags: dict[str, str] = {}
        self.game_version = game_version
        self.log: list[str] = []
        self.unmatched: list[str] = []
        self._used_keys: set[str] = set()
        self._installed_plugins: set[str] = set()

    # ----- conditions -----
    def _eval(self, deps: ET.Element | None) -> bool:
        if deps is None:
            return True
        op = deps.get("operator", "And")
        results = []
        for d in deps:
            tag = d.tag
            if tag == "flagDependency":
                results.append(self.flags.get(_ci(d.get("flag")), "") == (d.get("value") or ""))
            elif tag == "fileDependency":
                f = _ci(d.get("file"))
                state = d.get("state", "Active")
                present = f in self.active or f in self._installed_plugins
                if state == "Active":
                    results.append(present)
                elif state == "Inactive":
                    results.append(False)  # we only track active plugins
                else:  # Missing
                    results.append(not present)
            elif tag == "gameDependency":
                results.append(True)
            elif tag in ("fommDependency", "foseDependency", "nvseDependency", "fomodDependency"):
                results.append(True)
            elif tag == "dependencies":
                results.append(self._eval(d))
            else:
                results.append(True)
        if not results:
            return True
        return all(results) if op == "And" else any(results)

    def _plugin_type(self, plugin: ET.Element) -> str:
        td = plugin.find("typeDescriptor")
        if td is None:
            return "Optional"
        t = td.find("type")
        if t is not None:
            return t.get("name", "Optional")
        dt = td.find("dependencyType")
        if dt is not None:
            for pat in dt.findall("patterns/pattern"):
                if self._eval(pat.find("dependencies")):
                    tt = pat.find("type")
                    return tt.get("name", "Optional") if tt is not None else "Optional"
            dflt = dt.find("defaultType")
            return dflt.get("name", "Optional") if dflt is not None else "Optional"
        return "Optional"

    # ----- selection -----
    def _wanted(self, step: str, group: str):
        for key in (_ci(f"{step}/{group}"), _ci(group)):
            if key in self.selections:
                self._used_keys.add(key)
                v = self.selections[key]
                return [v] if isinstance(v, str) else list(v)
        return None

    def _choose(self, step_name: str, group: ET.Element) -> list[ET.Element]:
        gname = group.get("name", "")
        gtype = group.get("type", "SelectAny")
        plugins_el = group.find("plugins")
        plugins = _order(plugins_el.findall("plugin"), plugins_el) if plugins_el is not None else []
        types = {id(p): self._plugin_type(p) for p in plugins}
        usable = [p for p in plugins if types[id(p)] != "NotUsable"]
        wanted = self._wanted(step_name, gname)
        if wanted is not None:
            chosen = []
            for w in wanted:
                hit = [p for p in plugins if _ci(p.get("name")) == _ci(w)] or \
                      [p for p in plugins if fnmatch.fnmatch(_ci(p.get("name")), _ci(w))]
                if not hit:
                    self.unmatched.append(f"{step_name}/{gname}: option '{w}' not found "
                                          f"(have: {[p.get('name') for p in plugins]})")
                chosen += [h for h in hit if h not in chosen]
            # Required options are always installed
            chosen += [p for p in plugins if types[id(p)] == "Required" and p not in chosen]
        else:
            if gtype == "SelectAll":
                chosen = list(usable)
            else:
                chosen = [p for p in usable if types[id(p)] in ("Required", "Recommended")]
                if gtype in ("SelectExactlyOne", "SelectAtMostOne") and len(chosen) > 1:
                    chosen = chosen[:1]
                if not chosen and gtype in ("SelectExactlyOne", "SelectAtLeastOne") and usable:
                    chosen = [usable[0]]
        if gtype == "SelectExactlyOne" and len(chosen) != 1:
            self.unmatched.append(f"{step_name}/{gname}: SelectExactlyOne got {len(chosen)} options")
        self.log.append(f"[{step_name}] {gname} -> {[p.get('name') for p in chosen]}")
        return chosen

    # ----- file ops -----
    def _ops_from(self, files_el: ET.Element | None, origin: str) -> list[CopyOp]:
        ops = []
        if files_el is None:
            return ops
        for f in files_el:
            if f.tag not in ("file", "folder"):
                continue
            src_rel = (f.get("source") or "").replace("\\", "/").strip("/")
            dest = f.get("destination")
            if dest is None:
                dest = src_rel if f.tag == "file" else src_rel
            dest = dest.replace("\\", "/").strip("/")
            if f.tag == "file" and (dest == "" or dest.endswith("/")):
                dest = (dest + "/" + Path(src_rel).name).strip("/")
            src = self.base / src_rel if src_rel else self.base
            ops.append(CopyOp(src, dest, f.tag == "folder", int(f.get("priority", "0") or 0), origin))
        return ops

    def resolve(self) -> list[CopyOp]:
        ops: list[CopyOp] = []
        self._installed_plugins: set[str] = set()
        ops += self._ops_from(self.xml.find("requiredInstallFiles"), "required")
        steps_el = self.xml.find("installSteps")
        steps = _order(steps_el.findall("installStep"), steps_el) if steps_el is not None else []
        for step in steps:
            sname = step.get("name", "")
            if not self._eval(step.find("visible")):
                self.log.append(f"[{sname}] hidden")
                continue
            groups_el = step.find("optionalFileGroups")
            groups = _order(groups_el.findall("group"), groups_el) if groups_el is not None else []
            for group in groups:
                for plugin in self._choose(sname, group):
                    for flag in plugin.findall("conditionFlags/flag"):
                        self.flags[_ci(flag.get("name"))] = (flag.text or "")
                    new_ops = self._ops_from(plugin.find("files"), f"{sname}/{group.get('name')}/{plugin.get('name')}")
                    for op in new_ops:
                        if op.dest.lower().endswith((".esp", ".esm", ".esl")):
                            self._installed_plugins.add(Path(op.dest).name.lower())
                    ops += new_ops
        for i, pat in enumerate(self.xml.findall("conditionalFileInstalls/patterns/pattern")):
            if self._eval(pat.find("dependencies")):
                ops += self._ops_from(pat.find("files"), f"conditional#{i}")
        unused = set(self.selections) - self._used_keys
        for u in sorted(unused):
            self.unmatched.append(f"selection key '{u}' matched no group")
        ops.sort(key=lambda o: o.priority)  # stable: later/higher priority wins
        return ops


def apply_ops(ops: list[CopyOp], target: Path) -> list[str]:
    """Copy files into target (a mod folder). Returns warnings."""
    import shutil
    warnings = []
    for op in ops:
        dst = target / op.dest if op.dest else target
        if op.is_folder:
            if not op.source.is_dir():
                warnings.append(f"missing folder {op.source} ({op.origin})")
                continue
            for p in op.source.rglob("*"):
                if p.is_file():
                    out = dst / p.relative_to(op.source)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, out)
        else:
            if not op.source.is_file():
                warnings.append(f"missing file {op.source} ({op.origin})")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(op.source, dst)
    return warnings
