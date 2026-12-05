"""Phase 3 tests for OS action mapping, safety arming, and cooldowns."""

from palmrig.actions import ActionConfig, ActionController
from palmrig.gestures import GestureResult
from palmrig.tracker import TrackedHand


class FakeBackend:
    """In-memory InputBackend mock so tests never move the real OS cursor."""

    def __init__(self, width: int = 1920, height: int = 1080) -> None:
        self.w = width
        self.h = height
        self.events: list[tuple[object, ...]] = []

    def screen_size(self) -> tuple[int, int]:
        return self.w, self.h

    def move_cursor(self, x: int, y: int) -> None:
        self.events.append(("move", x, y))

    def mouse_down(self, button: str = "left") -> None:
        self.events.append(("down", button))

    def mouse_up(self, button: str = "left") -> None:
        self.events.append(("up", button))

    def click(self, button: str = "left") -> None:
        self.events.append(("click", button))

    def scroll(self, dx: int, dy: int) -> None:
        self.events.append(("scroll", dx, dy))

    def tap_key(self, key_name: str) -> None:
        self.events.append(("key", key_name))


def _dummy_hand(tip_xy: tuple[float, float] = (0.5, 0.5)) -> TrackedHand:
    norms = [(0.5, 0.5, 0.0)] * 21
    norms[4] = (*tip_xy, 0.0)
    norms[8] = (*tip_xy, 0.0)
    px = [(int(x * 640), int(y * 480)) for x, y, _ in norms]
    return TrackedHand(handedness="Right", score=0.95, landmarks_px=px, landmarks_norm=norms)


def test_disarmed_controller_emits_no_events() -> None:
    backend = FakeBackend()
    ctrl = ActionController(config=ActionConfig(enabled=False), backend=backend)
    status = ctrl.process(
        [_dummy_hand()],
        [GestureResult("POINT", 0.95, (False, True, False, False, False))],
    )
    assert status == "DISARMED"
    assert backend.events == []


def test_cursor_move_and_pinch_drag_release() -> None:
    backend = FakeBackend(1000, 1000)
    ctrl = ActionController(
        config=ActionConfig(enabled=True, cursor_smoothing=1.0, active_margin=0.0),
        backend=backend,
    )

    # POINT -> moves cursor to center (500, 500) approx
    s1 = ctrl.process(
        [_dummy_hand((0.5, 0.5))],
        [GestureResult("POINT", 0.95, (False, True, False, False, False))],
    )
    assert s1 == "CURSOR"
    assert ("move", 500, 500) in backend.events

    # PINCH -> mouse_down
    s2 = ctrl.process(
        [_dummy_hand((0.5, 0.5))],
        [GestureResult("PINCH", 0.92, (False, False, False, False, False))],
    )
    assert s2 == "CLICK / DRAG"
    assert ("down", "left") in backend.events

    # OPEN_PALM -> releases mouse_up
    s3 = ctrl.process(
        [_dummy_hand((0.5, 0.5))],
        [GestureResult("OPEN_PALM", 0.95, (True, True, True, True, True))],
    )
    assert s3 == "NEUTRAL"
    assert ("up", "left") in backend.events


def test_cooldown_gates_repeated_clicks_and_keys() -> None:
    backend = FakeBackend()
    ctrl = ActionController(
        config=ActionConfig(enabled=True, action_cooldown_s=0.5),
        backend=backend,
    )
    hand = [_dummy_hand()]
    ok_g = [GestureResult("OK", 0.95, (False, False, True, True, True))]
    up_g = [GestureResult("THUMBS_UP", 0.90, (True, False, False, False, False))]

    assert ctrl.process(hand, ok_g, now=1.0) == "RIGHT CLICK"
    assert ctrl.process(hand, ok_g, now=1.2) == "RIGHT CLICK (cooldown)"
    assert ctrl.process(hand, ok_g, now=1.6) == "RIGHT CLICK"
    assert backend.events.count(("click", "right")) == 2

    assert ctrl.process(hand, up_g, now=2.0) == "KEY:VOLUME_UP"
    assert ("key", "volume_up") in backend.events


def test_disarm_releases_active_drag() -> None:
    backend = FakeBackend()
    ctrl = ActionController(config=ActionConfig(enabled=True), backend=backend)
    ctrl.process(
        [_dummy_hand()],
        [GestureResult("PINCH", 0.9, (False, False, False, False, False))],
    )
    ctrl.set_armed(False)
    assert ("up", "left") in backend.events


def test_update_config_applies_live_bindings() -> None:
    backend = FakeBackend()
    ctrl = ActionController(config=ActionConfig(enabled=True), backend=backend)
    peace = [GestureResult("PEACE", 0.92, (False, True, True, False, False))]

    # Default PEACE is scroll_mode; rebind it live to key:space.
    new_cfg = ActionConfig(
        enabled=True,
        bindings={"PEACE": "key:space"},
    )
    ctrl.update_config(new_cfg)
    status = ctrl.process([_dummy_hand()], peace, now=1.0)
    assert status == "KEY:SPACE"
    assert ("key", "space") in backend.events
