"""Razor-thin sci-fi AI-vision FUI wireframe and biometric rig renderer."""

from __future__ import annotations

import math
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
FINGER_WIDTH_RATIOS: tuple[float, ...] = (0.088, 0.068, 0.072, 0.066, 0.058)


@dataclass(slots=True)
class RigStyle:
    """Visual styling for the sci-fi AI-vision wireframe rig."""

    color_bgr: tuple[int, int, int] = (0, 200, 255)      # Primary golden amber (#FFC800)
    accent_bgr: tuple[int, int, int] = (255, 220, 40)    # Secondary cyan telemetry (#28DCFF)
    contour_thickness: int = 1
    axis_thickness: int = 1
    joint_thickness: int = 1


class RigRenderer:
    """Draws a razor-thin sci-fi FUI anatomical wireframe & telemetry rig."""

    def __init__(self, style: RigStyle | None = None) -> None:
        self.style = style or RigStyle()

    def draw(self, frame_bgr: np.ndarray, hands: list[TrackedHand]) -> np.ndarray:
        """Render the sci-fi wireframe rig for all detected hands onto a copy of the frame."""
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

        gold = self.style.color_bgr
        cyan = self.style.accent_bgr
        thin = self.style.contour_thickness

        # 1. Subtle holographic palm polygon fill (~10% gold tint)
        wrist_left = pts[0] + 0.16 * (pts[17] - pts[9])
        wrist_right = pts[0] + 0.16 * (pts[1] - pts[5])
        palm_outline = np.array(
            [wrist_left, pts[17], pts[13], pts[9], pts[5], pts[2], pts[1], wrist_right],
            dtype=np.int32,
        )
        overlay = canvas.copy()
        cv2.fillPoly(overlay, [palm_outline], gold)
        cv2.addWeighted(overlay, 0.09, canvas, 0.91, 0.0, dst=canvas)

        # 2. Palmar hub + orbital biometric reticle + radiating vectors
        palm_center = 0.56 * pts[0] + 0.44 * pts[9]
        palm_anchor = 0.76 * pts[0] + 0.24 * pts[9]
        for mcp_idx in (1, 5, 9, 13, 17):
            self._line(canvas, palm_anchor, pts[mcp_idx], gold, thin)
        # Cross-knuckle structural mesh lines
        for a, b in ((1, 5), (5, 9), (9, 13), (13, 17)):
            self._line(canvas, pts[a], pts[b], cyan, thin)

        self._draw_orbital_reticle(canvas, palm_center, palm_scale, gold, cyan)

        # Outer palm wireframe envelope
        cv2.polylines(canvas, [palm_outline], isClosed=True, color=gold, thickness=thin, lineType=cv2.LINE_AA)

        # 3. Thin phalangeal bone axes, tapered outer rails, joint nodes & tip reticles
        for finger_idx, (chain, width_ratio) in enumerate(zip(FINGER_CHAINS, FINGER_WIDTH_RATIOS)):
            self._draw_finger_rig(
                canvas,
                pts,
                chain,
                palm_scale * width_ratio,
                gold,
                cyan,
                thin,
                is_primary_tip=(finger_idx in (0, 1)),
            )

        # 4. Corner-bracket FUI target lock around the hand
        self._draw_target_brackets(canvas, pts, hand, palm_scale, cyan)

    def _draw_orbital_reticle(
        self,
        canvas: np.ndarray,
        center: np.ndarray,
        palm_scale: float,
        gold: tuple[int, int, int],
        cyan: tuple[int, int, int],
    ) -> None:
        cx, cy = int(round(center[0])), int(round(center[1]))
        r_outer = max(12, int(round(palm_scale * 0.22)))
        r_inner = max(6, int(round(palm_scale * 0.11)))

        # Segmented outer orbital arcs (4 quadrants)
        for start_deg in (15, 105, 195, 285):
            cv2.ellipse(
                canvas,
                (cx, cy),
                (r_outer, r_outer),
                0,
                start_deg,
                start_deg + 60,
                cyan,
                1,
                lineType=cv2.LINE_AA,
            )

        # Inner ring + crosshair ticks
        cv2.circle(canvas, (cx, cy), r_inner, gold, 1, lineType=cv2.LINE_AA)
        cv2.circle(canvas, (cx, cy), 2, cyan, -1, lineType=cv2.LINE_AA)
        tick = max(4, r_inner // 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p0 = (cx + dx * (r_inner + 2), cy + dy * (r_inner + 2))
            p1 = (cx + dx * (r_inner + 2 + tick), cy + dy * (r_inner + 2 + tick))
            cv2.line(canvas, p0, p1, cyan, 1, lineType=cv2.LINE_AA)

    def _draw_finger_rig(
        self,
        canvas: np.ndarray,
        pts: np.ndarray,
        chain: tuple[int, ...],
        base_half_width: float,
        gold: tuple[int, int, int],
        cyan: tuple[int, int, int],
        thin: int,
        *,
        is_primary_tip: bool,
    ) -> None:
        joint_pts = [pts[i] for i in chain]

        # Central longitudinal bone axis
        for p0, p1 in zip(joint_pts[:-1], joint_pts[1:]):
            self._line(canvas, p0, p1, cyan, thin)

        left_rail: list[np.ndarray] = []
        right_rail: list[np.ndarray] = []

        taper_factors = (1.02, 0.92, 0.82, 0.66)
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

            # Thin joint divider cross-bar + precision joint node circle
            jx, jy = int(round(pt[0])), int(round(pt[1]))
            if idx < len(joint_pts) - 1:
                self._line(canvas, l_pt, r_pt, gold, thin)
                cv2.circle(canvas, (jx, jy), 3, cyan, 1, lineType=cv2.LINE_AA)

        # Tapered outer finger contour + pointed sci-fi tip cap
        tip_dir = joint_pts[-1] - joint_pts[-2]
        tip_norm = float(np.linalg.norm(tip_dir))
        tip_cap = joint_pts[-1] + (tip_dir / tip_norm * (base_half_width * 0.50) if tip_norm > 1e-3 else 0)

        contour = np.array(
            left_rail + [tip_cap] + list(reversed(right_rail)),
            dtype=np.int32,
        )
        cv2.polylines(canvas, [contour], isClosed=False, color=gold, thickness=thin, lineType=cv2.LINE_AA)

        # Fingertip target lock reticle
        tx, ty = int(round(joint_pts[-1][0])), int(round(joint_pts[-1][1]))
        tip_r = 5 if is_primary_tip else 4
        cv2.circle(canvas, (tx, ty), tip_r, cyan, 1, lineType=cv2.LINE_AA)
        cv2.circle(canvas, (tx, ty), 2, gold, -1, lineType=cv2.LINE_AA)

    @staticmethod
    def _draw_target_brackets(
        canvas: np.ndarray,
        pts: np.ndarray,
        hand: TrackedHand,
        palm_scale: float,
        cyan: tuple[int, int, int],
    ) -> None:
        h, w = canvas.shape[:2]
        pad = max(12, int(round(palm_scale * 0.12)))
        min_x = max(4, int(np.min(pts[:, 0])) - pad)
        min_y = max(4, int(np.min(pts[:, 1])) - pad)
        max_x = min(w - 5, int(np.max(pts[:, 0])) + pad)
        max_y = min(h - 5, int(np.max(pts[:, 1])) + pad)

        arm = max(10, int(round(palm_scale * 0.14)))
        corners = (
            ((min_x, min_y), (min_x + arm, min_y), (min_x, min_y + arm)),
            ((max_x, min_y), (max_x - arm, min_y), (max_x, min_y + arm)),
            ((min_x, max_y), (min_x + arm, max_y), (min_x, max_y - arm)),
            ((max_x, max_y), (max_x - arm, max_y), (max_x, max_y - arm)),
        )
        for origin, p_h, p_v in corners:
            cv2.line(canvas, origin, p_h, cyan, 1, lineType=cv2.LINE_AA)
            cv2.line(canvas, origin, p_v, cyan, 1, lineType=cv2.LINE_AA)

        telemetry = f"VEC::{hand.handedness[:1].upper()}  {int(hand.score * 100)}%"
        cv2.putText(
            canvas,
            telemetry,
            (min_x + 4, max(16, min_y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            cyan,
            1,
            cv2.LINE_AA,
        )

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
