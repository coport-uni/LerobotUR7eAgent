# Issue #35: render the eye-to-hand calibration ChArUco board as an
# A4-landscape PDF at exact scale, with a 100 mm scale bar and a label.
# Kept until the calibration script owns the board definition.
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

squares_x, squares_y = 7, 5
square_mm, marker_mm = 38.0, 28.0
dictionary_id = cv2.aruco.DICT_4X4_50
dictionary_name = "DICT_4X4_50"
page_mm = (297.0, 210.0)
# 24 px per mm makes every square (912 px), marker (672 px) and marker
# bit cell (112 px) a whole number of pixels, so nothing is resampled.
px_per_mm = 24
mm_per_inch = 25.4
scale_bar_mm = 100.0
default_out_dir = "docs/calibration"
file_stem = "charuco_7x5_38mm_a4"


def mm_to_px(length_mm: float) -> int:
    """Convert millimetres on paper to whole pixels."""
    return round(length_mm * px_per_mm)


def render_board() -> np.ndarray:
    """Draw the board, scale bar and label on a white A4 page."""
    dictionary = cv2.aruco.getPredefinedDictionary(dictionary_id)
    board = cv2.aruco.CharucoBoard(
        (squares_x, squares_y),
        square_mm / 1000,
        marker_mm / 1000,
        dictionary,
    )
    board_size = (
        mm_to_px(squares_x * square_mm),
        mm_to_px(squares_y * square_mm),
    )
    board_image = board.generateImage(board_size, marginSize=0, borderBits=1)

    page_w, page_h = mm_to_px(page_mm[0]), mm_to_px(page_mm[1])
    page = np.full((page_h, page_w), 255, dtype=np.uint8)
    left = (page_w - board_size[0]) // 2
    top = (page_h - board_size[1]) // 2
    page[top : top + board_size[1], left : left + board_size[0]] = board_image

    bar_y = top // 2
    bar_x0 = left
    bar_x1 = left + mm_to_px(scale_bar_mm)
    tick = mm_to_px(1.5)
    line = mm_to_px(0.3)
    cv2.line(page, (bar_x0, bar_y), (bar_x1, bar_y), 0, line)
    for x in (bar_x0, bar_x1):
        cv2.line(page, (x, bar_y - tick), (x, bar_y + tick), 0, line)
    cv2.putText(
        page,
        f"{scale_bar_mm:.0f} mm",
        (bar_x1 + mm_to_px(3), bar_y + mm_to_px(1)),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.4,
        0,
        6,
        cv2.LINE_AA,
    )
    label = (
        f"ChArUco {squares_x}x{squares_y}  square {square_mm:.0f} mm  "
        f"marker {marker_mm:.0f} mm  {dictionary_name}  |  print at 100% "
        f"(actual size), A4 landscape  |  check: 5 squares = "
        f"{5 * square_mm:.0f} mm"
    )
    cv2.putText(
        page,
        label,
        (left, top + board_size[1] + (page_h - top - board_size[1]) // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.0,
        0,
        5,
        cv2.LINE_AA,
    )
    return page


def check_board(page: np.ndarray) -> None:
    """Detect the rendered board and report the corner count and pitch."""
    dictionary = cv2.aruco.getPredefinedDictionary(dictionary_id)
    board = cv2.aruco.CharucoBoard(
        (squares_x, squares_y),
        square_mm / 1000,
        marker_mm / 1000,
        dictionary,
    )
    detector = cv2.aruco.CharucoDetector(board)
    corners, ids, _, _ = detector.detectBoard(page)
    expected = (squares_x - 1) * (squares_y - 1)
    found = 0 if ids is None else len(ids)
    print(f"detected corners: {found} / {expected}")
    if found >= 2:
        points = corners.reshape(-1, 2)
        pitch_px = np.median(np.abs(np.diff(points[:, 0])))
        print(f"corner pitch: {pitch_px / px_per_mm:.3f} mm")


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else default_out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = render_board()
    check_board(page)
    dpi = px_per_mm * mm_per_inch
    pdf_path = out_dir / f"{file_stem}.pdf"
    Image.fromarray(page).save(pdf_path, resolution=dpi)
    preview = cv2.resize(page, None, fx=0.125, fy=0.125)
    cv2.imwrite(str(out_dir / f"{file_stem}_preview.png"), preview)
    print(f"wrote {pdf_path} ({dpi:.1f} dpi, page {page_mm} mm)")


if __name__ == "__main__":
    main()
