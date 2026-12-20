#!/usr/bin/env python3
"""Build the AURELIA OS one-click appliance (.ova) from the bootable disk image.

usage: make-appliance.py <boot-disk.raw> <out.ova>

The appliance boots a normal MBR disk, so no optical media has to be attached
by the hypervisor: import the OVA and start it. A second, blank 20 GiB disk is
included for the Calamares installer to target.
"""

import hashlib
import json
import os
import subprocess
import sys
import tarfile

NAME = "aurelia-1.0-solstice"
BOOT_FILE = "aurelia-1.0-solstice-disk1.vmdk"
DATA_FILE = "aurelia-1.0-solstice-data1.vmdk"
OVF_FILE = NAME + ".ovf"
MF_FILE = NAME + ".mf"
DATA_BYTES = 20 * 1024 ** 3

OVF_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<Envelope ovf:version="1.0" xml:lang="en-US"
  xmlns="http://schemas.dmtf.org/ovf/envelope/1"
  xmlns:ovf="http://schemas.dmtf.org/ovf/envelope/1"
  xmlns:rasd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_ResourceAllocationSettingData"
  xmlns:vssd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_VirtualSystemSettingData"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <References>
    <File ovf:id="file1" ovf:href="{boot}" ovf:size="{boot_size}" ovf:capacity="{boot_bytes}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
    <File ovf:id="file2" ovf:href="{data}" ovf:size="{data_size}" ovf:capacity="{data_bytes}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
  </References>
  <DiskSection>
    <Info>Boot disk and installer target</Info>
    <Disk ovf:diskId="vmdisk1" ovf:fileRef="file1" ovf:capacity="{boot_bytes}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
    <Disk ovf:diskId="vmdisk2" ovf:fileRef="file2" ovf:capacity="{data_bytes}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
  </DiskSection>
  <NetworkSection>
    <Info>Networks</Info>
    <Network ovf:name="NAT">
      <Description>NAT networking, the same user-mode networking the tested QEMU runner uses</Description>
    </Network>
  </NetworkSection>
  <VirtualSystem ovf:id="aurelia-1.0-solstice">
    <Info>AURELIA OS 1.0 Solstice, build 15, bootable-disk appliance</Info>
    <Name>AURELIA OS 1.0 Solstice</Name>
    <OperatingSystemSection ovf:id="101" ovf:version="26.04">
      <Info>Ubuntu 26.04 LTS, 64-bit, KDE Plasma 6.6</Info>
    </OperatingSystemSection>
    <VirtualHardwareSection>
      <Info>2 vCPU, 4096 MB RAM, 16 MB video, boot disk on IDE 0, blank 20 GiB disk on IDE 1, one E1000 NIC</Info>
      <System>
        <vssd:ElementName>Virtual Hardware Family</vssd:ElementName>
        <vssd:InstanceID>0</vssd:InstanceID>
        <vssd:VirtualSystemIdentifier>aurelia-1.0-solstice</vssd:VirtualSystemIdentifier>
        <vssd:VirtualSystemType>vmware-07</vssd:VirtualSystemType>
      </System>
      <Item>
        <rasd:Caption>2 virtual CPUs</rasd:Caption>
        <rasd:Description>Number of virtual CPUs</rasd:Description>
        <rasd:InstanceID>1</rasd:InstanceID>
        <rasd:ResourceType>3</rasd:ResourceType>
        <rasd:VirtualQuantity>2</rasd:VirtualQuantity>
      </Item>
      <Item>
        <rasd:AllocationUnits>byte * 2^20</rasd:AllocationUnits>
        <rasd:Caption>4096 MB of memory</rasd:Caption>
        <rasd:Description>Memory Size</rasd:Description>
        <rasd:InstanceID>2</rasd:InstanceID>
        <rasd:ResourceType>4</rasd:ResourceType>
        <rasd:VirtualQuantity>4096</rasd:VirtualQuantity>
      </Item>
      <Item>
        <rasd:Address>0</rasd:Address>
        <rasd:Caption>ideController0</rasd:Caption>
        <rasd:Description>IDE Controller</rasd:Description>
        <rasd:InstanceID>3</rasd:InstanceID>
        <rasd:ResourceSubType>PIIX4</rasd:ResourceSubType>
        <rasd:ResourceType>5</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AddressOnParent>0</rasd:AddressOnParent>
        <rasd:Caption>disk1</rasd:Caption>
        <rasd:Description>Boot disk holding the AURELIA live system</rasd:Description>
        <rasd:HostResource>/disk/vmdisk1</rasd:HostResource>
        <rasd:InstanceID>4</rasd:InstanceID>
        <rasd:Parent>3</rasd:Parent>
        <rasd:ResourceType>17</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AddressOnParent>1</rasd:AddressOnParent>
        <rasd:Caption>disk2</rasd:Caption>
        <rasd:Description>Blank 20 GiB disk for the installer</rasd:Description>
        <rasd:HostResource>/disk/vmdisk2</rasd:HostResource>
        <rasd:InstanceID>5</rasd:InstanceID>
        <rasd:Parent>3</rasd:Parent>
        <rasd:ResourceType>17</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AutomaticAllocation>true</rasd:AutomaticAllocation>
        <rasd:Connection>NAT</rasd:Connection>
        <rasd:Caption>Ethernet adapter on NAT</rasd:Caption>
        <rasd:Description>E1000 Ethernet adapter</rasd:Description>
        <rasd:InstanceID>6</rasd:InstanceID>
        <rasd:ResourceSubType>E1000</rasd:ResourceSubType>
        <rasd:ResourceType>10</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:Address>0</rasd:Address>
        <rasd:Caption>usb</rasd:Caption>
        <rasd:Description>USB Controller</rasd:Description>
        <rasd:InstanceID>7</rasd:InstanceID>
        <rasd:ResourceType>23</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AllocationUnits>byte * 2^20</rasd:AllocationUnits>
        <rasd:Caption>16 MB video memory</rasd:Caption>
        <rasd:Description>Video RAM</rasd:Description>
        <rasd:InstanceID>8</rasd:InstanceID>
        <rasd:ResourceType>24</rasd:ResourceType>
        <rasd:VirtualQuantity>16</rasd:VirtualQuantity>
      </Item>
    </VirtualHardwareSection>
  </VirtualSystem>
</Envelope>
"""


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    raw, out = sys.argv[1], sys.argv[2]
    workdir = os.path.dirname(os.path.abspath(out))
    qemu_img = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "toolchain", "qemu", "qemu-img.exe")
    boot = os.path.join(workdir, BOOT_FILE)
    data = os.path.join(workdir, DATA_FILE)

    if not os.path.exists(boot):
        subprocess.run([qemu_img, "convert", "-f", "raw", "-O", "vmdk", "-o", "subformat=streamOptimized", raw, boot], check=True)
    if not os.path.exists(data):
        subprocess.run([qemu_img, "create", "-f", "vmdk", "-o", "subformat=streamOptimized", data, "%dG" % (DATA_BYTES // 1024 ** 3)], check=True)

    boot_meta = json.loads(subprocess.run([qemu_img, "info", "--output=json", boot], capture_output=True, text=True, check=True).stdout)
    data_meta = json.loads(subprocess.run([qemu_img, "info", "--output=json", data], capture_output=True, text=True, check=True).stdout)
    if int(data_meta["virtual-size"]) != DATA_BYTES:
        sys.exit("data disk has the wrong virtual size: %s" % data_meta["virtual-size"])

    payload = OVF_TEMPLATE.format(
        boot=BOOT_FILE,
        boot_size=os.path.getsize(boot),
        boot_bytes=int(boot_meta["virtual-size"]),
        data=DATA_FILE,
        data_size=os.path.getsize(data),
        data_bytes=DATA_BYTES,
    )
    ovf_path = os.path.join(workdir, OVF_FILE)
    with open(ovf_path, "w", newline="\n") as f:
        f.write(payload)

    mf_path = os.path.join(workdir, MF_FILE)
    with open(mf_path, "w", newline="\n") as f:
        for path in (ovf_path, boot, data):
            f.write("SHA1(%s)= %s\n" % (os.path.basename(path), sha1(path)))

    with tarfile.open(out, "w", format=tarfile.PAX_FORMAT) as tar:
        for path in (ovf_path, boot, data, mf_path):
            tar.add(path, arcname=os.path.basename(path))

    print("boot disk bytes:", boot_meta["virtual-size"])
    print("ova:", out, os.path.getsize(out))


if __name__ == "__main__":
    main()
