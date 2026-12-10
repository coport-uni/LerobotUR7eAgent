# Issue #36, spec B3/C3: write STEP (for CAD) and STL (for the slicer)
# files of 3D-printed test objects that the RealSense D435i, SAM3,
# Contact-GraspNet and the Robotiq Hand-E (50 mm stroke) can all
# handle: a 35 mm x 80 mm cylinder and a 40 mm cube, both standing on
# z = 0. Built with cadquery (OpenCascade), which is not a project
# dependency, so run it through uv:
#   uv run --no-project --python 3.12 --with cadquery \
#       python claude_test/make_grasp_objects.py
# Output: docs/objects/{cylinder_d35_h80,cube_40}.{step,stl}.
# Lifetime: until the objects are printed and used for B3 and C3.
from pathlib import Path

import cadquery as cq

out_dir = Path("docs/objects")
cylinder_diameter_mm = 35.0
cylinder_height_mm = 80.0
cube_mm = 40.0
# Chord tolerance of the STL export; far below a printer's resolution.
stl_tolerance_mm = 0.01
stl_angular_tolerance_rad = 0.05


def export(shape: cq.Workplane, name: str) -> None:
    """Write one solid as STEP and STL and print its size."""
    solid = shape.val()
    box = solid.BoundingBox()
    cq.exporters.export(shape, str(out_dir / f"{name}.step"))
    cq.exporters.export(
        shape,
        str(out_dir / f"{name}.stl"),
        tolerance=stl_tolerance_mm,
        angularTolerance=stl_angular_tolerance_rad,
    )
    print(
        f"{name}: {box.xlen:.1f} x {box.ylen:.1f} x {box.zlen:.1f} mm, "
        f"volume {solid.Volume() / 1000:.1f} cm3, valid {solid.isValid()}"
    )


def main() -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cylinder = (
        cq.Workplane("XY")
        .circle(cylinder_diameter_mm / 2)
        .extrude(cylinder_height_mm)
    )
    export(cylinder, "cylinder_d35_h80")
    cube = cq.Workplane("XY").box(cube_mm, cube_mm, cube_mm, centered=False)
    export(cube, "cube_40")


if __name__ == "__main__":
    main()
