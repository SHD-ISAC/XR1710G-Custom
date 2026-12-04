#!/usr/bin/env python3
"""Run the actual upgrade script against fake NAND/UBI and FIT helpers."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


MOCKS = r'''
board_name() { printf '%s' "$BOARD"; }
nand_find_ubi() { [ "$1" = ubi ] && [ "$NO_UBI" = 0 ] && echo ubi51; }
nand_find_volume() {
	[ "$1" = ubi51 ] && [ "$2" = factory ] && [ -e "$WORK/factory" ] && echo ubi51_0
}
find_mtd_index() { [ "$1" = vendor ] && echo 51; }
fit_check_image() { echo "check:$1"; return "$FIT_RC"; }
fit_do_upgrade() { echo "fit:$1"; }
nand_do_upgrade() { echo "nand:$1"; }
v() { :; }
cat() {
	case "$1" in
	/sys/class/mtd/mtd51/erasesize) echo "$ERASE" ;;
	/sys/class/mtd/mtd51/size) echo "$SIZE" ;;
	/sys/class/ubi/ubi51/avail_eraseblocks) echo "$FREE" ;;
	/sys/class/ubi/ubi51_0/type) echo "$TYPE" ;;
	/sys/class/ubi/ubi51_0/reserved_ebs) echo 1 ;;
	/sys/class/ubi/ubi51_0/usable_eb_size) echo 126976 ;;
	*) command cat "$@" ;;
	esac
}
dd() {
	local i args=("$@")
	for i in "${!args[@]}"; do
		[ "${args[i]}" != if=/dev/mtd51 ] || args[i]="if=$WORK/vendor"
		[ "${args[i]}" != if=/dev/ubi51_0 ] || args[i]="if=$WORK/factory"
	done
	command dd "${args[@]}"
}
hexdump() {
	local offset=0 length format file bytes
	while [ "$#" -gt 1 ]; do
		case "$1" in
		-v) shift ;;
		-s) offset="$2"; shift 2 ;;
		-n) length="$2"; shift 2 ;;
		-e) format="$2"; shift 2 ;;
		*) return 4 ;;
		esac
	done
	file="$1"
	[ "$file" != /dev/mtd51 ] || file="$WORK/vendor"
	[ "$file" != /dev/ubi51_0 ] || file="$WORK/factory"
	# Model the hexdump -s == EOF behavior observed on YYH's ARM BusyBox.
	if [ "$file" = "$WORK/factory" ] && [ -e "$file" ] &&
	   [ "$offset" != 0 ] && [ "$offset" = "$(wc -c < "$file")" ]; then offset=0; fi
	bytes="$(od -An -v -j "$offset" -N "$length" -tx1 "$file" 2>/dev/null)" || return 1
	set -- $bytes
	if [ "$length" = 6 ]; then
		[ "$#" = 6 ] && printf '%s:%s:%s:%s:%s:%s' "$@"
	else
		printf '%s' "$@"
	fi
}
ubimkvol() {
	[ "$*" = '/dev/ubi51 -N factory -t static -s 65536' ] || return 5
	echo create
	: > "$WORK/factory"
}
ubiupdatevol() {
	[ "$1" = /dev/ubi51_0 ] || return 6
	echo update
	[ "$WRITE_FAIL" = 0 ] && cp "$2" "$WORK/factory" || return 1
	if [ "$CORRUPT" = 1 ]; then printf Z | command dd of="$WORK/factory" bs=1 seek=100 conv=notrunc status=none; fi
}
source "$PLATFORM"
"$ENTRY" test.itb
'''


def main():
    platform = (Path(__file__).resolve().parents[2] /
                "target/linux/airoha/an7581/base-files/lib/upgrade/platform.sh")
    wlan = b"\x90\x79" + b"\xa5" * (0x1E00 - 2)
    wan, lan = bytes.fromhex("021122334455"), bytes.fromhex("021122334466")
    expected = bytearray(0x10000)
    expected[:len(wlan)] = wlan
    expected[0x5000:0x5006], expected[0x6000:0x6006] = wan, lan
    expected[0x7000:0x7001] = b"3"
    expected[0x8000:0x800B] = b"XR1710GTEST"
    cases = (
        ("preserve-valid", 0, "fit:test.itb"),
        ("short-existing-boundary", 1, ""),
        ("rebuild-missing", 0, "create\nupdate\nfit:test.itb"),
        ("rebuild-empty", 0, "update\nfit:test.itb"),
        ("relocated-pair", 0, "create\nupdate\nfit:test.itb"),
        ("crlf-and-ff", 0, "create\nupdate\nfit:test.itb"),
        ("prefer-pair", 0, "create\nupdate\nfit:test.itb"),
        ("unpaired-only", 0, "create\nupdate\nfit:test.itb"),
        ("two-dsds", 1, ""), ("two-unpaired", 1, ""), ("duplicate-field", 1, ""),
        ("bad-geometry", 1, ""), ("wrong-vendor-size", 1, ""),
        ("unexpected-volume-type", 1, ""), ("full-ubi", 1, ""),
        ("readback-mismatch", 1, "create\nupdate"),
        ("check-valid", 0, "check:test.itb"), ("check-rebuildable", 0, "check:test.itb"),
        ("check-ambiguous", 74, "check:test.itb"), ("check-full", 74, "check:test.itb"),
        ("short-dsd", 1, ""),
        ("short-eeprom", 1, ""),
        ("wrong-serial", 1, ""),
        ("multicast-mac", 1, ""),
        ("no-ubi", 1, ""),
        ("write-failed", 1, "create\nupdate"),
        ("fit-check-failure", 7, "check:test.itb"),
        ("w1700k-fit-dispatch", 0, "fit:test.itb"),
    )
    with tempfile.TemporaryDirectory(prefix="xr1710g-upgrade-") as tmp:
        root = Path(tmp)
        for name, code, stdout in cases:
            work = root / name
            work.mkdir()
            vendor, factory = work / "vendor", work / "factory"
            dsd = (f"wan_mac={wan.hex(':')}\nlan_mac={lan.hex(':')}\n"
                   "fan_id=3\nserial_number=XR1710GTEST\n").encode()
            if name == "wrong-serial":
                dsd = dsd.replace(b"XR1710G", b"W1700K_")
            if name == "multicast-mac":
                dsd = dsd.replace(b"02:11", b"03:11", 1)
            if name == "duplicate-field":
                dsd += b"wan_mac=02:aa:bb:cc:dd:ee\n"
            if name in ("relocated-pair", "check-rebuildable"):
                dsd = dsd.replace(b"\n", b"\x00")
            if name == "crlf-and-ff":
                dsd = dsd.replace(b"\n", b"\r\n\xff")
            base = 0x420000 if name in ("relocated-pair", "prefer-pair", "check-rebuildable") else 0x400000
            with vendor.open("wb") as f:
                f.seek(base)
                f.write(dsd)
                if name not in ("short-dsd", "short-eeprom"):
                    f.truncate(0x600000)
                if name in ("two-dsds", "check-ambiguous"):
                    f.seek(base + 0x20000)
                    f.write(dsd)
                if name != "short-dsd":
                    off = base + (0x25000 if name in ("unpaired-only", "two-unpaired") else 0x5000)
                    f.seek(off)
                    f.write(wlan if name != "short-eeprom" else wlan[:512])
                if name in ("prefer-pair", "two-unpaired"):
                    f.seek(0x405000 if name == "prefer-pair" else 0x445000)
                    f.write(b"\x90\x79" + b"\x5a" * (len(wlan) - 2))
            if name in ("preserve-valid", "check-valid"):
                factory.write_bytes(expected)
                vendor.unlink()  # Valid factory wins, even if vendor is unreadable.
            if name == "short-existing-boundary":
                factory.write_bytes(expected[:0x6000])
                vendor.unlink()
            if name in ("rebuild-empty", "unexpected-volume-type"):
                factory.touch()
            entry = "platform_check_image" if name == "fit-check-failure" or name.startswith("check-") else "platform_do_upgrade"
            board = "gemtek,w1700k-ubi" if name == "w1700k-fit-dispatch" else "gemtek,xr1710g-ubi"
            result = subprocess.run(
                [shutil.which("bash"), "-c", MOCKS], capture_output=True, text=True,
                env={**os.environ, "WORK": str(work), "PLATFORM": str(platform),
                     "ENTRY": entry, "BOARD": board, "NO_UBI": str(int(name == "no-ubi")),
                     "FIT_RC": "7" if name == "fit-check-failure" else "0",
                     "SIZE": str(0x800000 if name == "wrong-vendor-size" else 0x600000),
                     "ERASE": "0" if name == "bad-geometry" else "131072",
                     "TYPE": "dynamic" if name == "unexpected-volume-type" else "static",
                     "FREE": "0" if name in ("full-ubi", "check-full") else "1",
                     "CORRUPT": str(int(name == "readback-mismatch")),
                     "WRITE_FAIL": str(int(name == "write-failed"))}, timeout=5)
            assert (result.returncode, result.stdout.strip()) == (code, stdout), (
                name, result.returncode, result.stdout, result.stderr)
            if name in ("preserve-valid", "rebuild-missing", "rebuild-empty", "relocated-pair",
                        "crlf-and-ff", "prefer-pair", "unpaired-only", "check-valid"):
                assert factory.read_bytes() == expected, name
            elif name == "short-existing-boundary":
                assert factory.read_bytes() == expected[:0x6000], name
            elif name == "readback-mismatch":
                assert factory.read_bytes()[100] == ord("Z"), name
            elif name in ("write-failed", "unexpected-volume-type"):
                assert not factory.stat().st_size, name
            else:
                assert not factory.exists(), name
            print(f"PASS {name}", flush=True)


if __name__ == "__main__":
    main()
