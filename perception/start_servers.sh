#!/bin/bash
# Start the perception servers on the GPU container in the background.
# Only /workspace survives re-creating the container, so logs and pid files
# live there too. Run again after a restart; a running server is left
# alone.
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
log_dir=/workspace/logs/perception
capx_serving="$repo_dir/external/cap-x/capx/serving"
bind_host=${PERCEPTION_HOST:-0.0.0.0}
sam3_port=${SAM3_PORT:-17042}
# GraspNet off (user decision 2026-12-18, barely used in spec C3):
# graspnet_port=${GRASPNET_PORT:-17044}

# shellcheck source=/dev/null
. /workspace/capx_env.sh
mkdir -p "$log_dir"

start_server() {
    local name=$1 env_dir=$2 script=$3 port=$4
    local pid_file="$log_dir/$name.pid"
    if [[ -f $pid_file ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null; then
        echo "$name already running (pid $(cat "$pid_file"))"
        return
    fi
    (
        cd "$env_dir"
        nohup uv run --no-sync python "$script" \
            --host "$bind_host" --port "$port" \
            >"$log_dir/$name.log" 2>&1 &
        echo $! >"$pid_file"
    )
    echo "$name started on $bind_host:$port (log $log_dir/$name.log)"
}

start_server sam3 "$repo_dir/perception/sam3" \
    "$capx_serving/launch_sam3_server.py" "$sam3_port"
# GraspNet off. It starts through serve.py: see there why the renderer is
# replaced.
# start_server graspnet "$repo_dir/perception/graspnet" \
#     "$repo_dir/perception/graspnet/serve.py" "$graspnet_port"
