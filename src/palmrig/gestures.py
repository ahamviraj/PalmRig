"""Geometric hand gesture classifier and temporal debouncer."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .tracker import TrackedHand

FINGER_NAMES = ("thumb", "index", "middle", "ring", "pinky")


@dataclass(frozen=True, slots=True)
class GestureResult:
    """Classified gesture and per-finger extension states for a single hand."""

    name: str
    confidence: float
    finger_states: tuple[bool, bool, bool, bool, bool]  # thumb, index, middle, ring, pinky


def _dist(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def _joint_angle_deg(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Return the interior angle (degrees) at vertex b formed by segments b->a and b->c."""
    ba = a - b
    bc = c - b
    norm = float(np.linalg.norm(ba) * np.linalg.norm(bc))
    if norm < 1e-6:
        return 0.0
    cos_val = max(-1.0, min(1.0, float(np.dot(ba, bc)) / norm))
    return math.degrees(math.acos(cos_val))


class GestureClassifier:
    """Rule-based geometric gesture classifier invariant to hand scale and rotation."""

    def __init__(self, pinch_threshold: float = 0.34) -> None:
        self.pinch_threshold = pinch_threshold

    def classify(self, hand: TrackedHand) -> GestureResult:
        """Classify a single TrackedHand into a named gesture."""
        pts = np.array([(x, y) for x, y, _ in hand.landmarks_norm], dtype=np.float32)
        if len(pts) < 21:
            return GestureResult("UNKNOWN", 0.0, (False, False, False, False, False))

        wrist = pts[0]
        palm_scale = _dist(wrist, pts[9])
        if palm_scale < 1e-4:
            return GestureResult("UNKNOWN", 0.0, (False, False, False, False, False))

        # Thumb extension: tip is further from pinky MCP and index MCP than thumb MCP.
        thumb_ext = (
            _dist(pts[4], pts[17]) > _dist(pts[2], pts[17]) * 1.15
            and _dist(pts[4], pts[5]) > palm_scale * 0.42
        )

        # Finger extension for index, middle, ring, pinky: tip further from wrist than PIP + straight PIP angle.
        finger_indices = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
        fingers_ext: list[bool] = []
        for mcp, pip, tip in finger_indices:
            tip_dist = _dist(pts[tip], wrist)
            pip_dist = _dist(pts[pip], wrist)
            angle = _joint_angle_deg(pts[mcp], pts[pip], pts[tip])
            fingers_ext.append(tip_dist > pip_dist * 1.10 and angle > 130.0)

        states = (thumb_ext, fingers_ext[0], fingers_ext[1], fingers_ext[2], fingers_ext[3])
        idx_ext, mid_ext, ring_ext, pinky_ext = fingers_ext

        pinch_ratio = _dist(pts[4], pts[8]) / palm_scale
        # Require index tip to be forward of its MCP knuckle so a closed fist isn't misread as pinch.
        is_pinched = pinch_ratio < self.pinch_threshold and _dist(pts[8], wrist) > _dist(pts[5], wrist) * 1.05

        # Priority-ordered gesture rules
        if is_pinched:
            if mid_ext and ring_ext and pinky_ext:
                conf = min(0.99, 0.80 + (self.pinch_threshold - pinch_ratio) * 0.5)
                return GestureResult("OK", conf, states)
            if not (mid_ext and ring_ext and pinky_ext):
                conf = min(0.99, 0.80 + (self.pinch_threshold - pinch_ratio) * 0.5)
                return GestureResult("PINCH", conf, states)

        if thumb_ext and idx_ext and mid_ext and ring_ext and pinky_ext:
            return GestureResult("OPEN_PALM", 0.95, states)

        if not thumb_ext and not idx_ext and not mid_ext and not ring_ext and not pinky_ext:
            return GestureResult("FIST", 0.93, states)

        if not thumb_ext and not idx_ext and mid_ext and not ring_ext and not pinky_ext:
            return GestureResult("INSULT", 0.92, states)

        if idx_ext and pinky_ext and not mid_ext and not ring_ext:
            return GestureResult("SWAG", 0.92, states)

        if thumb_ext and idx_ext and mid_ext and not ring_ext and not pinky_ext:
            return GestureResult("GUN", 0.91, states)

        if thumb_ext and idx_ext and not mid_ext and not ring_ext and not pinky_ext:
            thumb_idx_pip = _dist(pts[4], pts[6]) / palm_scale
            if pinch_ratio < 1.05 or thumb_idx_pip < 0.85:
                return GestureResult("LOVE", 0.90, states)
            return GestureResult("SWAG", 0.90, states)

        if not thumb_ext and idx_ext and not mid_ext and not ring_ext and not pinky_ext:
            return GestureResult("POINT", 0.92, states)

        if not thumb_ext and idx_ext and mid_ext and not ring_ext and not pinky_ext:
            return GestureResult("PEACE", 0.92, states)

        if thumb_ext and not idx_ext and not mid_ext and not ring_ext and not pinky_ext:
            # Thumb pointing upward in image coordinates (smaller y = higher on screen).
            if pts[4][1] < pts[2][1] and pts[4][1] < wrist[1]:
                return GestureResult("THUMBS_UP", 0.90, states)

        return GestureResult("UNKNOWN", 0.50, states)

    def classify_frame(self, hands: list[TrackedHand]) -> list[GestureResult]:
        """Classify all hands in a frame, including two-hand gestures like LOVE (heart)."""
        results = [self.classify(h) for h in hands]
        if len(hands) == 2 and self._is_two_hand_heart(hands[0], hands[1]):
            return [
                GestureResult("LOVE", 0.94, r.finger_states)
                for r in results
            ]
        return results

    @staticmethod
    def _is_two_hand_heart(h0: TrackedHand, h1: TrackedHand) -> bool:
        p0 = np.array([(x, y) for x, y, _ in h0.landmarks_norm], dtype=np.float32)
        p1 = np.array([(x, y) for x, y, _ in h1.landmarks_norm], dtype=np.float32)
        if len(p0) < 21 or len(p1) < 21:
            return False
        avg_scale = (_dist(p0[0], p0[9]) + _dist(p1[0], p1[9])) * 0.5
        if avg_scale < 1e-4:
            return False
        thumb_dist = _dist(p0[4], p1[4]) / avg_scale
        index_dist = _dist(p0[8], p1[8]) / avg_scale
        thumbs_below_indices = p0[4][1] > p0[8][1] and p1[4][1] > p1[8][1]
        return thumb_dist < 0.45 and index_dist < 0.55 and thumbs_below_indices


class GestureDebouncer:
    """Temporal hysteresis filter that prevents single-frame gesture label flicker."""

    def __init__(self, min_frames: int = 4) -> None:
        self.min_frames = max(1, min_frames)
        self._stable: dict[str, GestureResult] = {}
        self._candidate_name: dict[str, str] = {}
        self._candidate_count: dict[str, int] = {}

    def update(self, hand_key: str, raw: GestureResult) -> GestureResult:
        """Update temporal state for a hand and return the stabilized GestureResult."""
        if hand_key not in self._stable:
            self._stable[hand_key] = raw
            self._candidate_name[hand_key] = raw.name
            self._candidate_count[hand_key] = self.min_frames
            return raw

        current = self._stable[hand_key]
        if raw.name == current.name:
            self._candidate_name[hand_key] = raw.name
            self._candidate_count[hand_key] = self.min_frames
            self._stable[hand_key] = raw
            return raw

        if self._candidate_name.get(hand_key) == raw.name:
            self._candidate_count[hand_key] = self._candidate_count.get(hand_key, 0) + 1
        else:
            self._candidate_name[hand_key] = raw.name
            self._candidate_count[hand_key] = 1

        if self._candidate_count[hand_key] >= self.min_frames:
            self._stable[hand_key] = raw
            return raw

        # Keep stabilized name, but reflect live finger states for responsive visual dots.
        return GestureResult(current.name, current.confidence, raw.finger_states)

    def prune(self, active_keys: set[str]) -> None:
        """Remove state for hands no longer present in the frame."""
        for key in list(self._stable):
            if key not in active_keys:
                del self._stable[key]
                self._candidate_name.pop(key, None)
                self._candidate_count.pop(key, None)
