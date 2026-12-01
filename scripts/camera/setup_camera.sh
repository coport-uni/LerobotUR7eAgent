#!/usr/bin/env bash
# Map the three HikVision PTZ cameras to fixed V4L2 loopback devices so
# LeRobot's opencv camera can open them by path. Ported from
# coport-uni/FR5ControllerVLA 1__setup_camera.sh; addresses and
# credentials now come from the repository .env file instead of being
# hardcoded.
#
# Camera <-> device mapping follows the last octet of each IP:
#   192.168.1.218 -> /dev/video18  (LeRobot key: top_left)
#   192.168.1.219 -> /dev/video19  (LeRobot key: top_right)
#   192.168.1.220 -> /dev/video20  (LeRobot key: top_mid)
#
# The v4l2loopback kernel module must be loaded on the HOST, because
# this container has no modules for the host kernel. The container
# shares the host /dev, so the devices appear here once loaded. See
# scripts/camera/README.md for the host command.
#
# Usage:
#   scripts/camera/setup_camera.sh check    # verify loopback devices
#   scripts/camera/setup_camera.sh preset   # move PTZ to CAMERA_PRESET
#   scripts/camera/setup_camera.sh stream   # spawn ffmpeg writers
#   scripts/camera/setup_camera.sh          # check, preset, stream
#
# Run scripts/camera/teardown_camera.sh before running this again: a
# leftover ffmpeg writer stalls OpenCV reads (FR5ControllerVLA G6).

set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "${script_dir}/../.." && pwd)"
env_file="${repo_dir}/.env"
log_dir="/tmp/rtsp_to_v4l2"

if [[ ! -f "${env_file}" ]]; then
    echo "Missing ${env_file}; copy .env.example and fill it in." >&2
    exit 1
fi
set -a
# shellcheck source=/dev/null
source "${env_file}"
set +a

IFS=, read -r -a camera_ips <<< "${CAMERA_IPS}"
IFS=, read -r -a video_nrs <<< "${CAMERA_VIDEO_NRS}"
rtsp_port="${CAMERA_RTSP_PORT:-554}"
camera_preset="${CAMERA_PRESET:-Preset 1}"

if [[ ${#camera_ips[@]} -ne ${#video_nrs[@]} ]]; then
    echo "CAMERA_IPS and CAMERA_VIDEO_NRS differ in length." >&2
    exit 1
fi

check_loopback() {
    local missing=0
    for nr in "${video_nrs[@]}"; do
        if [[ -e "/dev/video${nr}" ]]; then
            ls -l "/dev/video${nr}"
        else
            echo "MISSING: /dev/video${nr}" >&2
            missing=1
        fi
    done
    if [[ "${missing}" -eq 1 ]]; then
        echo "Load v4l2loopback on the host first" \
            "(scripts/camera/README.md)." >&2
        exit 1
    fi
}

goto_preset() {
    "${repo_dir}/.venv/bin/python" \
        "${script_dir}/goto_preset_all_ipcamera.py" "${camera_preset}"
}

stream_rtsp() {
    mkdir -p "${log_dir}"

    for i in "${!camera_ips[@]}"; do
        local ip="${camera_ips[$i]}"
        local nr="${video_nrs[$i]}"
        local device="/dev/video${nr}"
        local log="${log_dir}/cam_${nr}.log"
        local auth="${CAMERA_USER}:${CAMERA_PASS}"
        local url="rtsp://${auth}@${ip}:${rtsp_port}/${CAMERA_RTSP_PATH}"

        echo "Starting ${ip} -> ${device} (log: ${log})"
        # One background ffmpeg per camera; teardown_camera.sh kills
        # them by matching '/dev/video' in the command line.
        nohup ffmpeg -rtsp_transport tcp \
                     -i "${url}" \
                     -f v4l2 \
                     -vcodec rawvideo \
                     -pix_fmt yuv420p \
                     "${device}" \
                     >"${log}" 2>&1 &
    done

    echo "All ffmpeg writers started." \
        "Use scripts/camera/teardown_camera.sh to stop them."
}

case "${1:-all}" in
    check)  check_loopback ;;
    preset) goto_preset ;;
    stream) check_loopback; stream_rtsp ;;
    all)    check_loopback; goto_preset; stream_rtsp ;;
    *)
        echo "Usage: $0 {check|preset|stream|all}" >&2
        exit 1
        ;;
esac
