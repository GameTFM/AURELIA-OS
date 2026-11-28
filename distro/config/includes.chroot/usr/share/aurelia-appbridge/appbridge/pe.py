"""A small, real PE/COFF reader.

AppBridge decides architecture, .NET requirement and runtime dependencies by
reading the installer's own headers and import table, not by guessing from its
name. Malformed files raise PEError instead of crashing the UI.
"""
from __future__ import annotations

import mmap
import struct
from dataclasses import dataclass, field
from pathlib import Path

MACHINES = {
    0x014C: ("x86", 32),
    0x8664: ("x86_64", 64),
    0xAA64: ("arm64", 64),
    0xA64164: ("arm64ec", 64),
    0x01C4: ("arm", 32),
}
SUBSYSTEMS = {1: "native", 2: "windows-gui", 3: "console", 9: "windows-ce", 10: "efi"}


class PEError(Exception):
    pass


@dataclass
class PEInfo:
    path: str
    machine: str = "unknown"
    bits: int = 0
    subsystem: str = "unknown"
    os_version: str = ""
    subsystem_version: str = ""
    is_dll: bool = False
    is_driver: bool = False
    dotnet: bool = False
    dotnet_version: str = ""
    imports: list[str] = field(default_factory=list)
    signed: bool = False
    product_name: str = ""
    file_description: str = ""
    company: str = ""

    def as_dict(self) -> dict:
        return {
            "machine": self.machine, "bits": self.bits, "subsystem": self.subsystem,
            "os_version": self.os_version, "is_dll": self.is_dll, "is_driver": self.is_driver,
            "dotnet": self.dotnet, "dotnet_version": self.dotnet_version,
            "imports": self.imports, "signed": self.signed,
            "product_name": self.product_name, "file_description": self.file_description,
            "company": self.company,
        }


class _Reader:
    def __init__(self, data: mmap.mmap | bytes) -> None:
        self.data = data
        self.size = len(data)

    def u16(self, offset: int) -> int:
        if offset + 2 > self.size:
            raise PEError("truncated file")
        return struct.unpack_from("<H", self.data, offset)[0]

    def u32(self, offset: int) -> int:
        if offset + 4 > self.size:
            raise PEError("truncated file")
        return struct.unpack_from("<I", self.data, offset)[0]

    def u64(self, offset: int) -> int:
        if offset + 8 > self.size:
            raise PEError("truncated file")
        return struct.unpack_from("<Q", self.data, offset)[0]

    def bytes(self, offset: int, length: int) -> bytes:
        if offset < 0 or offset + length > self.size:
            return b""
        return self.data[offset:offset + length]

    def cstring(self, offset: int, limit: int = 256) -> str:
        if offset <= 0 or offset >= self.size:
            return ""
        end = min(self.size, offset + limit)
        chunk = self.data[offset:end]
        for index, byte in enumerate(chunk):
            if byte == 0:
                return chunk[:index].decode("ascii", "replace")
        return ""


def parse(path: Path) -> PEInfo:
    path = Path(path)
    try:
        handle = path.open("rb")
    except OSError as exc:
        raise PEError(str(exc)) from exc
    with handle:
        try:
            size = path.stat().st_size
            if size < 0x40:
                raise PEError("too small to be a PE file")
            data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError) as exc:
            raise PEError(str(exc)) from exc
        try:
            return _parse(_Reader(data), path)
        finally:
            try:
                data.close()
            except (BufferError, ValueError):
                pass


def _parse(reader: _Reader, path: Path) -> PEInfo:
    if reader.bytes(0, 2) != b"MZ":
        raise PEError("not a DOS/PE image")
    pe_offset = reader.u32(0x3C)
    if reader.bytes(pe_offset, 4) != b"PE\0\0":
        raise PEError("missing PE signature")
    coff = pe_offset + 4
    machine_id = reader.u16(coff)
    section_count = reader.u16(coff + 2)
    optional_size = reader.u16(coff + 16)
    characteristics = reader.u16(coff + 18)
    optional = coff + 20
    magic = reader.u16(optional)
    if magic not in (0x10B, 0x20B):
        raise PEError("unknown optional header")

    info = PEInfo(path=str(path))
    info.machine, info.bits = MACHINES.get(machine_id, (f"0x{machine_id:04x}", 0))
    info.is_dll = bool(characteristics & 0x2000)
    info.subsystem = SUBSYSTEMS.get(reader.u16(optional + 68), "unknown")
    info.os_version = f"{reader.u16(optional + 40)}.{reader.u16(optional + 42)}"
    info.subsystem_version = f"{reader.u16(optional + 48)}.{reader.u16(optional + 50)}"

    if magic == 0x10B:
        directory_count = reader.u32(optional + 92)
        directories = optional + 96
    else:
        directory_count = reader.u32(optional + 108)
        directories = optional + 112
    data_dirs: list[tuple[int, int]] = []
    for index in range(min(directory_count, 16)):
        rva = reader.u32(directories + index * 8)
        length = reader.u32(directories + index * 8 + 4)
        data_dirs.append((rva, length))

    sections = []
    section_table = optional + optional_size
    for index in range(min(section_count, 96)):
        base = section_table + index * 40
        name = reader.bytes(base, 8).split(b"\0", 1)[0].decode("ascii", "replace")
        virtual_size = reader.u32(base + 8)
        virtual_address = reader.u32(base + 12)
        raw_size = reader.u32(base + 16)
        raw_pointer = reader.u32(base + 20)
        sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer, name))
    sections.sort()

    def rva_to_offset(rva: int) -> int:
        for virtual_address, size, raw_pointer, _name in sections:
            if virtual_address <= rva < virtual_address + size:
                return raw_pointer + (rva - virtual_address)
        return -1

    import_rva, import_size = data_dirs[1]
    if import_rva and import_size:
        offset = rva_to_offset(import_rva)
        if offset > 0:
            info.imports = _imports(reader, offset, rva_to_offset)

    clr_rva, clr_size = data_dirs[14]
    if clr_rva and clr_size:
        offset = rva_to_offset(clr_rva)
        if offset > 0 and reader.bytes(offset, 4) == b"BSJB":
            info.dotnet = True
            info.dotnet_version = _clr_version(reader, offset)

    for _virtual, size, raw_pointer, name in sections:
        if name == ".rsrc" and raw_pointer and size:
            for attribute, value in _version_strings(reader, raw_pointer, size).items():
                setattr(info, attribute, value)
            break

    security_rva, security_size = data_dirs[4]
    info.signed = bool(security_rva and security_size)
    if info.subsystem == "native":
        info.is_driver = True
    return info


def _imports(reader: _Reader, offset: int, convert, limit: int = 256) -> list[str]:
    """Collect imported DLL names. Import descriptors hold RVAs, not file offsets."""
    names: list[str] = []
    for index in range(limit):
        descriptor = offset + index * 20
        try:
            original = reader.u32(descriptor)
            name_rva = reader.u32(descriptor + 12)
            first = reader.u32(descriptor + 16)
        except PEError:
            break
        if not (original or name_rva or first):
            break
        name_offset = convert(name_rva)
        if name_offset <= 0:
            continue
        name = reader.cstring(name_offset, 128).lower()
        if name and name not in names and name.endswith(".dll"):
            names.append(name)
    return sorted(names)


VERSION_LABELS = {
    "ProductName": "product_name",
    "FileDescription": "file_description",
    "CompanyName": "company",
}


def _version_strings(reader: _Reader, offset: int, size: int) -> dict[str, str]:
    """Read ProductName/FileDescription/CompanyName from the version resource.

    Installers are often shipped under an abbreviated file name (`npp.exe` for
    Notepad++), so the product name the vendor embedded is a better hint than
    the file name alone. The resource is a tree of aligned UTF-16 string blocks;
    scanning for the known keys is enough for these three values.
    """
    raw = reader.bytes(offset, min(size, 3_000_000))
    if not raw:
        return {}
    found: dict[str, str] = {}
    for label, attribute in VERSION_LABELS.items():
        token = label.encode("utf-16-le")
        cursor = 0
        while True:
            position = raw.find(token, cursor)
            if position < 0:
                break
            cursor = position + len(token)
            terminator = position + len(token)
            if raw[terminator:terminator + 2] != b"\x00\x00":
                continue
            value_at = terminator + 2
            # The value is aligned to a 32-bit boundary relative to the whole
            # resource block, so skip any null padding before the string starts.
            while value_at + 2 <= len(raw) and raw[value_at:value_at + 2] == b"\x00\x00" \
                    and value_at < terminator + 24:
                value_at += 2
            text = raw[value_at:value_at + 512].decode("utf-16-le", "replace")
            text = text.split("\x00", 1)[0].strip()
            if text and text.isprintable():
                found[attribute] = text
                break
    return found


def _clr_version(reader: _Reader, offset: int) -> str:
    try:
        length = reader.u32(offset + 12)
        if length > 64:
            return ""
        raw = reader.bytes(offset + 16, length)
        return raw.split(b"\0", 1)[0].decode("ascii", "replace").strip()
    except PEError:
        return ""


def looks_like_msi(path: Path) -> bool:
    try:
        with Path(path).open("rb") as handle:
            return handle.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    except OSError:
        return False


def looks_like_msix(path: Path) -> bool:
    """MSIX is a ZIP with AppxManifest.xml; Wine cannot install it."""
    try:
        with Path(path).open("rb") as handle:
            head = handle.read(4)
            if head[:2] != b"PK":
                return False
        import zipfile

        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()[:400]
        return any(name.lower().endswith("appxmanifest.xml") for name in names)
    except (OSError, ValueError, zipfile.BadZipFile):
        return False
