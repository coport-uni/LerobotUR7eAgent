# Purpose: explain a B3 run (issue #55) with figures, from the inputs.npz
# that verify_capx_graspnet.py saved (depth, intrinsics K, SAM3 mask, the
# GraspNet grasp poses and scores). No server, no robot. For each run it
# writes explain.png into the run folder:
#   (1) the pipeline: frame -> SAM3 mask -> depth points -> GraspNet;
#   (2) the colour frame with the mask and every grasp as a gripper
#       outline, coloured by score, the best five numbered;
#   (3) a zoom on the object with the same outlines;
#   (4)-(5) the object's 3D points (camera frame) with the gripper
#       outlines from two side viewpoints 90 degrees apart;
#   (6) the score histogram and the on-object check per grasp.
# The gripper outline is the Franka hand Contact-GraspNet was trained
# with: grasp origin at the hand base, approach along +z, fingers at
# +/-4 cm along x, finger tips 0.1034 m out (the "between the fingertips"
# point the on-object check uses).
#   uv run --no-project --with matplotlib --with numpy \
#       --with opencv-python-headless python claude_test/plot_b3_grasps.py \
#       docs/verification/2026-12-17_capx_B3_graspnet_cylinder ...
# ruff: noqa: E501 (claude_test waiver)
import json
import sys
from pathlib import Path

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402

font_file = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
font_manager.fontManager.addfont(font_file)
plt.rcParams["font.family"] = font_manager.FontProperties(
    fname=font_file
).get_name()
plt.rcParams["axes.unicode_minus"] = False

gripper_depth_m = 0.1034
finger_half_width_m = 0.04
palm_m = 0.066
margin_px = 6
depth_tolerance_m = 0.03  # verify_capx_graspnet.py default
best_n = 5


def gripper_lines(pose):
    """Gripper outline as 3D segments in the camera frame."""
    local = np.array(
        [
            [0, 0, 0],
            [0, 0, palm_m],
            [-finger_half_width_m, 0, palm_m],
            [finger_half_width_m, 0, palm_m],
            [-finger_half_width_m, 0, gripper_depth_m],
            [finger_half_width_m, 0, gripper_depth_m],
        ]
    )
    pts = local @ pose[:3, :3].T + pose[:3, 3]
    return [
        (pts[0], pts[1]),
        (pts[2], pts[3]),
        (pts[2], pts[4]),
        (pts[3], pts[5]),
    ]


def project(p, k):
    return np.array(
        [p[0] * k[0, 0] / p[2] + k[0, 2], p[1] * k[1, 1] / p[2] + k[1, 2]]
    )


def on_object(pose, depth, k, mask):
    centre = pose[:3, 3] + gripper_depth_m * pose[:3, 2]
    u, v = np.round(project(centre, k)).astype(int)
    h, w = mask.shape
    grown = cv2.dilate(
        mask.astype(np.uint8), np.ones((2 * margin_px + 1,) * 2, np.uint8)
    )
    if not (0 <= u < w and 0 <= v < h) or not grown[v, u]:
        return False, centre
    win = depth[
        max(0, v - margin_px) : v + margin_px + 1,
        max(0, u - margin_px) : u + margin_px + 1,
    ]
    valid = win[win > 0]
    return bool(
        valid.size and np.min(np.abs(valid - centre[2])) <= depth_tolerance_m
    ), centre


def main(run_dir: Path) -> None:
    data = np.load(run_dir / "inputs.npz")
    depth, k, mask = data["depth"], data["K"], data["mask"].astype(bool)
    grasps, scores = data["grasps"], data["scores"]
    summary = json.loads((run_dir / "summary.json").read_text())
    rgb = cv2.cvtColor(
        cv2.imread(str(run_dir / "color.png")), cv2.COLOR_BGR2RGB
    )
    order = np.argsort(scores)[::-1]
    cmap = plt.get_cmap("plasma")
    norm = plt.Normalize(scores.min(), scores.max())
    checks = [on_object(g, depth, k, mask) for g in grasps]

    fig = plt.figure(figsize=(18, 11.5))
    fig.suptitle(
        f"B3 Contact-GraspNet 결과: '{summary['prompt']}'  (SAM3 점수 {summary['sam3_score']}, grasp {len(grasps)}개, 물체 위 {summary['on_object']}개)",
        fontsize=16,
    )

    # (1) pipeline
    ax = fig.add_subplot(2, 3, 1)
    ax.axis("off")
    steps = [
        (
            "① RealSense 한 장",
            "컬러 640×480 + 정렬된 깊이(m) + 내부 파라미터 K",
        ),
        (
            "② SAM3 /segment",
            f"문장 '{summary['prompt']}' → 마스크 후보 중 점수 최고\n점수 {summary['sam3_score']}, {summary['mask_pixels']} px, 깊이 유효 {summary['mask_valid_depth_fraction'] * 100:.0f} %",
        ),
        (
            "③ Contact-GraspNet /plan",
            f"깊이 → 3D 점구름, 마스크 안 점을 물체로 지정\n물체 표면 접점마다 6자유도 grasp + 점수(0~1)\n{len(grasps)}개, 점수 최고 {scores.max():.3f}, 중앙 {np.median(scores):.3f}, {summary['plan_s']} s",
        ),
        (
            "④ 물체 위 검사 (이 스크립트)",
            f"손끝 사이 점 = 원점 + 0.1034 m × 접근축\n이 점이 마스크(+{margin_px} px) 안에 투영되고\n그 자리 깊이와 {depth_tolerance_m * 100:.0f} cm 이내면 '물체 위'\n→ {summary['on_object']}/{len(grasps)}",
        ),
    ]
    y = 0.95
    for title, body in steps:
        ax.text(0.02, y, title, fontsize=13, weight="bold", va="top")
        ax.text(0.06, y - 0.06, body, fontsize=10.5, va="top")
        y -= 0.25
    ax.set_title("계산 과정", fontsize=13)

    # (2) full frame with grasps
    ax = fig.add_subplot(2, 3, 2)
    overlay = rgb.copy()
    overlay[mask] = (
        0.55 * overlay[mask] + 0.45 * np.array([0, 120, 255])
    ).astype(np.uint8)
    ax.imshow(overlay)
    for rank, i in enumerate(order[::-1]):
        col = cmap(norm(scores[i]))
        for a, b in gripper_lines(grasps[i]):
            pa, pb = project(a, k), project(b, k)
            ax.plot([pa[0], pb[0]], [pa[1], pb[1]], color=col, lw=1.2)
    for rank, i in enumerate(order[:best_n], 1):
        c = project(grasps[i][:3, 3] + gripper_depth_m * grasps[i][:3, 2], k)
        ax.text(
            c[0] + 4,
            c[1] - 4,
            str(rank),
            color="white",
            fontsize=10,
            weight="bold",
            bbox=dict(fc="black", alpha=0.6, pad=1),
        )
    ax.set_title(
        "전체 화면: 파랑 = SAM3 마스크, 선 = grasp (색 = 점수)", fontsize=12
    )
    ax.axis("off")
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    fig.colorbar(sm, ax=ax, fraction=0.035, pad=0.01, label="GraspNet 점수")

    # (3) zoom
    ax = fig.add_subplot(2, 3, 3)
    vs, us = np.nonzero(mask)
    pad = 70
    u0, u1 = max(0, us.min() - pad), min(rgb.shape[1], us.max() + pad)
    v0, v1 = max(0, vs.min() - pad), min(rgb.shape[0], vs.max() + pad)
    ax.imshow(overlay[v0:v1, u0:u1], extent=(u0, u1, v1, v0))
    for i in order[::-1]:
        col = cmap(norm(scores[i]))
        lw = 2.4 if i in order[:best_n] else 0.8
        for a, b in gripper_lines(grasps[i]):
            pa, pb = project(a, k), project(b, k)
            ax.plot([pa[0], pb[0]], [pa[1], pb[1]], color=col, lw=lw)
    for rank, i in enumerate(order[:best_n], 1):
        c = project(grasps[i][:3, 3] + gripper_depth_m * grasps[i][:3, 2], k)
        ax.plot(c[0], c[1], "o", ms=5, mfc="white", mec="black")
        ax.text(
            c[0] + 3,
            c[1] - 3,
            str(rank),
            color="white",
            fontsize=11,
            weight="bold",
            bbox=dict(fc="black", alpha=0.6, pad=1),
        )
    ax.set_xlim(u0, u1)
    ax.set_ylim(v1, v0)
    ax.set_title(
        f"물체 확대: 굵은 선 = 점수 상위 {best_n}개, 흰 점 = 손끝 사이 점",
        fontsize=12,
    )
    ax.axis("off")

    # (4)-(5) 3D
    grown = cv2.dilate(
        mask.astype(np.uint8), np.ones((61, 61), np.uint8)
    ).astype(bool)
    vv, uu = np.nonzero(grown & (depth > 0))
    z = depth[vv, uu]
    pts = np.stack(
        [(uu - k[0, 2]) * z / k[0, 0], (vv - k[1, 2]) * z / k[1, 1], z], 1
    )
    obj = mask[vv, uu]
    colors = rgb[vv, uu] / 255.0
    for n, (elev, azim, label) in enumerate(
        [(12, -15, "옆에서 본 3D (A)"), (12, 75, "옆에서 본 3D (B, 90° 돌림)")]
    ):
        ax = fig.add_subplot(2, 3, 4 + n, projection="3d")
        step = 3
        ax.scatter(
            pts[~obj][::step, 0],
            pts[~obj][::step, 1],
            pts[~obj][::step, 2],
            s=0.5,
            c=colors[~obj][::step],
            alpha=0.35,
        )
        ax.scatter(
            pts[obj][::2, 0],
            pts[obj][::2, 1],
            pts[obj][::2, 2],
            s=1.5,
            c=[(0.1, 0.45, 1.0)],
        )
        for i in order[::-1]:
            col = cmap(norm(scores[i]))
            lw = 2.2 if i in order[:best_n] else 0.7
            for a, b in gripper_lines(grasps[i]):
                ax.plot(
                    [a[0], b[0]], [a[1], b[1]], [a[2], b[2]], color=col, lw=lw
                )
        centre = pts[obj].mean(0)
        r = max(0.09, float(np.ptp(pts[obj], 0).max()) * 1.2)
        ax.set_xlim(centre[0] - r, centre[0] + r)
        ax.set_ylim(centre[1] - r, centre[1] + r)
        ax.set_zlim(centre[2] - r, centre[2] + r)
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel("x (m)", labelpad=6)
        ax.set_ylabel("y (m)", labelpad=6)
        ax.set_zlabel("깊이 z (m)", labelpad=6)
        ax.tick_params(labelsize=8)
        ax.set_title(
            f"{label}\n카메라 좌표, 파랑 = 물체 점", fontsize=12, pad=14
        )

    # (6) scores and the on-object check
    ax = fig.add_subplot(2, 3, 6)
    ok = np.array([c[0] for c in checks])
    ax.hist(
        [scores[ok], scores[~ok]],
        bins=12,
        stacked=True,
        color=["#2b8a3e", "#c92a2a"],
        label=[f"물체 위 {ok.sum()}", f"벗어남 {(~ok).sum()}"],
    )
    ax.set_xlabel("GraspNet 점수 (모델이 성공 가능성으로 매긴 값, 0~1)")
    ax.set_ylabel("grasp 수")
    ax.legend()
    best = order[0]
    bc = checks[best][1]
    ax.set_title("점수 분포와 물체 위 검사", fontsize=12)
    ax.text(
        0.02,
        0.97,
        f"1번 grasp: 점수 {scores[best]:.3f}\n손끝 사이 점 (카메라 좌표, m)\n  x {bc[0]:+.3f}  y {bc[1]:+.3f}  z {bc[2]:.3f}\n카메라까지 {np.linalg.norm(bc):.3f} m",
        transform=ax.transAxes,
        va="top",
        fontsize=10,
        bbox=dict(fc="white", alpha=0.8),
    )
    fig.subplots_adjust(
        left=0.02, right=0.98, top=0.91, bottom=0.05, wspace=0.18, hspace=0.22
    )
    fig.savefig(run_dir / "explain.png", dpi=110)
    print(f"{run_dir}/explain.png: on object {ok.sum()}/{len(ok)}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        main(Path(arg))
