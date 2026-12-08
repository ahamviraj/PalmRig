"""Holographic sci-fi wireframe & biometric rig renderer inspired by palmrig-dual-view-wireframe."""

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

FINGER_WIDTH_RATIOS: tuple[float, ...] = (0.088, 0.068, 0.072, 0.066, 0.058)


def is_front_palm(hand: TrackedHand) -> bool:
    """Return True when the palmar (front) side of the hand faces the camera."""
    pts = hand.landmarks_px
    if len(pts) < 21:
        return True
    v1x, v1y = pts[5][0] - pts[0][0], pts[5][1] - pts[0][1]
    v2x, v2y = pts[17][0] - pts[0][0], pts[17][1] - pts[0][1]
    cross_z = v1x * v2y - v1y * v2x
    if hand.is_mirrored:
        return cross_z > 0 if hand.handedness == "Right" else cross_z < 0
    return cross_z < 0 if hand.handedness == "Right" else cross_z > 0


@dataclass(slots=True)
class RigStyle:
    """Visual styling for the holographic sci-fi wireframe rig."""

    color_bgr: tuple[int, int, int] = (0, 200, 255)      # Golden amber (#FFC800)
    accent_bgr: tuple[int, int, int] = (255, 220, 40)    # Neon cyan (#28DCFF)
    contour_thickness: int = 1
    axis_thickness: int = 1
    joint_thickness: int = 1
    enable_glow: bool = True


class RigRenderer:
    """Draws a glowing cyan & golden-amber holographic wireframe rig."""

    def __init__(self, style: RigStyle | None = None) -> None:
        self.style = style or RigStyle()

    def draw(self, frame_bgr: np.ndarray, hands: list[TrackedHand]) -> np.ndarray:
        """Render the holographic wireframe rig for all detected hands."""
        canvas = frame_bgr.copy()
        if not hands:
            return canvas

        glow_layer = np.zeros_like(canvas) if self.style.enable_glow else None
        for hand in hands:
            self._draw_hand(canvas, glow_layer, hand)

        if glow_layer is not None:
            blurred = cv2.GaussianBlur(glow_layer, (9, 9), 0)
            cv2.addWeighted(canvas, 1.0, blurred, 0.55, 0.0, dst=canvas)
        return canvas

    def _draw_hand(
        self,
        canvas: np.ndarray,
        glow: np.ndarray | None,
        hand: TrackedHand,
    ) -> None:
        pts = np.array(hand.landmarks_px, dtype=np.float32)
        if len(pts) < 21:
            return

        palm_scale = float(np.linalg.norm(pts[9] - pts[0]))
        if palm_scale < 10.0:
            return

        gold = self.style.color_bgr
        cyan = self.style.accent_bgr
        thin = self.style.contour_thickness
        front = is_front_palm(hand)

        # 1. Subtle holographic cyan/gold palm mesh tint
        wrist_left = pts[0] + 0.16 * (pts[17] - pts[9])
        wrist_right = pts[0] + 0.16 * (pts[1] - pts[5])
        palm_outline = np.array(
            [wrist_left, pts[17], pts[13], pts[9], pts[5], pts[2], pts[1], wrist_right],
            dtype=np.int32,
        )
        tint_overlay = canvas.copy()
        cv2.fillPoly(tint_overlay, [palm_outline], cyan)
        cv2.addWeighted(tint_overlay, 0.07, canvas, 0.93, 0.0, dst=canvas)

        # 2. Metacarpal vectors + cross-knuckle wireframe + holographic wrist-cuff arc
        palm_anchor = 0.78 * pts[0] + 0.22 * pts[9]
        for mcp_idx in (1, 5, 9, 13, 17):
            self._line_both(canvas, glow, palm_anchor, pts[mcp_idx], gold, thin)
        for a, b in ((1, 5), (5, 9), (9, 13), (13, 17)):
            self._line_both(canvas, glow, pts[a], pts[b], cyan, thin)

        # Outer palm contour in neon cyan
        cv2.polylines(canvas, [palm_outline], isClosed=True, color=cyan, thickness=thin, lineType=cv2.LINE_AA)
        if glow is not None:
            cv2.polylines(glow, [palm_outline], isClosed=True, color=cyan, thickness=2, lineType=cv2.LINE_AA)

        # Holographic wrist-cuff arc
        self._draw_wrist_cuff(canvas, glow, pts, palm_scale, gold, cyan)

        # 3. Circular orbital reticle ONLY on front palm (clean back palm)
        if front:
            palm_center = 0.55 * pts[0] + 0.45 * pts[9]
            self._draw_orbital_reticle(canvas, glow, palm_center, palm_scale, gold, cyan)

        # 4. Tapered phalangeal wireframe mesh, golden bone axes, joint rings & tip nodes
        for finger_idx, (chain, width_ratio) in enumerate(zip(FINGER_CHAINS, FINGER_WIDTH_RATIOS)):
            self._draw_finger_rig(
                canvas,
                glow,
                pts,
                chain,
                palm_scale * width_ratio,
                gold,
                cyan,
                thin,
                is_primary_tip=(finger_idx in (0, 1)),
            )

        # 5. Corner-bracket FUI target lock with front/back orientation telemetry
        self._draw_target_brackets(canvas, pts, hand, palm_scale, cyan, front=front)

    def _draw_wrist_cuff(
        self,
        canvas: np.ndarray,
        glow: np.ndarray | None,
        pts: np.ndarray,
        palm_scale: float,
        gold: tuple[int, int, int],
        cyan: tuple[int, int, int],
    ) -> None:
        """Draw a full 360-degree dual-ring holographic wrist band around the wrist."""
        wrist = pts[0]
        axis = pts[9] - pts[0]
        angle_deg = math.degrees(math.atan2(axis[1], axis[0])) + 90.0
        angle_rad = math.radians(angle_deg)
        rx = max(20, int(round(palm_scale * 0.38)))
        ry = max(7, int(round(palm_scale * 0.13)))
        cx, cy = int(round(wrist[0])), int(round(wrist[1]))

        # Offset lower ring slightly down along wrist axis
        axis_norm = float(np.linalg.norm(axis))
        down = (-axis / axis_norm) if axis_norm > 1e-3 else np.array([0.0, 1.0], dtype=np.float32)
        band_gap = max(6, int(round(palm_scale * 0.055)))
        cx2 = int(round(cx + down[0] * band_gap))
        cy2 = int(round(cy + down[1] * band_gap))

        # Back half of 360-degree band (180..360 deg, softer)
        dim_cyan = (int(cyan[0] * 0.55), int(cyan[1] * 0.55), int(cyan[2] * 0.55))
        cv2.ellipse(canvas, (cx, cy), (rx, ry), angle_deg, 180, 360, dim_cyan, 1, lineType=cv2.LINE_AA)
        cv2.ellipse(canvas, (cx2, cy2), (int(rx * 1.04), ry), angle_deg, 185, 355, dim_cyan, 1, lineType=cv2.LINE_AA)

        # Front half of 360-degree band (0..180 deg, bright segmented cyan + gold)
        for target, thick in ((canvas, 1), (glow, 2)):
            if target is None:
                continue
            cv2.ellipse(target, (cx, cy), (rx, ry), angle_deg, 0, 180, cyan, thick, lineType=cv2.LINE_AA)
            cv2.ellipse(target, (cx2, cy2), (int(rx * 1.04), ry), angle_deg, 8, 172, cyan, thick, lineType=cv2.LINE_AA)
            cv2.ellipse(
                target,
                ((cx + cx2) // 2, (cy + cy2) // 2),
                (int(rx * 1.08), int(ry * 1.05)),
                angle_deg,
                25,
                155,
                gold,
                thick,
                lineType=cv2.LINE_AA,
            )

        # Vertical cyber-band struts around the 360° collar
        cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)
        for deg in range(0, 360, 30):
            rad = math.radians(deg)
            lx, ly = rx * math.cos(rad), ry * math.sin(rad)
            px = lx * cos_a - ly * sin_a
            py = lx * sin_a + ly * cos_a
            p_top = (int(round(cx + px)), int(round(cy + py)))
            p_bot = (int(round(cx2 + px * 1.04)), int(round(cy2 + py)))
            col = cyan if deg <= 180 else dim_cyan
            cv2.line(canvas, p_top, p_bot, col, 1, lineType=cv2.LINE_AA)

    def _draw_orbital_reticle(
        self,
        canvas: np.ndarray,
        glow: np.ndarray | None,
        center: np.ndarray,
        palm_scale: float,
        gold: tuple[int, int, int],
        cyan: tuple[int, int, int],
    ) -> None:
        cx, cy = int(round(center[0])), int(round(center[1]))
        r_outer = max(14, int(round(palm_scale * 0.25)))
        r_mid = max(9, int(round(palm_scale * 0.16)))
        r_inner = max(5, int(round(palm_scale * 0.08)))

        for target, thick in ((canvas, 1), (glow, 2)):
            if target is None:
                continue
            for start_deg in (12, 102, 192, 282):
                cv2.ellipse(target, (cx, cy), (r_outer, r_outer), 0, start_deg, start_deg + 64, cyan, thick, lineType=cv2.LINE_AA)
            cv2.circle(target, (cx, cy), r_mid, gold, thick, lineType=cv2.LINE_AA)
            cv2.circle(target, (cx, cy), r_inner, cyan, thick, lineType=cv2.LINE_AA)

        cv2.circle(canvas, (cx, cy), 2, gold, -1, lineType=cv2.LINE_AA)
        tick = max(4, r_inner)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p0 = (cx + dx * (r_mid + 2), cy + dy * (r_mid + 2))
            p1 = (cx + dx * (r_mid + 2 + tick), cy + dy * (r_mid + 2 + tick))
            cv2.line(canvas, p0, p1, cyan, 1, lineType=cv2.LINE_AA)

    def _draw_finger_rig(
        self,
        canvas: np.ndarray,
        glow: np.ndarray | None,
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

        # Inner golden-amber phalangeal bone axis
        for p0, p1 in zip(joint_pts[:-1], joint_pts[1:]):
            self._line_both(canvas, glow, p0, p1, gold, thin)

        left_rail: list[np.ndarray] = []
        right_rail: list[np.ndarray] = []

        taper_factors = (1.02, 0.90, 0.80, 0.64)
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

            jx, jy = int(round(pt[0])), int(round(pt[1]))
            if idx < len(joint_pts) - 1:
                self._line_both(canvas, glow, l_pt, r_pt, cyan, thin)
                cv2.circle(canvas, (jx, jy), 3, gold, 1, lineType=cv2.LINE_AA)

        # Dense holographic wireframe mesh rungs (3 rungs per phalanx)
        for idx in range(len(joint_pts) - 1):
            for t in (0.28, 0.56, 0.82):
                rung_l = (1.0 - t) * left_rail[idx] + t * left_rail[idx + 1]
                rung_r = (1.0 - t) * right_rail[idx] + t * right_rail[idx + 1]
                self._line_both(canvas, None, rung_l, rung_r, cyan, thin)

        tip_dir = joint_pts[-1] - joint_pts[-2]
        tip_norm = float(np.linalg.norm(tip_dir))
        tip_cap = joint_pts[-1] + (tip_dir / tip_norm * (base_half_width * 0.48) if tip_norm > 1e-3 else 0)

        contour = np.array(
            left_rail + [tip_cap] + list(reversed(right_rail)),
            dtype=np.int32,
        )
        cv2.polylines(canvas, [contour], isClosed=False, color=cyan, thickness=thin, lineType=cv2.LINE_AA)
        if glow is not None:
            cv2.polylines(glow, [contour], isClosed=False, color=cyan, thickness=2, lineType=cv2.LINE_AA)

        # Glowing fingertip node
        tx, ty = int(round(joint_pts[-1][0])), int(round(joint_pts[-1][1]))
        tip_r = 5 if is_primary_tip else 4
        cv2.circle(canvas, (tx, ty), tip_r, cyan, 1, lineType=cv2.LINE_AA)
        cv2.circle(canvas, (tx, ty), 2, gold, -1, lineType=cv2.LINE_AA)
        if glow is not None:
            cv2.circle(glow, (tx, ty), tip_r, gold, -1, lineType=cv2.LINE_AA)

    @staticmethod
    def _draw_target_brackets(
        canvas: np.ndarray,
        pts: np.ndarray,
        hand: TrackedHand,
        palm_scale: float,
        cyan: tuple[int, int, int],
        *,
        front: bool,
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

        side_tag = "PALM" if front else "DORSAL"
        telemetry = f"VEC::{hand.handedness[:1].upper()} [{side_tag}] {int(hand.score * 100)}%"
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
    def _line_both(
        canvas: np.ndarray,
        glow: np.ndarray | None,
        p0: np.ndarray,
        p1: np.ndarray,
        color: tuple[int, int, int],
        thickness: int,
    ) -> None:
        pt0 = (int(round(p0[0])), int(round(p0[1])))
        pt1 = (int(round(p1[0])), int(round(p1[1])))
        cv2.line(canvas, pt0, pt1, color, thickness, lineType=cv2.LINE_AA)
        if glow is not None:
            cv2.line(glow, pt0, pt1, color, thickness + 1, lineType=cv2.LINE_AA)
