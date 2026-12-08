"""Visual HUD overlay for handedness, stabilized gestures, and finger states."""

from __future__ import annotations

import cv2
import numpy as np

from .gestures import GestureResult
from .tracker import TrackedHand

GOLD_BGR = (0, 200, 255)
DARK_BG_BGR = (24, 20, 17)
TEXT_BGR = (242, 236, 232)
MUTED_BGR = (165, 160, 150)


class HUDRenderer:
    """Draws per-hand gesture badges and finger-extension dots onto a BGR frame."""

    def draw(
        self,
        frame_bgr: np.ndarray,
        hands: list[TrackedHand],
        gestures: list[GestureResult],
        *,
        fps: float | None = None,
        source_label: str | None = None,
        action_status: str | None = None,
    ) -> np.ndarray:
        canvas = frame_bgr.copy()
        h, w = canvas.shape[:2]

        for hand, gesture in zip(hands, gestures):
            self._draw_hand_badge(canvas, hand, gesture, w, h)

        if fps is not None or source_label is not None or action_status is not None:
            parts = ["PalmRiG"]
            if source_label:
                parts.append(f"[{source_label}]")
            parts.append(f"Hands: {len(hands)}")
            if fps is not None:
                parts.append(f"FPS: {fps:.1f}")
            if action_status is not None:
                parts.append(f"OS: {action_status}")
            banner = "  |  ".join(parts)
            cv2.rectangle(canvas, (10, 8), (18 + len(banner) * 10, 38), DARK_BG_BGR, -1)
            cv2.rectangle(canvas, (10, 8), (18 + len(banner) * 10, 38), GOLD_BGR, 1)
            cv2.putText(
                canvas,
                banner,
                (18, 29),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                GOLD_BGR,
                1,
                cv2.LINE_AA,
            )

        return canvas

    def _draw_hand_badge(
        self,
        canvas: np.ndarray,
        hand: TrackedHand,
        gesture: GestureResult,
        frame_w: int,
        frame_h: int,
    ) -> None:
        xs = [pt[0] for pt in hand.landmarks_px]
        ys = [pt[1] for pt in hand.landmarks_px]
        if not xs or not ys:
            return

        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        label = f"{hand.handedness.upper()}  {gesture.name}  {int(gesture.confidence * 100)}%"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.55
        thickness = 1
        (tw, th), _ = cv2.getTextSize(label, font, font_scale, thickness)

        badge_w = max(tw + 20, 140)
        badge_h = th + 28
        cx = (min_x + max_x) // 2
        x1 = max(8, min(frame_w - badge_w - 8, cx - badge_w // 2))
        y1 = max(44, min_y - badge_h - 10)
        if min_y - badge_h - 10 < 44:
            y1 = min(frame_h - badge_h - 8, max_y + 12)
        x2 = x1 + badge_w
        y2 = y1 + badge_h

        # Translucent dark pill background
        roi = canvas[y1:y2, x1:x2]
        if roi.size > 0:
            overlay = np.full_like(roi, DARK_BG_BGR)
            cv2.addWeighted(overlay, 0.72, roi, 0.28, 0.0, dst=roi)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), GOLD_BGR, 1, lineType=cv2.LINE_AA)

        cv2.putText(
            canvas,
            label,
            (x1 + 10, y1 + th + 8),
            font,
            font_scale,
            GOLD_BGR if gesture.name != "UNKNOWN" else TEXT_BGR,
            thickness,
            cv2.LINE_AA,
        )

        # 5-dot finger state indicator (Thumb -> Pinky)
        dot_y = y2 - 9
        dot_start_x = x1 + 14
        for idx, extended in enumerate(gesture.finger_states):
            dot_x = dot_start_x + idx * 14
            if extended:
                cv2.circle(canvas, (dot_x, dot_y), 4, GOLD_BGR, -1, lineType=cv2.LINE_AA)
            else:
                cv2.circle(canvas, (dot_x, dot_y), 4, MUTED_BGR, 1, lineType=cv2.LINE_AA)
