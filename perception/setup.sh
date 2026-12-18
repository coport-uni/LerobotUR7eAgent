#!/bin/bash
# One-time setup of the perception servers on the GPU container (spec B4).
# Run from a fresh clone of this repository under /workspace:
#   git clone https://github.com/coport-uni/LerobotUR7eAgent.git \
#       /workspace/LerobotUR7eAgent
#   bash /workspace/LerobotUR7eAgent/perception/setup.sh
# Idempotent: steps already done are skipped. Only /workspace (a host
# bind mount) survives re-creating the container, so uv, Python, caches
# and environments live there.
# The container has no pip and no root, so uv comes from its release
# tarball, checked against the published SHA-256.
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
env_file=/workspace/capx_env.sh
uv_version=${UV_VERSION:-0.13.13}
uv_target=x86_64-unknown-linux-gnu
python_version=3.12

if [[ ! -f $env_file ]]; then
    cat >"$env_file" <<'EOF'
# Source this in every shell on the GPU container. Everything lives under
# /workspace because only /workspace survives re-creating the container.
export PATH=/workspace/.local/bin:$PATH
export UV_PYTHON_INSTALL_DIR=/workspace/.uv/python
export UV_CACHE_DIR=/workspace/.uv/cache
export UV_TOOL_DIR=/workspace/.uv/tools
export HF_HOME=/workspace/.cache/huggingface
export UV_PYTHON_BIN_DIR=/workspace/.local/bin
EOF
    echo "wrote $env_file"
fi
# shellcheck source=/dev/null
. "$env_file"

if ! command -v uv >/dev/null; then
    archive=uv-$uv_target.tar.gz
    url=https://github.com/astral-sh/uv/releases/download/$uv_version
    work=$(mktemp -d /workspace/.uv-download.XXXXXX)
    curl -fsSL -o "$work/$archive" "$url/$archive"
    curl -fsSL -o "$work/$archive.sha256" "$url/$archive.sha256"
    (cd "$work" && sha256sum -c "$archive.sha256")
    tar -xzf "$work/$archive" -C "$work"
    mkdir -p /workspace/.local/bin
    mv "$work/uv-$uv_target/uv" "$work/uv-$uv_target/uvx" \
        /workspace/.local/bin/
    echo "installed $(uv --version)"
else
    echo "uv present: $(uv --version)"
fi

uv python install "$python_version"

# Only the submodules the servers need; the rest of CaP-X's third-party
# tree (simulators, RL) is never fetched.
git -C "$repo_dir" submodule update --init --depth 1 external/cap-x
git -C "$repo_dir/external/cap-x" submodule update --init --depth 1 \
    capx/third_party/sam3
# GraspNet off (user decision 2026-12-18, barely used in spec C3):
# git -C "$repo_dir/external/cap-x" submodule update --init --depth 1 \
#     capx/third_party/contact_graspnet_pytorch

# GraspNet off: for server in sam3 graspnet; do
for server in sam3; do
    (cd "$repo_dir/perception/$server" && uv sync --frozen)
done

if [[ ! -s $HF_HOME/token ]]; then
    echo "NOTE: no Hugging Face token in $HF_HOME/token; SAM3 needs a" \
        "read token with access to facebook/sam3 (mode 600)."
fi
echo "setup done; start the servers with $repo_dir/perception/start_servers.sh"
