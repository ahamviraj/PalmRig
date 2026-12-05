"""Tests for X-Ray Portal dynamic shapes and temperatural X-Ray filters."""

import numpy as np
import pytest

from palmrig.tracker import TrackedHand
from palmrig.xray_portal import XRayPortalRenderer, apply_temperatural_xray, extract_portal_points


def _hand_with_tips(
    *,
    handedness: str = "Right",
    thumb_ext: bool = True,
    index_ext: bool = True,
    thumb_xy: tuple[float, float] = (0.3, 0.7),
    index_xy: tuple[float, float] = (0.3, 0.3),
) -> TrackedHand:
    norms = [(0.5, 0.5, 0.0)] * 21
    norms[0] = (0.5, 0.85, 0.0)
    norms[9] = (0.5, 0.60, 0.0)
    norms[17] = (0.40, 0.65, 0.0)
    norms[2] = (0.46, 0.75, 0.0)
    norms[5] = (0.48, 0.62, 0.0)
    norms[6] = (0.48, 0.55, 0.0)

    norms[4] = (*thumb_xy, 0.0) if thumb_ext else (0.45, 0.72, 0.0)
    norms[8] = (*index_xy, 0.0) if index_ext else (0.48, 0.63, 0.0)
    px = [(int(x * 640), int(y * 480)) for x, y, _ in norms]
    return TrackedHand(handedness=handedness, score=0.95, landmarks_px=px, landmarks_norm=norms)


def test_point_count_drives_auto_shape() -> None:
    frame = np.full((480, 640, 3), 80, dtype=np.uint8)
    renderer = XRayPortalRenderer()

    # 2 points (1 hand thumb + index) -> LINE
    h_two = [_hand_with_tips(thumb_xy=(0.25, 0.7), index_xy=(0.25, 0.3))]
    assert len(extract_portal_points(h_two)) == 2
    _, label_2 = renderer.draw(frame, h_two, shape_mode="auto")
    assert label_2 == "LINE (2 pts)"

    # 3 points -> TRIANGLE
    h_three = [
        _hand_with_tips(handedness="Left", thumb_xy=(0.25, 0.7), index_xy=(0.25, 0.3)),
        _hand_with_tips(handedness="Right", thumb_ext=False, index_ext=True, index_xy=(0.75, 0.3)),
    ]
    assert len(extract_portal_points(h_three)) == 3
    _, label_3 = renderer.draw(frame, h_three, shape_mode="auto")
    assert label_3 == "TRIANGLE (3 pts)"

    # 4 points (both hands thumb + index) -> SQUARE/QUAD
    h_four = [
        _hand_with_tips(handedness="Left", thumb_xy=(0.25, 0.7), index_xy=(0.25, 0.3)),
        _hand_with_tips(handedness="Right", thumb_xy=(0.75, 0.7), index_xy=(0.75, 0.3)),
    ]
    assert len(extract_portal_points(h_four)) == 4
    out_4, label_4 = renderer.draw(frame, h_four, shape_mode="auto")
    assert label_4 == "SQUARE/QUAD (4 pts)"
    assert out_4.shape == frame.shape
    # Exterior corner pixel remains untouched
    assert tuple(out_4[5, 5]) == (80, 80, 80)


@pytest.mark.parametrize("shape_mode,expected_prefix", [("rect", "RECT"), ("circle", "CIRCLE")])
def test_explicit_shape_modes(shape_mode: str, expected_prefix: str) -> None:
    frame = np.full((480, 640, 3), 100, dtype=np.uint8)
    hands = [
        _hand_with_tips(handedness="Left", thumb_xy=(0.25, 0.7), index_xy=(0.25, 0.3)),
        _hand_with_tips(handedness="Right", thumb_xy=(0.75, 0.7), index_xy=(0.75, 0.3)),
    ]
    _, label = XRayPortalRenderer().draw(frame, hands, shape_mode=shape_mode)  # type: ignore[arg-type]
    assert label.startswith(expected_prefix)


@pytest.mark.parametrize("filter_mode", ["hybrid", "thermal", "xray"])
def test_temperatural_xray_filter_presets(filter_mode: str) -> None:
    frame = np.random.randint(0, 255, (240, 320, 3), dtype=np.uint8)
    out = apply_temperatural_xray(frame, mode=filter_mode)  # type: ignore[arg-type]
    assert out.shape == frame.shape
    assert out.dtype == np.uint8
