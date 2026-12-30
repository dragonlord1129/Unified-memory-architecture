#!/usr/bin/env bash
set -euo pipefail
install_board() {
    set -eo pipefail
    . /etc/os-release
    if [[ $(uname -m) != aarch64 || $ID != ubuntu || $VERSION_ID != 22.04 ]] ||
       ! grep -aiq kd240 /proc/device-tree/{model,compatible}; then
        echo "Cannot confirm a KD240 running Ubuntu 22.04. Stopping."
        return 1
    fi
    cd "$HOME"
    ready() { curl -fsS --max-time 5 http://127.0.0.1:9090/lab -o /dev/null 2>/dev/null; }
    if ! ready; then
        sudo apt-get update
        sudo apt-get install -y git curl ca-certificates
        work=$(mktemp -d "$HOME/kria-install.XXXXXXXX")
        git clone https://github.com/Xilinx/Kria-PYNQ.git "$work/Kria-PYNQ"
        cd "$work/Kria-PYNQ"
        echo "Install log: $work/install.log"
        sudo bash install.sh -b KD240 2>&1 | tee "$work/install.log"
        for i in {1..30}; do ready && break; sleep 2; done
        ready || { echo "Jupyter did not respond. See $work/install.log"; return 1; }
    fi
    echo "Port 9090 responds. Checking PYNQ."
    if [[ -x /usr/local/share/pynq-venv/bin/python ]]; then
        sudo /usr/local/share/pynq-venv/bin/python -c 'import pynq; print("PYNQ",pynq.__version__); print("Devices",pynq.Device.devices); assert pynq.Device.devices'
    else
        echo "Verify pynq.Device.devices inside JupyterLab."
    fi
    hostname -I
}
if [[ $(uname -m) == aarch64 ]]; then install_board; exit; fi
host=${1:-}
if [[ -z $host ]]; then
    if getent ahostsv4 kria.local >/dev/null; then host=kria.local
    else read -rp 'KD240 IP address (run hostname -I on the board): ' host; fi
fi
[[ $host =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 2
payload=$(printf '%s\ninstall_board\n' "$(declare -f install_board)" | base64 -w0)
ssh -t -o ConnectTimeout=10 -o ServerAliveInterval=30 "ubuntu@$host" "bash -c \"\$(echo $payload | base64 -d)\""
echo "Open http://$host:9090/lab"
