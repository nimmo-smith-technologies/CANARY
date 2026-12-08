<!--
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Prepared microSD card (issue #38)

`build-card.sh` writes a card that provisions itself at its first boot, so that a new instrument needs no hand steps on the board:

```bash
sudo CANARY_USER_PASSWORD='...' ./build-card.sh --image BASE.img.xz /dev/sdX
./build-card.sh --image BASE.img.xz --dry-run /dev/sdX     # the plan only; no root, nothing changes
```

`BASE.img.xz` is the pinned base image, **PocketBeagle 2 Debian 13.3 2026-01-22 IoT (v6.12.x-ti)** from BeagleBoard.org
(about 0.9 GB; [release page](https://www.beagleboard.org/distros/pocketbeagle-2-debian-13-3-2026-01-22-iot-v6-12-x-ti)):

- image: <https://files.beagle.cc/file/beagleboard-public-2021/images/pocketbeagle2-debian-13.3-iot-v6.12-arm64-2026-01-22-8gb.img.xz>
- checksum: <https://files.beagle.cc/file/beagleboard-public-2021/images/pocketbeagle2-debian-13.3-iot-v6.12-arm64-2026-01-22-8gb.img.xz.sha256sum>
- SHA-256: `8395a3433e75465b7dbe4d5ab9d0cc03239f8d904a905e0466eec56a7e0f9b67`

Use this version, not a newer one: the dongle driver is built for its kernel. With the `.sha256sum` file saved beside the image,
the image is checked against it. The script also fetches the WiFi dongle's driver module (release `nst-ap-1` of
`nimmo-smith-technologies/rtl8188eus`, checked against its checksum and the base image's kernel), and writes:

| Partition | Content |
|-----------|---------|
| p1 boot   | as in the base image, plus the `canary` account in `sysconf.txt` |
| p2 swap   | as in the base image |
| p3 root   | as in the base image (about 6 GiB), plus the payload in `/var/lib/canary-image` and the first-boot service |
| p4 data   | ext4, label `canary-data`, 4 MiB aligned, from the end of root to 16 MiB before the end of the card; mounted at `/srv/canary/data` |

At the first boot the service `canary-firstboot` (log `/var/log/canary-firstboot.log`) copies the source tree to `~canary/canary-src`,
mounts the data partition, runs `provision.sh` (which includes the trims, the boot menu tidy and the package removal of #38), installs the
driver module and reboots. It needs no network and takes several minutes (the PRU firmware is built on the board). If a step fails
the service stops without rebooting and shows as failed.

After the second boot, set the RTC once from a known-good clock: `sudo canary-rtc set`.
