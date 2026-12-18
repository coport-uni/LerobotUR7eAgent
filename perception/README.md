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
| Contact-GraspNet `/plan` | 17044 | Switched off on 2026-12-18 (user decision: barely used in the spec C3 picks). Worked in spec B3: saved scenes, and a live RealSense frame on 2026-12-17 |

Ports 17046 and 17048 are spare. The servers have no authentication;
keep them on the lab network.

Switched off means: `setup.sh` no longer fetches or installs
Contact-GraspNet, `start_servers.sh` no longer starts it, and the
`ur7e_capx` policy no longer offers `plan_grasp`. The lines are commented
out and marked `GraspNet off`; `perception/graspnet/` is kept as it was
for spec B3. A GraspNet server started before the change keeps running
until it is stopped on the GPU machine.

Its gripper does not match the Hand-E either. Contact-GraspNet plans for
the Franka hand, which opens about 80 mm; the Hand-E opens about 50 mm:

- A grasp planned across more than 50 mm cannot be used, and
  `plan_grasp` returns poses and scores but no width, so the policy
  cannot filter such grasps out.
- On the 40 mm cube the Hand-E has about 5 mm of clearance a side, the
  Franka about 20 mm. A position error that the Franka absorbs can put a
  Hand-E finger on the cube.

This is a comparison of the dimensions, not a measured failure: no
planned pose has been executed as it is with the Hand-E.

## One-time setup on the GPU container

Only `/workspace` (a host bind mount) survives re-creating the
container (a `docker restart` keeps the rest too, but stops the
servers), so every tool, cache and environment lives there. From a
fresh clone:

```bash
git clone https://github.com/coport-uni/LerobotUR7eAgent.git \
    /workspace/LerobotUR7eAgent
bash /workspace/LerobotUR7eAgent/perception/setup.sh
```

`setup.sh` is idempotent and does:

1. writes `/workspace/capx_env.sh` (PATH, `UV_*` directories and
   `HF_HOME` under `/workspace`) unless it exists;
2. installs `uv` from its release tarball into `/workspace/.local/bin`
   after checking the published SHA-256 (the container has no `pip`);
3. `uv python install 3.12` (CaP-X declares Python 3.10-3.12);
4. fetches only `external/cap-x` and its `sam3` submodule (shallow);
5. `uv sync --frozen` in `perception/sam3`.

SAM3 also needs a read token of an account with access to
`facebook/sam3` in `$HF_HOME/token` (mode 600); `setup.sh` only warns
when it is missing. The checkpoint (`sam3.pt`, 3.3 GB) is downloaded on
first load. The Contact-GraspNet weights ship inside its repository.

## Run

```bash
/workspace/LerobotUR7eAgent/perception/start_servers.sh
```

Servers bind `0.0.0.0` (override with `PERCEPTION_HOST`), log to
`/workspace/logs/perception/<name>.log` and write a pid file next to
it. A server whose pid is still alive is left alone, so after a
restart the same command brings SAM3 back. SAM3 takes about 85 s to
load.

When switched on, GraspNet starts through
`perception/graspnet/serve.py`, not the CaP-X
script directly: `contact_graspnet_pytorch/data.py` imports its
training-time scene renderer (pyrender, then pyglet, which needs X11 or
EGL) at module level, and the GPU container has neither. `serve.py`
puts a stand-in renderer module in place (it raises if anything builds
it; the server never does) and then runs the unmodified CaP-X script.
`numpy` stays below 2.4 because the model calls `np.in1d`.

`perception/sam3/check_load.py` and `perception/graspnet/check_load.py`
load each model once without the server and print load time and GPU
memory; the GraspNet one also plans on the scene that ships with the
model.

## Measured (2026-12-10, RTX 3090)

| Item | Value |
|---|---|
| torch | 2.11.0+cu128 |
| SAM3 load (first run, includes the 3.3 GB download) | 132.9 s |
| SAM3 GPU memory | 3.36 GiB allocated after load, 4.62 GiB peak |
| SAM3 inference, warm | 0.53 s per prompt on a 640 x 480 image |
| `/segment` round trip from the robot side | 1.7-1.8 s warm, 3.8 s first call |
| GraspNet GPU memory (`check_load.py`, bundled scene) | 5.27 GiB peak |
| GraspNet plan, bundled scene, all 11 objects | 18.8 s |
| `/plan` round trip from the robot side, one object | 4.5-6.0 s (119-137 grasps) |
| Fresh install with warm caches (`setup.sh`) | 222 s; both servers up 93-211 s later |

The SAM3 round trip is dominated by the response size: the server runs
with `confidence_threshold=0.0` and returns every candidate (200 masks
of 640 x 480, about 61 MB). Filtering on the server side is a later
optimisation.

## Not in the repository

Weights, the Hugging Face cache, `uv` environments, Python installs and
tokens stay under `/workspace` on the GPU container.
