# Purpose: save the controller's payload settings and the wrist force
# sensor readings before the payload is estimated (issue #46, Task 23),
# read-only over RTDE receive (no control script, no motion). The TCP
# offset is derived from the controller's TCP pose and the joint FK.
#   .venv/bin/python claude_test/read_payload_state.py [--name before]
import argparse
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots_ur7e_capx.ik import flange_pose
from rtde_receive import RTDEReceiveInterface

robot_ip = "192.168.1.238"
samples = 50
sample_s = 0.02


def main(name: str) -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_payload_estimate")
    out_dir.mkdir(parents=True, exist_ok=True)
    receive = RTDEReceiveInterface(robot_ip)
    try:
        raw, tcp_force = [], []
        for _ in range(samples):
            raw.append(receive.getFtRawWrench())
            tcp_force.append(receive.getActualTCPForce())
            time.sleep(sample_s)
        joints = np.asarray(receive.getActualQ())
        tcp = np.asarray(receive.getActualTCPPose())
        state = {
            "taken": datetime.datetime.now().isoformat(timespec="seconds"),
            "payload_kg": receive.getPayload(),
            "payload_cog_m": list(receive.getPayloadCog()),
            "payload_inertia": list(receive.getPayloadInertia()),
            "joints_deg": np.round(np.degrees(joints), 3).tolist(),
            "tcp_pose": np.round(tcp, 5).tolist(),
            "ft_raw_mean": np.round(np.mean(raw, 0), 3).tolist(),
            "ft_raw_std": np.round(np.std(raw, 0), 3).tolist(),
            "tcp_force_mean": np.round(np.mean(tcp_force, 0), 3).tolist(),
        }
    finally:
        receive.disconnect()
    flange = flange_pose(joints)
    tcp_matrix = np.eye(4)
    tcp_matrix[:3, :3] = cv2.Rodrigues(tcp[3:])[0]
    tcp_matrix[:3, 3] = tcp[:3]
    offset = np.linalg.inv(flange) @ tcp_matrix
    state["tcp_offset_from_fk_m"] = np.round(offset[:3, 3], 4).tolist()
    turn = cv2.Rodrigues(offset[:3, :3])[0]
    state["tcp_offset_rotation_deg"] = round(
        float(np.degrees(np.linalg.norm(turn))), 3
    )
    (out_dir / f"{name}.json").write_text(json.dumps(state, indent=1))
    print(json.dumps(state, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="before")
    main(parser.parse_args().name)
