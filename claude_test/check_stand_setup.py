# Stand install check (no robot motion): read the UR7e joints, TCP and
# safety state, one RealSense colour + median depth frame and the IMU
# gravity vector. Purpose: compare the installed D435i stand with
# docs/mounts spec and record the candidate home pose.
#   .venv/bin/python claude_test/check_stand_setup.py
import datetime
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
from inspect_robots_ur7e.kinematics import frame_points
from inspect_robots_ur7e.workspace import Workspace
from inspect_robots_ur7e_capx.realsense import RealSenseCamera

robot_ip = "192.168.1.238"
depth_frames = 30
out_dir = Path(
    f"docs/verification/{datetime.date.today().isoformat()}_capx_stand_check"
)


def read_robot() -> dict:
    import rtde_receive

    receive = rtde_receive.RTDEReceiveInterface(robot_ip)
    q = np.array(
        [receive.getActualQ() for _ in range(20) if not time.sleep(0.01)]
    )
    joints = np.degrees(q.mean(0))
    points = frame_points(joints, Workspace.tcp_offset_m)
    state = {
        "joints_deg": joints.round(3).tolist(),
        "joint_spread_deg": float(np.degrees(np.ptp(q, 0)).max()),
        "controller_tcp_pose": [
            round(v, 4) for v in receive.getActualTCPPose()
        ],
        "fk_tcp_m": points[-1].round(4).tolist(),
        "frames_m": points.round(3).tolist(),
        "robot_mode": receive.getRobotMode(),
        "safety_mode": receive.getSafetyMode(),
        "workspace_violation": Workspace().violation(joints),
    }
    receive.disconnect()
    return state


def read_accel() -> list[float] | None:
    pipeline, config = rs.pipeline(), rs.config()
    config.enable_stream(rs.stream.accel)
    try:
        pipeline.start(config)
        rows = []
        for _ in range(100):
            m = (
                pipeline.wait_for_frames()[0]
                .as_motion_frame()
                .get_motion_data()
            )
            rows.append((m.x, m.y, m.z))
        pipeline.stop()
        return np.mean(rows, 0).round(4).tolist()
    except RuntimeError as error:
        print("accel failed:", error)
        return None


def main() -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    try:
        result["robot"] = read_robot()
    except Exception as error:  # noqa: BLE001
        result["robot_error"] = repr(error)
    result["accel_m_s2"] = read_accel()
    if result["accel_m_s2"]:
        # Accel axes follow the depth camera: x right, y down, z forward;
        # at rest it reads the upward reaction, so down = -accel.
        down = -np.array(result["accel_m_s2"])
        down /= np.linalg.norm(down)
        result["tilt_down_deg"] = round(math.degrees(math.asin(down[2])), 2)
        result["roll_deg"] = round(
            math.degrees(math.atan2(down[0], down[1])), 2
        )
    camera = RealSenseCamera()
    camera.connect()
    try:
        time.sleep(1)
        stack = []
        for _ in range(depth_frames):
            time.sleep(1 / 30)
            frame = camera.read()
            stack.append(frame.depth_m())
        k = camera.intrinsics
    finally:
        camera.disconnect()
    cube = np.where(np.stack(stack) > 0, np.stack(stack), np.nan)
    depth = np.nan_to_num(np.nanmedian(cube, 0))
    result["intrinsics"] = np.asarray(k).round(3).tolist()
    result["valid_depth_pct"] = round(float((depth > 0).mean() * 100), 1)
    h, w = depth.shape
    result["centre_depth_m"] = round(
        float(
            np.median(depth[h // 2 - 5 : h // 2 + 5, w // 2 - 5 : w // 2 + 5])
        ),
        4,
    )
    cv2.imwrite(
        str(out_dir / "color.png"), cv2.cvtColor(frame.color, cv2.COLOR_RGB2BGR)
    )
    np.savez_compressed(out_dir / "depth.npz", depth=depth)
    view = cv2.applyColorMap(
        cv2.convertScaleAbs(depth, alpha=200), cv2.COLORMAP_JET
    )
    view[depth <= 0] = 0
    cv2.imwrite(str(out_dir / "depth.png"), view)
    (out_dir / "summary.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
