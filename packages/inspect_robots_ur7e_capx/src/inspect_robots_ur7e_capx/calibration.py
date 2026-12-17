"""Eye-to-hand calibration of the fixed RealSense with a ChArUco board.

The board is fixed to the Hand-E and moves with the flange; the camera
is fixed. For every robot pose the camera sees the board
(``board_to_camera`` from ChArUco detection and PnP) and the controller
reports the flange (``flange_to_base`` from forward kinematics). Then

    board_to_camera = base_to_camera . flange_to_base . board_to_flange

for unknown, constant ``base_to_camera`` and ``board_to_flange``. This
is OpenCV's robot-world/hand-eye problem with the roles renamed: the
board plays OpenCV's camera, the flange its gripper, and the real
camera its world. The result the ``capx`` helpers use is the inverse,
``camera_to_base``.

The board must match ``claude_test/make_charuco_pdf.py``. Printers here
shrink it unevenly even at "actual size", so detection takes the
measured print scale along the board's x (7 squares) and y (5 squares)
and scales the object points before PnP.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt

board_squares = (7, 5)
board_square_m = 0.038
board_marker_m = 0.028
board_dictionary = cv2.aruco.DICT_4X4_50
# A pose with fewer interior corners than this is too ill-posed for PnP.
min_corners = 6
min_samples = 3
# The board on the C2 holder, measured by the user on 2026-12-17: 7
# squares 263 mm against 266 mm in the PDF (5 squares about 190 mm). The
# 20 C2 views fit an x/y ratio of 1.0008 and an even scale of 0.985 on the
# robot motion, so the print is even: the longer 7-square length sets
# both axes. The uneven 258 x 188 mm read on 2026-12-16 gave a 4.1 mm
# mean hand-eye residual against 0.87 mm with this value.
measured_print_scale = (263.0 / 266.0, 263.0 / 266.0)
no_print_scale = (1.0, 1.0)


def make_board(square_m: float = board_square_m) -> cv2.aruco.CharucoBoard:
    """The calibration board; pass the measured square size if it differs.

    The marker keeps the printed marker-to-square ratio.
    """
    marker_m = square_m * board_marker_m / board_square_m
    dictionary = cv2.aruco.getPredefinedDictionary(board_dictionary)
    return cv2.aruco.CharucoBoard(board_squares, square_m, marker_m, dictionary)


def to_matrix(
    rotation: npt.ArrayLike, translation: npt.ArrayLike
) -> npt.NDArray[np.float64]:
    """4 x 4 transform from a rotation (3x3 or Rodrigues) and a vector."""
    rotation = np.asarray(rotation, dtype=np.float64)
    if rotation.shape != (3, 3):
        rotation = cv2.Rodrigues(rotation.reshape(3))[0]
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = np.asarray(translation, dtype=np.float64).reshape(3)
    return matrix


def detect_board(
    image_rgb: npt.NDArray[np.uint8],
    camera_matrix: npt.NDArray[np.float64],
    distortion: npt.ArrayLike,
    board: cv2.aruco.CharucoBoard | None = None,
    print_scale: tuple[float, float] = no_print_scale,
) -> tuple[npt.NDArray[np.float64], int] | None:
    """Board pose in the camera frame, or None if too few corners.

    Args:
        image_rgb: Colour image, RGB.
        camera_matrix: 3 x 3 intrinsics of that image.
        distortion: Distortion coefficients of that image.
        board: Board definition; the printed PDF board by default.
        print_scale: Printed size over the PDF size along the board's
            x and y axes, e.g. ``measured_print_scale``.

    Returns:
        ``(board_to_camera, corner_count)``: the 4 x 4 transform taking
        board-frame points (metres) to camera-frame points.
    """
    board = board or make_board()
    detector = cv2.aruco.CharucoDetector(board)
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    corners, ids, _, _ = detector.detectBoard(gray)
    if ids is None or len(ids) < min_corners:
        return None
    object_points, image_points = board.matchImagePoints(corners, ids)
    object_points = object_points.reshape(-1, 3) * np.array(
        [print_scale[0], print_scale[1], 1.0], dtype=np.float32
    )
    ok, rvec, tvec = cv2.solvePnP(
        object_points,
        image_points,
        camera_matrix,
        np.asarray(distortion, dtype=np.float64),
        flags=cv2.SOLVEPNP_ITERATIVE,
    )
    if not ok:
        return None
    return to_matrix(rvec, tvec), int(len(ids))


@dataclass(frozen=True)
class EyeToHandResult:
    """Solved transforms and their residual over the samples.

    Attributes:
        camera_to_base: Camera-frame points to base-frame points.
        board_to_flange: Board-frame points to flange-frame points.
        residual_mm: Per-sample distance between the measured board
            origin in the camera frame and the one the solution
            predicts.
        residual_deg: Per-sample rotation angle between the two.
    """

    camera_to_base: npt.NDArray[np.float64]
    board_to_flange: npt.NDArray[np.float64]
    residual_mm: npt.NDArray[np.float64]
    residual_deg: npt.NDArray[np.float64]


def _rotation_deg(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]):
    cos = (np.trace(a[:3, :3].T @ b[:3, :3]) - 1.0) / 2.0
    return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))


def solve_eye_to_hand(
    board_to_camera: Sequence[npt.NDArray[np.float64]],
    flange_to_base: Sequence[npt.NDArray[np.float64]],
) -> EyeToHandResult:
    """Solve the fixed-camera calibration from paired poses.

    Args:
        board_to_camera: Board pose seen by the camera, per sample.
        flange_to_base: Flange pose from forward kinematics, per sample.

    Returns:
        The two constant transforms and the per-sample residuals.

    Raises:
        ValueError: With fewer than ``min_samples`` pairs.
    """
    if len(board_to_camera) != len(flange_to_base):
        raise ValueError("need one flange pose per board pose")
    if len(board_to_camera) < min_samples:
        raise ValueError(f"need at least {min_samples} poses")
    # OpenCV names: world2cam = camera_to_board (real camera = "world",
    # board = "cam"); base2gripper = base_to_flange.
    camera_to_board = [np.linalg.inv(m) for m in board_to_camera]
    base_to_flange = [np.linalg.inv(m) for m in flange_to_base]
    r_base2world, t_base2world, r_gripper2cam, t_gripper2cam = (
        cv2.calibrateRobotWorldHandEye(
            [m[:3, :3] for m in camera_to_board],
            [m[:3, 3].reshape(3, 1) for m in camera_to_board],
            [m[:3, :3] for m in base_to_flange],
            [m[:3, 3].reshape(3, 1) for m in base_to_flange],
        )
    )
    base_to_camera = to_matrix(r_base2world, t_base2world)
    flange_to_board = to_matrix(r_gripper2cam, t_gripper2cam)
    board_to_flange = np.linalg.inv(flange_to_board)
    residual_mm, residual_deg = [], []
    for measured, flange in zip(board_to_camera, flange_to_base, strict=True):
        predicted = base_to_camera @ flange @ board_to_flange
        residual_mm.append(
            float(np.linalg.norm(predicted[:3, 3] - measured[:3, 3]) * 1000)
        )
        residual_deg.append(_rotation_deg(predicted, measured))
    return EyeToHandResult(
        camera_to_base=np.linalg.inv(base_to_camera),
        board_to_flange=board_to_flange,
        residual_mm=np.asarray(residual_mm),
        residual_deg=np.asarray(residual_deg),
    )


def save_result(
    path: str | Path,
    result: EyeToHandResult,
    *,
    square_m: float,
    samples: int,
    print_scale: tuple[float, float] = no_print_scale,
    note: str = "",
) -> None:
    """Write the result as the JSON the ``ur7e_capx`` embodiment reads."""
    payload = {
        "camera_to_base": result.camera_to_base.round(6).tolist(),
        "board_to_flange": result.board_to_flange.round(6).tolist(),
        "residual_mm_mean": round(float(result.residual_mm.mean()), 3),
        "residual_mm_max": round(float(result.residual_mm.max()), 3),
        "residual_deg_mean": round(float(result.residual_deg.mean()), 4),
        "square_m": square_m,
        "print_scale_xy": [round(v, 5) for v in print_scale],
        "samples": samples,
        "note": note,
    }
    Path(path).write_text(json.dumps(payload, indent=2))
