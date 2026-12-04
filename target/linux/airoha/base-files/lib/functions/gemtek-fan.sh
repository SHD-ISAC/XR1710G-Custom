# NCT7802 indices change when the MT7996 and PHY monitors register.
gemtek_fan_find() {
	local hwmon
	for hwmon in /sys/class/hwmon/hwmon*; do
		[ -f "$hwmon/name" ] && [ "$(cat "$hwmon/name")" = nct7802 ] || continue
		printf '%s\n' "$hwmon"
		return 0
	done
	return 1
}

gemtek_fan_write() {
	[ -n "$1" ] && [ -w "$1/$2" ] && printf '%s\n' "$3" > "$1/$2"
}

gemtek_fan_restore() {
	gemtek_fan_write "$1" pwm1_enable 2 && return 0
	logger -t gemtek-fan "Could not restore automatic fan control"
	return 1
}
