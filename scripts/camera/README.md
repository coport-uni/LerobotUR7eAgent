# External cameras

The three HikVision PTZ cameras from coport-uni/FR5ControllerVLA are
reused unchanged: RTSP is piped through ffmpeg into v4l2loopback
devices, and LeRobot's `opencv` camera reads those devices.

| Camera IP     | Device        | LeRobot key |
|---------------|---------------|-------------|
| 192.168.1.218 | `/dev/video18`| `top_left`  |
| 192.168.1.219 | `/dev/video19`| `top_right` |
| 192.168.1.220 | `/dev/video20`| `top_mid`   |

Addresses and credentials come from the repository `.env` (see
`.env.example`). Never commit `.env`.

## 1. Host: load v4l2loopback (once per boot)

The dev container has no kernel modules for the host kernel, so the
module is loaded on the host. The container shares the host `/dev`, so
the devices then appear inside it.

```bash
sudo apt install -y v4l2loopback-dkms v4l2loopback-utils
sudo modprobe v4l2loopback devices=3 video_nr=18,19,20 \
    card_label="HikVision .218,HikVision .219,HikVision .220" \
    exclusive_caps=1,1,1
ls -l /dev/video18 /dev/video19 /dev/video20
```

To remove the devices later: `sudo modprobe -r v4l2loopback` (stop the
ffmpeg writers first).

## 2. Container: start the streams

```bash
scripts/camera/teardown_camera.sh   # always first (FR5 G6)
scripts/camera/setup_camera.sh      # check devices, PTZ preset, stream
```

`CAMERA_PRESET` in `.env` selects the PTZ preset (default `Preset 1`).
ffmpeg logs go to `/tmp/rtsp_to_v4l2/cam_<nr>.log`.

## 3. Container: verify through LeRobot

```bash
.venv/bin/python claude_test/check_lerobot_cameras.py
```

Expected: one line per camera with `shape=(720, 1280, 3)`, plus a saved
frame in `docs/verification/<date>_camera_check/`. The measured read rate follows the
RTSP source (~24 fps); the LeRobot control loop paces at 20 Hz.

`CAMERA_RTSP_PATH` selects the stream: `.../channels/01` is the main
stream (1280 x 720, used since 2026-12-16), `.../channels/02` the sub
stream (640 x 480, the same 16:9 view squeezed to 4:3). The configured
width and height must match the stream. Datasets recorded at 640 x 480
do not mix with new ones.

Keep the cameras' Video Frame Rate at 24 fps: ffmpeg assumes 24 fps for
this stream, and at 20 fps it repeats one frame in six.

## LeRobot camera config

Always set `backend` to V4L2 (`200`, `cv2.CAP_V4L2`). With the default
ANY backend OpenCV opens a `/dev/videoN` path through FFMPEG, which
rejects every property set, and LeRobot 0.7.0 then fails with
`failed to set capture_width=1280 (... width_success=False)`.

```
top_left: {type: opencv, index_or_path: /dev/video18, width: 1280,
           height: 720, fps: 20, backend: 200}
```
