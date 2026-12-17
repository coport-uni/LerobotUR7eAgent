# Calibration board

Board for the eye-to-hand calibration of the RealSense (spec C2): ChArUco
7 x 5, 38 mm squares, 28 mm markers, `DICT_4X4_50`, on A4 landscape.

| File | What |
| --- | --- |
| `charuco_7x5_38mm_a4.pdf` | The board, made by `claude_test/make_charuco_pdf.py` |
| `charuco_7x5_38mm_a4_preview.png` | Preview of the PDF |
| `charuco_7x5_38mm_a4_real.pdf` | The board as printed for use (same layout, with a 100 mm scale bar and a caption) |
| `UR7e_CaPX_보드홀더_설계사양서.md`, `.pdf` | Board holder design spec (Korean), edition 1 |
| `fig_*.svg`, `part_*.svg`, `photo_position.png` | Figures of the spec, drawn by `claude_test/make_board_holder_figs.py` |
| `q6_camera_side_check.png` | The camera-side clearance question asked before the design |
| `board_mount_guide.png` | First sketch of the mounting (2026-12-16), replaced by the spec |
| `realsense_camera_to_base.json` | C2 result (2026-12-17): camera-to-base transform, the `ur7e_capx` `extrinsics_file` |
| `KakaoTalk_20261217_135147346.jpg` | The board on the holder, photo by the user (a person at the edge blurred) |

## The printed board is smaller (first reading, superseded)

Measured on the board in use (2026-12-16): 7 squares are 258 mm and
5 squares 188 mm, against 266 and 190 mm in the PDF. A reprint at
actual size came out wrong as well, so the scale is corrected in
software instead. The board's homography in a RealSense frame gives
an x/y ratio of 0.982, the ruler 0.980.

`inspect_robots_ur7e_capx.calibration.detect_board` takes
`print_scale=(x, y)`, the printed size over the PDF size along the
board's 7-square (x) and 5-square (y) axes, and scales the board points
before PnP. `measured_print_scale` holds the values above. In a
synthetic test at 0.65 m the board origin is off by 23.6 mm without the
correction, 9.8 mm with a single 98 % scale and 0.1 mm with separate x
and y scales. Measure both lengths again for any other print.

## C2 result and the corrected scale (2026-12-17)

The C2 run with the board on the holder (20 poses, all 24 corners each)
showed that the reading above was wrong. With (258/266, 188/190) the
hand-eye residual was 4.1 mm on average (1.27 deg). A free x/y ratio
fits 1.0008 over the 20 views: this print is even. The user measured
the mounted board again: 7 squares 263 mm (5 squares about 190 mm).
`measured_print_scale` is now (263/266, 263/266), 37.57 mm squares.

| Result | Value |
|---|---|
| Hand-eye residual | 0.87 mm mean, 2.06 mm max, 0.27 deg mean |
| Leave one out | at most 0.88 mm, 0.12 deg |
| Lens in the base frame | (0.471, -0.515, 0.545) m |
| File | `realsense_camera_to_base.json` (the `ur7e_capx` extrinsics file) |

Evidence: `docs/verification/2026-12-17_capx_C2_poses/run_board/`.

## Mounting

See `UR7e_CaPX_보드홀더_설계사양서.md`. In short:

- The plate is 297 x 196 mm, printed in PETG as two halves joined by
  interlocking teeth, because A4 does not fit a 200 x 200 mm bed. A bar
  on the back, bolted to four bosses, keeps the halves flush.
- The paper is trimmed to 297 x 196 mm and held by two clamp strips in
  its side margins, with M4 bolts; no glue.
- The Hand-E rubber pads grip a 40 mm block; 0.8 mm pockets for the
  pads stop it from slipping out. The arm leaves the block 27 mm below
  the fingertips and runs toward the camera (-y) to the bar.
- The plate is tilted 25 deg back from vertical, its top edge 60 mm
  above the fingertips and 20 mm from the gripper body. Nothing sticks
  out of the camera side of the body there (checked by the user).
- 12 MISUMI SFB-M4X12 bolts and 12 nuts, about 330 g in all: change the
  controller payload for C2.
- At home the board centre is 0.444 m from the lens, 31.6 deg off its
  normal, at the bottom of the image; centre the C2 poses near TCP
  z 0.20-0.25 m and never go below TCP z 0.15 m (the plate's lower edge
  is about 98 mm below the TCP).

The exact placement does not matter, because the calibration solves
it; the board must not move. Keep the gripper closed during C2.
