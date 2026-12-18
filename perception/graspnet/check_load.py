"""Load Contact-GraspNet once on the GPU and plan on a bundled scene.

Run inside the GraspNet environment on the GPU container, before the
HTTP server is started. It builds the model the way CaP-X's
``launch_contact_graspnet_server.py`` does (same config, same
checkpoint), then plans grasps for every object of the scene that ships
with contact_graspnet_pytorch, and prints time, memory and the result.

GraspNet off since 2026-12-18 (user decision): ``start_servers.sh`` no
longer starts this server; kept as the record of spec B3.
"""

import time

import numpy as np
import torch
from serve import install, vendor_dir

install()

from capx.serving.launch_contact_graspnet_server import (  # noqa: E402
    load_contact_graspnet_config,
)
from contact_graspnet_pytorch.contact_grasp_estimator import (  # noqa: E402
    GraspEstimator,
)

bytes_per_gib = 1024**3
checkpoint_dir = vendor_dir / "checkpoints" / "contact_graspnet"
scene_file = vendor_dir / "test_data" / "0.npy"
# The same z range and passes the capx GraspNet client sends.
z_range = [0.2, 2.0]
forward_passes = 2


def main() -> None:
    """Build the model, plan for every object in one scene, print it."""
    print("torch", torch.__version__, "cuda", torch.version.cuda)
    print("device", torch.cuda.get_device_name(0))
    start = time.time()
    config = load_contact_graspnet_config(str(checkpoint_dir))
    estimator = GraspEstimator(config)
    checkpoint = torch.load(
        checkpoint_dir / "checkpoints" / "model.pt", weights_only=False
    )
    estimator.model.load_state_dict(checkpoint["model"], strict=True)
    print(
        f"load {time.time() - start:.1f} s, allocated "
        f"{torch.cuda.memory_allocated() / bytes_per_gib:.2f} GiB"
    )

    scene = np.load(scene_file, allow_pickle=True).item()
    segmap = scene["seg"]
    for attempt in range(2):
        start = time.time()
        pc_full, pc_segments, _ = estimator.extract_point_clouds(
            scene["depth"],
            scene["K"],
            segmap=segmap,
            z_range=z_range,
        )
        grasps, scores, _, _ = estimator.predict_scene_grasps(
            pc_full,
            pc_segments=pc_segments,
            local_regions=True,
            filter_grasps=True,
            forward_passes=forward_passes,
        )
        counts = {int(k): len(v) for k, v in grasps.items()}
        best = {
            int(k): round(float(np.max(v)), 3)
            for k, v in scores.items()
            if len(v)
        }
        print(
            f"plan {attempt}: {time.time() - start:.2f} s, "
            f"{len(pc_full)} points; grasps per object {counts}; "
            f"best score per object {best}"
        )
    peak = torch.cuda.max_memory_allocated() / bytes_per_gib
    print(f"peak allocated {peak:.2f} GiB")


if __name__ == "__main__":
    main()
