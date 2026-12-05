"""X-Ray Portal mode: dynamic point-count shapes with a temperatural X-Ray interior filter."""

from __future__ import annotations

import math
from typing import Literal

import cv2
import numpy as np

from .tracker import TrackedHand

FilterMode = Literal["hybrid", "thermal", "xray"]
ShapeMode = Literal["auto", "rect", "circle"]

CYAN_GLOW_BGR = (255, 220, 40)
GOLD_BGR = (0, 200, 255)
DARK_BG_BGR = (20, 18, 15)


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def extract_portal_points(hands: list[TrackedHand]) -> list[tuple[int, int]]:
    """Collect active thumb-tip (4) and index-tip (8) points from detected hands."""
    points: list[tuple[int, int]] = []
    for hand in hands:
        pts_norm = hand.landmarks_norm
        pts_px = hand.landmarks_px
        if len(pts_norm) < 21 or len(pts_px) < 21:
            continue

        wrist = (pts_norm[0][0], pts_norm[0][1])
        palm_scale = _dist(wrist, (pts_norm[9][0], pts_norm[9][1]))
        if palm_scale < 1e-4:
            continue

        # Thumb extended check
        thumb_ext = (
            _dist((pts_norm[4][0], pts_norm[4][1]), (pts_norm[17][0], pts_norm[17][1]))
            > _dist((pts_norm[2][0], pts_norm[2][1]), (pts_norm[17][0], pts_norm[17][1])) * 1.08
            and _dist((pts_norm[4][0], pts_norm[4][1]), (pts_norm[5][0], pts_norm[5][1])) > palm_scale * 0.35
        )
        # Index extended check
        idx_ext = (
            _dist((pts_norm[8][0], pts_norm[8][1]), wrist)
            > _dist((pts_norm[6][0], pts_norm[6][1]), wrist) * 1.05
        )

        if thumb_ext:
            points.append(pts_px[4])
        if idx_ext:
            points.append(pts_px[8])

    return points[:4]


def _order_polygon(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Order 3+ points counter-clockwise around their centroid to avoid self-intersection."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    return sorted(points, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))


def apply_temperatural_xray(frame_bgr: np.ndarray, mode: FilterMode = "hybrid") -> np.ndarray:
    """Apply a thermal, monochrome X-ray, or hybrid temperatural X-ray filter."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.8, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    if mode == "thermal":
        return cv2.applyColorMap(enhanced, cv2.COLORMAP_INFERNO)

    # Inverted bone/edge-enhanced X-ray base
    inverted = 255 - enhanced
    edges = cv2.Laplacian(enhanced, cv2.CV_16S, ksize=3)
    edges_abs = cv2.convertScaleAbs(edges)
    xray_gray = cv2.addWeighted(inverted, 0.85, edges_abs, 0.35, 0)
    xray_bgr = cv2.applyColorMap(xray_gray, cv2.COLORMAP_OCEAN)
    # Blend toward cool blue-white X-ray tint
    xray_mono = cv2.cvtColor(xray_gray, cv2.COLOR_GRAY2BGR)
    xray_clean = cv2.addWeighted(xray_mono, 0.65, xray_bgr, 0.35, 0)

    if mode == "xray":
        return xray_clean

    # Hybrid: Thermal Inferno + X-Ray edge structure + subtle scanlines
    thermal = cv2.applyColorMap(enhanced, cv2.COLORMAP_INFERNO)
    hybrid = cv2.addWeighted(thermal, 0.58, xray_clean, 0.42, 0)
    hybrid[::4, :] = (hybrid[::4, :].astype(np.float32) * 0.82).astype(np.uint8)
    return hybrid


class XRayPortalRenderer:
    """Renders dynamic point-count shapes filled with a temperatural X-Ray filter."""

    def draw(
        self,
        frame_bgr: np.ndarray,
        hands: list[TrackedHand],
        *,
        filter_mode: FilterMode = "hybrid",
        shape_mode: ShapeMode = "auto",
    ) -> tuple[np.ndarray, str]:
        canvas = frame_bgr.copy()
        points = extract_portal_points(hands)
        n = len(points)
        if n < 2:
            return canvas, f"WAITING ({n}/2+ pts)"

        h, w = canvas.shape[:2]
        mask = np.zeros((h, w), dtype=np.uint8)
        shape_label = ""

        if shape_mode == "circle":
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            cx = (min(xs) + max(xs)) // 2
            cy = (min(ys) + max(ys)) // 2
            rx = max(24, (max(xs) - min(xs)) // 2)
            ry = max(24, (max(ys) - min(ys)) // 2)
            radius = max(rx, ry) if n == 2 else None
            if radius is not None:
                cv2.circle(mask, (cx, cy), radius, 255, -1)
                cv2.circle(canvas, (cx, cy), radius, CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)
            else:
                cv2.ellipse(mask, (cx, cy), (rx, ry), 0, 0, 360, 255, -1)
                cv2.ellipse(canvas, (cx, cy), (rx, ry), 0, 0, 360, CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)
            shape_label = f"CIRCLE ({n} pts)"
            badge_anchor = (max(8, cx - 60), max(36, cy - (radius or ry) - 10))
        elif shape_mode == "rect":
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            if x2 - x1 < 20:
                x1, x2 = x1 - 15, x2 + 15
            if y2 - y1 < 20:
                y1, y2 = y1 - 15, y2 + 15
            cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)
            shape_label = f"RECT ({n} pts)"
            badge_anchor = (max(8, x1), max(36, y1 - 10))
        else:
            # Auto shape based on active point count: 2 -> Line, 3 -> Triangle, 4 -> Square/Quad
            if n == 2:
                p0, p1 = points[0], points[1]
                cv2.line(mask, p0, p1, 255, thickness=28, lineType=cv2.LINE_AA)
                cv2.line(canvas, p0, p1, CYAN_GLOW_BGR, thickness=3, lineType=cv2.LINE_AA)
                shape_label = "LINE (2 pts)"
                badge_anchor = (max(8, min(p0[0], p1[0])), max(36, min(p0[1], p1[1]) - 14))
            else:
                ordered = _order_polygon(points)
                poly = np.array(ordered, dtype=np.int32)
                cv2.fillPoly(mask, [poly], 255)
                cv2.polylines(canvas, [poly], isClosed=True, color=CYAN_GLOW_BGR, thickness=2, lineType=cv2.LINE_AA)
                shape_label = f"{'TRIANGLE' if n == 3 else 'SQUARE/QUAD'} ({n} pts)"
                badge_anchor = (max(8, min(p[0] for p in ordered)), max(36, min(p[1] for p in ordered) - 10))

        # Apply Temperatural X-Ray filter strictly inside the mask
        filtered = apply_temperatural_xray(frame_bgr, mode=filter_mode)
        mask_bool = mask > 0
        canvas[mask_bool] = filtered[mask_bool]

        # Re-draw crisp border + glowing vertex nodes on top of filtered interior
        if shape_mode == "circle":
            if n == 2:
                cv2.circle(canvas, (cx, cy), radius, CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)  # type: ignore[arg-type]
            else:
                cv2.ellipse(canvas, (cx, cy), (rx, ry), 0, 0, 360, CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)
        elif shape_mode == "rect":
            cv2.rectangle(canvas, (x1, y1), (x2, y2), CYAN_GLOW_BGR, 2, lineType=cv2.LINE_AA)
        elif n == 2:
            cv2.line(canvas, points[0], points[1], CYAN_GLOW_BGR, thickness=2, lineType=cv2.LINE_AA)
        else:
            cv2.polylines(canvas, [poly], isClosed=True, color=CYAN_GLOW_BGR, thickness=2, lineType=cv2.LINE_AA)

        for pt in points:
            cv2.circle(canvas, pt, 7, GOLD_BGR, -1, lineType=cv2.LINE_AA)
            cv2.circle(canvas, pt, 9, CYAN_GLOW_BGR, 1, lineType=cv2.LINE_AA)

        tag = f"X-RAY [{filter_mode.upper()}]  {shape_label}"
        cv2.putText(
            canvas,
            tag,
            badge_anchor,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            CYAN_GLOW_BGR,
            1,
            cv2.LINE_AA,
        )
        return canvas, shape_label
