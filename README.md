# PalmRig

> Real-time Python hand tracker and gesture HUD featuring a custom golden-yellow anatomical wireframe & phalangeal rig.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

---

## Overview

**PalmRig** tracks left and right hands in real time using **MediaPipe Hands** and **OpenCV**, rendering a custom anatomical wireframe rig—inspired by the golden-yellow phalangeal and palmar line mockups in [`mock-tracked/`](mock-tracked/)—and classifying hand gestures on a live HUD.

### Project Phases
1. **Visual Tracker & HUD (Current Focus):** Live webcam hand tracking, custom golden-yellow wireframe rig renderer, and stabilized gesture recognition HUD.
2. **Desktop / OS Controller (Planned):** Map recognized gestures to cursor movement, clicks, scrolling, media controls, and custom keyboard shortcuts.

---

## Reference Assets

| Folder | Description |
| :--- | :--- |
| [`mock-tracked/`](mock-tracked/) | Target golden-yellow anatomical wireframe & joint-grid overlay on left & right palms |
| [`palm-clean/`](palm-clean/) | Background-removed left & right palm cutouts for calibration and testing |
| [`palm-raw/`](palm-raw/) | Raw left & right palm photos for real-world lighting & background testing |

---

## Roadmap

See [PLAN.md](PLAN.md) for the full architecture and engineering plan.

- [x] Reference palm assets (`palm-raw/`, `palm-clean/`, `mock-tracked/`)
- [x] Project architecture & engineering plan (`PLAN.md`)
- [x] Phase 1: MediaPipe 21-landmark tracker + custom anatomical rig renderer + Desktop GUI
- [x] Phase 2: Geometric gesture classifier, temporal debouncing & live HUD
- [x] Phase 3: Configurable Desktop / OS gesture controller (`pynput`)
- [ ] Phase 4: Static image test suite & CLI packaging

---

## Quickstart (Setup)

```bash
# Clone the repository
git clone https://github.com/ahamviraj/PalmRig.git
cd PalmRig

# Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Launch the desktop GUI (with configurable Local & scrcpy camera settings)
PYTHONPATH=src python -m palmrig.gui

# Or via CLI:
# Default: local machine webcam
PYTHONPATH=src python -m palmrig.main

# Connected Android device camera via scrcpy_with_adb
PYTHONPATH=src python -m palmrig.main --scrcpy
# Optional scrcpy flags:
# PYTHONPATH=src python -m palmrig.main --scrcpy --scrcpy-facing back --scrcpy-size 1280x720 --scrcpy-fps 30
# PYTHONPATH=src python -m palmrig.main --scrcpy-list
```

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
