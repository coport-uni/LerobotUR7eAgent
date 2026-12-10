"""RealSense color + depth source for the ``capx`` perception helpers.

``capx`` segments the RGB image of one camera and plans grasps on the
depth image of the same camera, so every mask pixel must index the
depth pixel seen through the same ray. LeRobot 0.7.0's RealSense camera
returns color and depth on their own sensor grids and exposes no
intrinsics, so this module aligns depth to color with the SDK, converts
it to metres and reports the color intrinsics.

A background thread keeps the newest aligned pair so an observation at
20 Hz never waits for the 30 fps camera.
"""

import threading
import time
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pyrealsense2 as rs

default_width, default_height = 640, 480
default_fps = 30
first_frame_timeout_s = 5.0
frame_wait_ms = 1000
# Auto exposure needs about a second before the first frame is usable.
settle_frames = 30


@dataclass(frozen=True)
class RealSenseFrame:
    """One color frame with the depth aligned to it.

    Attributes:
        color: RGB image ``(H, W, 3)`` uint8.
        depth_raw: Depth ``(H, W)`` uint16 in device units, 0 = no data.
        depth_scale: Metres per device unit.
        number: Device frame counter of the color frame.
        timestamp_s: Host time the pair was received.
    """

    color: npt.NDArray[np.uint8]
    depth_raw: npt.NDArray[np.uint16]
    depth_scale: float
    number: int
    timestamp_s: float

    def depth_m(self) -> npt.NDArray[np.float32]:
        """Depth in metres, 0.0 where the sensor has no data."""
        return self.depth_raw.astype(np.float32) * np.float32(self.depth_scale)


def list_serials() -> list[str]:
    """Serial numbers of the connected RealSense devices."""
    return [
        device.get_info(rs.camera_info.serial_number)
        for device in rs.context().query_devices()
    ]


class RealSenseCamera:
    """Aligned color + depth stream from one RealSense.

    Args:
        serial: Device serial; empty selects the only connected device.
        width: Stream width in pixels (color and depth).
        height: Stream height in pixels.
        fps: Stream rate.
    """

    def __init__(
        self,
        serial: str = "",
        width: int = default_width,
        height: int = default_height,
        fps: int = default_fps,
    ) -> None:
        self.serial = serial
        self.width = width
        self.height = height
        self.fps = fps
        self._pipeline: rs.pipeline | None = None
        self._thread: threading.Thread | None = None
        self._running = threading.Event()
        self._lock = threading.Lock()
        self._latest: RealSenseFrame | None = None
        self._error: Exception | None = None
        self._intrinsics: npt.NDArray[np.float64] | None = None
        self._distortion: npt.NDArray[np.float64] | None = None

    @property
    def is_connected(self) -> bool:
        """True while the background reader runs."""
        return self._running.is_set()

    @property
    def intrinsics(self) -> npt.NDArray[np.float64]:
        """Color camera matrix ``(3, 3)``; depth shares it after alignment.

        Raises:
            RuntimeError: Before :meth:`connect`.
        """
        if self._intrinsics is None:
            raise RuntimeError("RealSense not connected")
        return self._intrinsics

    @property
    def distortion(self) -> npt.NDArray[np.float64]:
        """Color distortion coefficients (Brown-Conrady, 5 values)."""
        if self._distortion is None:
            raise RuntimeError("RealSense not connected")
        return self._distortion

    def connect(self) -> None:
        """Start streaming and wait for the first settled frame.

        Raises:
            RuntimeError: If no frame arrives within the timeout.
        """
        if self.is_connected:
            return
        config = rs.config()
        if self.serial:
            config.enable_device(self.serial)
        config.enable_stream(
            rs.stream.color, self.width, self.height, rs.format.rgb8, self.fps
        )
        config.enable_stream(
            rs.stream.depth, self.width, self.height, rs.format.z16, self.fps
        )
        pipeline = rs.pipeline()
        profile = pipeline.start(config)
        depth_sensor = profile.get_device().first_depth_sensor()
        depth_scale = depth_sensor.get_depth_scale()
        color_profile = profile.get_stream(
            rs.stream.color
        ).as_video_stream_profile()
        intr = color_profile.get_intrinsics()
        self._intrinsics = np.array(
            [[intr.fx, 0.0, intr.ppx], [0.0, intr.fy, intr.ppy], [0, 0, 1]],
            dtype=np.float64,
        )
        self._distortion = np.asarray(intr.coeffs, dtype=np.float64)
        for _ in range(settle_frames):
            pipeline.wait_for_frames(frame_wait_ms)
        self._pipeline = pipeline
        self._error = None
        self._running.set()
        self._thread = threading.Thread(
            target=self._read_loop,
            args=(pipeline, float(depth_scale)),
            name="realsense",
            daemon=True,
        )
        self._thread.start()
        deadline = time.monotonic() + first_frame_timeout_s
        while self.latest() is None:
            if time.monotonic() > deadline:
                self.disconnect()
                raise RuntimeError("RealSense delivered no frame")
            time.sleep(0.01)

    def _read_loop(self, pipeline: rs.pipeline, depth_scale: float) -> None:
        align = rs.align(rs.stream.color)
        while self._running.is_set():
            try:
                frames = align.process(pipeline.wait_for_frames(frame_wait_ms))
            except RuntimeError as exc:
                self._error = exc
                continue
            color_frame = frames.get_color_frame()
            depth_frame = frames.get_depth_frame()
            if not color_frame or not depth_frame:
                continue
            frame = RealSenseFrame(
                color=np.asanyarray(color_frame.get_data()).copy(),
                depth_raw=np.asanyarray(depth_frame.get_data()).copy(),
                depth_scale=depth_scale,
                number=int(color_frame.get_frame_number()),
                timestamp_s=time.time(),
            )
            with self._lock:
                self._latest = frame
                self._error = None

    def latest(self) -> RealSenseFrame | None:
        """Newest aligned pair, or None before the first one."""
        with self._lock:
            return self._latest

    def read(self) -> RealSenseFrame:
        """Newest aligned pair.

        Raises:
            RuntimeError: If not connected, or the reader has no frame.
        """
        if not self.is_connected:
            raise RuntimeError("RealSense not connected")
        frame = self.latest()
        if frame is None:
            raise RuntimeError(f"RealSense has no frame: {self._error}")
        return frame

    def disconnect(self) -> None:
        """Stop the reader and the stream."""
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2 * frame_wait_ms / 1000)
            self._thread = None
        if self._pipeline is not None:
            try:
                self._pipeline.stop()
            finally:
                self._pipeline = None
        with self._lock:
            self._latest = None
