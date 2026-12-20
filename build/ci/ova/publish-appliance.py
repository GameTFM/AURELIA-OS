import json
import os
import subprocess
import sys
import tempfile
import time

REPO = "GameTFM/AURELIA-OS"
TAG = "aurelia-1.0-solstice-appliance"
WORK = os.path.dirname(os.path.abspath(__file__))
ASSETS = [
    "aurelia-1.0-solstice-appliance.ova.part-00",
    "aurelia-1.0-solstice-appliance.ova.part-01",
    "aurelia-1.0-solstice-appliance.ova.sha256",
    "aurelia-1.0-solstice-appliance.ova.parts.sha256",
    "JOIN-THE-OVA.txt",
]

BODY = """A one-click virtual appliance for **AURELIA OS 1.0 Solstice, build 15**. Import it, start it - there is no ISO to attach, because the machine boots from its own disk.

**What is inside the OVA**

| Item | Detail |
|---|---|
| `aurelia-1.0-solstice-disk1.vmdk` | Bootable 3.3 GiB disk: MBR + GRUB, one ext4 partition holding build 15's kernel, initrd and `filesystem.squashfs` |
| `aurelia-1.0-solstice-data1.vmdk` | Blank 20 GiB disk for the Calamares installer |
| Hardware | 2 vCPU, 4096 MB RAM, 16 MB video, E1000 on NAT |
| Firmware | BIOS, boot order hard disk first |

**Download and import**

The appliance is 2.4 GB, so it ships as two parts (GitHub caps a release asset at 2 GiB):

```bash
cat aurelia-1.0-solstice-appliance.ova.part-00 \\
    aurelia-1.0-solstice-appliance.ova.part-01 > aurelia-1.0-solstice-appliance.ova
sha256sum -c aurelia-1.0-solstice-appliance.ova.sha256
```

Windows: `copy /b aurelia-1.0-solstice-appliance.ova.part-00+aurelia-1.0-solstice-appliance.ova.part-01 aurelia-1.0-solstice-appliance.ova`, then import the joined `.ova` (VirtualBox: *File > Import Appliance*; VMware: *File > Open*) and press Start.

**Why a disk instead of the ISO**

The live payload is build 15's own - the same kernel, initrd and `filesystem.squashfs` the split-ISO release and `vm/` run. Only the boot medium differs: the ISO's boot block only works from a CD-ROM, and copying the ISO straight onto a virtual hard disk stops at the GRUB prompt (tested). VirtualBox does not carry CD images inside an appliance, so an OVA that depended on an attached ISO would not be one-click. A normal MBR disk with GRUB and ext4 boots in every hypervisor without a second thought.

**Before you rely on it**

- Boot-tested here with QEMU/BIOS, both disks attached, through GRUB and casper to the live Plasma 6.6.7 desktop.
- **Not** imported into VirtualBox or VMware: neither is installed on the build host. The OVF is plain OVF 1.0 with two disks, so the import itself is the only step there.
- Software rendering only, so Plasma draws through llvmpipe; the panel visibility and Apex page-rendering gaps in `KNOWN_ISSUES.md` still apply.
- Calamares is configured but a full disk installation has not been exercised.

Every asset has a `*.sha256`; verify the parts before joining.
"""


def token():
    out = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line[len("password="):]
    raise SystemExit("no token")


def get_release(tok):
    res = subprocess.run(
        ["curl", "-sS", "-H", "Authorization: token " + tok,
         "https://api.github.com/repos/%s/releases/tags/%s" % (REPO, TAG)],
        capture_output=True, text=True, check=True).stdout
    try:
        data = json.loads(res)
    except Exception:
        return None
    return data if "id" in data else None


def main():
    tok = token()
    data = get_release(tok)
    if data is None:
        payload = {
            "tag_name": TAG,
            "target_commitish": "main",
            "name": "AURELIA OS 1.0 Solstice \u2014 one-click VM appliance (build 15)",
            "body": BODY,
            "draft": False,
            "prerelease": False,
        }
        rel_json = os.path.join(tempfile.gettempdir(), "aurelia-rel.json")
        with open(rel_json, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        res = subprocess.run(
            ["curl", "-sS", "-X", "POST",
             "-H", "Authorization: token " + tok,
             "-H", "Accept: application/vnd.github+json",
             "-H", "Content-Type: application/json",
             "-d", "@" + rel_json,
             "https://api.github.com/repos/%s/releases" % REPO],
            capture_output=True, text=True, check=True).stdout
        data = json.loads(res)
        if "id" not in data:
            print(res[:500], flush=True)
            sys.exit("release creation failed")
        print("created release", data["id"], flush=True)
    else:
        print("release exists", data["id"], flush=True)
        patch = {
            "name": "AURELIA OS 1.0 Solstice \u2014 one-click VM appliance (build 15)",
            "body": BODY,
        }
        rel_json = os.path.join(tempfile.gettempdir(), "aurelia-patch.json")
        with open(rel_json, "w", encoding="utf-8") as f:
            json.dump(patch, f)
        subprocess.run(
            ["curl", "-sS", "-X", "PATCH",
             "-H", "Authorization: token " + tok,
             "-H", "Accept: application/vnd.github+json",
             "-H", "Content-Type: application/json",
             "-d", "@" + rel_json,
             "https://api.github.com/repos/%s/releases/%d" % (REPO, data["id"])],
            capture_output=True, text=True, check=True)
        print("release body updated", flush=True)

    for a in data.get("assets", []):
        subprocess.run(
            ["curl", "-sS", "-X", "DELETE",
             "-H", "Authorization: token " + tok,
             "https://api.github.com/repos/%s/releases/assets/%d" % (REPO, a["id"])],
            capture_output=True, text=True)
        print("deleted asset", a["name"], flush=True)
    have = set()
    upload_url = data["upload_url"].split("{")[0]
    for name in ASSETS:
        if name in have:
            print("skip existing", name, flush=True)
            continue
        path = os.path.join(WORK, name)
        t0 = time.time()
        res = subprocess.run(
            ["curl", "-sS", "--max-time", "3600", "-X", "POST",
             "-H", "Authorization: token " + tok,
             "-H", "Content-Type: application/octet-stream",
             "--data-binary", "@" + path,
             "%s?name=%s" % (upload_url, name)],
            capture_output=True, text=True)
        try:
            out = json.loads(res.stdout)
        except Exception:
            print("upload raw:", res.stdout[:300], flush=True)
            continue
        print("uploaded", name, out.get("state"), out.get("size"), "%.0fs" % (time.time() - t0), flush=True)

    final = get_release(tok)
    for a in (final or {}).get("assets", []):
        print("asset", a["name"], a["size"], a["state"], flush=True)


if __name__ == "__main__":
    main()
