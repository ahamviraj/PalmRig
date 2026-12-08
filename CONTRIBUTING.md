# Contributing to PalmRiG

Thank you for your interest in contributing to **PalmRiG**! Whether it's a new gesture, a rig visual improvement, `scrcpy` compatibility fix, or bug report, contributions are always welcome.

---

## Development Setup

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
```

---

## Running Tests

All pull requests should pass the full `pytest` suite:

```bash
pytest -v
```

### Testing Static Reference Assets
You can test tracking, rig rendering, and gesture classification without a webcam using the bundled fixtures:

```bash
palmrig --image palm-raw/left-palm.png --output out.png
palmrig --image gesture-mock/gun.png --output gun_out.png
```

---

## Project Guidelines

- Keep modules focused and typed (`from __future__ import annotations`).
- If you add a new gesture in `src/palmrig/gestures.py`, add a reference test in `tests/test_gestures.py` and register it in `DEFAULT_BINDINGS` (`src/palmrig/actions.py`).
- If you change GUI controls (`src/palmrig/gui.py`), verify `PalmRigGUI` initializes and closes cleanly.
- Never commit local config files (`palmrig_config.json`), `snapshots/`, or downloaded `models/*.task` binaries (all are in `.gitignore`).

---

## Pull Request Checklist

- [ ] `pytest -v` passes with zero failures or skipped assertions.
- [ ] New features or CLI flags are documented in `README.md`.
- [ ] Changes follow the [Code of Conduct](CODE_OF_CONDUCT.md).
