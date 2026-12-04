"""Inspect SKSE64 plugin DLLs without loading them.

Post-AE SKSE (1.6.x runtimes) only loads plugins that export the
`SKSEPlugin_Version` data block; old SE-only plugins export just
`SKSEPlugin_Query`. This module parses the PE export table and the data block
so we can tell, offline, whether a DLL can load on a given game runtime.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

# SKSEPluginVersionData.versionIndependence flags
VI_ADDRESS_LIBRARY = 1 << 0   # kVersionIndependent_AddressLibraryPostAE
VI_SIGNATURES = 1 << 1        # kVersionIndependent_Signatures
VI_STRUCTS_POST629 = 1 << 2   # kVersionIndependent_StructsPost629
# versionIndependenceEx flags
VIEX_NO_STRUCT_USE = 1 << 0   # kVersionIndependentEx_NoStructUse


def make_runtime(version: str) -> int:
    """'1.6.1170.0' -> packed RUNTIME_VERSION used by SKSE."""
    parts = [int(p) for p in version.split(".")] + [0, 0, 0]
    major, minor, build, sub = parts[:4]
    return (major << 24) | (minor << 16) | ((build & 0xFFF) << 4) | (sub & 0xF)


def runtime_str(packed: int) -> str:
    return f"{packed >> 24}.{(packed >> 16) & 0xFF}.{(packed >> 4) & 0xFFF}.{packed & 0xF}"


RUNTIME_1_6_629 = make_runtime("1.6.629")


@dataclass
class SksePluginInfo:
    path: Path
    is_skse_plugin: bool
    has_version_export: bool
    has_query_export: bool
    name: str = ""
    author: str = ""
    plugin_version: int = 0
    version_independence: int = 0
    version_independence_ex: int = 0
    compatible_versions: list[int] = field(default_factory=list)
    se_version_required: int = 0
    error: str = ""

    def describe(self) -> str:
        if not self.is_skse_plugin:
            return "not an SKSE plugin (helper DLL)"
        if not self.has_version_export:
            return "SE-only plugin (no SKSEPlugin_Version export) - will not load on 1.6+"
        bits = []
        if self.version_independence & VI_ADDRESS_LIBRARY:
            bits.append("address-library")
        if self.version_independence & VI_SIGNATURES:
            bits.append("signatures")
        if self.version_independence & VI_STRUCTS_POST629:
            bits.append("structs-post-629")
        if self.version_independence_ex & VIEX_NO_STRUCT_USE:
            bits.append("no-struct-use")
        if self.compatible_versions:
            bits.append("exact: " + ", ".join(runtime_str(v) for v in self.compatible_versions))
        return "; ".join(bits) or "no compatibility info"


def compatibility(info: SksePluginInfo, runtime: str) -> tuple[bool, str]:
    """Replicates SKSE64's PluginManager compatibility check for an AE runtime."""
    if not info.is_skse_plugin:
        return True, "helper DLL"
    rt = make_runtime(runtime)
    if (rt >> 16) == 0x0105:  # 1.5.x: query-style plugins are fine
        if info.has_query_export or info.has_version_export:
            return True, "SE runtime"
    if not info.has_version_export:
        return False, "built for 1.5.97 only (no SKSEPlugin_Version export)"
    if info.version_independence & (VI_ADDRESS_LIBRARY | VI_SIGNATURES):
        if rt >= RUNTIME_1_6_629 and not (info.version_independence_ex & VIEX_NO_STRUCT_USE) \
                and not (info.version_independence & VI_STRUCTS_POST629):
            return False, "version-independent but uses pre-1.6.629 struct layouts"
        how = "address library" if info.version_independence & VI_ADDRESS_LIBRARY else "signature scanning"
        return True, f"version independent via {how}"
    if rt in info.compatible_versions:
        return True, f"built for {runtime_str(rt)}"
    listed = ", ".join(runtime_str(v) for v in info.compatible_versions) or "none"
    return False, f"only built for {listed}"


def _rva_to_offset(rva: int, sections) -> int | None:
    for vaddr, vsize, raw_ptr, raw_size in sections:
        if vaddr <= rva < vaddr + max(vsize, raw_size):
            return raw_ptr + (rva - vaddr)
    return None


def read_skse_plugin(path: Path) -> SksePluginInfo:
    path = Path(path)
    data = path.read_bytes()
    info = SksePluginInfo(path, False, False, False)
    try:
        if data[:2] != b"MZ":
            raise ValueError("not a PE file")
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\x00\x00":
            raise ValueError("bad PE signature")
        num_sections = struct.unpack_from("<H", data, pe + 6)[0]
        opt_size = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        dd = opt + (112 if magic == 0x20B else 96)
        export_rva, _export_size = struct.unpack_from("<II", data, dd)
        sec_table = opt + opt_size
        sections = []
        for i in range(num_sections):
            s = sec_table + i * 40
            vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", data, s + 8)
            sections.append((vaddr, vsize, raw_ptr, raw_size))
        if not export_rva:
            return info
        eo = _rva_to_offset(export_rva, sections)
        (_, _, _, _, _name, _base, n_funcs, n_names, funcs_rva, names_rva, ords_rva) = struct.unpack_from(
            "<IIHHIIIIIII", data, eo)
        names_off = _rva_to_offset(names_rva, sections)
        ords_off = _rva_to_offset(ords_rva, sections)
        funcs_off = _rva_to_offset(funcs_rva, sections)
        exports = {}
        for i in range(n_names):
            name_rva = struct.unpack_from("<I", data, names_off + 4 * i)[0]
            no = _rva_to_offset(name_rva, sections)
            name = data[no:data.index(b"\x00", no)].decode("ascii", "replace")
            ordinal = struct.unpack_from("<H", data, ords_off + 2 * i)[0]
            exports[name] = struct.unpack_from("<I", data, funcs_off + 4 * ordinal)[0]
        info.is_skse_plugin = "SKSEPlugin_Load" in exports
        info.has_query_export = "SKSEPlugin_Query" in exports
        if "SKSEPlugin_Version" in exports:
            info.has_version_export = True
            vo = _rva_to_offset(exports["SKSEPlugin_Version"], sections)
            (_data_version, info.plugin_version) = struct.unpack_from("<II", data, vo)
            info.name = data[vo + 8:vo + 264].split(b"\x00", 1)[0].decode("utf-8", "replace")
            info.author = data[vo + 264:vo + 520].split(b"\x00", 1)[0].decode("utf-8", "replace")
            info.version_independence_ex, info.version_independence = struct.unpack_from("<II", data, vo + 772)
            versions = struct.unpack_from("<16I", data, vo + 780)
            info.compatible_versions = [v for v in versions if v]
            info.se_version_required = struct.unpack_from("<I", data, vo + 844)[0]
    except Exception as exc:  # malformed or packed DLL
        info.error = str(exc)
    return info


if __name__ == "__main__":
    import sys
    target = sys.argv[1]
    for p in sys.argv[2:]:
        i = read_skse_plugin(Path(p))
        ok, why = compatibility(i, target)
        print(f"{'OK ' if ok else 'BAD'} {Path(p).name}: {i.name or '-'} | {i.describe()} | {why}")
