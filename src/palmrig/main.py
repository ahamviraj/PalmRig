"""CLI entry point for PalmRig Phase 1 live webcam and static image tracking."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2

from .actions import ActionConfig, ActionController
from .camera import CameraSource, LocalCamera, ScrcpyCamera, list_scrcpy_cameras
from .config import DEFAULT_SCRCPY_PATH
from .gestures import GestureClassifier, GestureDebouncer
from .gui import launch_gui
from .hud import HUDRenderer
from .rig_renderer import RigRenderer
from .tracker import HandTracker
from .xray_portal import XRayPortalRenderer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PalmRig — Hand Tracker & Anatomical Rig HUD")
    parser.add_argument("--gui", action="store_true", help="Launch the PalmRig desktop GUI")
    parser.add_argument("--camera", type=int, default=0, help="Local webcam index (default: 0)")
    parser.add_argument(
        "--scrcpy",
        action="store_true",
        help="Use connected Android device camera via scrcpy_with_adb instead of local webcam",
    )
    parser.add_argument(
        "--scrcpy-path",
        type=Path,
        default=DEFAULT_SCRCPY_PATH,
        help="Path to scrcpy.exe (default: scrcpy_with_adb/scrcpy.exe)",
    )
    parser.add_argument(
        "--scrcpy-facing",
        choices=("front", "back", "external"),
        default="front",
        help="Android camera facing when using --scrcpy (default: front)",
    )
    parser.add_argument(
        "--scrcpy-id",
        type=str,
        default=None,
        help="Explicit Android camera ID when using --scrcpy (overrides --scrcpy-facing)",
    )
    parser.add_argument(
        "--scrcpy-size",
        type=str,
        default=None,
        help="Optional camera resolution when using --scrcpy (e.g. 1280x720)",
    )
    parser.add_argument(
        "--scrcpy-fps",
        type=int,
        default=30,
        help="Android camera FPS when using --scrcpy (default: 30)",
    )
    parser.add_argument(
        "--scrcpy-extra",
        type=str,
        default="",
        help="Extra CLI flags passed to scrcpy (e.g. '--camera-torch')",
    )
    parser.add_argument(
        "--scrcpy-list",
        action="store_true",
        help="List available cameras on the connected Android device and exit",
    )
    parser.add_argument("--image", type=Path, default=None, help="Run on a static image instead of live camera")
    parser.add_argument("--output", type=Path, default=None, help="Optional output path when using --image")
    parser.add_argument("--no-mirror", action="store_true", help="Disable horizontal flip on live camera frames")
    parser.add_argument("--no-hud", action="store_true", help="Disable gesture HUD overlay")
    parser.add_argument("--control", action="store_true", help="Arm Phase 3 OS desktop control (mouse/scroll/keys)")
    parser.add_argument("--xray", action="store_true", help="Enable X-Ray Portal mode inside thumb/index shapes")
    parser.add_argument(
        "--xray-filter",
        choices=("hybrid", "thermal", "xray"),
        default="hybrid",
        help="X-Ray Portal filter preset (default: hybrid)",
    )
    parser.add_argument(
        "--xray-shape",
        choices=("auto", "rect", "circle"),
        default="auto",
        help="X-Ray Portal shape mode (default: auto = 2:Line, 3:Triangle, 4:Square/Quad)",
    )
    parser.add_argument("--max-hands", type=int, default=2, help="Maximum hands to track (default: 2)")
    return parser.parse_args()


def run_image(image_path: Path, output_path: Path | None, max_hands: int, show_hud: bool) -> int:
    frame = cv2.imread(str(image_path))
    if frame is None:
        print(f"Error: could not read image '{image_path}'")
        return 1

    renderer = RigRenderer()
    classifier = GestureClassifier()
    hud = HUDRenderer()
    with HandTracker(running_mode="IMAGE", max_num_hands=max_hands) as tracker:
        hands = tracker.detect(frame)

    gestures = classifier.classify_frame(hands)
    rendered = renderer.draw(frame, hands)
    if show_hud:
        rendered = hud.draw(rendered, hands, gestures)

    summary = [f"{h.handedness}:{g.name} ({h.score:.2f})" for h, g in zip(hands, gestures)]
    print(f"Detected {len(hands)} hand(s): {summary}")

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(output_path), rendered)
        print(f"Saved rendered output to '{output_path}'")
    else:
        cv2.imshow("PalmRig — Static Image", rendered)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    return 0


def run_live(
    source: CameraSource,
    source_label: str,
    mirror: bool,
    max_hands: int,
    show_hud: bool,
    arm_control: bool,
    xray: bool = False,
    xray_filter: str = "hybrid",
    xray_shape: str = "auto",
) -> int:
    renderer = RigRenderer()
    xray_renderer = XRayPortalRenderer()
    classifier = GestureClassifier()
    debouncer = GestureDebouncer(min_frames=4)
    hud = HUDRenderer()
    controller = ActionController(config=ActionConfig(enabled=arm_control))
    prev_time = time.perf_counter()

    try:
        with HandTracker(running_mode="VIDEO", max_num_hands=max_hands) as tracker:
            while True:
                ok, frame = source.read()
                if not ok or frame is None:
                    time.sleep(0.01)
                    continue

                if mirror:
                    frame = cv2.flip(frame, 1)

                timestamp_ms = int(time.perf_counter() * 1000)
                hands = tracker.detect(frame, timestamp_ms=timestamp_ms, mirrored=mirror)
                raw_gestures = classifier.classify_frame(hands)
                gestures = [debouncer.update(h.handedness, rg) for h, rg in zip(hands, raw_gestures)]
                debouncer.prune({h.handedness for h in hands})

                action_status = controller.process(hands, gestures) if arm_control else None

                now = time.perf_counter()
                fps = 1.0 / max(1e-6, now - prev_time)
                prev_time = now

                rendered = renderer.draw(frame, hands)
                if xray:
                    rendered, _ = xray_renderer.draw(
                        rendered,
                        hands,
                        filter_mode=xray_filter,  # type: ignore[arg-type]
                        shape_mode=xray_shape,  # type: ignore[arg-type]
                    )
                if show_hud:
                    rendered = hud.draw(
                        rendered,
                        hands,
                        gestures,
                        fps=fps,
                        source_label=source_label,
                        action_status=action_status,
                    )

                cv2.imshow("PalmRig", rendered)

                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
    finally:
        controller.release_all()
        source.release()
        cv2.destroyAllWindows()
    return 0


def main() -> int:
    args = parse_args()
    if args.gui:
        return launch_gui()
    if args.scrcpy_list:
        ok, output = list_scrcpy_cameras(args.scrcpy_path)
        print(output)
        return 0 if ok else 1
    if args.image is not None:
        return run_image(args.image, args.output, args.max_hands, show_hud=not args.no_hud)

    try:
        if args.scrcpy:
            source: CameraSource = ScrcpyCamera(
                scrcpy_path=args.scrcpy_path,
                camera_facing=args.scrcpy_facing,
                camera_id=args.scrcpy_id,
                camera_size=args.scrcpy_size,
                camera_fps=args.scrcpy_fps,
                extra_args=args.scrcpy_extra,
            )
            label = f"scrcpy:{args.scrcpy_id or args.scrcpy_facing}"
        else:
            source = LocalCamera(args.camera)
            label = f"cam:{args.camera}"
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"Error: {exc}")
        return 1

    return run_live(
        source,
        label,
        mirror=not args.no_mirror,
        max_hands=args.max_hands,
        show_hud=not args.no_hud,
        arm_control=args.control,
        xray=args.xray,
        xray_filter=args.xray_filter,
        xray_shape=args.xray_shape,
    )


if __name__ == "__main__":
    raise SystemExit(main())
