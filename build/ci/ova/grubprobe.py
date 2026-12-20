#!/usr/bin/env python3
"""Boot a disk image, wait for GRUB, and type commands through the monitor.

usage: grubprobe.py <disk> <format> <prefix> <wait_seconds> <command> [<command> ...]
"""

import os
import socket
import subprocess
import sys
import time

from bootcheck import QEMU, read_ppm, write_png

KEYS = {
    " ": "spc", "\n": "ret", "(": "shift-9", ")": "shift-0", "/": "slash",
    "-": "minus", "=": "equal", ".": "dot", "_": "shift-minus", "*": "shift-8",
    ":": "shift-semicolon", "+": "shift-equal",
}


def keyseq(ch):
    if ch in KEYS:
        return KEYS[ch]
    return ch


def main():
    disk, fmt, prefix, wait = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    commands = sys.argv[5:]
    port = 5100 + (os.getpid() % 200)
    cmd = [
        QEMU, "-name", "AURELIA-GRUBPROBE", "-machine", "pc", "-m", "4096", "-smp", "2",
        "-accel", "tcg", "-cpu", "max",
        "-drive", "file=%s,if=ide,format=%s,media=disk" % (disk, fmt),
        "-boot", "c", "-device", "virtio-vga", "-display", "none",
        "-monitor", "tcp:127.0.0.1:%d,server,nowait" % port,
        "-serial", "file:%s.serial.log" % prefix, "-no-reboot",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(6)
        sock = None
        for _ in range(30):
            try:
                sock = socket.create_connection(("127.0.0.1", port), timeout=5)
                break
            except OSError:
                time.sleep(1)
        sock.settimeout(10)
        time.sleep(2)
        try:
            sock.recv(65536)
        except socket.timeout:
            pass

        def mon(line):
            sock.sendall((line + "\n").encode())
            time.sleep(0.6)

        def shot(tag):
            ppm = "%s%s.ppm" % (prefix, tag)
            mon("screendump %s" % ppm)
            time.sleep(1.0)
            if os.path.exists(ppm):
                w, h, rgb = read_ppm(ppm)
                png = "%s%s.png" % (prefix, tag)
                write_png(png, w, h, rgb)
                print("shot", tag, "%dx%d" % (w, h), "->", png, flush=True)
                os.remove(ppm)
            else:
                print("shot", tag, "missing", flush=True)

        print("waiting %ds for the bootloader" % wait, flush=True)
        time.sleep(wait)
        shot("0")

        for i, command in enumerate(commands):
            for ch in command:
                mon("sendkey %s" % keyseq(ch))
            mon("sendkey ret")
            time.sleep(4)
            shot(str(i + 1))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
