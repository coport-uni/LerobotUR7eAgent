# perception

GPU-side perception servers for the UR7e code-as-policy (`capx`) work,
track B of `docs/UR7e_CaPX_개발사양서.md`. The servers are CaP-X's own
scripts from the `external/cap-x` submodule; this folder only holds the
environments that run them and the start script.

The GPU machine is itself a container, so nothing here builds or runs
another container. Each server gets its own `uv` environment.

| Server | Port | Status |
|---|---|---|
| SAM3 `/segment` | 17042 | Working (spec B2) |
| Contact-GraspNet `/plan` | 17044 | Not yet (spec B3) |

Ports 17046 and 17048 are spare. The servers have no authentication;
keep them on the lab network.

## One-time setup on the GPU container

Only `/workspace` survives a container restart, so every tool, cache
and environment lives there. `/workspace/capx_env.sh` sets the paths:

```bash
export PATH=/workspace/.local/bin:$PATH
export UV_PYTHON_INSTALL_DIR=/workspace/.uv/python
export UV_CACHE_DIR=/workspace/.uv/cache
export UV_TOOL_DIR=/workspace/.uv/tools
export UV_PYTHON_BIN_DIR=/workspace/.local/bin
export HF_HOME=/workspace/.cache/huggingface
```

1. Install `uv` from its release binary into `/workspace/.local/bin`
   (the container has no `pip`), checking the published SHA-256.
2. `uv python install 3.12`.
3. Clone this repository into `/workspace/LerobotUR7eAgent` and fetch
   only the submodules the servers need:
   ```bash
   git submodule update --init external/cap-x
   git -C external/cap-x submodule update --init --depth 1 \
       capx/third_party/sam3
   ```
4. Put a read token of an account with access to `facebook/sam3` in
   `$HF_HOME/token` (mode 600). The checkpoint (`sam3.pt`, 3.3 GB) is
   downloaded on first load.
5. `cd perception/sam3 && uv sync`.

CaP-X declares Python 3.10-3.12, so both servers use Python 3.12.

## Run

```bash
/workspace/LerobotUR7eAgent/perception/start_servers.sh
```

Servers bind `0.0.0.0` (override with `PERCEPTION_HOST`), log to
`/workspace/logs/perception/<name>.log` and write a pid file next to
it. A server whose pid is still alive is left alone. SAM3 takes about
85 s to load.

`perception/sam3/check_load.py` loads the model once without the
server and prints load time and GPU memory.

## Measured (2026-12-10, RTX 3090)

| Item | Value |
|---|---|
| torch | 2.11.0+cu128 |
| SAM3 load (first run, includes the 3.3 GB download) | 132.9 s |
| GPU memory | 3.36 GiB allocated after load, 4.62 GiB peak |
| Inference, warm | 0.53 s per prompt on a 640 x 480 image |
| `/segment` round trip from the robot side | 1.7-1.8 s warm, 3.8 s first call |

The round trip is dominated by the response size: the server runs with
`confidence_threshold=0.0` and returns every candidate (200 masks of
640 x 480, about 61 MB). Filtering on the server side is a later
optimisation.

## Not in the repository

Weights, the Hugging Face cache, `uv` environments, Python installs and
tokens stay under `/workspace` on the GPU container.
