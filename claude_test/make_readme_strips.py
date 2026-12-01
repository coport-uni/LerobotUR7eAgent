# Purpose: issue #29. Rebuilds the photo strips shown in the root README
# (A10 keyboard, A11 record/replay, B09 pass) from their evidence frames
# so every label is at least 18 pt as GitHub shows them: GitHub scales
# an image down to the README column (about 830 px), so a label needs
# 24 px (18 pt at 96 dpi) times width / 830 in the image itself.
# Two-by-two grids keep the images narrow enough for that.
# No robot access. Run: .venv/bin/python claude_test/make_readme_strips.py
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

repo_dir = Path(__file__).resolve().parents[1]
verification = repo_dir / "docs" / "verification"
bold_font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
readme_column_px = 830
min_shown_px = 24
panel_size = (640, 480)
label_px = 44
band_px = 68
panel_margin = 14

strips = {
    "2026-12-01_A10_keyboard/strip_top_left.jpg": [
        ("start_top_left.jpg", "start"),
        ("plus10_top_left.jpg", "'q' x10: J1 +10 deg"),
        ("minus10_top_left.jpg", "'a' x20: J1 -10 deg"),
        ("return_top_left.jpg", "'q' x10: back"),
    ],
    "2026-12-01_A11_record/strip_top_left.jpg": [
        ("dataset_last_top_left.jpg", "dataset: last frame"),
        ("before_replay_top_left.jpg", "before replay"),
        ("replay_end_top_left.jpg", "after lerobot-replay"),
        (None, "0.0029 deg from|the recording,|0.00-0.03 % pixels"),
    ],
    "2026-12-01_B09_agent_pick_place_attempt4_calls80_recover_cont/"
    "trial02/strip_top_right.jpg": [
        ("before_top_right.jpg", "before"),
        ("after_top_right.jpg", "after: ~23 mm to +y"),
    ],
}


def panel(folder, name, label, face):
    image = Image.new("RGB", (panel_size[0], panel_size[1] + band_px))
    draw = ImageDraw.Draw(image)
    if name is None:
        # A text-only panel: the measured result, one line per '|'.
        y = band_px + 120
        for line in label.split("|"):
            draw.text((panel_margin, y), line, fill="white", font=face)
            y += int(label_px * 1.5)
        return image
    photo = Image.open(folder / name).convert("RGB").resize(panel_size)
    image.paste(photo, (0, band_px))
    draw.text(
        (panel_margin, (band_px - label_px) // 2 - 4),
        label,
        fill="white",
        font=face,
    )
    return image


def build(target, items):
    face = ImageFont.truetype(bold_font, label_px)
    for _, label in items:
        for line in label.split("|"):
            if face.getlength(line) > panel_size[0] - 2 * panel_margin:
                raise ValueError(f"label too wide: {line}")
    folder = (verification / target).parent
    panels = [panel(folder, name, label, face) for name, label in items]
    columns = 2
    rows = (len(panels) + columns - 1) // columns
    width, height = panels[0].size
    sheet = Image.new("RGB", (width * columns, height * rows))
    for index, image in enumerate(panels):
        corner = ((index % columns) * width, (index // columns) * height)
        sheet.paste(image, corner)
    shown_px = label_px * readme_column_px / sheet.size[0]
    if shown_px < min_shown_px:
        raise ValueError(f"{target}: labels show at {shown_px:.1f} px")
    sheet.save(verification / target, quality=88)
    print(
        f"{target}: {sheet.size[0]}x{sheet.size[1]}, labels {label_px} px, "
        f"shown at about {shown_px:.1f} px in the README"
    )


def main():
    for target, items in strips.items():
        build(target, items)


if __name__ == "__main__":
    main()
