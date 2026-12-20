#!/usr/bin/env python3
"""Wrap a streamOptimized VMDK in an OVF envelope and pack it as an OVA.

usage: make-ova.py <disk.vmdk> <out.ova>

Produces three files next to the output: the .ovf, the .mf (SHA1 manifest) and
the .ova (a plain tar of ovf + vmdk + mf, which is what VirtualBox, VMware and
UTM read).
"""

import hashlib
import os
import sys
import tarfile

NAME = "aurelia-1.0-solstice"
DISK_FILE = "aurelia-1.0-solstice-disk1.vmdk"
OVF_FILE = NAME + ".ovf"
MF_FILE = NAME + ".mf"

OVF_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<Envelope ovf:version="1.0" xml:lang="en-US"
  xmlns="http://schemas.dmtf.org/ovf/envelope/1"
  xmlns:ovf="http://schemas.dmtf.org/ovf/envelope/1"
  xmlns:rasd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_ResourceAllocationSettingData"
  xmlns:vssd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_VirtualSystemSettingData"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <References>
    <File ovf:id="file1" ovf:href="{disk}" ovf:size="{disk_size}" ovf:capacity="{capacity}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
  </References>
  <DiskSection>
    <Info>Virtual disk for AURELIA OS 1.0 Solstice</Info>
    <Disk ovf:diskId="vmdisk1" ovf:fileRef="file1" ovf:capacity="{capacity}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
  </DiskSection>
  <NetworkSection>
    <Info>Networks</Info>
    <Network ovf:name="NAT">
      <Description>NAT network, the same user-mode networking the tested QEMU runner uses</Description>
    </Network>
  </NetworkSection>
  <VirtualSystem ovf:id="aurelia-1.0-solstice">
    <Info>AURELIA OS 1.0 Solstice, build 15 live appliance</Info>
    <Name>AURELIA OS 1.0 Solstice</Name>
    <OperatingSystemSection ovf:id="101" ovf:version="26.04">
      <Info>Ubuntu 26.04 LTS, 64-bit, KDE Plasma 6.6</Info>
    </OperatingSystemSection>
    <VirtualHardwareSection>
      <Info>2 vCPU, 4096 MB RAM, 16 MB video, IDE disk, one E1000 NIC</Info>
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
        <rasd:Description>Disk Image</rasd:Description>
        <rasd:HostResource>/disk/vmdisk1</rasd:HostResource>
        <rasd:InstanceID>4</rasd:InstanceID>
        <rasd:Parent>3</rasd:Parent>
        <rasd:ResourceType>17</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AutomaticAllocation>true</rasd:AutomaticAllocation>
        <rasd:Connection>NAT</rasd:Connection>
        <rasd:Caption>Ethernet adapter on NAT</rasd:Caption>
        <rasd:Description>E1000 Ethernet adapter</rasd:Description>
        <rasd:InstanceID>5</rasd:InstanceID>
        <rasd:ResourceSubType>E1000</rasd:ResourceSubType>
        <rasd:ResourceType>10</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:Address>0</rasd:Address>
        <rasd:Caption>usb</rasd:Caption>
        <rasd:Description>USB Controller</rasd:Description>
        <rasd:InstanceID>6</rasd:InstanceID>
        <rasd:ResourceType>23</rasd:ResourceType>
      </Item>
      <Item>
        <rasd:AllocationUnits>byte * 2^20</rasd:AllocationUnits>
        <rasd:Caption>16 MB video memory</rasd:Caption>
        <rasd:Description>Video RAM</rasd:Description>
        <rasd:InstanceID>7</rasd:InstanceID>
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
    disk, out = sys.argv[1], sys.argv[2]
    capacity = os.path.getsize(disk)  # overridden below with the real VMDK size
    workdir = os.path.dirname(os.path.abspath(out))
    os.makedirs(workdir, exist_ok=True)

    import subprocess

    qemu_img = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "toolchain", "qemu", "qemu-img.exe")
    info = subprocess.run([qemu_img, "info", "--output=json", disk], capture_output=True, text=True, check=True)
    import json

    meta = json.loads(info.stdout)
    capacity = meta["virtual-size"]

    payload = OVF_TEMPLATE.format(disk=DISK_FILE, disk_size=os.path.getsize(disk), capacity=capacity)
    ovf_path = os.path.join(workdir, OVF_FILE)
    with open(ovf_path, "w", newline="\n") as f:
        f.write(payload)

    mf_path = os.path.join(workdir, MF_FILE)
    with open(mf_path, "w", newline="\n") as f:
        for path in (os.path.join(workdir, DISK_FILE), ovf_path):
            f.write("SHA1(%s)= %s\n" % (os.path.basename(path), sha1(path)))

    with tarfile.open(out, "w", format=tarfile.PAX_FORMAT) as tar:
        tar.add(os.path.join(workdir, OVF_FILE), arcname=OVF_FILE)
        tar.add(os.path.join(workdir, DISK_FILE), arcname=DISK_FILE)
        tar.add(mf_path, arcname=MF_FILE)

    print("capacity bytes:", capacity)
    print("ova:", out, os.path.getsize(out))


if __name__ == "__main__":
    main()
