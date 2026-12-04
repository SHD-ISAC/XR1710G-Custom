#!/usr/bin/env python3
"""Run both fan services and their LuCI RPC against simulated hwmon devices."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[2]
BOARD = REPO / "target/linux/airoha"
LUCI = REPO / "package/luci-app-w1700k-fancontrol/root"


def main():
    with tempfile.TemporaryDirectory(prefix="xr1710g-hwmon-") as tmp:
        root = Path(tmp)
        lib = root / "lib/functions"
        lib.mkdir(parents=True)
        sys = root / "hwmon"
        sys.mkdir()
        helper = (BOARD / "base-files/lib/functions/gemtek-fan.sh").read_text()
        (lib / "gemtek-fan.sh").write_text(helper.replace("/sys/class/hwmon", str(sys)))
        (lib.parent / "functions.sh").write_text('board_name() { echo gemtek,xr1710g-ubi; }\n')
        decoy = sys / "hwmon5"
        decoy.mkdir()
        (decoy / "name").write_text("mt7996_phy0.0")
        (decoy / "pwm1_enable").write_text("unchanged")
        rpc = root / "rpc"
        rpc.write_text((LUCI / "usr/libexec/rpcd/luci.fan").read_text().replace("/sys/class/hwmon", str(sys)))
        boot = BOARD / "an7581/base-files/etc/init.d/airoha_fan"
        fan = LUCI / "etc/init.d/fan"
        setup = """
logger() { :; }
uci() {
  case "$3" in
  *.mode) echo "$MODE";; *.manual_pwm) echo "$MANUAL";; *.curve_preset) echo balanced;;
  *.point?_temp) echo 45;; *.point?_pwm) echo 80;; *) return 1;;
  esac
}
"""
        def run(script, command, code=0, mode="auto", pwm="127"):
            p = subprocess.run(["sh", "-c", setup + '\n. "$SCRIPT"\n' + command],
                               env={**os.environ, "IPKG_INSTROOT": str(root), "SCRIPT": str(script),
                                    "MODE": mode, "MANUAL": pwm}, text=True, capture_output=True)
            assert p.returncode == code, (script, command, p.stdout, p.stderr, p.returncode)
            assert (decoy / "pwm1_enable").read_text() == "unchanged"
            return p.stdout

        run(boot, "boot")
        run(fan, "start_service", 1)
        assert json.loads(run(rpc, "get_status"))["fan_mode"] == -1
        print("PASS missing-controller-with-decoy")
        hw = sys / "hwmon2"
        hw.mkdir()
        (hw / "name").write_text("nct7802")
        for key in ("pwm1", "pwm1_enable", *(f"pwm1_auto_point{i}_temp" for i in range(1, 6)),
                    *(f"pwm1_auto_point{i}_pwm" for i in range(1, 5))):
            (hw / key).touch()
        def value(name):
            return (hw / name).read_text().strip()
        run(boot, "boot")
        assert value("pwm1_enable") == "2" and value("pwm1_auto_point4_pwm") == "199"
        print("PASS stock-curve-dynamic-index")
        run(fan, "start_service")
        assert value("pwm1_enable") == "2" and value("pwm1_auto_point5_temp") == "45000"
        assert not (hw / "pwm1_auto_point5_pwm").exists()
        print("PASS luci-auto")
        run(fan, "reload_service", mode="manual")
        assert value("pwm1_enable") == "1" and value("pwm1") == "127"
        assert json.loads(run(rpc, "get_status"))["fan_pwm"] == 127
        print("PASS luci-manual-and-status")
        run(fan, "reload_service", 1, mode="manual", pwm="bad")
        assert value("pwm1_enable") == "2"
        print("PASS invalid-manual-restores-auto")
        (hw / "pwm1_auto_point2_temp").unlink()
        for service, command in ((boot, "boot"), (fan, "start_service")):
            (hw / "pwm1_auto_point3_temp").write_text("unchanged")
            run(service, command, 1)
            assert value("pwm1_enable") == "2" and value("pwm1_auto_point3_temp") == "unchanged"
        print("PASS stop-on-failed-write-and-restore-auto")


if __name__ == "__main__":
    main()
