#!/usr/bin/env bash
# Stop the ffmpeg writers started by setup_camera.sh. Ported from
# coport-uni/FR5ControllerVLA hkvision_related/rtsp_to_v4l2_teardown.sh.
#
# Unloading the v4l2loopback module is a host operation (the module was
# loaded on the host), so this script only stops the writers. Run
# `sudo modprobe -r v4l2loopback` on the host to remove the devices.
#
# Usage:
#   scripts/camera/teardown_camera.sh

set -euo pipefail

if pgrep -fa 'ffmpeg.*/dev/video' >/dev/null; then
    echo "Stopping ffmpeg writers..."
    pkill -TERM -f 'ffmpeg.*/dev/video' || true
    # Give the writers a moment to release the devices, then SIGKILL
    # any stragglers.
    sleep 2
    pkill -KILL -f 'ffmpeg.*/dev/video' || true
else
    echo "No ffmpeg writers running."
fi

echo "Remaining /dev/video* devices:"
ls /dev/video* 2>/dev/null || echo "  (none)"
