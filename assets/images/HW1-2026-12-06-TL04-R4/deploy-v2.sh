#!/usr/bin/env bash
# Operator only, after V1 screen failure. Reuses the verified R4 image.
# Changes the KMS CMA reservation and reboots HW1. Leaves the relay off.
set -euo pipefail
cd "$(dirname "$0")"
pi=pi_3bplus_01
root=mfdig-hw1-transfer
cfg=node-TL04R4-V2.yaml
boot=/boot/firmware/config.txt
old=$(ssh "$pi" cat /proc/sys/kernel/random/boot_id)
scp "$cfg" "$pi:$root/"
sha256sum "$cfg" | ssh "$pi" "cd $root && sha256sum -c -"
ssh -t "$pi" "set -e
 cd $root
 test ! -e logs/serve-TL04R4-2.log
 test ! -e node-before-TL04R4-2.yaml
 test ! -e $boot.before-TL04R4
 test \$(grep -cx 'dtoverlay=vc4-kms-v3d' $boot) -eq 1
 grep vc4 $boot
 sudo docker stop mfdig-node
 cp -p node.yaml node-before-TL04R4-2.yaml
 cp $cfg node.yaml
 sudo cp $boot $boot.before-TL04R4
 sudo sed -i 's/^dtoverlay=vc4-kms-v3d$/dtoverlay=vc4-kms-v3d,cma-384/' $boot
 grep -x 'dtoverlay=vc4-kms-v3d,cma-384' $boot
 sudo systemd-run --on-active=3s systemctl reboot"
new=
for n in {1..60}; do
    sleep 3
    new=$(ssh -oBatchMode=yes -oConnectTimeout=2 "$pi" cat /proc/sys/kernel/random/boot_id 2>/dev/null) || continue
    if [[ -n $new && $new != "$old" ]]; then break; fi
done
[[ -n $new && $new != "$old" ]] || { echo "Reboot unconfirmed"; exit 1; }
ssh -t "$pi" "set -e
 cd $root
 grep Cma /proc/meminfo
 grep -Eq '^CmaTotal: +393216 kB' /proc/meminfo
 sha256sum node.yaml node-before-TL04R4-2.yaml
 test ! -e logs/serve-TL04R4-2.log
 sudo sh -c 'LOG_LEVEL=DEBUG NODE_CONFIG=node.yaml setsid nohup ./run-node.sh > logs/serve-TL04R4-2.log 2>&1 < /dev/null &'
 sleep 8
 tail -n 3 logs/serve-TL04R4-2.log"
python3 ../../../capture-node/tools/mfdig-cli.py --host 192.168.0.150 call system.status |
 python3 -c 'import sys,json; s=json.load(sys.stdin); print(s); sys.exit(0 if s["camera"].get("buffer_count")==2 and not s["relay"]["on"] else 1)'
