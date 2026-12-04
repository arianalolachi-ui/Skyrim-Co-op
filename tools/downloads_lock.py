"""Lock and verify the exact download archives the setup is built from.

  python -I tools/downloads_lock.py lock      # write modlist/downloads.lock.json + DOWNLOADS.md (host)
  python -I tools/downloads_lock.py verify    # check MO2/downloads against the lock (friend)
  python -I tools/downloads_lock.py adopt     # move matching files from ~/Downloads into MO2/downloads (friend)

Files are matched by MD5, so the friend's browser can name them anything.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DL = PROJECT / "MO2" / "downloads"
LOCK = PROJECT / "modlist" / "downloads.lock.json"


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lock() -> int:
    inst = json.loads((PROJECT / "modlist" / "install.json").read_text(encoding="utf-8"))
    q = json.loads((PROJECT / "modlist" / "queue.json").read_text(encoding="utf-8"))
    by_archive = {v.get("archive"): v for v in q.values() if v.get("archive")}
    entries, missing = [], []
    seen = set()
    for e in inst["mods"]:
        for a in e.get("archives", []):
            name = a["file"]
            if name in seen:
                continue
            seen.add(name)
            p = DL / name
            if not p.exists():
                missing.append(name)
                continue
            src = by_archive.get(name)
            meta = (DL / (name + ".meta"))
            direct = None
            if meta.exists():
                for line in meta.read_text(encoding="utf-8").splitlines():
                    if line.startswith("directURL="):
                        direct = line.split("=", 1)[1]
            entry = {"archive": name, "size": p.stat().st_size, "md5": md5(p), "mod": e.get("id"),
                     "mo2_name": e.get("mo2_name"), "enabled": e.get("enabled", True)}
            if src:
                entry["nexus"] = {"mod": src["mod_id"], "file": src["file_id"],
                                  "url": f"https://www.nexusmods.com/skyrimspecialedition/mods/{src['mod_id']}?tab=files&file_id={src['file_id']}"}
            elif direct:
                entry["direct_url"] = direct
            entries.append(entry)
    LOCK.write_text(json.dumps({"archives": entries}, indent=1), encoding="utf-8")
    lines = ["# Downloads for the co-op setup", "",
             f"{len(entries)} archives, {sum(x['size'] for x in entries) / 1e9:.1f} GB. Download each into your browser's "
             "Downloads folder (any order), then run `python -I tools/downloads_lock.py adopt`. Files over 500 MB: "
             "choose **Standard download** in the pop-up. Direct links download without Nexus.", "",
             "| # | Mod | File | Size | Link |", "|---|---|---|---|---|"]
    for i, x in enumerate(sorted(entries, key=lambda x: (not x["enabled"], x["mod"] or "")), 1):
        url = (x.get("nexus") or {}).get("url") or x.get("direct_url") or ""
        tag = "" if x["enabled"] else " (optional/off)"
        lines.append(f"| {i} | {x['mo2_name']}{tag} | {x['archive'][:60]} | {x['size'] / 1e6:.1f} MB | [download]({url}) |")
    (PROJECT / "DOWNLOADS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"locked {len(entries)} archives; missing (not downloaded yet): {missing}")
    return 0


def _index(folder: Path) -> dict[tuple[int, str], Path]:
    out = {}
    for p in folder.iterdir():
        if p.is_file() and not p.name.endswith((".meta", ".crdownload", ".tmp")):
            out[(p.stat().st_size, "")] = p
    return out


def adopt() -> int:
    data = json.loads(LOCK.read_text(encoding="utf-8"))
    want = {(x["size"], x["md5"]): x for x in data["archives"]}
    sizes = {x["size"] for x in data["archives"]}
    moved = 0
    DL.mkdir(parents=True, exist_ok=True)
    for p in (Path.home() / "Downloads").iterdir():
        if not p.is_file() or p.stat().st_size not in sizes:
            continue
        x = want.get((p.stat().st_size, md5(p)))
        if x and not (DL / x["archive"]).exists():
            shutil.move(str(p), DL / x["archive"])
            moved += 1
            print("adopted", x["archive"])
    print(f"moved {moved} file(s)")
    return verify()


def verify() -> int:
    data = json.loads(LOCK.read_text(encoding="utf-8"))
    bad, missing = [], []
    for x in data["archives"]:
        p = DL / x["archive"]
        if not p.exists():
            (missing if x["enabled"] else []).append(x)
            continue
        if p.stat().st_size != x["size"] or md5(p) != x["md5"]:
            bad.append(x["archive"])
    print(f"{len(data['archives']) - len(missing) - len(bad)} OK, {len(missing)} missing (enabled mods), {len(bad)} corrupt")
    for x in missing:
        print("  MISSING", x["mo2_name"], "->", (x.get("nexus") or {}).get("url") or x.get("direct_url"))
    for b in bad:
        print("  CORRUPT", b)
    return 0 if not missing and not bad else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    raise SystemExit({"lock": lock, "verify": verify, "adopt": adopt}[cmd]())
