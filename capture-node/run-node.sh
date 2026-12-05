#!/usr/bin/env bash
# Run the capture-node command socket in Docker on the Pi.
# Status: proposed, not yet qualified on HW1 (see docs/TP-MFDIG-04.md).
set -euo pipefail
shopt -s nullglob

usage() {
    cat <<'EOF'
Usage: run-node.sh [extra docker run options]

Starts `serve` with host networking (port 5555) and stays in the foreground.
Stop it with Ctrl-C or `docker stop mfdig-node`; the agent turns the relay
off and closes the camera on SIGTERM.

NODE_CONFIG     Host path of the node YAML (default: ./node.yaml).
CAPTURE_DIR     Host staging directory for still.full raw tiles (default: ./captures).
CAPTURE_IMAGE   Image tag (default: mfdig-capture:node).
LOG_LEVEL       INFO (default) or DEBUG to log every controller line.
EOF
}

fail() {
    echo "$*" >&2
    exit 1
}

[[ ${1:-} == -h || ${1:-} == --help ]] && { usage; exit 0; }

image=${CAPTURE_IMAGE:-mfdig-capture:node}
config=$(realpath -- "${NODE_CONFIG:-node.yaml}") || fail "Set NODE_CONFIG to the node YAML."
[[ -f $config ]] || fail "Node config not found: $config"
capture_dir=${CAPTURE_DIR:-"$PWD/captures"}
mkdir -p -- "$capture_dir"

args=(run --rm --name mfdig-node --init --stop-timeout 20 --network host
      --user "$(id -u):$(id -g)")
declare -A added_groups=()
add_group() {
    if [[ -n $1 && ! -v added_groups[$1] ]]; then
        args+=(--group-add "$1")
        added_groups[$1]=1
    fi
}

# Camera: the same nodes the HW1 one-shot capture uses.
media=(/dev/media[0-9]*)
video=(/dev/video[0-9]*)
subdev=(/dev/v4l-subdev[0-9]*)
[[ ${#media[@]} -gt 0 && ${#video[@]} -gt 0 && ${#subdev[@]} -gt 0 ]] ||
    fail "CSI device nodes are missing. Check rpicam-hello --list-cameras on the Pi."
for device in "${media[@]}" "${video[@]}" "${subdev[@]}" \
        /dev/dma_heap/linux,cma /dev/dma_heap/reserved /dev/dma_heap/vidbuf_cached /dev/vchiq; do
    if [[ -c $device ]]; then
        args+=(--device "$device:$device:rw")
        add_group "$(stat -Lc %g -- "$device")"
    fi
done

# Relay GPIO.
[[ -c /dev/gpiochip0 ]] || fail "/dev/gpiochip0 is missing."
args+=(--device /dev/gpiochip0:/dev/gpiochip0:rw)
add_group "$(stat -Lc %g /dev/gpiochip0)"

# The SKR enumerates on USB only after relay.on powers it, so it cannot be
# passed with --device at start. Share the host /dev and allow USB ACM and
# USB serial character devices (majors 166 and 188) by cgroup rule instead.
args+=(--volume /dev:/dev --device-cgroup-rule 'c 166:* rmw' --device-cgroup-rule 'c 188:* rmw')
add_group "$(getent group dialout | cut -d: -f3)"

args+=(--mount "type=bind,src=/run/udev,dst=/run/udev,readonly")
args+=(--mount "type=bind,src=$config,dst=/etc/mfdig/node.yaml,readonly")
args+=(--volume "$(realpath -- "$capture_dir"):/captures")

exec docker "${args[@]}" "$@" "$image" serve --config /etc/mfdig/node.yaml --log-level "${LOG_LEVEL:-INFO}"
