"""Prepare the Skyrim Together dedicated server folder from the current MO2 instance.

Server/
  SkyrimTogetherServer.exe, STServer.dll   (copied from the STR mod)
  config/STServer.ini                      (kept; created on first sync)
  resources/<add-on resources>             (e.g. STR Plugin Messaging API relay)
  Data/loadorder.txt                       (exact enabled load order, base game first)
  Data/*.esm|esp|esl                       (hard links to the active plugin files)

The server reads Data/loadorder.txt and the plugin records from Data/, and with
ModPolicy:bEnableModCheck=true refuses any client whose plugins differ.
"""
from __future__ import annotations

import os
import secrets
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from skylib import core, mo2  # noqa: E402

PROJECT = HERE.parent
SERVER = PROJECT / "Server"
# This file is public (it ships to the friend), so a new password must be hard to guess for someone who reads it:
# 12 random characters, without ones that look alike (0/o, 1/l/i)
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"


def ini_text(password: str, admin: str) -> str:
    return f"""[GameServer]
uPort=10578
uMaxPlayerCount=4
bPremiumMode=true
sServerName=Skyrim Coop
sPassword={password}
sAdminPassword={admin}

[LiveServices]
bAnnounceServer=false

[Gameplay]
uDifficulty=3
bEnableGreetings=false
bEnablePvp=false
bSyncPlayerHomes=false
bEnableDeathSystem=true
uTimeScale=20
bSyncPlayerCalendar=false
bAutoPartyJoin=true
bEnableXpSync=true
bEnableItemDrops=false
fGoldLossFactor=0.0
bEnableMiscQuestSync=false

[ModPolicy]
bEnableModCheck=true
bAllowSKSE=true
bAllowMO2=true
"""


def link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def same_file(a: Path, b: Path) -> bool:
    """A hard link or a copy2 copy of the same file: same size and modification time."""
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    return sa.st_size == sb.st_size and int(sa.st_mtime) == int(sb.st_mtime)


def check(view: dict, order: list[str], str_dir: Path, server: Path) -> int:
    """Report, as one JSON line, whether the server folder already matches the current MO2 setup. Changes nothing.
    Exit 0: current, 3: a sync (and a server restart) is needed."""
    import json
    problems = []
    for f in ("SkyrimTogetherServer.exe", "STServer.dll"):
        if not same_file(str_dir / f, server / f):
            problems.append(f"{f} differs from the Skyrim Together Reborn mod")
    data = server / "Data"
    lo = data / "loadorder.txt"
    old = lo.read_text(encoding="utf-8").splitlines() if lo.exists() else []
    if old != order:
        added, removed = set(order) - set(old), set(old) - set(order)
        problems.append(f"load order differs ({len(added)} added, {len(removed)} removed"
                        f"{', order changed' if not added and not removed else ''})")
    for p in order:
        hit = view.get(p.lower())
        if hit and not same_file(hit[1], data / p):
            problems.append(f"{p} changed")
    want = {}
    for key, (origin, real) in view.items():
        if key.startswith("skyrimtogetherreborn/resources/"):
            want[Path(*real.parts[real.parts.index("resources") + 1:])] = real
    res = server / "resources"
    have = {p.relative_to(res) for p in res.rglob("*") if p.is_file()} if res.exists() else set()
    if set(want) != have or any(not same_file(real, res / rel) for rel, real in want.items()):
        problems.append("server resources differ")
    print(json.dumps({"current": not problems, "plugins": len(order), "problems": problems[:8],
                      "more_problems": max(0, len(problems) - 8)}))
    return 0 if not problems else 3


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=SERVER, help="server folder (default Server/); another folder gets a copy of Server/config")
    ap.add_argument("--port", type=int, help="override uPort in that folder's config (e.g. a test server next to the real one)")
    ap.add_argument("--check", action="store_true", help="only report (JSON) whether the folder matches the current setup")
    a = ap.parse_args()
    server = a.dest.resolve()
    inst = mo2.load_instance(PROJECT / "MO2")
    view = inst.vfs()
    str_dir = inst.mods_dir / "Skyrim Together Reborn" / "SkyrimTogetherReborn"
    if a.check:
        return check(view, core.load_order(inst, view), str_dir, server)
    server.mkdir(parents=True, exist_ok=True)
    for f in ("SkyrimTogetherServer.exe", "STServer.dll"):
        shutil.copy2(str_dir / f, server / f)

    cfg = server / "config" / "STServer.ini"
    if server != SERVER.resolve() and (SERVER / "config" / "STServer.ini").exists():
        cfg.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SERVER / "config" / "STServer.ini", cfg)
    if not cfg.exists():
        cfg.parent.mkdir(parents=True, exist_ok=True)
        pw = "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3))
        cfg.write_text(ini_text(pw, secrets.token_urlsafe(12)), encoding="utf-8")
        print(f"created {cfg} (server password: {pw})")
    if a.port:
        import re
        cfg.write_text(re.sub(r"(?m)^uPort=\d+", f"uPort={a.port}", cfg.read_text(encoding="utf-8")), encoding="utf-8")

    # add-on resources (anything that installs into SkyrimTogetherReborn/resources/)
    res = server / "resources"
    if res.exists():
        shutil.rmtree(res)
    for key, (origin, real) in view.items():
        if key.startswith("skyrimtogetherreborn/resources/"):
            out = res / Path(*real.parts[real.parts.index("resources") + 1:])
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(real, out)

    data = server / "Data"
    if data.exists():
        shutil.rmtree(data)
    data.mkdir()
    order = core.load_order(inst, view)
    missing = []
    for p in order:
        hit = view.get(p.lower())
        if not hit:
            missing.append(p)
            continue
        link_or_copy(hit[1], data / p)
    (data / "loadorder.txt").write_text("\n".join(order) + "\n", encoding="utf-8")
    print(f"server Data: {len(order)} plugins in load order, {len(missing)} missing {missing}")
    print(f"resources: {sorted(p.name for p in res.iterdir()) if res.exists() else []}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
