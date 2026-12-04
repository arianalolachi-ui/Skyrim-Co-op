"""Read Bethesda plugin (.esp/.esm/.esl) headers for Skyrim Special Edition.

Only the TES4 header record is parsed for masters/flags; an optional record walk
collects the object IDs of new forms so light (ESL) plugin limits can be checked.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

FLAG_MASTER = 0x00000001
FLAG_LOCALIZED = 0x00000080
FLAG_LIGHT = 0x00000200
FLAG_COMPRESSED = 0x00040000

RECORD_HEADER = struct.Struct("<4sIIIIHH")  # type, dataSize, flags, formID, vc, formVersion, unknown
GROUP_HEADER = struct.Struct("<4sI4sIIHH")  # 'GRUP', groupSize (incl. header), label, groupType, stamp, ...
SUB_HEADER = struct.Struct("<4sH")


class PluginError(Exception):
    pass


@dataclass
class PluginInfo:
    name: str
    path: Path
    flags: int
    form_version: int
    hedr_version: float
    num_records: int
    next_object_id: int
    masters: list[str] = field(default_factory=list)
    author: str = ""
    description: str = ""
    new_form_ids: list[int] | None = None  # object IDs (lower 24 bits) of forms this plugin defines

    @property
    def is_master(self) -> bool:
        return bool(self.flags & FLAG_MASTER) or self.name.lower().endswith((".esm", ".esl"))

    @property
    def is_light(self) -> bool:
        return bool(self.flags & FLAG_LIGHT) or self.name.lower().endswith(".esl")

    @property
    def is_localized(self) -> bool:
        return bool(self.flags & FLAG_LOCALIZED)


def _zstring(raw: bytes) -> str:
    raw = raw.split(b"\x00", 1)[0]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def read_plugin(path: Path, walk_forms: bool = False) -> PluginInfo:
    path = Path(path)
    with open(path, "rb") as fh:
        head = fh.read(RECORD_HEADER.size)
        if len(head) < RECORD_HEADER.size:
            raise PluginError(f"{path.name}: file too small to be a plugin")
        rtype, data_size, flags, _formid, _vc, form_version, _unk = RECORD_HEADER.unpack(head)
        if rtype != b"TES4":
            raise PluginError(f"{path.name}: not a TES4 plugin (found {rtype!r})")
        data = fh.read(data_size)
        info = PluginInfo(path.name, path, flags, form_version, 0.0, 0, 0)
        pos = 0
        ext_size = None
        while pos + SUB_HEADER.size <= len(data):
            sub, size = SUB_HEADER.unpack_from(data, pos)
            pos += SUB_HEADER.size
            if ext_size is not None:
                size, ext_size = ext_size, None
            payload = data[pos:pos + size]
            pos += size
            if sub == b"XXXX":
                ext_size = struct.unpack("<I", payload[:4])[0]
            elif sub == b"HEDR" and len(payload) >= 12:
                info.hedr_version, info.num_records, info.next_object_id = struct.unpack("<fiI", payload[:12])
            elif sub == b"MAST":
                info.masters.append(_zstring(payload))
            elif sub == b"CNAM":
                info.author = _zstring(payload)
            elif sub == b"SNAM":
                info.description = _zstring(payload)
        if walk_forms:
            info.new_form_ids = _walk_new_forms(fh, len(info.masters))
    return info


def _walk_new_forms(fh, master_count: int) -> list[int]:
    """Walk top-level groups and collect object IDs of records whose load-order
    index equals master_count (i.e. forms *defined* by this plugin)."""
    ids: list[int] = []
    fh.seek(0, 2)
    end = fh.tell()
    fh.seek(0)
    # skip TES4 record
    head = fh.read(RECORD_HEADER.size)
    _, data_size, *_ = RECORD_HEADER.unpack(head)
    fh.seek(data_size, 1)

    def walk(limit: int) -> None:
        while fh.tell() + 24 <= limit:
            hdr = fh.read(24)
            if hdr[:4] == b"GRUP":
                _, gsize, _label, _gtype, _stamp, _u1, _u2 = GROUP_HEADER.unpack(hdr)
                walk(fh.tell() - 24 + gsize)
            else:
                rtype, dsize, rflags, formid, *_ = RECORD_HEADER.unpack(hdr)
                if (formid >> 24) == master_count:
                    ids.append(formid & 0xFFFFFF)
                fh.seek(dsize, 1)

    walk(end)
    return ids


def light_plugin_problems(info: PluginInfo) -> list[str]:
    """Return problems that would make an ESL-flagged plugin unsafe."""
    problems = []
    if not info.is_light or info.new_form_ids is None:
        return problems
    if len(info.new_form_ids) > 4096:
        problems.append(f"defines {len(info.new_form_ids)} new forms (> 4096 light-plugin limit)")
    # 1.6.1130+ (HEDR 1.71) allows 0x000-0xFFF, older range is 0x800-0xFFF
    low = 0x000 if info.hedr_version >= 1.705 else 0x800
    bad = [fid for fid in info.new_form_ids if not (low <= fid <= 0xFFF)]
    if bad:
        problems.append(f"{len(bad)} new form IDs outside light range (e.g. {bad[0]:06X})")
    return problems


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        i = read_plugin(Path(p), walk_forms=True)
        print(i.name, f"flags=0x{i.flags:08X}", f"formver={i.form_version}", f"hedr={i.hedr_version:.2f}",
              f"master={i.is_master}", f"light={i.is_light}", "masters=", i.masters,
              "newforms=", len(i.new_form_ids or []))
