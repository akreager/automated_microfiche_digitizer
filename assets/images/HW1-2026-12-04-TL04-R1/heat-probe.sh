#!/usr/bin/env bash
# HW1 blower and light-bed thermistor probe (TL-MFDIG-04 follow-up).
# Run on the Pi from the directory that holds run-hw1.sh:  ./heat-probe.sh
# Stops serve, powers the controller through the GPIO22 relay, and sends
# M105, M106 P0 S255, M107 P0, then M17/M18 (steppers on/off, no motion) to
# test the FAN1 controller fan. The case light stays off. If the relay is
# already on, it starts at the powered checks. Leaves the controller powered;
# "pinctrl set 22 op dh" turns it off.
set -euo pipefail
cd "$(dirname "$0")"
export CAPTURE_IMAGE=${CAPTURE_IMAGE:-mfdig-capture:node}
# run-hw1.sh only auto-detects *marlin* names; HW1 enumerates as LeafLabs Maple.
export MARLIN_DEVICE=${MARLIN_DEVICE:-/dev/serial/by-id/usb-LeafLabs_Maple-if00}
mkdir -p logs
log=logs/heat-probe-$(date -u +%Y%m%dT%H%M%SZ).log
exec > >(tee -a "$log") 2>&1

g() { echo ">>> $1"; sudo -E ./run-hw1.sh gcode "$1"; }
ask() { local answer; read -r -p "$1 " answer </dev/tty; echo "operator: $answer"; }

date -u +%FT%TZ
if sudo docker ps --format '{{.Names}}' | grep -qx mfdig-node; then
    echo "stopping serve, which drops the relay"
    sudo docker stop mfdig-node >/dev/null
    sleep 2
fi
if pinctrl get 22 | grep -q '| lo'; then
    echo "relay already on (GPIO22 low)"
else
    ask "Controller unpowered. Is the blower off? (y/n)"
    sudo pinctrl set 22 op dl   # HW1 relay is active-low: low powers the controller
    echo "relay on at $(date -u +%T); waiting 10 s for USB and Marlin boot"
    sleep 10
fi
ask "Powered, no motion, no fan command yet. Blower off, slow or full? (off/slow/full)"
g M105
g "M106 P0 S255"
ask "After M106 P0 S255 (FAN0 header, PC6): did the blower start or speed up? (y/n)"
g "M107 P0"
ask "After M107 P0: did it stop or slow down? (y/n)"
g M17
echo "steppers enabled; the FAN1 controller fan (PC7) goes from 64 to 128 within 3 s"
sleep 4
ask "After M17 (no motion): did the blower start or speed up? (y/n)"
g M18
g M105
echo "done at $(date -u +%FT%TZ); log: $log"
