"""Move every configured HikVision camera to a named PTZ preset.

Ported from coport-uni/FR5ControllerVLA. Camera addresses, ONVIF ports
and credentials are read from the repository ``.env`` file instead of
being hardcoded. Each camera is handled independently so one offline
camera does not block the others.
"""

import logging
import os
import sys
from pathlib import Path

from onvif_controller import OnvifController

repo_dir = Path(__file__).resolve().parents[2]
default_preset = "Preset 1"


def load_env_file(env_path: Path) -> None:
    """Load ``KEY=VALUE`` lines into ``os.environ`` without overriding.

    Args:
        env_path: Path to a dotenv-style file. Missing files are
            ignored so values may also come from the shell.
    """
    if not env_path.is_file():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def read_camera_configs() -> list[dict]:
    """Build one connection config per camera from the environment.

    Returns:
        A list of dicts with ``ip``, ``port``, ``user`` and
        ``password`` keys, in the order of ``CAMERA_IPS``.

    Raises:
        ValueError: If ``CAMERA_IPS`` and ``CAMERA_ONVIF_PORTS`` have
            different lengths.
    """
    ips = os.environ["CAMERA_IPS"].split(",")
    ports = [int(p) for p in os.environ["CAMERA_ONVIF_PORTS"].split(",")]
    if len(ips) != len(ports):
        raise ValueError("CAMERA_IPS and CAMERA_ONVIF_PORTS differ in length")
    return [
        {
            "ip": ip,
            "port": port,
            "user": os.environ["CAMERA_USER"],
            "password": os.environ["CAMERA_PASS"],
        }
        for ip, port in zip(ips, ports, strict=True)
    ]


def goto_preset_all(preset_name: str) -> None:
    """Move every configured camera to the named preset, in order.

    Exceptions from a single camera are logged and swallowed so the
    remaining cameras still move.

    Args:
        preset_name: Target preset name, e.g. ``"Preset 1"``. It must
            already exist on each camera.
    """
    for cfg in read_camera_configs():
        try:
            camera = OnvifController(
                cfg["ip"], cfg["port"], cfg["user"], cfg["password"]
            )
            camera.camera_start()
            camera.go_to_preset(preset_name)
        except Exception as exc:
            logging.error("Camera %s failed: %s", cfg["ip"], exc)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    load_env_file(repo_dir / ".env")
    goto_preset_all(sys.argv[1] if len(sys.argv) > 1 else default_preset)
