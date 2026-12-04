RAMFS_COPY_BIN='fitblk fit_check_sign tr mktemp wc cmp'

REQUIRE_IMAGE_METADATA=1

gemtek_mac_valid() {
	local mac="$1"

	printf '%s\n' "$mac" | grep -qE '^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$' || return 1
	case "$mac" in
	00:00:00:00:00:00|ff:ff:ff:ff:ff:ff|FF:FF:FF:FF:FF:FF|?[13579bBdDfF]:*)
		return 1
		;;
	esac
}

gemtek_factory_valid() {
	local vol="$1"
	local off mac

	# Some BusyBox hexdump versions wrap to offset zero when -s is
	# exactly EOF. Prove the final MAC cell exists before decoding either.
	[ "$(dd if="$vol" bs=512 skip=48 count=1 2>/dev/null | wc -c)" -ge 6 ] || return 1
	[ "$(hexdump -v -n 2 -e '2/1 "%02x"' "$vol")" = "9079" ] || return 1

	for off in $((0x5000)) $((0x6000)); do
		mac="$(hexdump -v -s "$off" -n 6 -e '5/1 "%02x:" 1/1 "%02x"' "$vol")"
		gemtek_mac_valid "$mac" || return 1
	done
}

gemtek_mac_bytes() {
	local byte oct IFS=:
	for byte in $1; do
		oct="$(printf '%03o' "$((0x$byte))")" || return 1
		printf '%b' "\\0$oct"
	done
}

# Check the XR1710G vendor layout. The "check" mode used before stage two
# only builds a candidate in RAM; it never creates or writes UBI volumes.
gemtek_prepare_factory() (
	local prefix="$1" mode="$2" ubidev vol mtd size ebs off paired eeprom hits=0
	local dsd_off= paired_eeprom= wan lan fan serial work blob free reserved usable
	local base=$((0x400000)) delta=$((0x5000))

	ubidev="$(nand_find_ubi ubi)" || return 1
	[ -n "$ubidev" ] || return 1
	vol="$(nand_find_volume "$ubidev" factory)"
	[ -n "$vol" ] && gemtek_factory_valid "/dev/$vol" && return 0

	if [ -z "$vol" ]; then
		free="$(cat "/sys/class/ubi/$ubidev/avail_eraseblocks")" || return 1
		[ "$free" -ge 1 ] || { v "factory: no free eraseblock"; return 1; }
	else
		# Never resize, remove or overwrite an unexpected volume type.
		[ "$(cat "/sys/class/ubi/$vol/type")" = static ] || return 1
		reserved="$(cat "/sys/class/ubi/$vol/reserved_ebs")" || return 1
		usable="$(cat "/sys/class/ubi/$vol/usable_eb_size")" || return 1
		[ "$reserved" -ge 1 ] && [ "$usable" -ge 65536 ] || return 1
	fi

	mtd="$(find_mtd_index vendor)"
	case "$mtd" in ''|*[!0-9]*) return 1 ;; esac
	size="$(cat "/sys/class/mtd/mtd$mtd/size")" || return 1
	ebs="$(cat "/sys/class/mtd/mtd$mtd/erasesize")" || return 1
	case "$ebs" in ''|*[!0-9]*) return 1 ;; esac
	[ "$size" = "$((0x600000))" ] && [ "$ebs" -ge 65536 ] &&
		[ "$ebs" -le "$((0x100000))" ] && [ "$((base % ebs))" -eq 0 ] || return 1
	mtd="/dev/mtd$mtd"

	work="$(mktemp -d /tmp/xr1710g-factory.XXXXXX)" || return 1
	trap 'rm -rf "$work"' EXIT
	trap 'exit 1' HUP INT TERM
	blob="$work/factory.bin"

	# A bad eraseblock can move both records. Require one DSD; prefer a
	# calibration record in its own block, otherwise require one candidate.
	off=$base
	while [ "$((off + delta + 0x1e00))" -le "$size" ]; do
		if dd if="$mtd" of="$work/dsd" bs=4096 skip=$((off / 4096)) count=1 2>/dev/null &&
		   [ "$(wc -c < "$work/dsd")" -eq 4096 ]; then
			LC_ALL=C tr -c ' -~' '\n' < "$work/dsd" > "$work/fields" || return 1
			if grep -q '^serial_number=' "$work/fields"; then
				[ -z "$dsd_off" ] || { v "factory: ambiguous vendor DSD"; return 1; }
				dsd_off=$off
				awk -F= '/^(wan_mac|lan_mac|serial_number|fan_id)=/ { if (++seen[$1] > 1) exit 1 }' "$work/fields" || return 1
				wan="$(sed -n 's/^wan_mac=//p' "$work/fields")"
				lan="$(sed -n 's/^lan_mac=//p' "$work/fields")"
				fan="$(sed -n 's/^fan_id=//p' "$work/fields")"
				serial="$(sed -n 's/^serial_number=//p' "$work/fields")"
				case "$serial" in "$prefix"*) ;; *) return 1 ;; esac
				gemtek_mac_valid "$wan" && gemtek_mac_valid "$lan" || return 1
			fi
		fi
		paired=$((off + delta))
		if [ "$(hexdump -v -s "$paired" -n 2 -e '2/1 "%02x"' "$mtd" 2>/dev/null)" = "9079" ]; then
			eeprom=$paired
			hits=$((hits + 1))
			[ "$off" != "$dsd_off" ] || paired_eeprom=$paired
		fi
		off=$((off + ebs))
	done
	[ -n "$dsd_off" ] || { v "factory: no usable XR1710G vendor data"; return 1; }
	if [ -n "$paired_eeprom" ]; then
		eeprom=$paired_eeprom
	elif [ "$hits" != 1 ]; then
		v "factory: no unambiguous calibration data"
		return 1
	fi

	# A successful short dd is still incomplete calibration data. Validate
	# the read before padding the final volume with zeros.
	dd if="$mtd" of="$work/eeprom" bs=512 skip=$((eeprom / 512)) count=15 2>/dev/null || return 1
	[ "$(wc -c < "$work/eeprom")" -eq $((0x1e00)) ] || return 1
	dd if=/dev/zero of="$blob" bs=4096 count=16 2>/dev/null || return 1
	dd if="$work/eeprom" of="$blob" conv=notrunc 2>/dev/null || return 1
	gemtek_mac_bytes "$wan" | dd of="$blob" bs=4096 seek=5 conv=notrunc 2>/dev/null || return 1
	gemtek_mac_bytes "$lan" | dd of="$blob" bs=4096 seek=6 conv=notrunc 2>/dev/null || return 1
	printf '%s' "$fan" | dd of="$blob" bs=4096 seek=7 conv=notrunc 2>/dev/null || return 1
	printf '%s' "$serial" | dd of="$blob" bs=4096 seek=8 conv=notrunc 2>/dev/null || return 1
	[ "$(wc -c < "$blob")" -eq $((0x10000)) ] || return 1
	gemtek_factory_valid "$blob" || return 1

	[ "$mode" != check ] || return 0
	if [ -z "$vol" ]; then
		ubimkvol "/dev/$ubidev" -N factory -t static -s $((0x10000)) || return 1
		vol="$(nand_find_volume "$ubidev" factory)"
	fi
	[ -n "$vol" ] || return 1
	ubiupdatevol "/dev/$vol" "$blob" || return 1
	dd if="/dev/$vol" of="$work/readback" bs=4096 count=16 2>/dev/null &&
		cmp -s "$blob" "$work/readback" || { v "factory: readback mismatch"; return 1; }
	v "factory: rebuilt and verified"
	return 0
)

nokia_initial_setup()
{
	[ "$(rootfs_type)" = "tmpfs" ] || return 0

	fw_setenv bootcmd "flash read 0xc0000 0x800000 0x85000000; bootm 0x85000000"
}

platform_check_image() {
	local board=$(board_name)

	[ "$#" -gt 1 ] && return 1

	case "$board" in
	nokia,xg-040g-md)
		nand_do_platform_check "$board" "$1"
		return $?
		;;
	gemtek,xr1710g-ubi)
		fit_check_image "$1" || return $?
		gemtek_prepare_factory XR1710G check || {
			v "factory: cannot preserve or rebuild calibration; upgrade stopped"
			return 74
		}
		;;
	nokia,xg-040g-md-ubi|\
	quantum,q1000k-ubi)
		fit_check_image "$1"
		return $?
		;;
	esac

	return 0
}

platform_do_upgrade() {
	local board=$(board_name)

	case "$board" in
		gemtek,xr1710g-ubi)
			gemtek_prepare_factory XR1710G || return 1
			fit_do_upgrade "$1"
			;;
		gemtek,w1700k-ubi|\
		nokia,xg-040g-md-ubi|\
		quantum,q1000k-ubi)
			fit_do_upgrade "$1"
			;;
		*)
			nand_do_upgrade "$1"
			;;
	esac
}

platform_pre_upgrade() {
	local board=$(board_name)

	case "$board" in
	nokia,xg-040g-md)
		nokia_initial_setup
		;;
	*)
		;;
	esac
}
