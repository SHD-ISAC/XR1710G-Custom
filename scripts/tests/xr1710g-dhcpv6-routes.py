#!/usr/bin/env python3
"""Run the shipped odhcp6c route calculation against a mock netifd."""
from pathlib import Path
import subprocess


def main():
    path = Path(__file__).resolve().parents[2] / "package/network/ipv6/odhcp6c/files/dhcpv6.script"
    script = path.read_text()
    # Only load the handler. Avoid the router-only imports and event dispatcher.
    handler = script[script.index("setup_interface ()"):script.index("teardown_interface()")]
    mocks = """
set -e
cat() { [ "$1" = /proc/sys/net/ipv6/conf/testwan/hop_limit ] && echo 64; }
network_generate_iface_iaid() { printf -v "$1" '%s' mock; }
proto_init_update() { :; }
proto_add_ipv6_prefix() { :; }
proto_add_ipv6_route() { printf '%s|%s|%s|%s|%s|%s|%s\\n' "$1" "$2" "$3" "$4" "$5" "${6:-}" "${8:-}"; }
proto_add_data() { :; }
proto_close_data() { :; }
proto_send_update() { :; }
"""
    src = "2001:db8:10::/56"
    pd = src + ",600,1200"
    prefs = (256, 384, 512, 640)
    routes = " ".join(f"::/0,fe80::{i},600,{m}" for i, m in enumerate(prefs, 1))
    def expected(metrics):
        return [f"::|0|fe80::{i}|{m}|600||" for i, m in enumerate(metrics, 1)]

    cases = [
        ("default RA preferences", {"RA_ROUTES": routes}, expected(prefs)),
        ("configured interface metric", {"RA_ROUTES": routes, "METRIC": "20"}, expected(range(20, 24))),
        ("source-specific PD", {"PREFIXES": pd, "NOSOURCEFILTER": "", "METRIC": "20",
                                "RA_ROUTES": "::/0,fe80::1,600,512"}, [f"::|0|fe80::1|22|600|{src}|"]),
        ("fallback route last", {"PREFIXES": pd, "SERVER": "fe80::9", "METRIC": "20",
                                 "FAKE_ROUTES": "1"}, ["::|0|fe80::9|4116|1200||"]),
        ("low on-link metric", {"RA_ROUTES": "2001:db8:1::/64,,600,128", "METRIC": "20"},
         ["2001:db8:1::|64||128|600||1"]),
    ]
    for name, env, want in cases:
        result = subprocess.run(["/bin/bash", "-c", mocks + handler + "\nsetup_interface testwan"],
                                env={"LC_ALL": "C", "DYNAMIC": "0", "NOSOURCEFILTER": "1", **env},
                                capture_output=True, text=True, check=True, timeout=5)
        actual = result.stdout.splitlines()
        if actual != want:
            raise ValueError(f"{name}: expected {want}, got {actual}")
        print("PASS", name)


if __name__ == "__main__":
    main()
