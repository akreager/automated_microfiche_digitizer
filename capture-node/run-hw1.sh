#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob nocaseglob

usage() {
    cat <<'EOF'
Usage: run-hw1.sh gcode 'M115'
       run-hw1.sh capture first.png

MARLIN_DEVICE   Host controller path; auto-detects a unique Marlin USB ID.
CAPTURE_DIR     Host directory for PNG files (default: ./captures).
CAPTURE_IMAGE   Local image tag (default: mfdig-capture:hw1).
EOF
}

fail() {
    echo "$*" >&2
    exit 1
}

image=${CAPTURE_IMAGE:-mfdig-capture:hw1}
args=(run --rm --user "$(id -u):$(id -g)")
declare -A added_groups=()

# Keep host file ownership and grant access to the specific device's group.
add_device() {
    local source=$1 target=$2 gid
    gid=$(stat -Lc %g -- "$source")
    if [[ ! -v added_groups[$gid] ]]; then
        args+=(--group-add "$gid")
        added_groups[$gid]=1
    fi
    args+=(--device "$source:$target:rw")
}

case ${1:-} in
    -h|--help|'')
        usage
        exit 0
        ;;
    gcode|capture) ;;
    *)
        usage >&2
        exit 2
        ;;
esac

if [[ $# == 1 || ${2:-} == --help || ${2:-} == -h ]]; then
    exec docker "${args[@]}" "$image" "$@"
fi

if [[ $1 == gcode ]]; then
    device=${MARLIN_DEVICE:-}
    if [[ -z $device ]]; then
        matches=(/dev/serial/by-id/*marlin*)
        [[ ${#matches[@]} == 1 ]] ||
            fail "Set MARLIN_DEVICE to the HW1 controller (see /dev/serial/by-id/ or /dev/ttyACM*)."
        device=${matches[0]}
    fi
    [[ -c $device ]] || fail "Controller is not a character device: $device"
    add_device "$(realpath -- "$device")" /dev/marlin
else
    media=(/dev/media[0-9]*)
    video=(/dev/video[0-9]*)
    subdev=(/dev/v4l-subdev[0-9]*)
    [[ ${#media[@]} -gt 0 && ${#video[@]} -gt 0 && ${#subdev[@]} -gt 0 ]] ||
        fail "CSI device nodes are missing. Check rpicam-hello --list-cameras on the Pi."
    [[ -c /dev/dma_heap/linux,cma || -c /dev/dma_heap/vidbuf_cached ]] ||
        fail "The Pi camera DMA heap is missing. Check native capture on the Pi."
    for device in "${media[@]}" "${video[@]}" "${subdev[@]}" \
            /dev/dma_heap/linux,cma /dev/dma_heap/reserved /dev/dma_heap/vidbuf_cached; do
        [[ -c $device ]] && add_device "$device" "$device"
    done
    capture_dir=${CAPTURE_DIR:-"$PWD/captures"}
    mkdir -p -- "$capture_dir"
    args+=(--mount type=bind,src=/run/udev,dst=/run/udev,readonly)
    args+=(--volume "$(realpath -- "$capture_dir"):/captures")
fi

exec docker "${args[@]}" "$image" "$@"
