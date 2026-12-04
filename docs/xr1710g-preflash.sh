#!/bin/sh
# Run on a running OpenWrt system (including YYH). Read-only; prints no MACs,
# serial numbers or calibration bytes. Success is not proof of bootloader compatibility.
fail() { echo "STOP: $*" >&2; exit 1; }
read_one() { cat "$1" 2>/dev/null; }

board="$(read_one /tmp/sysinfo/board_name)" || fail "Cannot read the running board name"
case "$board" in gemtek,xr1710g-ubi|econet,xr1710g-ubi) ;; *) fail "Unexpected running board: $board" ;; esac
compat="$(uci -q get 'system.@system[0].compat_version')" || fail "Running system does not report compatibility 2.0"
[ "$compat" = 2.0 ] || fail "Reported layout version is $compat, expected 2.0"
echo "PASS: XR1710G UBI board, reported compatibility 2.0"

find_partition() {
	local p name count=0 match=
	for p in /sys/class/mtd/mtd*; do
		name="$(read_one "$p/name")" || continue
		[ "$name" = "$1" ] || continue
		match=$p
		count=$((count + 1))
	done
	[ "$count" = 1 ] && printf '%s\n' "$match"
}
check_partition() {
	local p start size
	p="$(find_partition "$1")" || fail "$1 partition absent or ambiguous"
	start="$(read_one "$p/offset")" || fail "Cannot verify $1 offset"
	size="$(read_one "$p/size")" || fail "Cannot verify $1 size"
	[ "$start" = "$2" ] && [ "$size" = "$3" ] || fail "$1 partition does not match the expected layout"
}
check_partition vendor 0 $((0x600000))
check_partition chainloader $((0x600000)) $((0x100000))
check_partition ubi $((0x700000)) $((0x1b700000))
check_partition reserved_bmt $((0x1be00000)) $((0x4200000))
echo "PASS: all four running MTD partition offsets and sizes match"
ubi_mtd="$(find_partition ubi)" || fail "Cannot identify UBI partition"
idx=${ubi_mtd##*/mtd}
count=0
for v in /sys/class/ubi/ubi*_*; do
	[ "$(read_one "$v/name")" = factory ] || continue
	id=${v##*/}
	[ "$(read_one "/sys/class/ubi/${id%_*}/mtd_num")" = "$idx" ] || continue
	vol="$v"
	count=$((count + 1))
done
[ "$count" = 1 ] || fail "Exactly one attached factory volume on the target UBI partition is required"
[ "$(read_one "$vol/type")" = static ] || fail "Unexpected factory volume type"
bytes="$(read_one "$vol/data_bytes")" || fail "Cannot verify factory data length"
[ "$bytes" -ge 65536 ] 2>/dev/null || fail "Factory data is empty or short"
dev="/dev/${vol##*/}"
# Read the data as well as the size attribute: BusyBox hexdump -s at EOF
# can otherwise report the first bytes as though they were a MAC address.
[ "$(dd if="$dev" bs=4096 count=16 2>/dev/null | wc -c)" -eq 65536 ] || fail "Incomplete factory read"
[ "$(hexdump -v -n 2 -e '2/1 "%02x"' "$dev" 2>/dev/null)" = 9079 ] || fail "MT7996 factory header missing"
for offset in 20480 24576; do
	mac="$(hexdump -v -s "$offset" -n 6 -e '5/1 "%02x:" 1/1 "%02x"' "$dev" 2>/dev/null)" || fail "Cannot read factory MAC cell"
	printf '%s\n' "$mac" | grep -Eq '^[0-9a-f]{2}(:[0-9a-f]{2}){5}$' || fail "Short factory MAC cell"
	case "$mac" in 00:00:00:00:00:00|?[13579bdf]:*) fail "Invalid factory MAC cell" ;; esac
done
echo "PASS: nonempty factory, expected EEPROM header and two plausible unicast MAC cells"
echo "Still verify your installed bootloader and recovery method; these checks cannot prove boot or RF calibration."
