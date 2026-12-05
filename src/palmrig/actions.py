"""Phase 3 Desktop / OS gesture-to-action controller with safety arming."""

from __future__ import annotations

import ctypes
import os
import time
from dataclasses import dataclass, field
from typing import Protocol

from .gestures import GestureResult
from .tracker import TrackedHand

DEFAULT_BINDINGS: dict[str, str] = {
    "POINT": "cursor_move",
    "PINCH": "left_click_drag",
    "PEACE": "scroll_mode",
    "OK": "right_click",
    "THUMBS_UP": "key:volume_up",
    "GUN": "neutral",
    "SWAG": "neutral",
    "LOVE": "neutral",
    "INSULT": "neutral",
    "FIST": "neutral",
    "OPEN_PALM": "neutral",
}

GESTURE_KEYS: tuple[str, ...] = tuple(DEFAULT_BINDINGS.keys())

AVAILABLE_ACTIONS: tuple[str, ...] = (
    "cursor_move",
    "left_click_drag",
    "scroll_mode",
    "right_click",
    "neutral",
    "key:volume_up",
    "key:volume_down",
    "key:play_pause",
    "key:space",
    "key:enter",
    "key:esc",
    "key:left",
    "key:right",
)


class InputBackend(Protocol):
    """Abstract OS input backend for mouse and keyboard control."""

    def screen_size(self) -> tuple[int, int]: ...

    def move_cursor(self, x: int, y: int) -> None: ...

    def mouse_down(self, button: str = "left") -> None: ...

    def mouse_up(self, button: str = "left") -> None: ...

    def click(self, button: str = "left") -> None: ...

    def scroll(self, dx: int, dy: int) -> None: ...

    def tap_key(self, key_name: str) -> None: ...


class PynputBackend:
    """Real OS input backend powered by pynput."""

    def __init__(self) -> None:
        from pynput.keyboard import Controller as KeyController, Key
        from pynput.mouse import Button, Controller as MouseController

        self._mouse = MouseController()
        self._keyboard = KeyController()
        self._Button = Button
        self._Key = Key
        self._key_map = {
            "volume_up": Key.media_volume_up,
            "volume_down": Key.media_volume_down,
            "play_pause": Key.media_play_pause,
            "space": Key.space,
            "enter": Key.enter,
            "esc": Key.esc,
            "left": Key.left,
            "right": Key.right,
            "up": Key.up,
            "down": Key.down,
        }

    def screen_size(self) -> tuple[int, int]:
        if os.name == "nt":
            u32 = ctypes.windll.user32
            return int(u32.GetSystemMetrics(0)), int(u32.GetSystemMetrics(1))
        return 1920, 1080

    def move_cursor(self, x: int, y: int) -> None:
        self._mouse.position = (x, y)

    def _btn(self, button: str) -> object:
        return self._Button.right if button == "right" else self._Button.left

    def mouse_down(self, button: str = "left") -> None:
        self._mouse.press(self._btn(button))

    def mouse_up(self, button: str = "left") -> None:
        self._mouse.release(self._btn(button))

    def click(self, button: str = "left") -> None:
        self._mouse.click(self._btn(button), 1)

    def scroll(self, dx: int, dy: int) -> None:
        self._mouse.scroll(dx, dy)

    def tap_key(self, key_name: str) -> None:
        key = self._key_map.get(key_name, key_name)
        self._keyboard.press(key)
        self._keyboard.release(key)


@dataclass(slots=True)
class ActionConfig:
    """Configuration for gesture-to-OS-action mapping."""

    enabled: bool = False
    cursor_smoothing: float = 0.35
    active_margin: float = 0.15
    scroll_speed: int = 3
    action_cooldown_s: float = 0.55
    bindings: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_BINDINGS))


class ActionController:
    """Translates stabilized gestures into smooth OS mouse/keyboard actions."""

    def __init__(
        self,
        config: ActionConfig | None = None,
        backend: InputBackend | None = None,
    ) -> None:
        self.config = config or ActionConfig()
        self._backend: InputBackend = backend or PynputBackend()
        self.armed = self.config.enabled
        self._dragging = False
        self._cursor_xy: tuple[float, float] | None = None
        self._last_scroll_y: float | None = None
        self._last_trigger_ts: dict[str, float] = {}

    def set_armed(self, armed: bool) -> None:
        """Arm or disarm OS control, releasing any held mouse buttons on disarm."""
        if not armed and self._dragging:
            self._backend.mouse_up("left")
            self._dragging = False
        if not armed:
            self._last_scroll_y = None
        self.armed = armed

    def release_all(self) -> None:
        """Ensure no mouse buttons remain pressed on shutdown."""
        if self._dragging:
            self._backend.mouse_up("left")
            self._dragging = False

    def update_config(self, new_config: ActionConfig) -> None:
        """Apply updated bindings and sensitivity settings live."""
        if self._dragging:
            self._backend.mouse_up("left")
            self._dragging = False
        self._last_scroll_y = None
        self.config = new_config

    def process(
        self,
        hands: list[TrackedHand],
        gestures: list[GestureResult],
        *,
        now: float | None = None,
    ) -> str:
        """Execute the action bound to the primary hand's gesture."""
        if not self.armed:
            return "DISARMED"

        if not hands or not gestures:
            if self._dragging:
                self._backend.mouse_up("left")
                self._dragging = False
            self._last_scroll_y = None
            return "ARMED (No hand)"

        hand = hands[0]
        gesture = gestures[0]
        action = self.config.bindings.get(gesture.name, "neutral")
        ts = now if now is not None else time.monotonic()

        # Release drag whenever leaving left_click_drag.
        if action != "left_click_drag" and self._dragging:
            self._backend.mouse_up("left")
            self._dragging = False

        if action != "scroll_mode":
            self._last_scroll_y = None

        if action == "cursor_move":
            self._move_from_landmark(hand.landmarks_norm[8])
            return "CURSOR"

        if action == "left_click_drag":
            # Move smoothly using midpoint between thumb tip (4) and index tip (8).
            tx, ty, _ = hand.landmarks_norm[4]
            ix, iy, _ = hand.landmarks_norm[8]
            self._move_from_landmark(((tx + ix) * 0.5, (ty + iy) * 0.5, 0.0))
            if not self._dragging:
                self._backend.mouse_down("left")
                self._dragging = True
                return "CLICK / DRAG"
            return "DRAG"

        if action == "scroll_mode":
            mid_y = hand.landmarks_norm[8][1]
            if self._last_scroll_y is None:
                self._last_scroll_y = mid_y
                return "SCROLL"
            delta_y = self._last_scroll_y - mid_y
            if abs(delta_y) > 0.018:
                steps = int(round(delta_y * 40 * self.config.scroll_speed / 3))
                if steps != 0:
                    self._backend.scroll(0, steps)
                    self._last_scroll_y = mid_y
                    return f"SCROLL {steps:+d}"
            return "SCROLL"

        if action == "right_click":
            if self._cooldown_ok("right_click", ts):
                self._backend.click("right")
                return "RIGHT CLICK"
            return "RIGHT CLICK (cooldown)"

        if action.startswith("key:"):
            key_name = action.split(":", 1)[1]
            if self._cooldown_ok(action, ts):
                self._backend.tap_key(key_name)
                return f"KEY:{key_name.upper()}"
            return f"KEY:{key_name.upper()} (cooldown)"

        return "NEUTRAL"

    def _cooldown_ok(self, key: str, now: float) -> bool:
        last = self._last_trigger_ts.get(key, -1e9)
        if now - last >= self.config.action_cooldown_s:
            self._last_trigger_ts[key] = now
            return True
        return False

    def _move_from_landmark(self, lm_norm: tuple[float, float, float]) -> None:
        sw, sh = self._backend.screen_size()
        m = max(0.0, min(0.4, self.config.active_margin))
        span = max(1e-3, 1.0 - 2.0 * m)
        nx = max(0.0, min(1.0, (lm_norm[0] - m) / span))
        ny = max(0.0, min(1.0, (lm_norm[1] - m) / span))
        target_x = nx * (sw - 1)
        target_y = ny * (sh - 1)

        alpha = max(0.05, min(1.0, self.config.cursor_smoothing))
        if self._cursor_xy is None:
            sx, sy = target_x, target_y
        else:
            sx = alpha * target_x + (1.0 - alpha) * self._cursor_xy[0]
            sy = alpha * target_y + (1.0 - alpha) * self._cursor_xy[1]
        self._cursor_xy = (sx, sy)
        self._backend.move_cursor(int(round(sx)), int(round(sy)))
