"""Inspect Robots embodiment ``ur7e_capx``: ``ur7e`` plus a RealSense.

It subclasses the verified ``ur7e`` embodiment instead of copying it,
so the stop hold, resume slew, tick pacing, workspace guard and the
follower's step clip and watchdog stay exactly as verified in A01-C04.
What it adds is what the ``capx`` helpers need:

* a fixed RealSense whose RGB image is the ``realsense`` camera;
* ``Observation.extra`` entries ``depth`` (metres, aligned to that
  image), ``intrinsics`` and, once calibrated, ``extrinsics``;
* an optional box guard around the home TCP for runs before the camera
  is calibrated (spec A4 and C1: +/-50 mm per axis).
"""

import dataclasses
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from inspect_robots import Action, Box, CameraSpec, HealthCheck, HealthReport
from inspect_robots.errors import SafetyAbort
from inspect_robots.guard import GuardContribution
from inspect_robots.types import StepResult
from inspect_robots_ur7e.embodiment import (
    Ur7eEmbodiment,
    dim_labels,
    joint_labels,
)
from inspect_robots_ur7e.kinematics import frame_points
from inspect_robots_ur7e.workspace import Workspace

from .ik import tcp_pose, wxyz_from_rotation
from .realsense import RealSenseCamera, list_serials

camera_name = "realsense"
# Spec C1 (2026-12-17): Sonnet 5.5 wrapped its code in tool-call markup in
# 17 of 52 turns (one run stopped after three in a row) and twice put text
# before FINISH; the "Replies" sentence of the notes answers that.
# Spec C1 (2026-12-17): the observation after a capx motion chunk was
# read while the arm still trailed the chunk's last target (2.35 mm short
# on a 3 cm lift), and the FINISH hold then pulled the arm back to that
# stale state. ``Ur7eCapxPolicy`` marks the last action of each motion
# chunk with this meta key; ``step()`` then holds that target until the
# readback reaches it, so the next observation is the settled pose.
settle_meta_key = "ur7e_capx_settle"
settle_tolerance_deg = 0.02
settle_timeout_s = 3.0
# User decision 2026-12-16: the CaP-X home is the pose A4 started from,
# tool straight down in front of the RealSense stand. The ``ur7e`` home
# stays as it is for the B and C checks.
default_capx_home_deg = "0.000,-94.418,-109.174,-66.410,89.976,-179.976"
# User decision 2026-12-16: the CaP-X TCP box around that home, first
# chosen to keep the RealSense within 0.59-0.73 m of every target and
# 0.29 m from the stand. z is in the base frame.
# User decision 2026-12-17 (issue #51): the floor is the lowest TCP point
# the operator jogged the robot to as safe, controller TCP z -0.0272 m
# (FK -0.0271, `docs/verification/2026-12-17_capx_floor_point/`), rounded
# up to -0.027. The old floor 0.05 kept the fingertips 77 mm above the
# mat, too high to grasp the 40 mm cube for spec C3.
# User decision 2026-12-18 (issue #61): y widened from -0.20..0.00 along
# the RealSense's viewing direction (it looks towards +y). Mat points stay
# in its image for y -0.25..+0.10; at +0.05 they are 0.80 m away.
capx_x_m = (0.40, 0.65)
capx_y_m = (-0.25, 0.05)
capx_z_m = (-0.027, 0.30)
# The controller TCP (180 mm from the flange) lies 20 mm beyond the Hand-E
# fingertips (160 mm, measured 2026-12-16), so the fingertips sit 20 mm
# above the TCP when the tool points down. The mat top is at about
# z -0.0115 m from the C2 calibration at the work centre (-0.016 from the
# ruler and FK estimate).
tcp_beyond_fingertip_m = 0.020
mat_z_m = -0.012
# Spec C3 notes (2026-12-18). The Hand-E
# fingers close along the TCP x axis, base y at the CaP-X home: the
# operator saw them on the camera side and the far side of the cube in C3
# trial 2, and the RealSense frame shows one finger in front of it
# (`docs/verification/2026-12-18_capx_C3_gripper_axis/`). An earlier
# reading of top_left (base x) was wrong. The C2 check
# put base-frame points from the RealSense within 4.0 mm of FK on average
# (max 4.8). At the camera end of the box the arm hides the middle of the
# RealSense image (`docs/verification/2026-12-18_capx_y_edges/`: TCP at
# y -0.24 covered 99 % of the cube at y -0.09).
# GraspNet off (user decision 2026-12-18, see policy.py): its poses are
# for a Franka hand: build_6d_grasp puts the point between the fingertips
# 0.1034 m along the approach (z) axis, the fingers closing along x.
# franka_fingertip_depth_m = 0.1034
calibration_check_mean_mm = 4.0
calibration_check_max_mm = 4.8
occluding_tcp_y_m = -0.20
# Task 32 (2026-12-21, user decision after the bottle pilot): at home the
# Hand-E itself stands between the RealSense and what is just beyond it.
# It hid the top 15 mm (the neck) of the 94 mm brown bottle standing 7 cm
# beyond the home TCP, away from the camera
# (`docs/verification/2026-12-21_capx_bottle_precheck_moved/`), and in
# both Sonnet pilot trials the agent aimed by the body below and put a
# finger on the rim (`2026-12-21_capx_bottle_pilot/`). From the TCP below
# the bottle was seen whole.
home_hidden_top_mm = 15
home_hidden_beyond_cm = 7
look_aside_tcp_m = (0.60, -0.02, 0.20)
# C3 trial 5 (2026-12-18) stopped when a fully open finger (raw 3 of the
# 0-255 range over the 50 mm stroke, about 49.4 mm) came down on the
# 40 mm cube. After trials 1, 3 and 4 the closed fingers had centred the
# cube in base y, so the TCP y is its true y: the median of the top-face
# points read up to 6.3 mm toward the camera, the 2nd-98th percentile
# midpoint within 2.7 mm (claude_test/analyse_c3_cube_centre.py,
# docs/verification/2026-12-18_capx_C3_pick/cube_centre_estimators.json).
hand_e_open_width_m = 0.0494
reference_object_width_m = 0.040
top_face_median_lean_mm = 6.3
top_face_midpoint_error_mm = 2.7
# The band behind those numbers: points within 8 mm of the 95th
# percentile of height. In trial 6 the agent kept 4 mm below the highest
# point instead, which held only the 18 mm of the face nearest the camera
# and put its aim 7 mm toward it.
top_face_band_m = 0.008


def capx_workspace(z_low: float = capx_z_m[0]) -> Workspace:
    """The ``ur7e_capx`` TCP box; ``z_low`` overrides its floor."""
    return Workspace(
        x_low=capx_x_m[0],
        x_high=capx_x_m[1],
        y_low=capx_y_m[0],
        y_high=capx_y_m[1],
        z_low=z_low,
        z_high=capx_z_m[1],
    )


axis_names = "xyz"
extrinsics_shape = (4, 4)

# The ``ur7e`` docs are kept up to their home-TCP sentence; what follows
# it there (cameras, stops, tracking) is written for the tool-calling
# ``ur7e_agent`` and is replaced below with what holds under ``capx``.
base_docs_end = "At home the tool tip is near"
# The ``ur7e`` workspace sentence prints z with two decimals and calls
# z = 0 the table; under ``capx`` it is replaced from here on.
base_docs_workspace = "Workspace:"
workspace_docs = (
    "Workspace: the TCP must stay inside x {ws.x_low:.2f}..{ws.x_high:.2f},"
    " y {ws.y_low:.2f}..{ws.y_high:.2f}, z {ws.z_low:.3f}..{ws.z_high:.2f} m"
    " in the base frame; elbow and wrists stay above z {ws.arm_z_low:.2f}"
    " m. Moves that leave it are refused before they start. The TCP is"
    " {beyond_mm:.0f} mm beyond the Hand-E fingertips, so with the tool"
    " pointing down the fingertips are {beyond_mm:.0f} mm above the TCP: to"
    " put them at height h, send TCP z = h - {beyond:.3f}. The mat top is"
    " at about z {mat:.3f} m; at the floor the fingertips are about"
    " {clearance_mm:.0f} mm above it.\n"
)
home_tip_docs = "At home the TCP is near x {x:.2f}, y {y:.2f}, z {z:.2f} m.\n"
ceiling_docs = (
    "Cameras: {names} {verb} fixed ceiling camera{plural} looking down at"
    " the table, and `{camera}` is a fixed RealSense depth camera; none is"
    " on the wrist.{top_left}\n"
)
top_left_docs = (
    " In top_left, a positive joint1 move swings the arm towards the top"
    " of the image."
)
capx_docs = """\
Depth: `segment()` uses the `{camera}` image; `obs["depth"]` is its
depth in metres aligned pixel for pixel (0 = no data), `obs["intrinsics"]`
its 3x3 camera matrix.{extrinsics} Look with the arm near home: with the
TCP at the camera end of the box (y below about {occluding_y:.2f}) the arm
hides the middle of the image. With the arm at home, the gripper itself
hides what stands just beyond it, on the side away from the camera: in a
check it hid the top {hidden_mm:.0f} mm of a bottle {beyond_cm:.0f} cm
beyond the home TCP. To measure such an object, move the TCP aside first,
for example to ({aside[0]:.2f}, {aside[1]:.2f}, {aside[2]:.2f}) m, and
segment it in the next turn, whose observation shows the new pose.
IK: `solve_ik(position, quaternion_wxyz)` takes the TCP position in the
base frame, metres, and returns six joint angles in degrees for
`move_to_joints`, choosing the solution nearest the previous answer (home
at the start). A target outside the joint range or the workspace raises
ConnectionError whose text holds `UR7e IK:` and the reason: the server
is running, the target is refused.
{grasp}Motion: `move_to_joints` moves all six joints together in a straight line
in joint space at up to about 8 deg/s, so the tool tip curves slightly
(about 1 mm over a 5 cm move); split long or straight-line moves into
steps of 1-2 cm.
Stops: a collision or excess force puts the controller in a protective
stop; the arm then ignores commands. The state text does not show it:
when a move did not arrive, print `obs.get("motion_report")`, which is
None until a stop and then holds `lines` saying whether the controller is
still stopped (its advice about `move_joints` is for another agent;
`move_to_joints` always sets all six joints).
Tracking: after the last target a turn queued, the arm is held there
until every joint is within 0.02 deg of it (at most 3 s), so the state
at the start of the next turn is the settled pose.
Replies: write plain Python only; there are no tools, so never wrap the
code in tool-call markup such as `<invoke>` or `<parameter>`, which fails
as a SyntaxError. Put any explanation in `#` comments: a sentence of
prose before the code also fails as a SyntaxError, and so does writing
the next turn's report yourself; reply with one program and wait for its
result. To stop, reply with FINISH or GIVE_UP alone, with no other
text.{box}
"""
extrinsics_docs = (
    ' `obs["extrinsics"]` is the 4x4 camera-to-base transform (points in'
    " the camera frame, metres, to the base frame); in a check, points it"
    " mapped were {mean:.1f} mm from the arm's own position on average and"
    " at most {most:.1f} mm."
)
grasp_docs = (
    "Grasping: at home the tool points straight down with quaternion_wxyz"
    " {quaternion} (TCP x along base {axes[0]}, y along base {axes[1]}, z"
    " along base {axes[2]}); a turn about the base z axis keeps it pointing"
    " down. The Hand-E fingers close along the TCP x axis."
    # GraspNet off:
    # " `plan_grasp` poses are for a Franka hand: the point between its"
    # " fingertips is {depth:.4f} m along the pose's z (approach) axis"
    # " from its origin, and its fingers close along the pose's x axis."
    "{centring}\n"
)
centring_docs = (
    " Fully open, the Hand-E fingers are about {open_mm:.0f} mm apart, so"
    " an object {object_mm:.0f} mm wide leaves about {side_mm:.0f} mm on"
    " each side along the closing axis, and a finger lands on the object"
    " when the aim is off by more."
)
slant_docs = (
    " The RealSense looks along base {look} at a slant, so the points near"
    " an object's top include the top of the face toward the camera. Take"
    " the 95th percentile of the object's point heights as its top and keep"
    " the points within {band_mm:.0f} mm of it; a narrower band, or one"
    " measured from the highest point, holds only the part of the top"
    " nearest the camera. In a check the median of that band sat up to"
    " {lean:.0f} mm toward the camera (base {toward}), while the midpoint"
    " between its 2nd and 98th percentiles along each base axis was within"
    " {mid:.0f} mm of where the closed fingers then centred the object."
)
no_extrinsics_docs = (
    " No camera-to-base calibration is loaded: camera coordinates cannot"
    " be turned into base-frame targets yet."
)
box_docs = (
    "\nTest box: the TCP must stay within +/-{half:.3f} m of the home TCP"
    " ({cx:.3f}, {cy:.3f}, {cz:.3f}) m on every axis; a step outside it"
    " ends the run, so keep targets a few millimetres inside it."
)


def load_extrinsics(path: str) -> npt.NDArray[np.float64] | None:
    """Read a camera-to-base 4x4 transform from a JSON file, or None.

    The file is written by the calibration script; its
    ``camera_to_base`` entry holds the matrix row by row.

    Raises:
        ValueError: If the file has no valid 4x4 ``camera_to_base``.
    """
    if not path:
        return None
    data = json.loads(Path(path).read_text())
    matrix = np.asarray(data.get("camera_to_base"), dtype=np.float64)
    if matrix.shape != extrinsics_shape:
        raise ValueError(f"{path}: camera_to_base must be 4x4")
    return matrix


def _nearest_axis(direction: npt.ArrayLike) -> str:
    """The signed base axis ('+x', '-z', ...) closest to a direction."""
    vector = np.asarray(direction, dtype=np.float64)
    index = int(np.argmax(np.abs(vector)))
    sign = "+" if vector[index] >= 0 else "-"
    return sign + axis_names[index]


class StartBoxGuard:
    """Abort the run when the TCP leaves a box around a fixed centre."""

    def __init__(
        self, center_m: npt.ArrayLike, half_size_m: float, tcp_offset_m: Any
    ) -> None:
        self.center_m = np.asarray(center_m, dtype=np.float64)
        self.half_size_m = float(half_size_m)
        self.tcp_offset_m = tcp_offset_m

    def violation(self, joints_deg: npt.ArrayLike) -> str | None:
        """Explain why a pose leaves the box, or return None."""
        joints = np.asarray(joints_deg, dtype=np.float64)[: len(joint_labels)]
        tcp = frame_points(joints, self.tcp_offset_m)[-1]
        offset = tcp - self.center_m
        for axis, value in zip(axis_names, offset, strict=True):
            if abs(value) > self.half_size_m:
                return (
                    f"TCP {axis} is {value * 1000:+.1f} mm from the home "
                    f"TCP, outside the +/-{self.half_size_m * 1000:.0f} mm "
                    "test box"
                )
        return None

    def review(self, action: Action, store: dict[str, Any]) -> Action:
        """Pass an in-box action unchanged, else abort.

        Raises:
            SafetyAbort: If the action's TCP leaves the box.
        """
        reason = self.violation(action.data)
        if reason is not None:
            raise SafetyAbort(f"ur7e_capx box guard: {reason}")
        return action


class Ur7eCapxEmbodiment(Ur7eEmbodiment):
    """``ur7e`` with a RealSense for the ``capx`` code-as-policy policy.

    Args:
        home_deg: Six comma-separated home joint angles in degrees;
            give the IK server the same value when it is changed.
        tcp_z_low: Floor of the TCP box, metres in the base frame;
            give the IK server the same value when it is changed.
        realsense_serial: RealSense serial; empty takes the only one.
        realsense_width: RealSense stream width, pixels.
        realsense_height: RealSense stream height, pixels.
        extrinsics_file: JSON from the calibration script with the
            camera-to-base transform; empty until calibrated.
        box_m: Half size of the box guard around the home TCP, metres;
            0 (default) turns it off.
        hikvision: Comma-separated ceiling cameras to open (default all
            three); leave one out when its stream is down.
        **kwargs: Every other ``ur7e`` embodiment argument.
    """

    def __init__(
        self,
        home_deg: str = default_capx_home_deg,
        tcp_z_low: float = capx_z_m[0],
        realsense_serial: str = "",
        realsense_width: int = 640,
        realsense_height: int = 480,
        extrinsics_file: str = "",
        box_m: float = 0.0,
        hikvision: str = "top_left,top_right,top_mid",
        **kwargs: Any,
    ) -> None:
        super().__init__(home_deg=home_deg, tcp_z_low=tcp_z_low, **kwargs)
        wanted = [n.strip() for n in str(hikvision).split(",") if n.strip()]
        unknown = set(wanted) - set(self.camera_devices)
        if unknown:
            raise ValueError(f"unknown HikVision camera(s): {sorted(unknown)}")
        for name in list(self.camera_devices):
            if name not in wanted:
                del self.camera_devices[name]
                del self.robot_config.cameras[name]
        self.realsense = RealSenseCamera(
            str(realsense_serial), int(realsense_width), int(realsense_height)
        )
        self.extrinsics = load_extrinsics(str(extrinsics_file))
        self.box_m = float(box_m)
        self.box_guard: StartBoxGuard | None = None
        if self.box_m > 0:
            center = frame_points(self.home_deg, self.workspace.tcp_offset_m)
            self.box_guard = StartBoxGuard(
                center[-1], self.box_m, self.workspace.tcp_offset_m
            )
            reason = self.box_guard.violation(self.home_deg)
            if reason is not None:  # cannot happen; guards the maths
                raise ValueError(reason)
        # Only the newest observation's depth is kept: capx reads depth
        # while the model thinks, when no step has run since the
        # observation it was shown, and older observations stay small.
        self._depth_id = 0
        self._depth_cache: tuple[int, npt.NDArray[np.float32]] | None = None

        base = self.info
        cameras = (
            *(
                spec
                for spec in base.observation_space.cameras
                if spec.name in self.camera_devices
            ),
            CameraSpec(
                camera_name, int(realsense_height), int(realsense_width)
            ),
        )
        box_text = ""
        if self.box_guard is not None:
            cx, cy, cz = self.box_guard.center_m
            box_text = box_docs.format(half=self.box_m, cx=cx, cy=cy, cz=cz)
        docs = self._capx_docs(base.docs or "", box_text)
        self.info = dataclasses.replace(
            base,
            name="ur7e_capx",
            observation_space=dataclasses.replace(
                base.observation_space, cameras=cameras
            ),
            docs=docs,
        )

    def _make_workspace(self, tcp_z_low: float) -> Workspace:
        """The CaP-X box instead of the ``ur7e`` one."""
        return capx_workspace(tcp_z_low)

    def _capx_docs(self, base_docs: str, box_text: str) -> str:
        """Model-facing notes: ``ur7e`` limits plus what ``capx`` sees.

        Raises:
            ValueError: If the ``ur7e`` docs no longer contain the
                sentence this text is spliced at.
        """
        for splice in (base_docs_workspace, base_docs_end):
            if splice not in base_docs:
                raise ValueError(
                    f"ur7e docs changed: {splice!r} not found; "
                    "update the ur7e_capx docs"
                )
        ws = self.workspace
        workspace = workspace_docs.format(
            ws=ws,
            beyond=tcp_beyond_fingertip_m,
            beyond_mm=tcp_beyond_fingertip_m * 1000,
            mat=mat_z_m,
            clearance_mm=(ws.z_low + tcp_beyond_fingertip_m - mat_z_m) * 1000,
        )
        x, y, z = frame_points(self.home_deg, self.workspace.tcp_offset_m)[-1]
        home_rotation = tcp_pose(self.home_deg, self.workspace.tcp_offset_m)
        quaternion = wxyz_from_rotation(home_rotation[:3, :3])
        grasp = grasp_docs.format(
            quaternion="[" + ", ".join(f"{v:.4f}" for v in quaternion) + "]",
            axes=[_nearest_axis(c) for c in home_rotation[:3, :3].T],
            # GraspNet off: depth=franka_fingertip_depth_m,
            centring=self._centring_docs(),
        )
        names = list(self.camera_devices)
        ceiling = ceiling_docs.format(
            names=", ".join(names) if names else "no",
            verb="is a" if len(names) == 1 else "are",
            plural="" if len(names) == 1 else "s",
            camera=camera_name,
            top_left=top_left_docs if "top_left" in names else "",
        )
        return (
            base_docs.split(base_docs_workspace)[0]
            + workspace
            + home_tip_docs.format(x=x, y=y, z=z)
            + ceiling
            + capx_docs.format(
                camera=camera_name,
                extrinsics=(
                    extrinsics_docs.format(
                        mean=calibration_check_mean_mm,
                        most=calibration_check_max_mm,
                    )
                    if self.extrinsics is not None
                    else no_extrinsics_docs
                ),
                occluding_y=occluding_tcp_y_m,
                hidden_mm=home_hidden_top_mm,
                beyond_cm=home_hidden_beyond_cm,
                aside=look_aside_tcp_m,
                grasp=grasp,
                box=box_text,
            )
        )

    def _centring_docs(self) -> str:
        """Finger clearance, plus the RealSense slant when calibrated."""
        text = centring_docs.format(
            open_mm=hand_e_open_width_m * 1000,
            object_mm=reference_object_width_m * 1000,
            side_mm=(hand_e_open_width_m - reference_object_width_m) / 2 * 1000,
        )
        if self.extrinsics is None:
            return text
        optical_axis = np.asarray(self.extrinsics, dtype=np.float64)[:3, 2]
        level = np.array([optical_axis[0], optical_axis[1], 0.0])
        look = _nearest_axis(level)
        toward = ("-" if look[0] == "+" else "+") + look[1:]
        return text + slant_docs.format(
            look=look,
            toward=toward,
            band_mm=top_face_band_m * 1000,
            lean=top_face_median_lean_mm,
            mid=top_face_midpoint_error_mm,
        )

    def step(self, action: Action) -> StepResult:
        """``ur7e`` step; after a chunk's marked last action, settle.

        Returns:
            The step result, with a fresh observation read after the
            arm settled when ``action.meta`` carries ``settle_meta_key``.
        """
        result = super().step(action)
        if not action.meta.get(settle_meta_key):
            return result
        self.settle()
        return dataclasses.replace(result, observation=self._observe(None))

    def settle(self) -> bool:
        """Re-send the last target each tick until the joints reach it.

        Returns:
            True once every joint is within ``settle_tolerance_deg`` of
            the last sent target; False after ``settle_timeout_s`` or
            during a controller stop, which leaves the arm where it is.
        """
        assert self.robot is not None and self.robot.driver is not None
        if self._last_sent is None:
            return True
        target = self._last_sent
        command = {
            f"{label}.pos": float(value)
            for label, value in zip(dim_labels, target, strict=True)
        }
        joints_target = target[: len(joint_labels)]
        deadline = time.monotonic() + settle_timeout_s
        while True:
            joints = np.degrees(self.robot.driver.joints())
            if np.max(np.abs(joints - joints_target)) <= settle_tolerance_deg:
                return True
            if self.robot.stop_report.active or time.monotonic() > deadline:
                return False
            self._wait_tick()
            self.robot.send_action(command)
            self._last_step_time = time.monotonic()

    def contribute_guards(self, action_space: Box) -> GuardContribution:
        """Workspace guard of ``ur7e``, plus the box guard when enabled."""
        guards = tuple(super().contribute_guards(action_space).guards)
        if self.box_guard is not None:
            guards = (*guards, ("ur7e-capx-box", self.box_guard))
        return GuardContribution(guards=guards)

    def health(self) -> HealthReport:
        """``ur7e`` checks plus the RealSense being connected."""
        report = super().health()
        serials = list_serials()
        wanted = self.realsense.serial
        found = wanted in serials if wanted else len(serials) == 1
        detail = f"{len(serials)} RealSense device(s) connected"
        return HealthReport(
            checks=(*report.checks, HealthCheck("realsense", found, detail))
        )

    def reset(self, scene: Any, *, seed: int | None = None) -> Any:
        """Start the RealSense, then the ``ur7e`` reset (move home)."""
        self.realsense.connect()
        self._depth_cache = None
        return super().reset(scene, seed=seed)

    def close(self) -> None:
        """Release the robot, then the RealSense."""
        try:
            super().close()
        finally:
            self.realsense.disconnect()
            self._depth_cache = None

    def _observe(self, instruction: str | None) -> Any:
        observation = super()._observe(instruction)
        frame = self.realsense.read()
        self._depth_id += 1
        depth_id = self._depth_id
        self._depth_cache = (depth_id, frame.depth_m())
        extra = dict(observation.extra)
        extra["depth"] = lambda: self._depth_for(depth_id)
        extra["intrinsics"] = self.realsense.intrinsics
        extra["realsense_frame"] = frame.number
        if self.extrinsics is not None:
            extra["extrinsics"] = self.extrinsics
        return dataclasses.replace(
            observation,
            images={**observation.images, camera_name: frame.color},
            extra=extra,
        )

    def _depth_for(self, depth_id: int) -> npt.NDArray[np.float32]:
        cache = self._depth_cache
        if cache is None or cache[0] != depth_id:
            raise KeyError(
                "depth is kept only for the newest observation; read "
                "obs['depth'] in the turn that received it"
            )
        return cache[1]
