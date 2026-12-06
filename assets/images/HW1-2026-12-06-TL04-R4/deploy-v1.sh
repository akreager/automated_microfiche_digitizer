#!/usr/bin/env bash
# Operator step on the workstation. Leaves controller power off.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
pi=pi_3bplus_01
remote=mfdig-hw1-transfer
config=node-TL04R4-V1.yaml
builds="$HOME/Documents/mfdig/docker_builds"
image=mfdig-node-TL04R4-$(git rev-parse --short HEAD).tar
builder=(docker)
if ! docker buildx inspect mfdig-arm64 >/dev/null 2>&1; then
    builder=(sudo docker)
fi
"${builder[@]}" buildx build --builder mfdig-arm64 --platform linux/arm64 -t mfdig-capture:node \
    --output "type=docker,dest=$builds/$image" capture-node
scp "$builds/$image" "$here/$config" capture-node/run-node.sh "$pi:$remote/"
{ (cd "$builds" && sha256sum "$image") && (cd "$here" && sha256sum "$config") && (cd capture-node && sha256sum run-node.sh); } | \
    tee "$builds/$image.sha256" | ssh "$pi" "cd $remote && sha256sum -c -"
cat "$builds/$image.sha256"
ssh -t "$pi" "set -e
    cd $remote
    sha256sum $image node.yaml $config
    sudo docker load -i $image
    if sudo docker inspect mfdig-node >/dev/null 2>&1; then
        sudo docker stop mfdig-node
    fi
    n=1
    while test -e logs/serve-TL04R4-\$n.log; do n=\$((n+1)); done
    log=logs/serve-TL04R4-\$n.log
    cp -p node.yaml node-before-TL04R4-\$n.yaml
    cp $config node.yaml
    sudo sh -c \"LOG_LEVEL=DEBUG NODE_CONFIG=node.yaml setsid nohup ./run-node.sh > \$log 2>&1 < /dev/null &\"
    sleep 6
    echo \$log
    tail -n 3 \$log"
python3 capture-node/tools/mfdig-cli.py --host 192.168.0.150 call camera.status | \
    python3 -c 'import sys,json; s=json.load(sys.stdin); print(s); sys.exit(0 if s.get("buffer_count")==1 and s["backend"]=="picamera2" else 1)'

