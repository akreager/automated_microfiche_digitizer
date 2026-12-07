#!/usr/bin/env bash
# TL-MFDIG-05 R1. Operator step on the workstation, from the TL-MFDIG-04 R6 script.
# Builds the supervisor image from the committed source (HEAD), transfers it
# with node-TL05R1.yaml, verifies SHA-256 on both hosts, backs up the Pi's
# node.yaml, installs the R1 config as node.yaml, then restarts serve on a fresh
# numbered log. No reboot. Leaves the relay off: power-on, the blower test and
# the setpoint hold are r1.py's.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
pi=pi_3bplus_01
host=192.168.0.150
remote=mfdig-hw1-transfer
config=node-TL05R1.yaml
builds="$HOME/Documents/mfdig/docker_builds"
image=mfdig-node-TL05R1-$(git rev-parse --short HEAD).tar

# The image holds only committed files, whatever the working tree holds.
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git archive HEAD capture-node | tar -x -C "$src"
builder=(docker)
if ! docker buildx inspect mfdig-arm64 >/dev/null 2>&1; then
    builder=(sudo docker)
fi
"${builder[@]}" buildx build --builder mfdig-arm64 --platform linux/arm64 -t mfdig-capture:node \
    --output "type=docker,dest=$builds/$image" "$src/capture-node"
scp "$builds/$image" "$src/capture-node/run-node.sh" "$here/$config" "$pi:$remote/"
{ (cd "$builds" && sha256sum "$image") && (cd "$src/capture-node" && sha256sum run-node.sh) &&
  (cd "$here" && sha256sum "$config"); } | tee "$builds/$image.sha256" | ssh "$pi" "cd $remote && sha256sum -c -"
cat "$builds/$image.sha256"
ssh -t "$pi" "set -e
    cd $remote
    sudo docker load -i $image
    if sudo docker inspect mfdig-node >/dev/null 2>&1; then
        sudo docker stop mfdig-node
    fi
    n=1
    while test -e logs/serve-TL05R1-\$n.log; do n=\$((n+1)); done
    log=logs/serve-TL05R1-\$n.log
    cp -p node.yaml node-before-TL05R1-\$n.yaml
    cp $config node.yaml
    sha256sum $image run-node.sh node.yaml node-before-TL05R1-\$n.yaml
    sudo sh -c \"LOG_LEVEL=DEBUG NODE_CONFIG=node.yaml setsid nohup ./run-node.sh > \$log 2>&1 < /dev/null &\"
    sleep 8
    echo \$log
    tail -n 3 \$log"
# The new image reports a supervisor block; the old one has no such key.
python3 capture-node/tools/mfdig-cli.py --host "$host" call system.status | python3 -c '
import json, sys
s = json.load(sys.stdin)
camera, motion, sup = s["camera"], s["motion"], s.get("supervisor")
blower = {"setpoint_c": 40.0, "kp": 30, "ti_s": 180, "min_level": 64, "kick_level": 255, "kick_ms": 500,
          "override_c": 3, "cool_off_c": 30, "deadband_levels": 8, "send_interval_s": 2.0}
checks = {
    "relay off": s["relay"]["on"] is False,
    "controller disconnected": motion["connected"] is False,
    "no fault": motion["fault"] is None,
    "lost_replies is 0": motion.get("lost_replies") == 0,
    "camera backend picamera2": camera["backend"] == "picamera2",
    "camera idle": camera["mode"] == "idle",
    "buffer_count 2": camera["buffer_count"] == 2,
    "locked controls (16 periods)": camera["locked_controls"] ==
        {"exposure_us": 15980, "analogue_gain": 1.0, "colour_gains": [2.543, 2.149]},
    "new image: supervisor present, not running (relay off)": sup is not None and sup["running"] is False,
    "supervisor: TH0 every 2 s, no ceiling": sup is not None and
        (sup["config"]["report_interval_s"], sup["config"]["ceiling_c"]) == (2, None),
    "supervisor: placeholder blower config": sup is not None and sup["config"]["blower"] == blower,
}
print(json.dumps(s, indent=1))
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", name)
sys.exit(0 if all(checks.values()) else 1)'
