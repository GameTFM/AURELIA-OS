"""GPU, Vulkan and video-decode detection plus the graphics profiles.

AURELIA never installs a vendor driver here; it reports what the machine has and
chooses conservative environment variables for the prefix.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import util

VENDORS = {
    "0x10de": ("NVIDIA", "nvidia"),
    "0x1002": ("AMD", "amd"),
    "0x1022": ("AMD", "amd"),
    "0x8086": ("Intel", "intel"),
    "0x13b5": ("ARM", "arm"),
    "0x1af4": ("virtio", "virtio"),
}

MODES = {
    "performance": {
        "label": "Performance",
        "description": "Unlimited frame rate, mailbox presentation, shader cache on disk.",
        "env": {"DXVK_FRAME_RATE": "0", "MESA_VK_WSI_PRESENT_MODE": "mailbox",
                "__GL_SHADER_DISK_CACHE": "1", "DXVK_HUD": "0"},
    },
    "balanced": {
        "label": "Balanced",
        "description": "Driver defaults; the best starting point for most applications.",
        "env": {},
    },
    "compatibility": {
        "label": "Compatibility",
        "description": "Wine's own Direct3D implementation instead of DXVK, for broken drivers.",
        "env": {"PROTON_USE_WINED3D": "1", "DXVK_HUD": "0"},
    },
    "battery": {
        "label": "Battery saving",
        "description": "Caps frames at 30 and waits for vblank to keep the GPU idle.",
        "env": {"DXVK_FRAME_RATE": "30", "MESA_VK_WSI_PRESENT_MODE": "fifo"},
    },
}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _pci_cards() -> list[dict]:
    cards: list[dict] = []
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        vendor = _read(card / "device/vendor").lower()
        device = _read(card / "device/device").lower()
        if not vendor:
            continue
        name = VENDORS.get(vendor, (vendor, "unknown"))[0]
        vram = 0
        for candidate in ("mem_info_vram_total", "mem_info_vis_vram_total"):
            raw = _read(card / "device" / candidate)
            if raw.isdigit():
                vram = int(raw)
                break
        cards.append({"vendor": name, "vendor_id": vendor, "device_id": device,
                      "vram": vram, "path": str(card)})
    return cards


def _lspci_names() -> list[str]:
    names: list[str] = []
    if not util.which("lspci"):
        return names
    result = util.run(["lspci"], timeout=10)
    if not result.ok:
        return names
    for line in result.output.splitlines():
        lowered = line.lower()
        if "vga compatible controller" in lowered or "3d controller" in lowered or "display controller" in lowered:
            names.append(line.split(":", 2)[-1].strip())
    return names


def vulkan_status() -> dict:
    icds = []
    for directory in (Path("/usr/share/vulkan/icd.d"), Path("/etc/vulkan/icd.d")):
        if directory.is_dir():
            icds.extend(sorted(path.name for path in directory.glob("*.json")))
    summary = ""
    if util.which("vulkaninfo"):
        result = util.run(["vulkaninfo", "--summary"], timeout=20)
        if result.ok:
            for line in result.output.splitlines():
                if "deviceName" in line or "driverName" in line or "apiVersion" in line:
                    summary += line.strip() + "\n"
        else:
            summary = "vulkaninfo could not query a device."
    return {"available": bool(icds), "icds": icds, "summary": summary.strip()[:1200]}


def video_decode() -> dict:
    info = {"vaapi": False, "vdpau": False, "nvenc": False, "detail": ""}
    if util.which("vainfo"):
        result = util.run(["vainfo"], timeout=15)
        info["vaapi"] = result.ok and "VAProfile" in result.output
        if result.ok:
            profiles = [line.strip() for line in result.output.splitlines() if "VAProfile" in line]
            info["detail"] = "; ".join(profiles[:6])
    info["vdpau"] = Path("/usr/lib/x86_64-linux-gnu/vdpau/libvdpau_nvidia.so.1").exists()
    info["nvenc"] = "nvidia" in " ".join(_lspci_names()).lower()
    return info


def report() -> dict:
    cards = _pci_cards()
    names = _lspci_names()
    vendor = cards[0]["vendor"] if cards else (names[0].split()[0] if names else "unknown")
    vram = max((card["vram"] for card in cards), default=0)
    try:
        import shutil

        total = shutil.disk_usage(Path.home()).total
    except OSError:
        total = 0
    return {
        "cards": cards,
        "names": names,
        "vendor": vendor,
        "vram": vram,
        "vram_human": util.human_size(vram) if vram else "unknown",
        "vulkan": vulkan_status(),
        "decode": video_decode(),
        "session": os.environ.get("XDG_SESSION_TYPE", ""),
        "compositor": os.environ.get("XDG_CURRENT_DESKTOP", ""),
        "disk_total": total,
    }


def mode_environment(mode: str, dxvk: bool) -> dict:
    env = dict(MODES.get(mode, MODES["balanced"])["env"])
    if not dxvk:
        env["PROTON_USE_WINED3D"] = "1"
    return env
