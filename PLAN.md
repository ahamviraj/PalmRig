# PalmRig — Detailed Engineering Plan

**PalmRig** is a Python-based real-time hand tracking and gesture recognition system featuring a custom **golden-yellow anatomical wireframe & phalangeal rig** HUD, with a modular architecture designed to expand into desktop/OS gesture control.

---

## 1. Visual & Functional Goals

Based on the reference assets in this repository:
- **`palm-raw/`**: Unprocessed left and right palm photographs for real-world lighting/background testing.
- **`palm-clean/`**: Background-removed left and right palm cutouts for isolated landmark calibration and unit testing.
- **`mock-tracked/`**: Target visual style for the live HUD overlay:
  - Bright golden-yellow (`#FFC800` / BGR `(0, 200, 255)`) anatomical wireframe.
  - Outer palm & finger silhouette/contour envelope.
  - Central phalangeal bone axis along each finger with horizontal joint-divider lines at the MCP, PIP, and DIP joints.
  - Radiating palmar/metacarpal lines from a lower-palm anchor point up to the base of each finger and thumb.

### Primary Focus
1. **Now (Phases 1–2):** Live webcam Visual Tracker & HUD — accurate dual-hand tracking, custom anatomical rig rendering, and real-time gesture classification + HUD readout.
2. **Later (Phase 3):** Desktop / OS Controller — map stabilized gestures to mouse movement, clicks, scrolling, media keys, and custom shortcuts.

---

## 2. Tech Stack

- **Language:** Python 3.10+
- **Hand Landmark Detection:** `mediapipe` (MediaPipe Hands — 21 3D landmarks per hand, left/right handedness classification)
- **Video & Rendering:** `opencv-python` (`cv2`) + `numpy`
- **Testing:** `pytest` (using `palm-clean/` and `palm-raw/` as static verification fixtures)
- **Future OS Control (Phase 3):** `pyautogui` / `pynput`

---

## 3. Target Repository Structure

```text
hand-gestures/
├── mock-tracked/           # Target wireframe visual mockups (left & right palm)
├── palm-clean/             # Background-removed palm reference images
├── palm-raw/               # Raw palm reference images
├── src/
│   └── palmrig/
│       ├── __init__.py
│       ├── main.py         # CLI entry point & main capture/render loop
│       ├── tracker.py      # MediaPipe Hands wrapper & landmark smoothing
│       ├── rig_renderer.py # Custom golden anatomical wireframe & joint-grid renderer
│       ├── gestures.py     # Geometric gesture classifier & temporal debouncer
│       ├── hud.py          # On-screen HUD (FPS, handedness, gesture label, confidence)
│       └── actions.py      # [Phase 3] OS/desktop action mapper (mouse, scroll, shortcuts)
├── tests/
│   ├── test_tracker.py     # Landmark detection checks on palm-clean/ & palm-raw/
│   └── test_gestures.py    # Unit tests for geometric gesture rules & debouncing
├── PLAN.md
├── README.md
├── LICENSE
├── .gitignore
└── requirements.txt
```

---

## 4. Phased Implementation Roadmap

### Phase 1: Core Hand Tracking & Custom Anatomical Rig Renderer (MVP)
- **1.1 MediaPipe Tracker (`tracker.py`):**
  - Initialize `mp.solutions.hands.Hands` with `max_num_hands=2`, configurable `min_detection_confidence` and `min_tracking_confidence`.
  - Normalize output into a clean `TrackedHand` dataclass containing `handedness` (`"Left"` / `"Right"`), `confidence`, and 21 `(x, y, z)` pixel/normalized landmarks.
  - Add optional Exponential Moving Average (EMA) landmark smoothing to eliminate jitter.
- **1.2 Custom Anatomical Rig Renderer (`rig_renderer.py`):**
  - Replicate the `mock-tracked/` aesthetic instead of default MediaPipe dots/sticks:
    - **Palmar Anchor & Radiating Lines:** Compute a lower-palm anchor point near the wrist/heel of the palm and draw radiating metacarpal lines to landmarks `1, 5, 9, 13, 17` (thumb CMC/MCP and finger MCPs).
    - **Phalangeal Bone Axes & Joint Grids:** Draw continuous longitudinal lines along each finger (`MCP -> PIP -> DIP -> TIP`) and perpendicular/angled cross-bars at each joint scaled to estimated finger width.
    - **Outer Envelope:** Draw a clean golden-yellow (`(0, 200, 255)`) outline around the palm polygon and finger segments.
- **1.3 Live Webcam Loop (`main.py`):**
  - Capture frames via `cv2.VideoCapture`, mirror horizontally for natural interaction, run tracking + rig rendering, and exit cleanly on `q` or `Esc`.

### Phase 2: Gesture Recognition & Visual HUD
- **2.1 Geometric Gesture Classifier (`gestures.py`):**
  - Compute finger extension states (using joint angles and tip-to-wrist vs. PIP-to-wrist distances so it remains invariant to hand rotation and scale).
  - Support core gestures:
    - `OPEN_PALM` (all 5 digits extended)
    - `FIST` (all digits curled)
    - `POINT` (index extended, others curled)
    - `PEACE` (index + middle extended)
    - `PINCH` (thumb tip `4` & index tip `8` distance below normalized threshold)
    - `THUMBS_UP` (thumb extended upward, others curled)
    - `OK` (thumb + index pinch, middle/ring/pinky extended)
- **2.2 Temporal Smoothing & Debouncing:**
  - Require `N` consecutive consistent frames (e.g., 4–5 frames) before switching the active gesture label to prevent flickering.
- **2.3 Visual HUD (`hud.py`):**
  - Render a minimal, high-contrast overlay showing:
    - Per-hand bounding badge (`LEFT` / `RIGHT`), active gesture name, and confidence.
    - Live FPS counter and tracking status indicator.

### Phase 3: Desktop / OS Controller (Future Expansion)
- **3.1 Action Mapper (`actions.py`):**
  - Map stabilized gestures to OS actions via `pyautogui` / `pynput`:
    - `POINT` -> Smooth cursor movement (with deadzone & acceleration curve).
    - `PINCH` -> Left click / drag-and-drop.
    - `PEACE` -> Vertical scroll mode.
    - `OPEN_PALM` -> Pause / neutral state (safety "disarm" gesture).
- **3.2 Safety & Configurability:**
  - Add a JSON/YAML gesture-to-action config file and an explicit "Armed / Disarmed" toggle so accidental hand movements don't trigger unintended clicks.

### Phase 4: Verification, Calibration & Packaging
- **4.1 Static Image Verification (`tests/`):**
  - Run `tracker.py` against `palm-clean/left-palm.png`, `palm-clean/right-palm.png`, `palm-raw/left-palm.png`, and `palm-raw/right-palm.png` to verify both hands are detected with `OPEN_PALM` classification.
  - Save rendered outputs from `rig_renderer.py` to compare visually against `mock-tracked/`.
- **4.2 CLI & Packaging:**
  - Support CLI arguments: `--camera 0`, `--image <path>`, `--no-hud`, `--mirror`.
  - Add `pyproject.toml` for editable install (`pip install -e .`).

### Phase 5: GUI Binding & Sensitivity Editor
- **5.1 Live Config Updates (`actions.py`):**
  - Export `GESTURE_KEYS` and `AVAILABLE_ACTIONS` catalog and add `ActionController.update_config()` so live rebinding releases any active drag and applies immediately.
- **5.2 Binding & Sensitivity Dialog (`gui.py`):**
  - Modal `BindingEditorDialog` with per-gesture action dropdowns, EMA cursor smoothing, active-margin deadzone, scroll speed, and cooldown sliders, plus Reset Defaults and Apply & Save.

### Phase 6: Face Masking (Privacy & Cyber-HUD)
- **6.1 MediaPipe Face Detector & Masker (`face_mask.py`):**
  - Wrap `mp.tasks.vision.FaceDetector` using `blaze_face_short_range.tflite` (auto-downloaded to `models/` via `paths.py`, and bundled into `PalmRig.exe`).
  - Smooth detected face bounding boxes across frames (with slight padding) to prevent edge jitter and protect privacy at `30+ FPS`.
  - Support 4 switchable presets (`blur`, `pixelate`, `solid`, `cyber`):
    - `blur`: Strong Gaussian blur inside an elliptical/rounded face region.
    - `pixelate`: Downsample + nearest-neighbor mosaic censorship.
    - `solid`: Clean dark `#111318` privacy blackout.
    - `cyber`: Dark translucent visor + golden-yellow (`#FFC800`) wireframe/eye-bar HUD mask with `PRIVACY MASK` tag.
- **6.2 Pipeline Order & Privacy:**
  - Apply face masking **before** `RigRenderer`, `XRayPortalRenderer`, and `HUDRenderer` so hand skeletons and gesture badges remain sharp even when hands cross in front of the face, and so saved snapshots are always privacy-masked when enabled.
- **6.3 Config, GUI & CLI Integration:**
  - Add `face_mask_enabled` and `face_mask_style` to `AppConfig` (`config.py`).
  - Add **Face Mask** toggle button in the GUI bottom dock, plus toggle & style selector in the collapsible drawer (`gui.py`).
  - Add `--face-mask` and `--face-mask-style {blur,pixelate,solid,cyber}` to CLI (`main.py`).
- **6.4 Verification & Packaging:**
  - Add unit tests (`tests/test_face_mask.py`) verifying all 4 presets on synthetic/image frames and `FaceMasker` lifecycle.
  - Rebuild `PalmRig.exe` with `blaze_face_short_range.tflite` bundled, push to `main`, and update the GitHub Release.

---

## 5. Success Criteria

- Smooth `30+ FPS` real-time tracking on standard CPU webcam input.
- Visual rig overlay closely matches the golden-yellow anatomical wireframe style in `mock-tracked/`.
- Reliable distinction between Left and Right palms and zero-flicker gesture labels.
- Passing `pytest` suite against `palm-clean/` and `palm-raw/` reference images.
