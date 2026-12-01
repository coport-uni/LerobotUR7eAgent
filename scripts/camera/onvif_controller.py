"""Minimal ONVIF PTZ preset control for the HikVision cameras.

Ported from coport-uni/FR5ControllerVLA hkvision_related, keeping only
what the camera setup needs: connect, list presets, go to a preset.
"""

import logging

from onvif import ONVIFCamera


class OnvifController:
    """Connection to one ONVIF PTZ camera.

    The constructor does not touch the network; call ``camera_start``
    before any preset operation.
    """

    def __init__(self, ip: str, port: int, user: str, password: str):
        self._ip = ip
        self._port = port
        self._user = user
        self._password = password
        self._ptz = None
        self._profile = None

    def camera_start(self) -> None:
        """Open the ONVIF session and pick the first media profile."""
        camera = ONVIFCamera(self._ip, self._port, self._user, self._password)
        media = camera.create_media_service()
        self._ptz = camera.create_ptz_service()
        self._profile = media.GetProfiles()[0]
        logging.info("Camera %s connected", self._ip)

    def get_presets(self) -> list:
        """Return the preset objects stored on the camera.

        Returns:
            ONVIF preset objects, each with ``Name`` and ``token``.
        """
        request = self._ptz.create_type("GetPresets")
        request.ProfileToken = self._profile.token
        return self._ptz.GetPresets(request)

    def go_to_preset(self, preset_name: str):
        """Move the camera to the preset with the given name.

        Args:
            preset_name: Name of a preset stored on the camera.

        Returns:
            The ONVIF response, or ``None`` if no preset matched.
        """
        for preset in self.get_presets():
            if str(preset.Name) == preset_name:
                request = self._ptz.create_type("GotoPreset")
                request.ProfileToken = self._profile.token
                request.PresetToken = preset.token
                logging.info("Camera %s -> %s", self._ip, preset_name)
                return self._ptz.GotoPreset(request)
        logging.warning("Camera %s: preset %r not found", self._ip, preset_name)
        return None
