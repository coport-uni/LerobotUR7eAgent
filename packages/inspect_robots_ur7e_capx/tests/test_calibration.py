"""Spec A5: the eye-to-hand calibration recovers a known camera pose.

Board images are rendered with a pinhole model from a known
camera-to-base transform and a known board-to-flange mount, for robot
poses around home; the solver must return the transform it was built
from (spec A5: within 1 mm and 0.1 degree without noise).
"""

import math

import cv2
import numpy as np
from inspect_robots_ur7e_capx.calibration import (
    detect_board,
    make_board,
    solve_eye_to_hand,
    to_matrix,
)
from inspect_robots_ur7e_capx.embodiment import default_capx_home_deg
from inspect_robots_ur7e_capx.ik import tcp_pose

home = np.array([float(v) for v in default_capx_home_deg.split(",")])
# Calibration runs at 1280 x 720 (spec 3.4); the matrix is the D435i's
# measured 1280 x 720 colour intrinsics (2026-12-10).
image_size = (1280, 720)
camera_matrix = np.array([[911.2, 0.0, 644.0], [0.0, 910.9, 368.4], [0, 0, 1]])
no_distortion = np.zeros(5)
board_px_per_m = 4000
board_margin_px = 80
# An uneven print like the 258 x 188 mm reading of 2026-12-16 (97 % x
# 99 %), so the test keeps covering separate x and y scales.
uneven_print_scale = (258.0 / 266.0, 188.0 / 190.0)
wanted_samples = 25
joint_jitter_deg = 15.0
max_attempts = 400
background_gray = 120
supersample = 4
tolerance_mm = 1.0
tolerance_deg = 0.1
noisy_pixel_sigma = 2.0
noisy_joint_sigma_deg = 0.02
noisy_tolerance_mm = 5.0


def _look_at(eye: np.ndarray, target: np.ndarray) -> np.ndarray:
    """camera_to_base for a camera at ``eye`` looking at ``target``."""
    forward = (target - eye) / np.linalg.norm(target - eye)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    return to_matrix(np.column_stack([right, down, forward]), eye)


# The synthetic camera aims at the flange at home, so the jittered poses
# keep the board in view wherever home is.
true_camera_to_base = _look_at(
    np.array([1.35, 0.20, 0.85]), tcp_pose(home, (0.0, 0.0, 0.0))[:3, 3]
)


def _board_mount() -> np.ndarray:
    """board_to_flange that shows the board square-on to the camera at home.

    The board's centre sits 5 cm in front of the flange towards the
    camera; perturbing the joints then tilts it by up to tens of degrees.
    """
    flange = tcp_pose(home, (0.0, 0.0, 0.0))
    camera = true_camera_to_base
    board = make_board()
    columns, rows = board.getChessboardSize()
    half = np.array([columns, rows]) * board.getSquareLength() / 2
    centre = flange[:3, 3] - 0.05 * camera[:3, 2]
    origin = centre - half[0] * camera[:3, 0] - half[1] * camera[:3, 1]
    board_to_base = to_matrix(camera[:3, :3], origin)
    return np.linalg.inv(flange) @ board_to_base


true_board_to_flange = _board_mount()


def _board_sprite() -> tuple[np.ndarray, np.ndarray]:
    """Board image and the homography from board metres to its pixels."""
    board = make_board()
    size = (
        int(
            board.getChessboardSize()[0]
            * board.getSquareLength()
            * board_px_per_m
        )
        + 2 * board_margin_px,
        int(
            board.getChessboardSize()[1]
            * board.getSquareLength()
            * board_px_per_m
        )
        + 2 * board_margin_px,
    )
    sprite = board.generateImage(size, marginSize=board_margin_px)
    corners, ids, _, _ = cv2.aruco.CharucoDetector(board).detectBoard(sprite)
    object_points, image_points = board.matchImagePoints(corners, ids)
    homography, _ = cv2.findHomography(
        object_points.reshape(-1, 3)[:, :2], image_points.reshape(-1, 2)
    )
    return sprite, homography


def _render(
    sprite: np.ndarray,
    sprite_from_board: np.ndarray,
    board_to_camera: np.ndarray,
) -> np.ndarray:
    """Pinhole image of the board, supersampled like a real sensor.

    Warping straight to 640 x 480 aliases the 4000 px/m sprite and costs
    about 1 mm of PnP accuracy; rendering at ``supersample`` times the
    size and averaging down removes that.
    """
    scaled = camera_matrix.copy()
    scaled[:2] *= supersample
    scaled[:2, 2] += (supersample - 1) / 2
    plane = scaled @ board_to_camera[:3][:, [0, 1, 3]]
    big = cv2.warpPerspective(
        sprite,
        plane @ np.linalg.inv(sprite_from_board),
        (image_size[0] * supersample, image_size[1] * supersample),
        flags=cv2.INTER_LINEAR,
        borderValue=background_gray,
    )
    gray = cv2.resize(big, image_size, interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)


def _samples(pixel_sigma: float, joint_sigma_deg: float):
    rng = np.random.default_rng(7)
    sprite, sprite_from_board = _board_sprite()
    base_to_camera = np.linalg.inv(true_camera_to_base)
    measured, flanges = [], []
    for _ in range(max_attempts):
        joints = home + rng.uniform(-joint_jitter_deg, joint_jitter_deg, 6)
        flange = tcp_pose(joints, (0.0, 0.0, 0.0))
        board_to_camera = base_to_camera @ flange @ true_board_to_flange
        if board_to_camera[2, 3] <= 0:
            continue
        image = _render(sprite, sprite_from_board, board_to_camera)
        if pixel_sigma > 0:
            noise = rng.normal(0.0, pixel_sigma, image.shape)
            image = np.clip(image + noise, 0, 255).astype(np.uint8)
        found = detect_board(image, camera_matrix, no_distortion)
        if found is None:
            continue
        reported = joints + rng.normal(0.0, joint_sigma_deg, 6)
        measured.append(found[0])
        flanges.append(tcp_pose(reported, (0.0, 0.0, 0.0)))
        if len(measured) == wanted_samples:
            break
    assert len(measured) == wanted_samples, f"only {len(measured)} views"
    return measured, flanges


def _errors(result) -> tuple[float, float]:
    translation_mm = 1000 * np.linalg.norm(
        result.camera_to_base[:3, 3] - true_camera_to_base[:3, 3]
    )
    relative = result.camera_to_base[:3, :3].T @ true_camera_to_base[:3, :3]
    angle = math.degrees(
        math.acos(np.clip((np.trace(relative) - 1) / 2, -1.0, 1.0))
    )
    return float(translation_mm), angle


def test_recovers_camera_pose_without_noise() -> None:
    result = solve_eye_to_hand(*_samples(0.0, 0.0))
    translation_mm, angle = _errors(result)
    print(
        f"noise-free: camera {translation_mm:.3f} mm, {angle:.4f} deg; "
        f"residual mean {result.residual_mm.mean():.3f} mm"
    )
    assert translation_mm < tolerance_mm
    assert angle < tolerance_deg
    mount_mm = 1000 * np.linalg.norm(
        result.board_to_flange[:3, 3] - true_board_to_flange[:3, 3]
    )
    assert mount_mm < tolerance_mm


def test_noise_stays_within_a_few_millimetres() -> None:
    result = solve_eye_to_hand(
        *_samples(noisy_pixel_sigma, noisy_joint_sigma_deg)
    )
    translation_mm, angle = _errors(result)
    print(
        f"noisy: camera {translation_mm:.3f} mm, {angle:.4f} deg; "
        f"residual mean {result.residual_mm.mean():.3f} mm"
    )
    assert translation_mm < noisy_tolerance_mm


def test_print_scale_corrects_an_uneven_print() -> None:
    """A board printed at 97 % x 99 % sits where detection says it does."""
    sprite, sprite_from_board = _board_sprite()
    tilt = np.radians(35.0)
    rotation = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, np.cos(tilt), -np.sin(tilt)],
            [0.0, np.sin(tilt), np.cos(tilt)],
        ]
    )
    board_to_camera = to_matrix(rotation, [-0.13, -0.08, 0.65])
    stretch = np.diag([*uneven_print_scale, 1.0, 1.0])
    image = _render(sprite, sprite_from_board, board_to_camera @ stretch)
    errors_mm = {}
    for name, scale in (
        ("plain", (1.0, 1.0)),
        ("scaled", uneven_print_scale),
    ):
        found = detect_board(
            image, camera_matrix, no_distortion, print_scale=scale
        )
        assert found is not None
        errors_mm[name] = 1000 * np.linalg.norm(
            found[0][:3, 3] - board_to_camera[:3, 3]
        )
    print(f"board origin error: {errors_mm}")
    assert errors_mm["scaled"] < tolerance_mm
    assert errors_mm["plain"] > noisy_tolerance_mm
