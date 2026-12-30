#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
mountpoint=${KD240_MOUNT:?Set KD240_MOUNT to the mounted microSD partition}
: "${KD240_UUID:?Set KD240_UUID to the expected partition UUID}"
: "${KD240_SERIAL:?Set KD240_SERIAL to the USB reader ID_SERIAL}"
part=$(findmnt -rn -M "$mountpoint" -o SOURCE)
[[ -b "$part" ]] || { echo "Cannot access $part. Run in your laptop terminal."; exit 1; }
disk=/dev/$(lsblk -ndo PKNAME "$part")
check_target() {
    [[ -b "$disk" && "$part" == "${disk}1" &&
       $(lsblk -dnro TRAN "$disk") == usb &&
       $(lsblk -bdnro SIZE "$disk") == 31117541376 &&
       $(lsblk -dnro RO "$disk") == 0 &&
       $(lsblk -nrpo NAME "$disk") == "$disk"$'\n'"$part" &&
       $(lsblk -dnro UUID "$part") == "$KD240_UUID" &&
       $(udevadm info -q property -n "$disk" | grep '^ID_SERIAL=') == "ID_SERIAL=$KD240_SERIAL" ]] ||
       { echo "Drive identity, layout or write status changed. Stopping."; exit 1; }
}
check_target
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
url=https://people.canonical.com/~platform/images/xilinx/kria24-ubuntu-22.04/iot-limerick-kria-classic-server-2204-classic-22.04-kd05-20240223-170.img.xz
curl --fail --show-error --location --proto '=https' --retry 3 -o "$tmp/os.xz" "$url"
xz -dc "$tmp/os.xz" > "$tmp/os.img"
bytes=$(stat -c %s "$tmp/os.img")
(( bytes > 1000000000 && bytes <= 31117541376 ))
check_target
lsblk -o NAME,MODEL,SIZE,FSTYPE,LABEL,MOUNTPOINTS "$disk"
read -rp "Confirm this is the KD240 microSD in a USB reader. Type ERASE to overwrite all of $disk: " answer
[[ "$answer" == ERASE ]]
sudo -v
check_target
[[ $(findmnt -rn -M "$mountpoint" -o SOURCE) == "$part" ]]
sudo umount "$part"
check_target
[[ -z $(lsblk -nrpo MOUNTPOINTS "$disk" | tr -d '[:space:]') ]]
sudo dd if="$tmp/os.img" of="$disk" bs=4M conv=fsync status=progress
echo "Verifying the written image..."
sudo cmp -n "$bytes" "$tmp/os.img" "$disk"
echo "KD240 image verified. Safely eject the card before removing it."
