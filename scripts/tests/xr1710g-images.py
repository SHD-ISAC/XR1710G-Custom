#!/usr/bin/env python3
"""Inspect both built images with U-Boot, libfdt, fwtool and SquashFS tools."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zlib


BOARD = "gemtek_xr1710g-ubi"
DEVICES = {"gemtek,xr1710g-ubi", "econet,xr1710g-ubi"}


def require(value, message):
    if not value:
        raise ValueError(message)


def fdt(file, option, *args):
    return subprocess.check_output(["fdtget", option, str(file), *args],
                                   text=True).strip().split()


def check_board(dtb):
    def prop(node, name):
        return fdt(dtb, "-ts", node, name)

    def cells(node, name):
        return tuple(int(v, 16) for v in fdt(dtb, "-tx", node, name))

    require(prop("/", "compatible")[0] == "gemtek,xr1710g-ubi", "wrong DTB board")
    require({"ubi.block=0,fit", "root=/dev/fit0"} <= set(prop("/chosen", "bootargs")),
            "unexpected boot arguments")
    parts = "/soc/spi@1fa10000/nand@0/partitions"
    expected = {"vendor": (0, 0x600000), "chainloader": (0x600000, 0x100000),
                "ubi": (0x700000, 0x1b700000), "reserved_bmt": (0x1be00000, 0x4200000)}
    nodes = {}
    for child in fdt(dtb, "-l", parts):
        node = f"{parts}/{child}"
        name, = prop(node, "label")
        require(cells(node, "reg") == expected[name], f"{name}: wrong flash layout")
        require(("read-only" in fdt(dtb, "-p", node)) == (name != "ubi"),
                f"{name}: wrong read-only flag")
        nodes[name] = node
    require(nodes.keys() == expected.keys(), "missing flash partition")
    volumes = nodes["ubi"] + "/volumes"
    vols = {prop(f"{volumes}/{n}", "volname")[0]: f"{volumes}/{n}"
            for n in fdt(dtb, "-l", volumes)}
    require(cells("/chosen", "rootdisk") == cells(vols["fit"], "phandle"),
            "rootdisk does not refer to the fit volume")
    for cell, offset, size in (("eeprom@0", 0, 0x1e00), ("macaddr@5000", 0x5000, 6),
                               ("macaddr@6000", 0x6000, 6)):
        require(cells(f"{vols['factory']}/nvmem-layout/{cell}", "reg") == (offset, size),
                f"wrong factory cell: {cell}")
    scu = "/soc/clock-controller@1fb00000"
    require(cells(scu, "#phy-cells") == (1,), "SCU cannot supply the SerDes PHY")
    for index, address in ((2, "1fac0000"), (3, "1fae0000")):
        usbphy = f"/soc/phy@{address}"
        require(cells(usbphy, "phys") == (*cells(scu, "phandle"), index),
                f"{usbphy}: broken SCU SerDes link")
    pcie = "/soc/pcie@1fc40000"
    require(prop(pcie, "status") == ["okay"] and
            cells(pcie, "phys") == (*cells("/soc/phy@1fae0000", "phandle"), 4),
            "third PCIe controller lost its USB3/PCIe PHY")
    sensor = "/soc/i2c0@1fbf8000/hwmon@2e/channel@2"
    require(cells(sensor, "reg") == (2,) and prop(sensor, "status") == ["disabled"],
            "disconnected RTD2 sensor is enabled")
    ports = "/soc/switch@1fb58000/ports"
    require([prop(f"{ports}/port@{p}", "label") for p in (1, 2)] == [["lan2"], ["lan3"]],
            "wrong 1 GbE switch port mapping")


def extract(image, work):
    cfg = "/configurations/" + fdt(image, "-ts", "/configurations", "default")[0]
    nodes = fdt(image, "-l", "/images")
    outputs = {}
    for i, node in enumerate(nodes):
        path = "/images/" + node
        out = work / node
        subprocess.run(["dumpimage", "-T", "flat_dt", "-p", str(i), "-o", str(out), str(image)],
                       stdout=subprocess.DEVNULL, check=True)
        data = out.read_bytes()
        algorithms = set()
        for child in fdt(image, "-l", path):
            if not child.startswith("hash"):
                continue
            algo, = fdt(image, "-ts", path + "/" + child, "algo")
            digest = (zlib.crc32(data).to_bytes(4, "big") if algo == "crc32"
                      else hashlib.new(algo, data).digest())
            stored = bytes(int(v, 16) for v in fdt(image, "-tbx", path + "/" + child, "value"))
            require(stored == digest, f"{image.name}: {node} {algo} mismatch")
            algorithms.add(algo)
        require("crc32" in algorithms and algorithms & {"sha1", "sha256"},
                f"{image.name}: missing hashes for {node}")
        outputs[node] = out
    tree, = fdt(image, "-ts", cfg, "fdt")
    dtb = outputs[tree]
    check_board(dtb)
    if image.name.endswith("-sysupgrade.itb"):
        loadables = fdt(image, "-ts", cfg, "loadables")
        fs, = [outputs[n] for n in loadables if fdt(image, "-ts", "/images/" + n, "type") == ["filesystem"]]
        script = subprocess.check_output(["unsquashfs", "-cat", str(fs), "etc/board.d/02_network"])
        require(re.search(rb'gemtek,xr1710g-ubi\)\s*ucidef_set_interfaces_lan_wan\s+'
                          rb'"eth2 lan2 lan3"\s+"eth1"\s*;;', script), "wrong LAN/WAN setup in SquashFS")
        def cat_in_root(path):
            return subprocess.check_output(["unsquashfs", "-cat", str(fs), path])
        require(b"gemtek_fan_find()" in cat_in_root("lib/functions/gemtek-fan.sh"),
                "fan support missing from SquashFS")
        for path in ("etc/init.d/fan", "etc/init.d/airoha_fan", "usr/libexec/rpcd/luci.fan"):
            require(b"/lib/functions/gemtek-fan.sh" in cat_in_root(path),
                    f"{path} does not use the board fan lookup")
        upgrade = cat_in_root("lib/upgrade/platform.sh")
        require(b"gemtek_prepare_factory XR1710G check" in upgrade and
                b'cmp -s "$blob" "$work/readback"' in upgrade, "factory safeguards missing")
        tools = subprocess.check_output(["unsquashfs", "-l", str(fs), "usr/bin/cmp"]).splitlines()
        require(b"squashfs-root/usr/bin/cmp" in tools, "no cmp for upgrade readback")
    return hashlib.sha256(dtb.read_bytes()).digest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("commit")
    cli.add_argument("--fwtool", default="fwtool")
    args = cli.parse_args()
    out = args.directory
    profiles = json.loads((out / "profiles.json").read_text())
    revision = profiles["version_code"]
    abbrev = revision.rpartition("-")[2]
    require(profiles["target"] == "airoha/an7581" and re.fullmatch(r"[0-9a-f]{7,40}", abbrev)
            and args.commit.startswith(abbrev),
            "wrong target or source revision")
    profile = profiles["profiles"][BOARD]
    require(set(profile["supported_devices"]) == DEVICES, "wrong supported devices")
    require(not list(out.glob("*xr1710g*chainload*")), "unexpected chainloader artifact")
    manifest, = out.glob(f"*{BOARD}.manifest")
    packages = {line.partition(" - ")[0] for line in manifest.read_text().splitlines()}
    required = {"dnsmasq-full", "odhcp6c", "odhcpd-ipv6only", "netifd", "firewall4", "luci",
                "uhttpd", "fitblk", "kmod-mt7996e", "kmod-mt7996-firmware",
                "airoha-en7581-mt7996-npu-firmware"}
    require("dnsmasq" not in packages and required <= packages,
            f"wrong device packages: plain dnsmasq={'dnsmasq' in packages}, missing {required - packages}")
    trees = []
    with tempfile.TemporaryDirectory(prefix="xr1710g-images-") as tmp:
        for suffix in ("-squashfs-sysupgrade.itb", "-initramfs-recovery.itb"):
            record, = [x for x in profile["images"] if x["name"].endswith(suffix)]
            image = out / record["name"]
            require(image.stat().st_size == record["size"] and
                    hashlib.sha256(image.read_bytes()).hexdigest() == record["sha256"], image.name)
            trees.append(extract(image, Path(tmp)))
            if suffix == "-squashfs-sysupgrade.itb":
                meta = json.loads(subprocess.check_output([args.fwtool, "-i", "-", str(image)]))
                require(meta["compat_version"] == "2.0" and set(meta["new_supported_devices"]) == DEVICES
                        and meta["version"]["revision"] == revision and meta["version"]["board"] == BOARD,
                        "incompatible sysupgrade metadata")
            print(f"PASS {image.name}: {record['sha256']}", flush=True)
    require(trees[0] == trees[1], "recovery and sysupgrade contain different device trees")
    print(f"PASS matching XR1710G DTBs: {trees[0].hex()}")


if __name__ == "__main__":
    main()
