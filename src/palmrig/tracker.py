"""MediaPipe HandLandmarker wrapper with optional EMA landmark smoothing."""

from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from .paths import app_dir, bundle_dir

DEFAULT_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
DEFAULT_MODEL_PATH = bundle_dir() / "models" / "hand_landmarker.task"
_WRITABLE_MODEL_PATH = app_dir() / "models" / "hand_landmarker.task"
_FLIP_HANDEDNESS = {"Left": "Right", "Right": "Left"}


@dataclass(slots=True)
class TrackedHand:
    """Normalized and pixel-space hand landmarks for a single detected hand."""

    handedness: str
    score: float
    landmarks_px: list[tuple[int, int]]
    landmarks_norm: list[tuple[float, float, float]]
    is_mirrored: bool = True


def ensure_model(model_path: Path = DEFAULT_MODEL_PATH) -> Path:
    """Ensure the MediaPipe hand_landmarker.task model exists locally."""
    if model_path.exists():
        return model_path
    if model_path == DEFAULT_MODEL_PATH and _WRITABLE_MODEL_PATH.exists():
        return _WRITABLE_MODEL_PATH
    target = _WRITABLE_MODEL_PATH if model_path == DEFAULT_MODEL_PATH else model_path
    target.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(DEFAULT_MODEL_URL, target)
    return target


class HandTracker:
    """Detects up to two hands and returns 21-point landmarks per hand."""

    def __init__(
        self,
        *,
        running_mode: Literal["IMAGE", "VIDEO"] = "VIDEO",
        max_num_hands: int = 2,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        smoothing_alpha: float = 0.55,
        model_path: Path = DEFAULT_MODEL_PATH,
    ) -> None:
        resolved_model = ensure_model(model_path)
        mode = (
            vision.RunningMode.IMAGE
            if running_mode == "IMAGE"
            else vision.RunningMode.VIDEO
        )
        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(resolved_model)),
            running_mode=mode,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._running_mode = running_mode
        self._smoothing_alpha = smoothing_alpha
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._prev_norm: dict[str, np.ndarray] = {}
        self._last_timestamp_ms = -1

    def __enter__(self) -> HandTracker:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """Release MediaPipe resources."""
        self._landmarker.close()

    def detect(
        self,
        frame_bgr: np.ndarray,
        timestamp_ms: int | None = None,
        *,
        mirrored: bool = True,
    ) -> list[TrackedHand]:
        """Run hand landmark detection on a BGR frame.

        MediaPipe HandLandmarker expects unmirrored input; when ``mirrored`` is
        True (selfie/flipped view), Left/Right labels are swapped to match the
        user's real-world hand.
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return []

        height, width = frame_bgr.shape[:2]
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)

        if self._running_mode == "IMAGE":
            result = self._landmarker.detect(mp_image)
        else:
            ts = timestamp_ms if timestamp_ms is not None else self._last_timestamp_ms + 33
            if ts <= self._last_timestamp_ms:
                ts = self._last_timestamp_ms + 1
            self._last_timestamp_ms = ts
            result = self._landmarker.detect_for_video(mp_image, ts)

        hands: list[TrackedHand] = []
        active_labels: set[str] = set()

        for idx, hand_landmarks in enumerate(result.hand_landmarks):
            handedness_list = result.handedness[idx] if idx < len(result.handedness) else []
            raw_label = handedness_list[0].category_name if handedness_list else f"Hand{idx}"
            label = _FLIP_HANDEDNESS.get(raw_label, raw_label) if mirrored else raw_label
            score = float(handedness_list[0].score) if handedness_list else 0.0
            active_labels.add(label)

            coords = np.array(
                [(lm.x, lm.y, lm.z) for lm in hand_landmarks], dtype=np.float32
            )
            if self._running_mode == "VIDEO" and 0.0 < self._smoothing_alpha < 1.0:
                if label in self._prev_norm:
                    coords = (
                        self._smoothing_alpha * coords
                        + (1.0 - self._smoothing_alpha) * self._prev_norm[label]
                    )
                self._prev_norm[label] = coords

            landmarks_norm = [(float(x), float(y), float(z)) for x, y, z in coords]
            landmarks_px = [
                (int(round(x * width)), int(round(y * height)))
                for x, y, _ in coords
            ]
            hands.append(
                TrackedHand(
                    handedness=label,
                    score=score,
                    landmarks_px=landmarks_px,
                    landmarks_norm=landmarks_norm,
                    is_mirrored=mirrored,
                )
            )

        # Drop stale smoothing state for hands that left the frame.
        for stale_label in list(self._prev_norm):
            if stale_label not in active_labels:
                del self._prev_norm[stale_label]

        return hands
