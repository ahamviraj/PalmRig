"""Phase 1 verification tests against palm-clean and palm-raw reference images."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from palmrig import HandTracker, RigRenderer

ROOT = Path(__file__).resolve().parents[1]

REFERENCE_IMAGES = [
    ROOT / "palm-clean" / "left-palm.png",
    ROOT / "palm-clean" / "right-palm.png",
    ROOT / "palm-raw" / "left-palm.png",
    ROOT / "palm-raw" / "right-palm.png",
]


@pytest.mark.parametrize("image_path", REFERENCE_IMAGES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_tracker_detects_21_landmarks(image_path: Path) -> None:
    frame = cv2.imread(str(image_path))
    assert frame is not None, f"Failed to load {image_path}"

    with HandTracker(running_mode="IMAGE", max_num_hands=2) as tracker:
        hands = tracker.detect(frame)

    assert len(hands) == 1
    hand = hands[0]
    assert len(hand.landmarks_px) == 21
    assert len(hand.landmarks_norm) == 21
    assert hand.score > 0.5
    expected_side = "Left" if "left" in image_path.name else "Right"
    assert hand.handedness == expected_side


def test_unmirrored_flag_preserves_raw_handedness() -> None:
    image_path = ROOT / "palm-clean" / "left-palm.png"
    frame = cv2.imread(str(image_path))
    assert frame is not None
    unmirrored = cv2.flip(frame, 1)

    with HandTracker(running_mode="IMAGE", max_num_hands=2) as tracker:
        hands = tracker.detect(unmirrored, mirrored=False)

    assert len(hands) == 1
    assert hands[0].handedness == "Left"


def test_rig_renderer_draws_golden_wireframe() -> None:
    image_path = ROOT / "palm-raw" / "left-palm.png"
    frame = cv2.imread(str(image_path))
    assert frame is not None

    with HandTracker(running_mode="IMAGE", max_num_hands=2) as tracker:
        hands = tracker.detect(frame)

    renderer = RigRenderer()
    rendered = renderer.draw(frame, hands)

    assert rendered.shape == frame.shape
    # Rendered image must differ from original where golden lines were drawn.
    diff = np.abs(rendered.astype(np.int16) - frame.astype(np.int16)).sum()
    assert diff > 0
