#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Writes a ready-to-provision microSD card for the instrument (issue #38) from the pinned BeagleBoard.org base image:
#   1. checks the base image against its checksum, and fetches the WiFi dongle's driver module (release of
#      github.com/nimmo-smith-technologies/rtl8188eus) and checks it against its checksum and the kernel of the base image;
#   2. writes the base image to the card;
#   3. adds a data partition (ext4, label canary-data, 4 MiB aligned) from the end of the root partition to the end of the card;
#   4. puts the first-boot payload on the root partition (the source tree, the module, the first-boot service, a fstab line for the
#      data partition) and the user account settings in sysconf.txt.
# At the first boot in the PocketBeagle 2 the first-boot service runs provision.sh (which also applies the trims of #38),
# installs the module and reboots; that takes several minutes and needs no network. Everything the board needs comes from this
# repository, the base image and the module release.
#
# Run on a Linux development machine, as root. DEVICE is the card (for example /dev/sdb or /dev/mmcblk0; check with lsblk), or a
# regular file of at least 10 GiB (it is attached as a loop device), which makes an image that can be written to a card later.
#     sudo ./build-card.sh --image BASE.img.xz /dev/sdX
#     ./build-card.sh --image BASE.img.xz --dry-run /dev/sdX      # prints the plan; needs no root and changes nothing
# Options:
#     --image FILE         the pinned base image (.img.xz); FILE.sha256sum beside it is used if present   (required)
#     --module FILE        the 8188eu.ko to install (FILE.sha256 beside it is used if present); default: fetched with gh or curl
#     --release TAG        the module release to fetch (default nst-ap-1, built for the base image's kernel)
#     --no-module          no driver module (for a dongle the kernel drives as an access point)
#     --authorized-key F   a public key file for the canary account's ssh login
#     --yes                do not ask for the device name to be typed
# The canary account's password is read from the environment variable CANARY_USER_PASSWORD or asked for (it is written to the
# card's sysconf.txt, which the board rewrites without it at its first boot; it is not stored anywhere else).

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL="6.12.57-ti-arm64-r58"
RELEASE=nst-ap-1
MODULE_REPO=nimmo-smith-technologies/rtl8188eus
ALIGN=8192                 # sectors: 4 MiB
MARGIN=32768               # sectors left unallocated at the end of the card (16 MiB)
MIN_SECTORS=$((10 * 1024 * 2048))   # 10 GiB

IMAGE="" MODULE="" NO_MODULE=0 DRY=0 YES=0 KEYFILE="" DEVICE=""
while [ $# -gt 0 ]; do
	case "$1" in
	--image) IMAGE="$2"; shift 2 ;;
	--module) MODULE="$2"; shift 2 ;;
	--release) RELEASE="$2"; shift 2 ;;
	--no-module) NO_MODULE=1; shift ;;
	--authorized-key) KEYFILE="$2"; shift 2 ;;
	--dry-run) DRY=1; shift ;;
	--yes) YES=1; shift ;;
	-h | --help) sed -n 2,34p "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
	-*) echo "unknown option $1" >&2; exit 2 ;;
	*) DEVICE="$1"; shift ;;
	esac
done
if [ -z "$IMAGE" ] || [ -z "$DEVICE" ]; then
	echo "usage: $0 --image BASE.img.xz [--dry-run] DEVICE   (see the top of the script)" >&2
	exit 2
fi
[ -f "$IMAGE" ] || { echo "no such file: $IMAGE" >&2; exit 2; }
if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then echo "run as root (sudo), or add --dry-run" >&2; exit 2; fi

N=8
n=0
step() { n=$((n + 1)); echo; echo "[$n/$N] $*"; }
die() { echo "build-card: $*" >&2; exit 1; }

# ---- 1. the base image
step "checking the base image"
if [ -f "$IMAGE.sha256sum" ]; then
	(cd "$(dirname "$IMAGE")" && sha256sum -c "$(basename "$IMAGE").sha256sum") || die "the base image does not match its checksum"
else
	echo "  (no $IMAGE.sha256sum beside it: the checksum is not checked)"
fi
# the partition table of the image, from its first 1 MiB
head_file="$(mktemp)"
xz -dc "$IMAGE" | head -c 1048576 > "$head_file" 2> /dev/null || true
table="$(sfdisk -d "$head_file" 2> /dev/null)" || die "cannot read the image's partition table"
rm -f "$head_file"
p3_line="$(printf '%s\n' "$table" | grep -E '^[^ ]+3 *:')" || die "no third partition in the image"
p3_start="$(printf '%s' "$p3_line" | sed -E 's/.*start= *([0-9]+),.*/\1/')"
p3_size="$(printf '%s' "$p3_line" | sed -E 's/.*size= *([0-9]+),.*/\1/')"
p3_end=$((p3_start + p3_size))
echo "  image: root partition from sector $p3_start, $((p3_size / 2048)) MiB, ends at sector $p3_end"

# ---- 2. the driver module
step "the WiFi dongle's driver module"
if [ -n "${SUDO_USER:-}" ]; then user_home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"; else user_home="$HOME"; fi
CACHE="${XDG_CACHE_HOME:-$user_home/.cache}/canary-image"
if [ "$NO_MODULE" = 1 ]; then
	echo "  none requested"
else
	if [ -z "$MODULE" ]; then
		mkdir -p "$CACHE/$RELEASE"
		if [ ! -f "$CACHE/$RELEASE/8188eu.ko" ]; then
			echo "  fetching release $RELEASE of $MODULE_REPO"
			if command -v gh > /dev/null && [ -z "${SUDO_USER:-}" ]; then
				gh release download "$RELEASE" -R "$MODULE_REPO" -D "$CACHE/$RELEASE" --clobber
			else
				for f in 8188eu.ko 8188eu.ko.sha256; do
					curl -fL --progress-bar -o "$CACHE/$RELEASE/$f" "https://github.com/$MODULE_REPO/releases/download/$RELEASE/$f"
				done
			fi
		fi
		MODULE="$CACHE/$RELEASE/8188eu.ko"
	fi
	[ -f "$MODULE" ] || die "no such module file: $MODULE"
	if [ -f "$MODULE.sha256" ]; then
		want="$(cut -d' ' -f1 "$MODULE.sha256")"
		[ "$want" = "$(sha256sum "$MODULE" | cut -d' ' -f1)" ] || die "the module does not match its checksum"
		echo "  checksum ok"
	else
		echo "  (no $MODULE.sha256: the checksum is not checked)"
	fi
	built_for="$(strings "$MODULE" | sed -n 's/^vermagic=\([^ ]*\) .*/\1/p' | head -1)"
	[ "$built_for" = "$KERNEL" ] || die "the module is built for '$built_for', the base image's kernel is $KERNEL"
	echo "  built for $built_for"
fi

# ---- the card
if [ -f "$DEVICE" ]; then
	total=$(($(stat -c %s "$DEVICE") / 512))
	kind="image file"
else
	[ -b "$DEVICE" ] || die "$DEVICE is neither a block device nor a regular file"
	total="$(blockdev --getsz "$DEVICE" 2> /dev/null || true)"
	[ -n "$total" ] || die "cannot read the size of $DEVICE (needs root; use sudo)"
	kind="block device"
fi
[ "$total" -ge "$MIN_SECTORS" ] || die "$DEVICE is only $((total / 2048)) MiB; at least 10 GiB is needed"
p4_start=$(((p3_end + ALIGN - 1) / ALIGN * ALIGN))
p4_size=$(((total - MARGIN - p4_start) / ALIGN * ALIGN))
echo
echo "plan for $DEVICE ($kind, $((total / 2048)) MiB):"
echo "  p1 boot, p2 swap, p3 root: as in the image (root $((p3_size / 2048)) MiB)"
echo "  p4 canary-data (ext4): sectors $p4_start to $((p4_start + p4_size - 1)), $((p4_size / 2048)) MiB, 4 MiB aligned"
echo "  payload: the source tree ($SRC), ${MODULE:+the module $MODULE, }the first-boot service; account canary in sysconf.txt"
if [ "$DRY" = 1 ]; then echo; echo "dry run: nothing was changed"; exit 0; fi

if [ -b "$DEVICE" ]; then
	if lsblk -nrpo MOUNTPOINT "$DEVICE" | grep -q .; then die "$DEVICE has a mounted partition; unmount it first"; fi
	rootdev="$(findmnt -n -o SOURCE / || true)"
	rootdisk="/dev/$(lsblk -no PKNAME "$rootdev" 2> /dev/null | head -1)"
	[ "$DEVICE" != "$rootdisk" ] || die "$DEVICE holds the running system"
	lsblk -o NAME,SIZE,MODEL,TRAN,FSTYPE,LABEL "$DEVICE"
fi
if [ "$YES" = 0 ]; then
	echo
	echo "Everything on $DEVICE will be erased."
	read -r -p "Type the device name ($DEVICE) to go on: " answer
	[ "$answer" = "$DEVICE" ] || die "not confirmed"
fi

PASSWORD="${CANARY_USER_PASSWORD:-}"
if [ -z "$PASSWORD" ]; then
	read -r -s -p "Password for the canary account on the board: " PASSWORD; echo
	read -r -s -p "Again: " again; echo
	[ "$PASSWORD" = "$again" ] || die "the passwords differ"
fi
[ -n "$PASSWORD" ] || die "an empty password is not accepted"
case "$PASSWORD" in *$'\n'*) die "the password must be one line" ;; esac

LOOP=""
MNT="$(mktemp -d)"
cleanup() {
	set +e
	mountpoint -q "${MNT:?}/root" && umount "${MNT:?}/root"
	mountpoint -q "${MNT:?}/boot" && umount "${MNT:?}/boot"
	[ -n "$LOOP" ] && losetup -d "$LOOP"
	rmdir "${MNT:?}/root" "${MNT:?}/boot" "${MNT:?}" 2> /dev/null
}
trap cleanup EXIT
mkdir -p "$MNT/root" "$MNT/boot"
TARGET="$DEVICE"
if [ -f "$DEVICE" ]; then
	LOOP="$(losetup -f --show -P "$DEVICE")"
	TARGET="$LOOP"
fi
part() { case "$TARGET" in *[0-9]) echo "${TARGET}p$1" ;; *) echo "${TARGET}$1" ;; esac; }

# ---- 3. write the image
step "writing the base image ($(du -m "$IMAGE" | cut -f1) MiB compressed; a few minutes)"
if command -v pv > /dev/null; then
	xz -dc "$IMAGE" | pv -s "$(xz --robot -l "$IMAGE" | awk '/^totals/ {print $5}')" | dd of="$TARGET" bs=4M conv=fsync status=none
else
	xz -dc "$IMAGE" | dd of="$TARGET" bs=4M conv=fsync status=progress
fi
sync

# ---- 4. the data partition
step "adding the data partition"
printf 'start=%d, size=%d, type=83\n' "$p4_start" "$p4_size" | sfdisk --append --no-reread "$TARGET" > /dev/null
partprobe "$TARGET" 2> /dev/null || blockdev --rereadpt "$TARGET" || true
udevadm settle
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -b "$(part 4)" ] && break; sleep 1; done
[ -b "$(part 4)" ] || die "the new partition $(part 4) did not appear"
mkfs.ext4 -q -m 0 -L canary-data "$(part 4)"
echo "  $(part 4): ext4, label canary-data"

# ---- 5. the root partition: payload and first-boot service
step "putting the payload on the root partition"
mount "$(part 3)" "$MNT/root"
R="$MNT/root"
[ -f "$R/etc/fstab" ] && [ -d "$R/usr/lib/systemd" ] || die "the root partition does not look like the base image's"
install -d -m 0755 "$R/var/lib/canary-image" "$R/var/lib/canary-image/src"
(cd "$SRC" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='*.dtbo' --exclude='*.out' --exclude='*.o' -cf - .) \
	| tar -xf - -C "$R/var/lib/canary-image/src"
if [ "$NO_MODULE" = 0 ]; then
	install -m 0644 "$MODULE" "$R/var/lib/canary-image/8188eu.ko"
	if [ -f "$MODULE.sha256" ]; then install -m 0644 "$MODULE.sha256" "$R/var/lib/canary-image/8188eu.ko.sha256"; fi
fi
install -m 0755 "$SRC/image/canary-firstboot" "$R/usr/local/sbin/canary-firstboot"
install -m 0644 "$SRC/image/canary-firstboot.service" "$R/etc/systemd/system/canary-firstboot.service"
mkdir -p "$R/etc/systemd/system/multi-user.target.wants"
ln -sf /etc/systemd/system/canary-firstboot.service "$R/etc/systemd/system/multi-user.target.wants/canary-firstboot.service"
mkdir -p "$R/srv/canary/data"
if ! grep -q 'canary-data' "$R/etc/fstab"; then
	printf '\n# the data store (issue #38): its own partition, so that a full store cannot affect the system\nLABEL=canary-data  /srv/canary/data  ext4  noatime,nofail  0  2\n' >> "$R/etc/fstab"
fi
echo "  payload $(du -sm "$R/var/lib/canary-image" | cut -f1) MiB, first-boot service enabled, fstab line added"
umount "$MNT/root"

# ---- 6. sysconf.txt on the boot partition
step "the canary account (boot partition, sysconf.txt)"
mount "$(part 1)" "$MNT/boot"
{
	echo
	echo "# written by build-card.sh"
	echo "user_name=canary"
	echo "user_password=$PASSWORD"
	if [ -n "$KEYFILE" ]; then echo "user_authorized_key=$(head -1 "$KEYFILE")"; fi
} >> "$MNT/boot/sysconf.txt"
umount "$MNT/boot"
echo "  user canary${KEYFILE:+ with the ssh key from $KEYFILE}"

# ---- 7. checks
step "checking the result"
e2fsck -fn "$(part 3)" > /dev/null && echo "  root filesystem: clean"
e2fsck -fn "$(part 4)" > /dev/null && echo "  data filesystem: clean"
sfdisk -l "$TARGET" | sed 's/^/  /'
sync

step "done"
echo "Put the card in the PocketBeagle 2 and power it (the dongle on the dock gives WiFi once the first boot has finished)."
echo "The first boot provisions the board and reboots by itself, in about 10 to 20 minutes; its log is /var/log/canary-firstboot.log."
echo "Afterwards: set the RTC once from a known-good clock: sudo canary-rtc set"
