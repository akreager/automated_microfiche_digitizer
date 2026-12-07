#!/usr/bin/env bash
# TL-MFDIG-04 R6. Operator step on the workstation, from the R4 V1 script.
# Builds the lost-reply image from the committed source (HEAD), transfers it,
# verifies SHA-256 on both hosts, then restarts serve on a fresh numbered log.
# node.yaml stays V2 (node-TL04R4-V2.yaml). No reboot. Leaves the relay off:
# power-on, homing and captures are soak.py's.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
pi=pi_3bplus_01
host=192.168.0.150
remote=mfdig-hw1-transfer
config=node-TL04R4-V2.yaml
builds="$HOME/Documents/mfdig/docker_builds"
image=mfdig-node-TL04R6-$(git rev-parse --short HEAD).tar
config_sha=$(sha256sum "$here/$config" | cut -d' ' -f1)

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
scp "$builds/$image" "$src/capture-node/run-node.sh" "$pi:$remote/"
{ (cd "$builds" && sha256sum "$image") && (cd "$src/capture-node" && sha256sum run-node.sh) &&
  echo "$config_sha  node.yaml"; } | tee "$builds/$image.sha256" | ssh "$pi" "cd $remote && sha256sum -c -"
cat "$builds/$image.sha256"
ssh -t "$pi" "set -e
    cd $remote
    sha256sum $image run-node.sh node.yaml
    sudo docker load -i $image
    if sudo docker inspect mfdig-node >/dev/null 2>&1; then
        sudo docker stop mfdig-node
    fi
    n=1
    while test -e logs/serve-TL04R6-\$n.log; do n=\$((n+1)); done
    log=logs/serve-TL04R6-\$n.log
    cp -p node.yaml node-before-TL04R6-\$n.yaml
    sudo sh -c \"LOG_LEVEL=DEBUG NODE_CONFIG=node.yaml setsid nohup ./run-node.sh > \$log 2>&1 < /dev/null &\"
    sleep 8
    echo \$log
    tail -n 3 \$log"
# The new image reports motion.lost_replies; the old one has no such key.
python3 capture-node/tools/mfdig-cli.py --host "$host" call system.status | python3 -c '
import json, sys
s = json.load(sys.stdin)
camera, motion = s["camera"], s["motion"]
checks = {
    "relay off": s["relay"]["on"] is False,
    "controller disconnected": motion["connected"] is False,
    "no fault": motion["fault"] is None,
    "new image: lost_replies is 0": motion.get("lost_replies") == 0,
    "camera backend picamera2": camera["backend"] == "picamera2",
    "camera idle": camera["mode"] == "idle",
    "buffer_count 2": camera["buffer_count"] == 2,
    "locked controls (16 periods)": camera["locked_controls"] ==
        {"exposure_us": 15980, "analogue_gain": 1.0, "colour_gains": [2.543, 2.149]},
}
print(json.dumps(s, indent=1))
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", name)
sys.exit(0 if all(checks.values()) else 1)'
