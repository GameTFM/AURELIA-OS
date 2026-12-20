#!/usr/bin/env python3
"""Boot a disk image headless in QEMU and grab screenshots from the monitor.

usage: bootcheck.py <disk> <format> <out_prefix> [seconds]

Writes <out_prefix>N.png and prints the mean/variance of each frame so a blank
or single-colour screen is obvious without opening the image.
"""

import os
import socket
import struct
import subprocess
import sys
import time
import zlib

QEMU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "toolchain", "qemu", "qemu-system-x86_64.exe")


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    # P6\n<w> <h>\n255\n
    parts = []
    idx = 0
    while len(parts) < 4:
        while data[idx : idx + 1].isspace():
            idx += 1
        if data[idx : idx + 1] == b"#":
            while data[idx : idx + 1] not in (b"\n", b""):
                idx += 1
            continue
        start = idx
        while not data[idx : idx + 1].isspace():
            idx += 1
        parts.append(data[start:idx])
    idx += 1
    w, h = int(parts[1]), int(parts[2])
    return w, h, data[idx : idx + w * h * 3]


def write_png(path, w, h, rgb):
    raw = b"".join(b"\x00" + rgb[y * w * 3 : (y + 1) * w * 3] for y in range(h))

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def stats(rgb):
    n = len(rgb)
    step = max(1, n // 20000)
    vals = rgb[:: step]
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / len(vals)
    return mean, var


def main():
    disk, fmt, prefix = sys.argv[1], sys.argv[2], sys.argv[3]
    total = int(sys.argv[4]) if len(sys.argv) > 4 else 420
    mode = sys.argv[5] if len(sys.argv) > 5 else "disk"
    port = 4700 + (os.getpid() % 200)
    mon = os.path.join(os.path.dirname(os.path.abspath(prefix)), "mon%d.sock" % (os.getpid() % 1000))

    cmd = [
        QEMU,
        "-name", "AURELIA-OVA-CHECK",
        "-machine", "pc",
        "-m", "4096",
        "-smp", "2",
        "-accel", "tcg",
        "-cpu", "max",
    ]
    if mode == "cd" and os.environ.get("DATA_DISK"):
        cmd += [
            "-drive", "file=%s,if=ide,index=0,format=vmdk,media=disk" % os.environ["DATA_DISK"],
            "-drive", "file=%s,if=ide,index=2,format=%s,media=cdrom" % (disk, fmt),
            "-boot", "d",
        ]
    elif mode == "cd":
        cmd += ["-drive", "file=%s,if=ide,format=%s,media=cdrom" % (disk, fmt), "-boot", "d"]
    elif mode == "efi":
        share = os.path.join(os.path.dirname(QEMU), "share")
        varsfile = "%s.vars.fd" % prefix
        if not os.path.exists(varsfile):
            with open(os.path.join(share, "edk2-x86_64-vars.fd" if os.path.exists(os.path.join(share, "edk2-x86_64-vars.fd")) else "edk2-i386-vars.fd"), "rb") as src:
                with open(varsfile, "wb") as dst:
                    dst.write(src.read())
        cmd += [
            "-drive", "if=pflash,format=raw,readonly=on,file=%s" % os.path.join(share, "edk2-x86_64-code.fd"),
            "-drive", "if=pflash,format=raw,file=%s" % varsfile,
            "-drive", "file=%s,if=ide,format=%s,media=disk" % (disk, fmt),
            "-boot", "c",
        ]
    elif os.environ.get("DATA_DISK"):
        cmd += [
            "-drive", "file=%s,if=ide,index=0,format=%s,media=disk" % (disk, fmt),
            "-drive", "file=%s,if=ide,index=1,format=vmdk,media=disk" % os.environ["DATA_DISK"],
            "-boot", "c",
        ]
    else:
        cmd += ["-drive", "file=%s,if=ide,format=%s,media=disk" % (disk, fmt), "-boot", "c"]
    cmd += [
        "-device", "virtio-vga",
        "-display", "none",
        "-netdev", "user,id=net0",
        "-device", "e1000,netdev=net0",
        "-monitor", "tcp:127.0.0.1:%d,server,nowait" % port,
        "-serial", "file:%s.serial.log" % prefix,
        "-no-reboot",
    ]
    log = open("%s.qemu.log" % prefix, "w")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)

    deadline = time.time() + total
    shot = 0
    try:
        time.sleep(5)
        sock = None
        for _ in range(30):
            try:
                sock = socket.create_connection(("127.0.0.1", port), timeout=5)
                break
            except OSError:
                time.sleep(1)
        if sock is None:
            print("monitor not reachable")
            return 1
        sock.settimeout(15)

        def send(cmd):
            sock.sendall((cmd + "\n").encode())
            time.sleep(1.0)
            sock.settimeout(1.0)
            buf = b""
            try:
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
            except socket.timeout:
                pass
            sock.settimeout(15)
            return buf

        send("")
        interval = total / 6.0
        while time.time() < deadline:
            time.sleep(interval)
            shot += 1
            ppm = "%s%d.ppm" % (prefix, shot)
            send("screendump %s" % ppm)
            if os.path.exists(ppm):
                w, h, rgb = read_ppm(ppm)
                mean, var = stats(rgb)
                png = "%s%d.png" % (prefix, shot)
                write_png(png, w, h, rgb)
                print("shot %d %dx%d mean=%.1f var=%.0f -> %s" % (shot, w, h, mean, var, png), flush=True)
                os.remove(ppm)
            else:
                print("shot %d: no frame" % shot, flush=True)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=20)
        except Exception:
            proc.kill()
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
