"""Start CaP-X's Contact-GraspNet server on a GPU host without X11 or EGL.

``contact_graspnet_pytorch/data.py`` imports ``scene_renderer`` (pyrender,
then pyglet, which needs X11 or EGL) at module level, but only its
training-time ``PointCloudReader`` renders; the grasp estimator the
server runs uses the point-cloud functions of ``data.py`` alone. The GPU
container has neither library and no root to install them, so this
launcher registers a stand-in ``scene_renderer`` whose ``SceneRenderer``
raises if anything ever builds it, puts CaP-X and the model on
``sys.path``, and runs the unmodified server script with the command
line it was given (``--host``, ``--port``).

GraspNet off since 2026-12-18 (user decision): ``start_servers.sh`` no
longer starts this server; kept as the record of spec B3.
"""

import runpy
import sys
import types
from pathlib import Path

repo_dir = Path(__file__).resolve().parents[2]
capx_dir = repo_dir / "external" / "cap-x"
vendor_dir = capx_dir / "capx" / "third_party" / "contact_graspnet_pytorch"
serving_dir = capx_dir / "capx" / "serving"
server_script = serving_dir / "launch_contact_graspnet_server.py"
renderer_module = "contact_graspnet_pytorch.scene_renderer"


class SceneRenderer:
    """Stand-in for the training renderer; the server never builds one."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise RuntimeError(
            "scene rendering is not available in the GraspNet server "
            "environment (no X11/EGL); only training uses it"
        )


def install() -> None:
    """Make CaP-X and the model importable without the renderer."""
    for path in (
        capx_dir,
        vendor_dir,
        vendor_dir / "Pointnet_Pointnet2_pytorch",
    ):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    stand_in = types.ModuleType(renderer_module)
    stand_in.SceneRenderer = SceneRenderer
    sys.modules[renderer_module] = stand_in


def main() -> None:
    """Run the CaP-X server script as ``__main__`` with this argv."""
    install()
    sys.argv[0] = str(server_script)
    runpy.run_path(str(server_script), run_name="__main__")


if __name__ == "__main__":
    main()
