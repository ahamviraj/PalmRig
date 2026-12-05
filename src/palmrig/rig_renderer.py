"""Custom golden-yellow anatomical wireframe and phalangeal rig renderer."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .tracker import TrackedHand

# MediaPipe 21-landmark indices for each finger (base -> tip).
FINGER_CHAINS: tuple[tuple[int, ...], ...] = (
    (1, 2, 3, 4),      # Thumb
    (5, 6, 7, 8),      # Index
    (9, 10, 11, 12),   # Middle
    (13, 14, 15, 16),  # Ring
    (17, 18, 19, 20),  # Pinky
)

# Relative finger half-width multipliers (scaled against palm size).
FINGER_WIDTH_RATIOS: tuple[float, ...] = (0.095, 0.075, 0.078, 0.072, 0.064)


@dataclass(slots=True)
class RigStyle:
    """Visual styling for the anatomical wireframe rig."""

    color_bgr: tuple[int, int, int] = (0, 200, 255)  # Golden yellow (#FFC800)
    contour_thickness: int = 2
    axis_thickness: int = 2
    joint_thickness: int = 2


class RigRenderer:
    """Draws the PalmRig anatomical wireframe overlay onto a BGR frame."""

    def __init__(self, style: RigStyle | None = None) -> None:
        self.style = style or RigStyle()

    def draw(self, frame_bgr: np.ndarray, hands: list[TrackedHand]) -> np.ndarray:
        """Render the anatomical rig for all detected hands onto a copy of the frame."""
        canvas = frame_bgr.copy()
        for hand in hands:
            self._draw_hand(canvas, hand)
        return canvas

    def _draw_hand(self, canvas: np.ndarray, hand: TrackedHand) -> None:
        pts = np.array(hand.landmarks_px, dtype=np.float32)
        if len(pts) < 21:
            return

        palm_scale = float(np.linalg.norm(pts[9] - pts[0]))
        if palm_scale < 10.0:
            return

        color = self.style.color_bgr
        c_thick = max(1, int(round(self.style.contour_thickness * max(1.0, palm_scale / 220.0))))
        a_thick = max(1, int(round(self.style.axis_thickness * max(1.0, palm_scale / 240.0))))

        # 1. Palmar anchor hub (lower-center palm) + radiating metacarpal lines
        palm_anchor = 0.76 * pts[0] + 0.24 * pts[9]
        for mcp_idx in (1, 5, 9, 13, 17):
            self._line(canvas, palm_anchor, pts[mcp_idx], color, a_thick)

        # 2. Outer palm envelope connecting wrist-heel, pinky, knuckles, thumb base
        wrist_left = pts[0] + 0.18 * (pts[17] - pts[9])
        wrist_right = pts[0] + 0.18 * (pts[1] - pts[5])
        palm_outline = np.array(
            [wrist_left, pts[17], pts[13], pts[9], pts[5], pts[2], pts[1], wrist_right],
            dtype=np.int32,
        )
        cv2.polylines(canvas, [palm_outline], isClosed=True, color=color, thickness=c_thick, lineType=cv2.LINE_AA)

        # 3. Phalangeal bone axes, outer finger rails, and joint cross-bars
        for chain, width_ratio in zip(FINGER_CHAINS, FINGER_WIDTH_RATIOS):
            self._draw_finger_rig(canvas, pts, chain, palm_scale * width_ratio, color, c_thick, a_thick)

    def _draw_finger_rig(
        self,
        canvas: np.ndarray,
        pts: np.ndarray,
        chain: tuple[int, ...],
        base_half_width: float,
        color: tuple[int, int, int],
        c_thick: int,
        a_thick: int,
    ) -> None:
        joint_pts = [pts[i] for i in chain]

        # Central longitudinal bone axis
        for p0, p1 in zip(joint_pts[:-1], joint_pts[1:]):
            self._line(canvas, p0, p1, color, a_thick)

        left_rail: list[np.ndarray] = []
        right_rail: list[np.ndarray] = []

        # Taper slightly from MCP toward fingertip
        taper_factors = (1.05, 0.96, 0.88, 0.72)
        for idx, pt in enumerate(joint_pts):
            if idx == 0:
                tangent = joint_pts[1] - joint_pts[0]
            elif idx == len(joint_pts) - 1:
                tangent = joint_pts[-1] - joint_pts[-2]
            else:
                tangent = joint_pts[idx + 1] - joint_pts[idx - 1]

            norm = float(np.linalg.norm(tangent))
            if norm < 1e-3:
                normal = np.array([1.0, 0.0], dtype=np.float32)
            else:
                unit = tangent / norm
                normal = np.array([-unit[1], unit[0]], dtype=np.float32)

            hw = base_half_width * taper_factors[idx]
            l_pt = pt + normal * hw
            r_pt = pt - normal * hw
            left_rail.append(l_pt)
            right_rail.append(r_pt)

            # Horizontal/perpendicular joint divider bar at each knuckle/joint
            if idx < len(joint_pts) - 1:
                self._line(canvas, l_pt, r_pt, color, self.style.joint_thickness)

        # Draw outer finger contour rails + fingertip arch
        tip_dir = joint_pts[-1] - joint_pts[-2]
        tip_norm = float(np.linalg.norm(tip_dir))
        tip_cap = joint_pts[-1] + (tip_dir / tip_norm * (base_half_width * 0.55) if tip_norm > 1e-3 else 0)

        contour = np.array(
            left_rail + [tip_cap] + list(reversed(right_rail)),
            dtype=np.int32,
        )
        cv2.polylines(canvas, [contour], isClosed=False, color=color, thickness=c_thick, lineType=cv2.LINE_AA)

    @staticmethod
    def _line(
        canvas: np.ndarray,
        p0: np.ndarray,
        p1: np.ndarray,
        color: tuple[int, int, int],
        thickness: int,
    ) -> None:
        cv2.line(
            canvas,
            (int(round(p0[0])), int(round(p0[1]))),
            (int(round(p1[0])), int(round(p1[1]))),
            color,
            thickness,
            lineType=cv2.LINE_AA,
        )
