# XR1710G integration and build verification

Official OpenWrt main is merged into the XR1710G port originally based on
YYH's `xr1710g-6.18-integration` branch. The
[December 27 update](xr1710g-update-2026-12-27.md) merges OpenWrt main
(`7aa56224d9`) and ports targeted fixes from YYH's rebased
`xr1710g-6.18-integration` (`42c2108cf6`). This fork keeps its own device tree
and interface names so retained settings continue to address the same ports.
See the [December 27 update](xr1710g-update-2026-12-27.md) for the latest
source cutoff and CI verification results. Physical-device validation remains
pending.

The first October 23 build failed on a superseded mac80211 patch. The
[follow-up correction](xr1710g-update-2026-10-23.md#follow-up-mac80211-preparation-failure-and-correction)
retains upstream's management-frame link selection and adds a full mac80211
patch-stack preflight plus ten behavioral regression cases. The corrected
[full build succeeded](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/39949393948)
on October 23 at 20:32 China time.

A second audit found that the preceding candidate's plain `dnsmasq` can fail
to start with retained DNSSEC settings from YYH's `dnsmasq-full`. The October 6
candidate restored the full variant and its YYH-equivalent feature set; that
selection is preserved in the new update. The actual ARM program extracted
from the October 6 image passed the configuration
regression tests under QEMU; no DNS/DHCP service was started by these tests.
See the [second image audit](xr1710g-network-regression.md#second-image-audit-retained-dnsdhcp-settings).

**The earlier hardware test failed:** after flashing the old build at
`f628bdc4dba371d9a0f00d3ba2ac392759e79d99`, the owner reported no Wi-Fi and
no usable Ethernet, including after a reset attempt, and has rolled back.
Do not use that old artifact as a known-good firmware.
The [code audit](xr1710g-network-regression.md) identifies a deterministic
MT7996 teardown deadlock introduced by duplicate backports. That audit checked
the corrected October 6 images; the current source also passes its teardown
regression cases. The exact failing boot was not logged.

- Device baseline: `c82129e7348fda30b9e2f90572e4f1b3c555c7f2`
- YYH targeted-port baseline: `42c2108cf6f3d0ba9840df3f7e7b78764b2176ea`
- Official main at the current source cutoff: `7aa56224d9bb496e68e4f3461895b50acb59e2f4`
- Kernel: Linux 6.18.68
- Wireless: mac80211 backports 7.2 (package release 25); mt76 2026-12-17~8ff5a5a1
- Target: `airoha/an7581`, `gemtek_xr1710g-ubi`

## Verified build from December 27 (`1bee6e893e`)

[Download the firmware](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/52146694436/artifacts/17994256120)
for commit `1bee6e893e` (`35,285,207` bytes, ZIP SHA256
`c264fb3f9e5f894e747b8e2556f36e72d8cb05029fda72f8b4b1ba58661a5546`) before
January 11, 2027 at 02:46 China time (`2027-01-10T18:46:48Z`). See the
[December 27 verification record](xr1710g-update-2026-12-27.md#verified-firmware)
for merged upstream baselines, refreshed feeds, CI workflow hardening, and
21/21 passing steps in run `52146694436` (cold-cache build in `65m43s`, new
`build-tools-cache` saved).

## Previous build from December 17 (`b4a48bb788`)

[Download the firmware](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/49993945896/artifacts/17090093166)
for commit `b4a48bb788` (`r39697-b4a48bb788`, ZIP SHA256
`76edac88ba4ec0aeab18e3a2bbb511f24f38520fced11ec241ab8034f6823e4f`) before
December 31, 2026 at 15:14 China time (`2026-12-31T07:14:12Z`). See the
[December 16 verification record](xr1710g-update-2026-12-16.md#verified-firmware)
for image hashes, CI regression results (`forward-path` 11/11, `nft-path` 10/10,
`dnsmasq` under QEMU, `mt76`, `mac80211`, `firewall4`, `upgrade`, `fan`, `dhcpv6`),
and the verified `sha_pinning_required: true` repository policy.

## Verified build from December 4

[Download the firmware](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/47352590252/artifacts/15856465789)
for `r38849-0d1457436a` before December 18 at 23:22 China time. The
[verification record](xr1710g-update-2026-12-04.md#verified-firmware)
includes both image hashes, what was checked and a
[read-only preflash check for YYH](xr1710g-update-2026-12-04.md#before-the-first-upgrade-from-yyh).

## Verified build from November 30

The [successful firmware build](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/46375184307) produced
`r38768-e21b13ead7`. Both downloaded images passed independent checks.
[Download the firmware](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/46375184307/artifacts/15358434444) before December 14, 2026 at 16:29:58
China time. The [verification record](xr1710g-update-2026-11-30.md#verified-firmware-build)
lists both SHA256 values, the flash layout and the services checked in
the images. Physical-device results are still pending.

## Verified build from November 26

Firmware `r38692-ec9021235b` passed its
[full build](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/45841303317)
and independent inspection of both images. The sysupgrade image is
15,754,164 bytes (15.02 MiB) and recovery is 13,762,560 bytes (13.125 MiB).
The images both contain Linux 6.18.64, and the sysupgrade metadata declares
compatibility 2.0.

[Download firmware](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/45841303317/artifacts/15132827050)
until December 10 at 23:31 China time. See the
[verification record](xr1710g-update-2026-11-26.md#verified-firmware-build)
for checksums and coverage. Physical-device validation remains pending.

## Historical verified build (November 7; artifact expired)

Firmware `r38299-a0474cc72f` passed a full build and image inspection.
The sysupgrade image is 15,860,660 bytes (15.13 MiB); recovery is 13,893,632
bytes (13.25 MiB). The manifest retains dnsmasq-full, MT7996, the Airoha
NPU firmware, and IPv6 support.

The [full build](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/42351001144), 44 host-side behavioral cases, image checksums
and ARM DNS/DHCP configuration checks passed. Both images contain Linux
6.18.60 and the same XR1710G DTB as the October 25 build. The sysupgrade
metadata retains compatibility version 2.0.

See the [build and image record](xr1710g-update-2026-11-07.md#full-build-and-independent-image-checks)
for checksums and scope. The artifact expired on November 21 at 16:10 China
time. That candidate was not validated on physical hardware.

The preceding [October 25 build](xr1710g-update-2026-10-25.md#full-build-and-independent-image-checks)
also passed its full build and image checks.

## Historical verified build (October 6; artifact expired)

This section applies only to source `b03fae0c161829b54ea83cb173992d3c9fff205c`,
not the October 23 update. Its 14-day artifacts expired on October 20.

[GitHub Actions run 37524409837](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/37524409837)
completed successfully on 2026-10-06 at 21:27 UTC (2026-10-07 05:27 China time).
It built the target Linux kernel, wireless drivers, selected packages and
complete firmware images from source. The mt76 archive hash check, whole-stack
patch application with `--fuzz=0`, all five regression cases, image metadata
checks, `sha256sum -c sha256sums` and the new ARM dnsmasq configuration tests
passed. [Build logs and configuration](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/37524409837/artifacts/11445585633)
include both regression logs.

The downloaded artifact ZIP digest and all seven image-directory checksums
were verified independently. The kernel, DTB and rootfs FIT hashes also match.
The `mt7996e.ko` modules extracted from sysupgrade squashfs and recovery
initramfs are identical and no longer contain the consecutive same-mutex
locking sequence. The manifest lists 189 packages, `dnsmasq-full` 2.93-r3 and
MT7996 package release `r5`; the firmware revision is `r36905-b03fae0c16`.
The packaged DNSSEC trust anchors and the dnsmasq binary are identical in both
images. The sysupgrade binary passes basic DNS/DHCP and
DNSSEC/DHCPv6/nftset/conntrack configuration tests under QEMU. The checked core
programs and all their required libraries resolve to 33 files in the image.

The former CI firmware artifact is no longer a current download. It contained:

- `openwrt-airoha-an7581-gemtek_xr1710g-ubi-squashfs-sysupgrade.itb`
- `openwrt-airoha-an7581-gemtek_xr1710g-ubi-initramfs-recovery.itb`
- `sha256sums`, image profiles, package manifest and build information

The sysupgrade image is 15,827,892 bytes (approximately 15.09 MiB); recovery is
13,762,560 bytes (13.125 MiB). The sysupgrade is 576 KiB larger than the preceding
14.53 MiB candidate because dnsmasq-full and its dependencies are restored.
Network services, MT7996/NPU firmware and startup links are present. The
embedded XR1710G DTB and all 11 regular hardware-firmware files match the actual
YYH August 31 release byte-for-byte.

The [follow-up boot and configuration audit](xr1710g-network-regression.md#third-audit-module-loading-configuration-migration-and-upgrade-planning)
also checked all 81 kernel-module dependencies, seven offline network
configuration cases, native ucode module loading and mocked UBI volume
planning. It found no additional firmware defect requiring a source change.
These checks do not replace physical-device validation.

| Image suffix | SHA256 |
| --- | --- |
| `squashfs-sysupgrade.itb` | `e6e4229591189a249ef170ac6cea2e63c9f36daf4f8978f5f3ae2c11c10a8e88` |
| `initramfs-recovery.itb` | `2889080c740d3e79cb5dd396ae07fb67cafd04601e442e023ae18b3c8fd96972` |

This artifact's retention ended on 2026-10-20 at 21:27 UTC. Check the source
commit and build result when choosing a new artifact. Neither a historical
build nor a successful new build establishes physical-device validation.

## Earlier failed hardware test

[Run 37156965190](https://github.com/SHD-ISAC/XR1710G-Custom/actions/runs/37156965190)
at `f628bdc4dba371d9a0f00d3ba2ac392759e79d99` compiled successfully on
2026-10-03, but the owner's subsequent hardware test failed as described above.
That artifact and the older local compilation establish only that the old
source compiled; they did not catch the runtime deadlock. Use the source-specific
audit and build records when reviewing the correction.

## Flash compatibility: check before upgrading

The device-specific XR1710G DTS and flash layout from device baseline
`c82129e` are preserved. The shared SoC description has changed through
upstream updates, so compare layout and port assignments rather than assuming
a byte-identical DTB. Verify the layout on the installed system before upgrading.
The image explicitly declares compatibility version **2.0**. The inherited
XR1710G device definition warns that the BMT/BBT boundary changed: migration
from the older layout requires an XR1710G chainloader/U-Boot matching the new
layout, followed by booting recovery/initramfs and recreating UBI.

Do not bypass an image compatibility rejection with `sysupgrade -F`.
Deselecting "keep settings" alone does not perform this layout migration.
Do not flash a W1700K bootloader or infer that this archive includes an XR1710G
chainloader; it contains the two firmware images listed above.

Read-only checks on the currently running router:

```sh
ubus call system board
uci -q get 'system.@system[0].compat_version'
cat /proc/mtd
```

An absent compatibility value is treated as 1.0 by OpenWrt's upgrade check.
The reported value alone is insufficient: confirm the actual flash layout
and installed bootloader before choosing an upgrade procedure.

## Build and maintain

The pinned feeds and device seed are in `configs/`. On a host with OpenWrt's
build dependencies installed:

```sh
cp configs/xr1710g-feeds.conf feeds.conf
./scripts/feeds update -a
./scripts/feeds install -a
cp configs/xr1710g.config .config
make defconfig
make download -j8
python3 scripts/tests/check-xr1710g-mac80211.py
bash scripts/tests/check-xr1710g-mt76.sh
make -j$(nproc) V=s
python3 scripts/tests/xr1710g-dnsmasq-regression.py build_dir/target-*/root-airoha
```

Continue development on `xr1710g-custom`. The `XR1710G firmware` workflow uses
commit-pinned actions, builds this device on code pushes, checks image outputs,
and caches host tools and the source-built cross-toolchain for subsequent runs.
Documentation-only pushes do not rebuild firmware. Upstream multi-target
workflows only run in the official OpenWrt repository.

## Hardware validation

The corrected build and targeted regression tests do not establish that the
previous AP-mode IPv6/upload stall is fixed. Boot, Wi-Fi association/MLO,
Ethernet links, IPv4/IPv6 transfers in both
directions, AP/bridge behavior, and reboot recovery still need testing on an
actual XR1710G. The owner's first flash failed as described above. Hardware
results should record the exact firmware commit and network mode; source
regression tests and successful builds cannot establish hardware recovery.
