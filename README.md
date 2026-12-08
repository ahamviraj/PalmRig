<p align="center">
  <img src="brand-assets/banner.png" alt="PalmRiG Banner" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/ahamviraj/PalmRig/releases/latest"><img src="https://img.shields.io/badge/Release-v1.1%20Windows%20.exe-FFC800?style=flat-square" alt="Release v1.1" /></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.10%2B-28DCFF?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-3CCB7F?style=flat-square" alt="License: MIT" /></a>
  <a href="https://github.com/ahamviraj/PalmRig/stargazers"><img src="https://img.shields.io/github/stars/ahamviraj/PalmRig?style=flat-square&color=FFC800" alt="GitHub Stars" /></a>
</p>

<h3 align="center">
  Real-time Python hand tracker featuring a 360° sci-fi holographic wireframe rig, 11+ stabilized gestures, X-Ray Portal mode, Android <code>scrcpy</code> camera streaming, and OS desktop control.
</h3>

---

## Why PalmRiG?

Most hand-tracking demos draw plain red dots and sticks on a bare OpenCV window. **PalmRiG** turns MediaPipe 21-landmark tracking into a full desktop tool:

- **360° Holographic Sci-Fi Rig** — Razor-thin cyan (`#28DCFF`) & golden-amber (`#FFC800`) 3D phalangeal mesh, glowing knuckle/tip nodes, a 360° dual-ring wrist band, and an orbital biometric reticle that appears **only on the front palm** (keeping the back of the hand clean).
- **11+ Gestures with Zero-Flicker Debouncing** — Scale- and rotation-invariant geometric classifier (`OPEN_PALM`, `FIST`, `POINT`, `PEACE`, `PINCH`, `OK`, `THUMBS_UP`, `GUN`, `SWAG`, `LOVE` 1-hand & 2-hand heart, `INSULT`).
- **X-Ray Portal Mode** — Frame live shapes with your thumbs & index fingers (**2 pts** → Line, **3 pts** → Triangle, **4 pts** → Square/Quad, plus `rect`/`circle`) filled with a live `hybrid`, `thermal`, or `xray` filter.
- **OS Desktop Control + Live Binding Editor** — Safety-armed cursor movement, click & drag, vertical scroll, right-click, and media keys with live sensitivity/deadzone sliders.
- **Use Your Phone as a Camera (`scrcpy`)** — Stream any connected Android device's front or back camera over a zero-temp-file Windows named pipe.

---

## Visual Concepts & UI

| Holographic Rig Concept | Minimal Floating-HUD GUI |
| :---: | :---: |
| <img src="inspiration/palmrig-dual-view-wireframe.jpg" alt="Holographic Wireframe Concept" width="420" /> | <img src="inspiration/palmrig-ui-reimagined.png" alt="PalmRig Floating HUD UI" width="420" /> |

---

## Quickstart

### Option 1: Standalone Windows `.exe` (No Python Required)
1. Download **`PalmRig.exe`** from [**Latest Release (v1.1)**](https://github.com/ahamviraj/PalmRig/releases/latest).
2. Double-click `PalmRig.exe` — MediaPipe, OpenCV, `hand_landmarker.task`, and `scrcpy_with_adb` are all bundled.

### Option 2: Run from Source
```bash
git clone https://github.com/ahamviraj/PalmRig.git
cd PalmRig

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
pip install -e .

# Launch the floating-HUD desktop GUI
palmrig-gui
```

### CLI Examples
```bash
# Default: local machine webcam
palmrig

# Stream connected Android phone camera via scrcpy_with_adb
palmrig --scrcpy --scrcpy-facing front

# Enable X-Ray Portal mode with thermal/x-ray hybrid filter
palmrig --xray --xray-filter hybrid --xray-shape auto

# Arm Phase 3 OS desktop control (mouse, drag, scroll, media keys)
palmrig --control

# Run on a static image
palmrig --image palm-raw/left-palm.png --output out.png
```

---

## Supported Gestures & Default OS Bindings

| Gesture | Default OS Action | Description |
| :--- | :--- | :--- |
| `POINT` | `cursor_move` | Smooth EMA-filtered cursor tracking |
| `PINCH` | `left_click_drag` | Left click & drag (releases when opened) |
| `PEACE` | `scroll_mode` | Vertical scroll up/down |
| `OK` | `right_click` | Cooldown-gated right click |
| `THUMBS_UP` | `key:volume_up` | Media volume up |
| `GUN` / `SWAG` / `LOVE` / `INSULT` | `neutral` | Custom-bindable in **Edit Bindings & Sensitivity...** |
| `OPEN_PALM` / `FIST` | `neutral` | Safe idle / pause state |

---

## Project Structure

```text
PalmRig/
├── brand-assets/       # Logo (SVG/PNG/ICO), README banner & 1280x640 social preview
├── gesture-mock/       # Reference images for GUN, INSULT, LOVE, SWAG
├── inspiration/        # UI & holographic dual-view concept art
├── palm-clean/         # Background-removed palm test fixtures
├── palm-raw/           # Raw palm test photos
├── scrcpy_with_adb/    # Bundled scrcpy 5.0.1 + adb for Android camera streaming
├── src/palmrig/        # Core tracker, holographic rig renderer, gestures, X-Ray, OS actions & GUI
└── tests/              # 35 pytest unit & integration tests
```

---

## Roadmap

- [x] **Phase 1:** MediaPipe 21-landmark tracker + Desktop GUI + Android `scrcpy` camera support
- [x] **Phase 2:** 11+ geometric gestures, two-hand `LOVE` detection, temporal debouncing & live HUD
- [x] **Phase 3:** Safety-armed OS desktop controller (`pynput`)
- [x] **Phase 4:** `pyproject.toml` packaging, CLI entrypoints & standalone Windows `.exe` (`v1.0`)
- [x] **Phase 5:** Live GUI Binding & Sensitivity Editor + X-Ray Portal + 360° holographic rig
- [ ] **Phase 6:** Privacy & Cyber-HUD Face Masking (`blur`, `pixelate`, `solid`, `cyber`) — see [PLAN.md](PLAN.md)

---

## Contributing, Sponsoring & License

Contributions, issues, and feature ideas are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md).

- **Run tests before opening a PR:** `pytest -v`
- **Support the project:** Click **Sponsor** at the top of the repo or [sponsor `@ahamviraj`](https://github.com/sponsors/ahamviraj)

Licensed under the **MIT License** — see [LICENSE](LICENSE).
