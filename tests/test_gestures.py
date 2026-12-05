"""Phase 2 tests for geometric gesture classification, debouncing, and HUD rendering."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from palmrig import GestureClassifier, GestureDebouncer, GestureResult, HUDRenderer, HandTracker, TrackedHand

ROOT = Path(__file__).resolve().parents[1]

OPEN_PALM_IMAGES = [
    ROOT / "palm-clean" / "left-palm.png",
    ROOT / "palm-clean" / "right-palm.png",
    ROOT / "palm-raw" / "left-palm.png",
    ROOT / "palm-raw" / "right-palm.png",
]


def _make_hand(
    *,
    thumb_ext: bool = False,
    thumb_up: bool = False,
    index_ext: bool = False,
    middle_ext: bool = False,
    ring_ext: bool = False,
    pinky_ext: bool = False,
    pinch: bool = False,
) -> TrackedHand:
    """Build a synthetic 21-landmark hand in normalized [0, 1] coordinates."""
    pts = [(0.0, 0.0, 0.0)] * 21
    # Wrist at bottom center
    pts[0] = (0.50, 0.85, 0.0)

    # Thumb
    if pinch:
        pts[1] = (0.56, 0.78, 0.0)
        pts[2] = (0.60, 0.70, 0.0)
        pts[3] = (0.58, 0.60, 0.0)
        pts[4] = (0.55, 0.50, 0.0)
    elif thumb_up:
        pts[1] = (0.55, 0.78, 0.0)
        pts[2] = (0.58, 0.68, 0.0)
        pts[3] = (0.58, 0.56, 0.0)
        pts[4] = (0.58, 0.44, 0.0)
    elif thumb_ext:
        pts[1] = (0.58, 0.78, 0.0)
        pts[2] = (0.66, 0.70, 0.0)
        pts[3] = (0.74, 0.62, 0.0)
        pts[4] = (0.82, 0.54, 0.0)
    else:
        pts[1] = (0.56, 0.78, 0.0)
        pts[2] = (0.58, 0.72, 0.0)
        pts[3] = (0.54, 0.68, 0.0)
        pts[4] = (0.49, 0.66, 0.0)

    def _finger(x: float, mcp_y: float, extended: bool, pinched_tip: tuple[float, float] | None = None) -> list[tuple[float, float, float]]:
        if pinched_tip is not None:
            return [
                (x, mcp_y, 0.0),
                (x, mcp_y - 0.08, 0.0),
                (x - 0.01, mcp_y - 0.12, 0.0),
                (pinched_tip[0], pinched_tip[1], 0.0),
            ]
        if extended:
            return [
                (x, mcp_y, 0.0),
                (x, mcp_y - 0.10, 0.0),
                (x, mcp_y - 0.20, 0.0),
                (x, mcp_y - 0.28, 0.0),
            ]
        return [
            (x, mcp_y, 0.0),
            (x, mcp_y - 0.05, 0.0),
            (x, mcp_y + 0.02, 0.0),
            (x, mcp_y + 0.07, 0.0),
        ]

    index_pinch_tip = (0.55, 0.51) if pinch else None
    pts[5:9] = _finger(0.56, 0.62, index_ext, pinched_tip=index_pinch_tip)
    pts[9:13] = _finger(0.50, 0.60, middle_ext)
    pts[13:17] = _finger(0.44, 0.62, ring_ext)
    pts[17:21] = _finger(0.38, 0.65, pinky_ext)

    px = [(int(x * 640), int(y * 480)) for x, y, _ in pts]
    return TrackedHand(handedness="Right", score=0.98, landmarks_px=px, landmarks_norm=pts)


@pytest.mark.parametrize("image_path", OPEN_PALM_IMAGES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_reference_palms_classify_as_open_palm(image_path: Path) -> None:
    frame = cv2.imread(str(image_path))
    assert frame is not None

    with HandTracker(running_mode="IMAGE", max_num_hands=2) as tracker:
        hands = tracker.detect(frame)

    assert len(hands) == 1
    result = GestureClassifier().classify(hands[0])
    assert result.name == "OPEN_PALM"
    assert all(result.finger_states)


def test_synthetic_gesture_rules() -> None:
    clf = GestureClassifier()
    assert clf.classify(_make_hand()).name == "FIST"
    assert clf.classify(_make_hand(index_ext=True)).name == "POINT"
    assert clf.classify(_make_hand(index_ext=True, middle_ext=True)).name == "PEACE"
    assert clf.classify(_make_hand(thumb_up=True)).name == "THUMBS_UP"
    assert clf.classify(_make_hand(pinch=True)).name == "PINCH"
    assert clf.classify(_make_hand(pinch=True, middle_ext=True, ring_ext=True, pinky_ext=True)).name == "OK"


def test_gesture_debouncer_hysteresis() -> None:
    debouncer = GestureDebouncer(min_frames=3)
    palm = GestureResult("OPEN_PALM", 0.95, (True, True, True, True, True))
    fist = GestureResult("FIST", 0.93, (False, False, False, False, False))

    assert debouncer.update("Right", palm).name == "OPEN_PALM"
    # Single-frame noise should not flip the label.
    assert debouncer.update("Right", fist).name == "OPEN_PALM"
    assert debouncer.update("Right", fist).name == "OPEN_PALM"
    # 3rd consecutive FIST frame commits the transition.
    assert debouncer.update("Right", fist).name == "FIST"

    debouncer.prune(set())
    assert debouncer.update("Right", palm).name == "OPEN_PALM"


def test_hud_renderer_draws_badge() -> None:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    hand = _make_hand(index_ext=True, middle_ext=True)
    gesture = GestureResult("PEACE", 0.92, (False, True, True, False, False))
    rendered = HUDRenderer().draw(frame, [hand], [gesture], fps=30.0, source_label="cam:0")
    assert rendered.shape == frame.shape
    assert rendered.sum() > 0


GESTURE_MOCK_CASES = [
    (ROOT / "gesture-mock" / "gun.png", "GUN"),
    (ROOT / "gesture-mock" / "insult.jpg", "INSULT"),
    (ROOT / "gesture-mock" / "love.jpg", "LOVE"),
    (ROOT / "gesture-mock" / "love-2.png", "LOVE"),
    (ROOT / "gesture-mock" / "swag.png", "SWAG"),
    (ROOT / "gesture-mock" / "swag-2.png", "SWAG"),
]


@pytest.mark.parametrize("image_path,expected_gesture", GESTURE_MOCK_CASES, ids=lambda x: x.name if isinstance(x, Path) else x)
def test_gesture_mock_images(image_path: Path, expected_gesture: str) -> None:
    frame = cv2.imread(str(image_path))
    assert frame is not None, f"Failed to load {image_path}"

    with HandTracker(running_mode="IMAGE", max_num_hands=2) as tracker:
        hands = tracker.detect(frame, mirrored=False)

    assert len(hands) >= 1
    results = GestureClassifier().classify_frame(hands)
    assert all(r.name == expected_gesture for r in results)
