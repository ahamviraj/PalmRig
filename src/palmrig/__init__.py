"""PalmRig: Real-time hand tracking, gesture recognition, and anatomical wireframe HUD."""

from .camera import LocalCamera, ScrcpyCamera
from .gestures import GestureClassifier, GestureDebouncer, GestureResult
from .hud import HUDRenderer
from .rig_renderer import RigRenderer, RigStyle
from .tracker import HandTracker, TrackedHand

__all__ = [
    "HandTracker",
    "TrackedHand",
    "RigRenderer",
    "RigStyle",
    "GestureClassifier",
    "GestureDebouncer",
    "GestureResult",
    "HUDRenderer",
    "LocalCamera",
    "ScrcpyCamera",
]
