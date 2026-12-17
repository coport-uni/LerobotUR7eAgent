# Draws the figures of the C2 board holder spec (docs/calibration/) from one
# set of dimensions, and prints the derived numbers quoted in the spec.
# Run from the repo root: .venv/bin/python claude_test/make_board_holder_figs.py
# ruff: noqa: E501 (claude_test waiver: long Korean labels)
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

out = Path("docs/calibration")
font = "Noto Sans KR, Noto Sans CJK KR, WenQuanYi Zen Hei, sans-serif"

# Frame used throughout: origin at the centre of the fingertip ends, u
# toward the camera (finger motion axis, base -y at home), v along the
# plate width (base +x), h up toward the flange (base +z at home).
tilt = math.radians(25)
body_half = 33.0  # body half width along u at the plate top height
gap_top = 20.0
u_top, h_top = body_half + gap_top, 60.0  # rib back at the plate top edge
rib, skin, paper, strip_t = 8.0, 3.0, 0.1, 2.5
boss_h, bar_t, bump, pad_t = 9.0, 4.0, 2.0, 5.0
plate_len, plate_w = 196.0, 297.0
half_w = plate_w / 2
squares = (258.0, 188.0)
block_u, block_v, block_h = (-20.0, 20.0), 30.0, (-27.0, 23.0)
pocket = (25.0, 21.0, 0.8, -0.5)  # v, h, depth, lower edge h
arm_h = (-27.0, -41.0)
arm_v = 30.0
bar_s, bar_v = (38.0, 158.0), 56.0
boss_s, boss_v = (50.0, 146.0), 20.0
strip_w, strip_edge, strip_s = 12.0, 3.0, (3.0, 193.0)
clamp_s = (20.0, 98.0, 176.0)
clamp_v = half_w - strip_edge - strip_w / 2
teeth_n, teeth_depth, teeth_gap = 7, 12.0, 0.15
inner_rib_v, seam_rib_v = 80.0, 14.0


def plate_point(s, d):
    """Point on the plate side section: s down the slant, d off the rib back."""
    return (
        u_top + s * math.sin(tilt) + d * math.cos(tilt),
        h_top - s * math.cos(tilt) + d * math.sin(tilt),
    )


def s_at(h, d):
    return (h_top - h + d * math.sin(tilt)) / math.cos(tilt)


d_bar_front, d_bar_rear = -(boss_h - rib), -(boss_h - rib) - bar_t
d_pad_rear = d_bar_rear - pad_t
arm_mid_h = sum(arm_h) / 2
s_arm = s_at(arm_mid_h, d_bar_rear)
arm_bolt_s = (s_arm - 12.5, s_arm + 12.5)
pad_s = (s_arm - 20, s_arm + 20)
arm_end = [plate_point(s_at(h, d_pad_rear), d_pad_rear) for h in arm_h]
d_paper = rib + skin
bottom = plate_point(plate_len, 0)
centre = plate_point(plate_len / 2, d_paper)

derived = {
    "arm_bolt_s": [round(x, 1) for x in arm_bolt_s],
    "pad_s": [round(x, 1) for x in pad_s],
    "arm_end_u_top_bottom": [round(p[0], 1) for p in arm_end],
    "arm_length_from_block_face": round(arm_end[0][0] - block_u[1], 1),
    "plate_bottom_uh": [round(x, 1) for x in bottom],
    "board_centre_uh": [round(x, 1) for x in centre],
    "finger_to_rib_gap_at_body_bottom": round(
        plate_point(s_at(45.5, 0), 0)[0] - 27.4, 1
    ),
}

# Mass in grams: PETG 1.27 g/cm3, 60 % effective fill.
rib_len = (
    2 * (plate_w - 2 * seam_rib_v)
    + 2 * plate_len * 2
    + 2 * (half_w - seam_rib_v - rib)
    + 2 * (plate_len - 2 * 3)
)
vol = {
    "plate": plate_w * plate_len * skin + rib_len * 3 * rib + 10 * 1000,
    "bar": (bar_s[1] - bar_s[0]) * bar_v * bar_t + 2 * 14 * 14 * bump,
    "strips": 2 * strip_w * (strip_s[1] - strip_s[0]) * strip_t,
    "h1": 40 * block_v * 50
    + (arm_end[0][0] - block_u[0]) * arm_v * 14
    + 40 * 30 * pad_t,
}
grams = {k: round(v / 1000 * 1.27 * 0.6) for k, v in vol.items()}
grams["bolts_nuts_paper"] = 12 * 1.6 + 12 * 1.1 + 5
derived["mass_g"] = grams
derived["mass_total_g"] = round(sum(grams.values()))


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.items = w, h, []

    def add(self, s):
        self.items.append(s)

    def line(self, pts, stroke="#222", width=1.2, dash=None, fill="none"):
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<polyline points="{p}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{width}"{da}/>'
        )

    def poly(self, pts, fill, stroke="#222", width=1.0, dash=None):
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<polygon points="{p}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{width}"{da}/>'
        )

    def circle(self, x, y, r, fill="none", stroke="#222", width=1.0):
        self.add(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{width}"/>'
        )

    def text(self, x, y, s, size=13, fill="#111", anchor="start", bold=False):
        b = ' font-weight="700"' if bold else ""
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-family="{font}"{b}>{s}</text>'
        )

    def dim(self, a, b, label, off=0.0, size=12, color="#0b57d0"):
        (x1, y1), (x2, y2) = a, b
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy)
        nx, ny = -dy / n * off, dx / n * off
        p1, p2 = (x1 + nx, y1 + ny), (x2 + nx, y2 + ny)
        if off:
            self.line([a, p1], color, 0.6)
            self.line([b, p2], color, 0.6)
        self.line([p1, p2], color, 0.9)
        for p, sgn in ((p1, 1), (p2, -1)):
            ux, uy = dx / n * sgn, dy / n * sgn
            self.poly(
                [
                    p,
                    (p[0] + 7 * ux - 2.5 * uy, p[1] + 7 * uy + 2.5 * ux),
                    (p[0] + 7 * ux + 2.5 * uy, p[1] + 7 * uy - 2.5 * ux),
                ],
                color,
                color,
                0.5,
            )
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        self.text(mx + 4, my - 4, label, size, color)

    def save(self, name):
        body = "\n".join(self.items)
        (out / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" '
            f'height="{self.h}" viewBox="0 0 {self.w} {self.h}">\n'
            f'<rect width="100%" height="100%" fill="white"/>\n{body}\n</svg>\n'
        )


blue, orange, grey, dark = "#3b82f6", "#f59e0b", "#9ca3af", "#374151"


def draw_side():
    k, ox, oy = 2.4, 470.0, 560.0
    svg = Svg(820, 1080)
    pt = lambda u, h: (ox - u * k, oy - h * k)  # noqa: E731
    pp = lambda s, d: pt(*plate_point(s, d))  # noqa: E731
    svg.text(
        20,
        30,
        "옆에서 본 조립 (홈 자세, 왼쪽 = 카메라 쪽 -y, 실제 비율)",
        17,
        bold=True,
    )
    svg.poly(
        [pt(-37.5, 190), pt(37.5, 190), pt(37.5, 160), pt(-37.5, 160)],
        "#d1d5db",
    )
    svg.text(*pt(-40, 175), "UR 손목", 12)
    svg.poly(
        [pt(-37.5, 160), pt(37.5, 160), pt(37.5, 146), pt(-37.5, 146)],
        "#4b5563",
    )
    body = [
        (-37.5, 146),
        (-37.5, 120),
        (-29, 95),
        (-29, 80),
        (-33, 70),
        (-33, 45.5),
        (33, 45.5),
        (33, 70),
        (29, 80),
        (29, 95),
        (37.5, 120),
        (37.5, 146),
    ]
    svg.poly([pt(*p) for p in body], "#6b7280")
    svg.text(*pt(-40, 120), "Hand-E 몸통", 12)
    for sg in (-1, 1):
        f = [
            (19.2, 0),
            (19.2, 20),
            (25, 30),
            (25, 45.5),
            (33, 45.5),
            (33, 28),
            (27.4, 18),
            (27.4, 0),
        ]
        svg.poly([pt(sg * u, h) for u, h in f], "#e5e7eb")
    svg.text(*pt(-45, 10), "손가락(고무 패드 안쪽)", 12)
    blk = [
        (block_u[0], block_h[1]),
        (block_u[1], block_h[1]),
        (block_u[1], arm_h[1]),
        (block_u[0], arm_h[1]),
    ]
    svg.poly([pt(*p) for p in blk], orange)
    a0, a1 = arm_end
    svg.poly(
        [pt(block_u[1], arm_h[0]), pt(*a0), pt(*a1), pt(block_u[1], arm_h[1])],
        orange,
    )
    svg.poly(
        [
            pp(pad_s[0], d_bar_rear),
            pp(pad_s[1], d_bar_rear),
            pp(pad_s[1], d_pad_rear),
            pp(pad_s[0], d_pad_rear),
        ],
        orange,
    )
    svg.text(*pt(-25, -52), "H1 블록 + 팔 + 받침", 12, "#b45309")
    svg.poly(
        [
            pp(bar_s[0], d_bar_front),
            pp(bar_s[1], d_bar_front),
            pp(bar_s[1], d_bar_rear),
            pp(bar_s[0], d_bar_rear),
        ],
        "#10b981",
    )
    svg.line([pp(60, d_bar_rear), pt(10, -80)], "#047857", 0.7)
    svg.text(*pt(25, -86), "H2 이음 막대", 12, "#047857")
    svg.poly(
        [pp(0, 0), pp(plate_len, 0), pp(plate_len, rib), pp(0, rib)],
        "#dbeafe",
        blue,
        0.8,
    )
    svg.poly(
        [
            pp(0, rib),
            pp(plate_len, rib),
            pp(plate_len, d_paper),
            pp(0, d_paper),
        ],
        blue,
        blue,
    )
    svg.line([pp(0, d_paper + 0.6), pp(plate_len, d_paper + 0.6)], "#111", 1.6)
    svg.poly(
        [
            pp(strip_s[0], d_paper),
            pp(strip_s[1], d_paper),
            pp(strip_s[1], d_paper + strip_t),
            pp(strip_s[0], d_paper + strip_t),
        ],
        grey,
    )
    svg.line([pp(150, d_paper + strip_t), pt(185, -150)], blue, 0.7)
    svg.text(*pt(190, -158), "판 반쪽 2개(리브 8 + 앞판 3)", 12, blue)
    svg.text(*pt(190, -172), "+ 종이 + 누름 띠(옆 여백)", 12, blue)
    svg.line([pt(-45, 0), pt(150, 0)], "#16a34a", 0.8, "5,4")
    svg.text(*pt(-45, 3), "손끝 h = 0", 12, "#16a34a")
    svg.dim(pt(-78, 0), pt(-78, h_top), "60", 0)
    svg.line([pt(-78, h_top), pt(u_top, h_top)], "#0b57d0", 0.5, "3,3")
    svg.dim(pt(body_half, h_top + 8), pt(u_top, h_top + 8), "틈 20", 0)
    b = plate_point(plate_len, 0)
    svg.dim(pt(-78, 0), pt(-78, b[1]), f"{-b[1]:.0f}", 0)
    svg.line([pt(-78, b[1]), pt(*b)], "#0b57d0", 0.5, "3,3")
    svg.line([pt(-80, -186), pt(190, -186)], "#111", 3)
    svg.text(*pt(-40, -180), "매트(손끝 아래 약 186)", 12)
    svg.dim(pt(-30, b[1]), pt(-30, -186), "약 68", 0, 11)
    svg.dim(
        pp(0, d_paper + strip_t + 14),
        pp(plate_len, d_paper + strip_t + 14),
        "196",
        0,
    )
    t0 = pt(u_top, h_top)
    svg.line([t0, (t0[0], t0[1] + 130)], "#0b57d0", 0.6, "4,3")
    svg.text(t0[0] - 40, t0[1] + 120, "25°", 13, "#0b57d0")
    c = pt(150, 175)
    e = pt(105, 130)
    svg.line([c, e], "#ca8a04", 2.2)
    svg.poly(
        [e, (e[0] - 4, e[1] - 12), (e[0] - 12, e[1] - 4)], "#ca8a04", "#ca8a04"
    )
    svg.text(c[0] - 10, c[1] - 8, "카메라 시선(45° 아래)", 12, "#a16207")
    svg.dim(
        pt(block_u[0] - 4, arm_h[0]), pt(block_u[0] - 4, arm_h[1]), "14", 0, 11
    )
    svg.text(
        20,
        1040,
        "치수 mm. 손끝 h = 0은 컨트롤러 TCP보다 20 mm 위, "
        "플랜지에서 160 mm 아래.",
        12,
        dark,
    )
    svg.text(
        20,
        1062,
        "판 아래 끝은 홈 자세에서 매트 위 약 70 mm. "
        "C2 동안 TCP z 0.15 m 아래로 내리지 않는다.",
        12,
        dark,
    )
    svg.save("fig_side.svg")


def draw_front():
    k, ox, oy = 2.3, 410.0, 80.0
    svg = Svg(820, 640)
    svg.text(20, 30, "앞에서 본 판 (카메라 쪽, 종이 면)", 17, bold=True)
    pitch = plate_len / teeth_n
    for sign, name in ((-1, "L (로봇 base 쪽, x -)"), (1, "R (x +)")):
        edge = ox + sign * half_w * k
        seam = []
        for i in range(teeth_n):
            left_owns = i % 2 == 0
            v = teeth_depth / 2 if left_owns else -teeth_depth / 2
            seam.append((ox + v * k, oy + i * pitch * k))
            seam.append((ox + v * k, oy + (i + 1) * pitch * k))
        pts = [(edge, oy)] + seam + [(edge, oy + plate_len * k)]
        svg.poly(pts, "#eff6ff" if sign < 0 else "#dbeafe", blue, 1.2)
        svg.text(
            ox + sign * 75 * k,
            oy + plate_len * k + 22,
            name,
            13,
            blue,
            "middle",
        )
    sw, sh = squares
    svg.poly(
        [
            (ox - sw / 2 * k, oy + 4 * k),
            (ox + sw / 2 * k, oy + 4 * k),
            (ox + sw / 2 * k, oy + (4 + sh) * k),
            (ox - sw / 2 * k, oy + (4 + sh) * k),
        ],
        "none",
        "#111",
        1.0,
        "6,4",
    )
    svg.text(
        ox, oy + 100 * k, "ChArUco 사각형 영역 258 × 188", 14, "#111", "middle"
    )
    for sign in (-1, 1):
        x0 = ox + sign * (half_w - strip_edge) * k
        x1 = ox + sign * (half_w - strip_edge - strip_w) * k
        svg.poly(
            [
                (x0, oy + strip_s[0] * k),
                (x1, oy + strip_s[0] * k),
                (x1, oy + strip_s[1] * k),
                (x0, oy + strip_s[1] * k),
            ],
            "#d1d5db",
            "#4b5563",
        )
        for s in clamp_s:
            svg.circle(ox + sign * clamp_v * k, oy + s * k, 4.5, "#6b7280")
    svg.text(
        ox - half_w * k, oy - 10, "누름 띠 C × 2 (M4 × 3씩)", 12, "#374151"
    )
    svg.dim(
        (ox - half_w * k, oy + plate_len * k + 40),
        (ox + half_w * k, oy + plate_len * k + 40),
        "297",
        0,
    )
    svg.dim(
        (ox + half_w * k + 18, oy),
        (ox + half_w * k + 18, oy + plate_len * k),
        "196",
        0,
    )
    svg.dim(
        (ox - half_w * k, oy + 160 * k),
        (ox - sw / 2 * k, oy + 160 * k),
        "약 19.5",
        0,
        11,
    )
    svg.dim((ox + 60 * k, oy), (ox + 60 * k, oy + 4 * k), "4", 0, 11)
    svg.dim(
        (ox - half_w * k, oy + 30 * k),
        (ox - clamp_v * k, oy + 30 * k),
        "9",
        0,
        11,
    )
    svg.text(
        20,
        600,
        "이음선(톱니)은 종이 아래에 숨는다. 종이는 297 × 196으로 "
        "잘라 위아래를 사각형에서 4 mm씩 남긴다.",
        12,
        dark,
    )
    svg.text(
        20,
        620,
        "나사 머리는 사각형 밖 옆 여백에만 있다. "
        "판 위치는 calibration이 구하므로 종이를 맞추는 정밀도는 필요 없다.",
        12,
        dark,
    )
    svg.save("fig_front.svg")


def draw_back():
    k, ox, oy = 2.3, 410.0, 80.0
    svg = Svg(820, 620)
    svg.text(
        20, 30, "뒤에서 본 판 (그리퍼 쪽, 좌우가 앞과 반대)", 17, bold=True
    )
    pitch = plate_len / teeth_n
    for sign in (-1, 1):
        edge = ox + sign * half_w * k
        seam = []
        for i in range(teeth_n):
            v = -(teeth_depth / 2 if i % 2 == 0 else -teeth_depth / 2)
            seam.append((ox + v * k, oy + i * pitch * k))
            seam.append((ox + v * k, oy + (i + 1) * pitch * k))
        svg.poly(
            [(edge, oy)] + seam + [(edge, oy + plate_len * k)],
            "#f8fafc",
            blue,
            1.0,
        )
        for v0, v1 in (
            (half_w - 3, half_w),
            (seam_rib_v, seam_rib_v + 3),
            (inner_rib_v - 1.5, inner_rib_v + 1.5),
        ):
            svg.poly(
                [
                    (ox + sign * v0 * k, oy),
                    (ox + sign * v1 * k, oy),
                    (ox + sign * v1 * k, oy + plate_len * k),
                    (ox + sign * v0 * k, oy + plate_len * k),
                ],
                "#bfdbfe",
                blue,
                0.5,
            )
        for s0 in (0, plate_len - 3, plate_len / 2 - 1.5):
            a, b = (
                (seam_rib_v, half_w)
                if s0 != plate_len / 2 - 1.5
                else (seam_rib_v + 3, half_w - 3)
            )
            svg.poly(
                [
                    (ox + sign * a * k, oy + s0 * k),
                    (ox + sign * b * k, oy + s0 * k),
                    (ox + sign * b * k, oy + (s0 + 3) * k),
                    (ox + sign * a * k, oy + (s0 + 3) * k),
                ],
                "#bfdbfe",
                blue,
                0.5,
            )
        for s in boss_s:
            svg.circle(
                ox + sign * boss_v * k, oy + s * k, 6 * k, "#93c5fd", blue
            )
            svg.circle(ox + sign * boss_v * k, oy + s * k, 2.4 * k, "white")
        for s in clamp_s:
            x = ox + sign * clamp_v * k
            svg.poly(
                [
                    (x - 6 * k, oy + (s - 6) * k),
                    (x + 6 * k, oy + (s - 6) * k),
                    (x + 6 * k, oy + (s + 6) * k),
                    (x - 6 * k, oy + (s + 6) * k),
                ],
                "#93c5fd",
                blue,
                0.8,
            )
            svg.circle(x, oy + s * k, 2.4 * k, "white")
            inward = -sign
            svg.line(
                [(x, oy + s * k), (x + inward * 9 * k, oy + s * k)],
                "#1d4ed8",
                1.5,
            )
    bs0, bs1 = bar_s
    svg.poly(
        [
            (ox - bar_v / 2 * k, oy + bs0 * k),
            (ox + bar_v / 2 * k, oy + bs0 * k),
            (ox + bar_v / 2 * k, oy + bs1 * k),
            (ox - bar_v / 2 * k, oy + bs1 * k),
        ],
        "#a7f3d0cc",
        "#047857",
        1.4,
    )
    p0, p1 = pad_s
    svg.poly(
        [
            (ox - 15 * k, oy + p0 * k),
            (ox + 15 * k, oy + p0 * k),
            (ox + 15 * k, oy + p1 * k),
            (ox - 15 * k, oy + p1 * k),
        ],
        "#fcd34dcc",
        "#b45309",
        1.4,
    )
    for s in arm_bolt_s:
        svg.circle(ox, oy + s * k, 2.4 * k, "white", "#b45309")
    svg.text(
        ox + 32 * k,
        oy + bs0 * k + 14,
        "H2 이음 막대 56 × 120 × 4",
        12,
        "#047857",
    )
    svg.text(ox - 95 * k, oy + p0 * k + 30, "H1 받침 30 × 40", 12, "#b45309")
    svg.text(
        ox - 145 * k,
        oy - 10,
        "리브 높이 8, 두께 3. 원 = 보스(높이 9). "
        "네모 = 누름 띠 너트 보스, 굵은 선 = 너트 넣는 쪽",
        12,
        "#1e3a8a",
    )
    svg.dim(
        (ox + 30 * k, oy + boss_s[0] * k),
        (ox + 30 * k, oy + boss_s[1] * k),
        "96",
        0,
        11,
    )
    svg.dim(
        (ox - boss_v * k, oy + 30 * k),
        (ox + boss_v * k, oy + 30 * k),
        "40",
        0,
        11,
    )
    svg.text(
        20,
        580,
        f"보스 s = {boss_s[0]:.0f}, {boss_s[1]:.0f}, v = ±20. "
        f"H1 볼트 s = {arm_bolt_s[0]:.1f}, {arm_bolt_s[1]:.1f}, v = 0. "
        "누름 띠 볼트 s = 20, 98, 176, 가장자리에서 9.",
        12,
        dark,
    )
    svg.text(
        20,
        600,
        "s는 판 위 끝에서 아래로 잰 거리, v는 이음선에서 옆으로 잰 거리.",
        12,
        dark,
    )
    svg.save("fig_back.svg")


def draw_teeth():
    k = 3.0
    svg = Svg(820, 470)
    svg.text(20, 30, "이음선 톱니 (앞에서 본 확대, 위 3칸)", 17, bold=True)
    ox, oy = 230.0, 60.0
    pitch = plate_len / teeth_n
    for i in range(3):
        left = i % 2 == 0
        y0, y1 = oy + i * pitch * k, oy + (i + 1) * pitch * k
        if left:
            svg.poly(
                [
                    (ox - 40 * k, y0),
                    (ox + 6 * k, y0),
                    (ox + 6 * k, y1),
                    (ox - 40 * k, y1),
                ],
                "#eff6ff",
                blue,
            )
            svg.poly(
                [
                    (ox + 6.2 * k, y0),
                    (ox + 40 * k, y0),
                    (ox + 40 * k, y1),
                    (ox + 6.2 * k, y1),
                ],
                "#dbeafe",
                blue,
            )
        else:
            svg.poly(
                [
                    (ox - 40 * k, y0),
                    (ox - 6.2 * k, y0),
                    (ox - 6.2 * k, y1),
                    (ox - 40 * k, y1),
                ],
                "#eff6ff",
                blue,
            )
            svg.poly(
                [
                    (ox - 6 * k, y0),
                    (ox + 40 * k, y0),
                    (ox + 40 * k, y1),
                    (ox - 6 * k, y1),
                ],
                "#dbeafe",
                blue,
            )
    svg.text(ox - 38 * k, oy + 20, "L", 15, blue, bold=True)
    svg.text(ox + 34 * k, oy + 20, "R", 15, blue, bold=True)
    svg.dim((ox + 44 * k, oy), (ox + 44 * k, oy + pitch * k), "28", 0)
    svg.dim(
        (ox - 6 * k, oy + 3 * pitch * k + 14),
        (ox + 6 * k, oy + 3 * pitch * k + 14),
        "12",
        0,
    )
    tx = 440
    rows = [
        "톱니 7개, 28 mm 간격. L이 1·3·5·7번, R이 2·4·6번을 가진다.",
        "톱니 깊이 12. 톱니는 앞판(3 mm)만 있고 리브는 이음선에서",
        "14 mm 떨어져 끝난다.",
        "틈: 옆면마다 0.15, 톱니 끝과 뿌리 사이 0.2.",
        "  → 손으로 눌러 끼워지고 흔들림이 없어야 한다.",
        "  → 먼저 위 2칸만 시험 인쇄해 틈을 정한다.",
        "톱니는 판 면 안에서 위아래·좌우로 맞물린다.",
        "앞뒤로 어긋나는 것은 뒤의 H2 막대가 막는다",
        "(보스 4개에 M4 4개).",
        "틈이 크면 0.05씩 줄여 다시 인쇄한다.",
        "접착제는 쓰지 않는다(분해해 보관).",
    ]
    for i, r in enumerate(rows):
        svg.text(tx, 80 + i * 24, r, 13, dark)
    svg.save("fig_teeth.svg")


def draw_screws():
    svg = Svg(820, 420)
    svg.text(
        20, 30, "M4 × 12 체결부 단면 (MISUMI SFB-M4X12, 길이 12)", 17, bold=True
    )
    k = 9.0
    cols = [
        (
            "A. 누름 띠 (6곳)",
            [
                ("누름 띠", strip_t, grey),
                ("종이", 0.4, "#fff"),
                ("앞판", skin, blue),
                ("너트 3.2", 3.2, "#fde68a"),
                ("남는 끝", 12 - strip_t - paper - skin - 3.2, None),
            ],
        ),
        (
            "B. 막대 → 보스 (4곳)",
            [
                ("H2 막대", bar_t, "#10b981"),
                ("보스", 4.0, "#93c5fd"),
                ("너트 3.2", 3.2, "#fde68a"),
                ("남는 끝", 0.8, None),
            ],
        ),
        (
            "C. 받침 → 막대 (2곳)",
            [
                ("H1 받침", pad_t, orange),
                ("H2 막대 + 볼록", bar_t + bump - 3.2, "#10b981"),
                ("너트 3.2(육각 자리)", 3.2, "#fde68a"),
                ("남는 끝", 12 - pad_t - bar_t - bump, None),
            ],
        ),
    ]
    for ci, (title, layers) in enumerate(cols):
        x = 110 + ci * 260
        y = 100
        svg.text(x - 60, 52, title, 14, bold=True)
        svg.poly(
            [
                (x - 5.5 * k / 2, y - 2.2 * k),
                (x + 5.5 * k / 2, y - 2.2 * k),
                (x + 5.5 * k / 2, y),
                (x - 5.5 * k / 2, y),
            ],
            "#6b7280",
        )
        for name, t, col in layers:
            if col:
                svg.poly(
                    [
                        (x - 9 * k, y),
                        (x + 9 * k, y),
                        (x + 9 * k, y + t * k),
                        (x - 9 * k, y + t * k),
                    ],
                    col,
                    "#333",
                    0.6,
                )
            svg.text(
                x + 10 * k,
                y + t * k / 2 + 4,
                f"{name} {t:.1f}" if "너트" not in name else name,
                11,
            )
            y += t * k
        svg.poly(
            [
                (x - 2 * k, 100),
                (x + 2 * k, 100),
                (x + 2 * k, 100 + 12 * k),
                (x - 2 * k, 100 + 12 * k),
            ],
            "#11182755",
            "#111",
            0.8,
        )
    svg.text(
        20,
        330,
        "구멍 Ø4.8, 머리 자리 Ø11(거치대 사양서와 같음). "
        "토크 0.5 N·m 이하(종이와 PETG가 눌려 찢어지지 않게).",
        12,
        dark,
    )
    svg.text(
        20,
        352,
        "B의 너트는 보스 옆 홈으로 밀어 넣고, C의 너트는 막대 앞면의 "
        "육각 자리(맞은편 7.1)에 눌러 끼운다.",
        12,
        dark,
    )
    svg.text(
        20,
        374,
        "A의 너트는 판 가장자리 보스의 옆 홈에 넣는다. "
        "볼트 끝은 어느 곳에서도 앞판이나 종이에 닿지 않는다.",
        12,
        dark,
    )
    svg.save("fig_screws.svg")


def draw_h1():
    k = 2.6
    svg = Svg(820, 560)
    svg.text(20, 30, "H1 블록 + 팔 + 받침 (1개, 한 덩어리 인쇄)", 17, bold=True)
    ox, oy = 120.0, 190.0
    pt = lambda u, h: (ox + u * k, oy - h * k)  # noqa: E731
    blk = [
        (block_u[0], block_h[1]),
        (block_u[1], block_h[1]),
        (block_u[1], arm_h[1]),
        (block_u[0], arm_h[1]),
    ]
    svg.poly([pt(*p) for p in blk], "#fde68a", "#92400e")
    a0, a1 = arm_end
    svg.poly(
        [pt(block_u[1], arm_h[0]), pt(*a0), pt(*a1), pt(block_u[1], arm_h[1])],
        "#fde68a",
        "#92400e",
    )
    pad = [
        plate_point(s, d)
        for s, d in (
            (pad_s[0], d_bar_rear),
            (pad_s[1], d_bar_rear),
            (pad_s[1], d_pad_rear),
            (pad_s[0], d_pad_rear),
        )
    ]
    svg.poly([pt(*p) for p in pad], "#fcd34d", "#92400e")
    for s in arm_bolt_s:
        p, q = plate_point(s, d_bar_rear), plate_point(s, d_pad_rear)
        svg.line([pt(*p), pt(*q)], "#111", 1.0, "3,2")
    for sg in (-1, 1):
        u = sg * (20 - pocket[2] / 2)
        svg.line(
            [pt(u, pocket[3]), pt(u, pocket[3] + pocket[1])], "#dc2626", 2.0
        )
    svg.text(*pt(-24, 26), "패드 홈(양쪽, 빨강)", 11, "#dc2626")
    svg.dim(
        pt(block_u[0], block_h[1] + 6), pt(block_u[1], block_h[1] + 6), "40", 0
    )
    svg.dim(
        pt(block_u[0] - 6, block_h[1]),
        pt(block_u[0] - 6, block_h[0]),
        f"{block_h[1] - block_h[0]:.0f}",
        0,
    )
    svg.dim(
        pt(block_u[0] - 16, arm_h[0]), pt(block_u[0] - 16, arm_h[1]), "14", 0
    )
    svg.dim(
        pt(block_u[1], arm_h[1] - 8),
        pt(a1[0], arm_h[1] - 8),
        f"{a1[0] - block_u[1]:.1f}",
        0,
    )
    svg.line([pt(-30, 0), pt(100, 0)], "#16a34a", 0.7, "5,4")
    svg.text(*pt(-30, 2), "손끝 h = 0", 11, "#16a34a")
    svg.text(*pt(40, 52), "받침 면은 수직에서 25°", 12, "#92400e")
    svg.text(
        *pt(40, 44),
        f"볼트 2개, 간격 25, 받침 40 × 30 × {pad_t:.0f}",
        12,
        "#92400e",
    )
    fx, fy = 470.0, 80.0
    svg.text(fx, fy - 12, "블록 옆면(손가락이 닿는 면)", 13, bold=True)
    kk = 5.0
    bw, bh = block_v * kk, (block_h[1] - block_h[0]) * kk
    svg.poly(
        [(fx, fy), (fx + bw, fy), (fx + bw, fy + bh), (fx, fy + bh)],
        "#fde68a",
        "#92400e",
    )
    py0 = fy + (block_h[1] - (pocket[3] + pocket[1])) * kk
    px0 = fx + (block_v - pocket[0]) / 2 * kk
    svg.poly(
        [
            (px0, py0),
            (px0 + pocket[0] * kk, py0),
            (px0 + pocket[0] * kk, py0 + pocket[1] * kk),
            (px0, py0 + pocket[1] * kk),
        ],
        "#fecaca",
        "#dc2626",
    )
    svg.text(
        fx + bw / 2,
        py0 + pocket[1] * kk / 2 + 5,
        "홈 25 × 21, 깊이 0.8",
        12,
        "#991b1b",
        "middle",
    )
    svg.dim((fx, fy + bh + 12), (fx + bw, fy + bh + 12), "30", 0)
    svg.dim((fx + bw + 12, py0), (fx + bw + 12, py0 + pocket[1] * kk), "21", 0)
    svg.dim((fx + bw + 40, fy), (fx + bw + 40, py0), "2.5", 0, 11)
    rows = [
        "· 손가락은 블록 폭 40을 잡는다. 홈 바닥 사이는 38.4로, 열린 폭 50보다",
        "  작아 끝까지 닫히지 않는다(물체 감지 상태로 꽉 잡힘).",
        "· 홈 위 벽 2.5가 고무 패드 위 끝에 걸려 블록이 아래로 빠지지 않는다.",
        "· 블록 윗면 h = 23은 손가락이 30° 꺾이는 곳(h = 20)보다 위지만,",
        "  꺾인 손가락은 바깥으로 벌어지므로 2 mm 이상 떨어진다.",
        "· 팔(30 × 14)은 손끝보다 27 mm 아래를 지나므로 손가락과 닿지 않는다.",
        "· 인쇄: 왼쪽 그림의 옆모습을 바닥에 눕힌다(두께 30이 높이). 서포트 없음.",
    ]
    for i, r in enumerate(rows):
        svg.text(20, 400 + i * 22, r, 12, dark)
    svg.save("part_h1.svg")


def draw_h2_c():
    svg = Svg(820, 470)
    svg.text(20, 30, "H2 이음 막대 (1개), C 누름 띠 (2개)", 17, bold=True)
    k = 2.6
    ox, oy = 60.0, 60.0
    bar_len = bar_s[1] - bar_s[0]
    svg.poly(
        [
            (ox, oy),
            (ox + bar_v * k, oy),
            (ox + bar_v * k, oy + bar_len * k),
            (ox, oy + bar_len * k),
        ],
        "#a7f3d0",
        "#047857",
    )
    for s in boss_s:
        for v in (-boss_v, boss_v):
            svg.circle(
                ox + (bar_v / 2 + v) * k,
                oy + (s - bar_s[0]) * k,
                2.4 * k,
                "white",
                "#047857",
            )
    for s in arm_bolt_s:
        x, y = ox + bar_v / 2 * k, oy + (s - bar_s[0]) * k
        svg.poly(
            [
                (x - 7 * k, y - 7 * k),
                (x + 7 * k, y - 7 * k),
                (x + 7 * k, y + 7 * k),
                (x - 7 * k, y + 7 * k),
            ],
            "#6ee7b7",
            "#047857",
            0.6,
            "3,2",
        )
        svg.circle(x, y, 2.4 * k, "white", "#047857")
    svg.dim(
        (ox, oy + bar_len * k + 12),
        (ox + bar_v * k, oy + bar_len * k + 12),
        "56",
        0,
    )
    svg.dim(
        (ox + bar_v * k + 12, oy),
        (ox + bar_v * k + 12, oy + bar_len * k),
        "120",
        0,
    )
    svg.dim(
        (ox - 14, oy + (boss_s[0] - bar_s[0]) * k),
        (ox - 14, oy + (boss_s[1] - bar_s[0]) * k),
        "96",
        0,
        11,
    )
    rows = [
        "H2: 두께 4. 앞면(판 쪽)의 H1 볼트 자리 2곳에",
        "14 × 14, 높이 2의 볼록과 육각 너트 자리",
        "(맞은편 7.1, 깊이 3.2)를 둔다.",
        f"보스 구멍 4개: 위 끝에서 {boss_s[0] - bar_s[0]:.0f}, "
        f"{boss_s[1] - bar_s[0]:.0f}, 가운데에서 ±20.",
        f"H1 구멍 2개: 위 끝에서 {arm_bolt_s[0] - bar_s[0]:.1f}, "
        f"{arm_bolt_s[1] - bar_s[0]:.1f}, 가운데.",
        "판 리브(높이 8)보다 보스가 1 높아 막대가",
        "리브에 닿지 않는다.",
        "",
        "C: 12 × 190 × 2.5, 구멍 3개(끝에서 17, 95, 173),",
        "가운데 줄 = 판 가장자리에서 9.",
        "종이 쪽 면의 모서리는 0.5 모따기(종이 자국 방지).",
        "인쇄: 모두 넓은 면을 바닥으로. 서포트 없음.",
    ]
    for i, r in enumerate(rows):
        svg.text(300, 80 + i * 24, r, 13, dark)
    cx, cy = 300.0, 380.0
    kk = 2.4
    svg.poly(
        [
            (cx, cy),
            (cx + 190 * kk, cy),
            (cx + 190 * kk, cy + 12 * kk),
            (cx, cy + 12 * kk),
        ],
        "#d1d5db",
        "#374151",
    )
    for s in (17, 95, 173):
        svg.circle(cx + s * kk, cy + 6 * kk, 2.4 * kk, "white", "#374151")
    svg.dim(
        (cx, cy + 12 * kk + 10), (cx + 190 * kk, cy + 12 * kk + 10), "190", 0
    )
    svg.save("part_h2_c.svg")


def draw_photo():
    src = cv2.imread("docs/verification/2026-12-16_capx_stand_tilt/color.png")
    k_mat = np.array([[607.439, 0, 322.676], [0, 607.259, 245.627], [0, 0, 1]])
    tip = np.array([0.492, -0.133, 0.170])
    lens = np.array([0.471, -0.488, tip[2] + 0.551 - 0.196])
    t, roll, yaw = math.radians(44.93), math.radians(-1.89), math.radians(92.67)
    h = np.array([math.cos(yaw), math.sin(yaw), 0])
    up = np.array([0, 0, 1.0])
    f = math.cos(t) * h - math.sin(t) * up
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    d = np.cross(f, r)
    r2 = math.cos(roll) * r + math.sin(roll) * d
    rot = np.stack([r2, np.cross(f, r2), f])
    shift = np.array([-3.0, -15.0])  # fitted on the fingertips and objects

    def project(s, v, dd=d_paper):
        u_, h_ = plate_point(s, dd)
        p = tip + np.array([v, -u_, h_]) / 1000
        c = rot @ (p - lens)
        q = k_mat @ c
        return q[:2] / q[2] + shift, c[2]

    scale = 2
    img = Image.fromarray(cv2.cvtColor(src, cv2.COLOR_BGR2RGB)).resize(
        (640 * scale, 480 * scale), Image.BICUBIC
    )
    dr = ImageDraw.Draw(img, "RGBA")
    corners = [
        project(0, -half_w)[0],
        project(0, half_w)[0],
        project(plate_len, half_w)[0],
        project(plate_len, -half_w)[0],
    ]
    dr.polygon(
        [tuple(p * scale) for p in corners],
        fill=(59, 130, 246, 70),
        outline=(59, 130, 246),
        width=4,
    )
    sw, sh = squares
    sq = [
        project(4, -sw / 2)[0],
        project(4, sw / 2)[0],
        project(4 + sh, sw / 2)[0],
        project(4 + sh, -sw / 2)[0],
    ]
    for a, b in zip(sq, sq[1:] + sq[:1]):
        dr.line([tuple(a * scale), tuple(b * scale)], fill="white", width=3)
    fnt = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 30)
    dr.rectangle([0, 0, 1280, 92], fill=(0, 0, 0, 170))
    dr.text(
        (16, 8),
        "홈 자세에서 판이 보일 위치 (2026-12-16 RealSense 640 × 480에 계산)",
        font=fnt,
        fill="white",
    )
    dr.text(
        (16, 50),
        "파랑 = 판 297 × 196, 흰 선 = 사각형 영역 258 × 188",
        font=fnt,
        fill=(147, 197, 253),
    )
    img.save(out / "photo_position.png")
    dist = project(plate_len / 2, 0)[1]
    normal = np.array([0, -math.cos(tilt), math.sin(tilt)])
    u_c, h_c = plate_point(plate_len / 2, d_paper)
    c_base = tip + np.array([0, -u_c, h_c]) / 1000
    to_lens = (lens - c_base) / np.linalg.norm(lens - c_base)
    derived["board_centre_distance_m"] = round(float(dist), 3)
    derived["board_view_angle_deg"] = round(
        math.degrees(math.acos(float(normal @ to_lens))), 1
    )
    derived["photo_corners_px"] = [
        [round(float(x)) for x in p] for p in corners
    ]


draw_side()
draw_front()
draw_back()
draw_teeth()
draw_screws()
draw_h1()
draw_h2_c()
draw_photo()
print(json.dumps(derived, indent=1, ensure_ascii=False))
