"""Tkinter desktop GUI for PalmRig with configurable local & scrcpy camera sources."""

from __future__ import annotations

import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from .actions import AVAILABLE_ACTIONS, DEFAULT_BINDINGS, GESTURE_KEYS, ActionConfig, ActionController
from .camera import CameraSource, LocalCamera, ScrcpyCamera, list_scrcpy_cameras
from .config import AppConfig, ScrcpyConfig, load_config, save_config
from .gestures import GestureClassifier, GestureDebouncer
from .hud import HUDRenderer
from .paths import app_dir
from .rig_renderer import RigRenderer
from .tracker import HandTracker

BG_DARK = "#111318"
BG_PANEL = "#181C24"
BG_INPUT = "#222733"
FG_TEXT = "#E8ECF2"
FG_MUTED = "#98A2B3"
ACCENT_GOLD = "#FFC800"
ACCENT_DARK = "#111318"
STATUS_OK = "#3CCB7F"
STATUS_ERR = "#F97066"


class PalmRigGUI(tk.Tk):
    """Desktop GUI for live hand tracking and scrcpy configuration."""

    def __init__(self) -> None:
        super().__init__()
        self.title("PalmRig — Hand Tracker & Anatomical Rig HUD")
        self.geometry("1160x720")
        self.minsize(960, 620)
        self.configure(bg=BG_DARK)

        self._cfg = load_config()
        self._running = False
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._photo_ref: ImageTk.PhotoImage | None = None
        self._latest_bgr: np.ndarray | None = None
        self._frame_lock = threading.Lock()
        self._active_controller: ActionController | None = None

        self._init_styles()
        self._init_vars()
        self._build_layout()
        self._toggle_source_fields()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _init_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG_PANEL)
        style.configure("Dark.TFrame", background=BG_DARK)
        style.configure("TLabel", background=BG_PANEL, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("Header.TLabel", background=BG_PANEL, foreground=ACCENT_GOLD, font=("Segoe UI", 10, "bold"))
        style.configure("Muted.TLabel", background=BG_PANEL, foreground=FG_MUTED, font=("Segoe UI", 8))
        style.configure("TRadiobutton", background=BG_PANEL, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("TCheckbutton", background=BG_PANEL, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure(
            "TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=FG_TEXT,
        )

    def _init_vars(self) -> None:
        self.var_source = tk.StringVar(value=self._cfg.source_mode)
        self.var_local_cam = tk.IntVar(value=self._cfg.local_camera_index)
        self.var_mirror = tk.BooleanVar(value=self._cfg.mirror)
        self.var_show_rig = tk.BooleanVar(value=self._cfg.show_rig)
        self.var_show_hud = tk.BooleanVar(value=self._cfg.show_hud)
        self.var_arm_control = tk.BooleanVar(value=self._cfg.actions.enabled)
        self.var_max_hands = tk.IntVar(value=self._cfg.max_hands)

        self.var_scrcpy_path = tk.StringVar(value=self._cfg.scrcpy.scrcpy_path)
        self.var_scrcpy_facing = tk.StringVar(value=self._cfg.scrcpy.camera_facing)
        self.var_scrcpy_id = tk.StringVar(value=self._cfg.scrcpy.camera_id or "")
        self.var_scrcpy_size = tk.StringVar(value=self._cfg.scrcpy.camera_size or "auto")
        self.var_scrcpy_fps = tk.IntVar(value=self._cfg.scrcpy.camera_fps)
        self.var_scrcpy_extra = tk.StringVar(value=self._cfg.scrcpy.extra_args)

        self.var_status = tk.StringVar(value="Idle — choose a camera source and click Start Tracking.")
        self.var_metrics = tk.StringVar(value="FPS: 0.0  |  Hands: 0")

    def _build_layout(self) -> None:
        container = tk.Frame(self, bg=BG_DARK)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 4))

        # Left: Video preview
        preview_frame = tk.Frame(container, bg=BG_DARK, highlightbackground="#2A303E", highlightthickness=1)
        preview_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        self.canvas_label = tk.Label(
            preview_frame,
            bg=BG_DARK,
            fg=FG_MUTED,
            text="PalmRig Preview\n\nSelect Local Webcam or Android (scrcpy)\nand press Start Tracking.",
            font=("Segoe UI", 12),
        )
        self.canvas_label.pack(fill=tk.BOTH, expand=True)

        # Right: Controls sidebar
        sidebar = tk.Frame(container, bg=BG_PANEL, width=340, padx=14, pady=12)
        sidebar.pack(side=tk.RIGHT, fill=tk.Y)
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="CAMERA SOURCE", style="Header.TLabel").pack(anchor="w")
        src_row = ttk.Frame(sidebar)
        src_row.pack(fill=tk.X, pady=(4, 10))
        ttk.Radiobutton(
            src_row,
            text="Local Webcam",
            variable=self.var_source,
            value="local",
            command=self._toggle_source_fields,
        ).pack(side=tk.LEFT, padx=(0, 14))
        ttk.Radiobutton(
            src_row,
            text="Android (scrcpy)",
            variable=self.var_source,
            value="scrcpy",
            command=self._toggle_source_fields,
        ).pack(side=tk.LEFT)

        # Local Webcam section
        self.local_frame = ttk.Frame(sidebar)
        self.local_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(self.local_frame, text="Local Camera Index:").pack(side=tk.LEFT)
        tk.Spinbox(
            self.local_frame,
            from_=0,
            to=9,
            width=5,
            textvariable=self.var_local_cam,
            bg=BG_INPUT,
            fg=FG_TEXT,
            buttonbackground=BG_INPUT,
            relief=tk.FLAT,
        ).pack(side=tk.RIGHT)

        # scrcpy Configuration section
        ttk.Label(sidebar, text="SCRCPY CONFIGURATION", style="Header.TLabel").pack(anchor="w", pady=(4, 4))
        self.scrcpy_frame = ttk.Frame(sidebar)
        self.scrcpy_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(self.scrcpy_frame, text="scrcpy.exe Path:", style="Muted.TLabel").pack(anchor="w")
        path_row = ttk.Frame(self.scrcpy_frame)
        path_row.pack(fill=tk.X, pady=(2, 6))
        self.ent_scrcpy_path = tk.Entry(
            path_row, textvariable=self.var_scrcpy_path, bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        )
        self.ent_scrcpy_path.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)
        self.btn_browse = tk.Button(
            path_row, text="...", width=3, command=self._browse_scrcpy, bg="#2A303E", fg=FG_TEXT, relief=tk.FLAT
        )
        self.btn_browse.pack(side=tk.RIGHT, padx=(4, 0))

        grid = ttk.Frame(self.scrcpy_frame)
        grid.pack(fill=tk.X, pady=2)
        grid.columnconfigure(1, weight=1)

        ttk.Label(grid, text="Facing:").grid(row=0, column=0, sticky="w", pady=3)
        self.cmb_facing = ttk.Combobox(
            grid, textvariable=self.var_scrcpy_facing, values=("front", "back", "external"), state="readonly"
        )
        self.cmb_facing.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=3)

        ttk.Label(grid, text="Camera ID:").grid(row=1, column=0, sticky="w", pady=3)
        self.ent_cam_id = tk.Entry(
            grid, textvariable=self.var_scrcpy_id, bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        )
        self.ent_cam_id.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=3, ipady=2)

        ttk.Label(grid, text="Resolution:").grid(row=2, column=0, sticky="w", pady=3)
        self.cmb_size = ttk.Combobox(
            grid, textvariable=self.var_scrcpy_size, values=("auto", "1280x720", "1920x1080", "640x480")
        )
        self.cmb_size.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=3)

        ttk.Label(grid, text="FPS:").grid(row=3, column=0, sticky="w", pady=3)
        self.cmb_fps = ttk.Combobox(grid, textvariable=self.var_scrcpy_fps, values=(30, 24, 15, 60))
        self.cmb_fps.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=3)

        ttk.Label(grid, text="Extra Args:").grid(row=4, column=0, sticky="w", pady=3)
        self.ent_extra = tk.Entry(
            grid, textvariable=self.var_scrcpy_extra, bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        )
        self.ent_extra.grid(row=4, column=1, sticky="ew", padx=(8, 0), pady=3, ipady=2)

        self.btn_detect = tk.Button(
            self.scrcpy_frame,
            text="Detect Android Cameras",
            command=self._detect_scrcpy_cameras,
            bg="#2A303E",
            fg=FG_TEXT,
            relief=tk.FLAT,
            pady=4,
        )
        self.btn_detect.pack(fill=tk.X, pady=(6, 4))

        self.txt_detect = tk.Text(
            self.scrcpy_frame,
            height=4,
            bg=BG_DARK,
            fg=FG_MUTED,
            font=("Consolas", 8),
            relief=tk.FLAT,
            wrap=tk.WORD,
        )
        self.txt_detect.pack(fill=tk.X)
        self.txt_detect.insert("1.0", "Click 'Detect Android Cameras' to inspect connected devices.")
        self.txt_detect.configure(state=tk.DISABLED)

        # Tracking & Display section
        ttk.Label(sidebar, text="TRACKING & DISPLAY", style="Header.TLabel").pack(anchor="w", pady=(8, 4))
        ttk.Checkbutton(sidebar, text="Mirror Video", variable=self.var_mirror).pack(anchor="w", pady=2)
        ttk.Checkbutton(sidebar, text="Show Golden Wireframe Rig", variable=self.var_show_rig).pack(anchor="w", pady=2)
        ttk.Checkbutton(sidebar, text="Show Gesture HUD", variable=self.var_show_hud).pack(anchor="w", pady=2)

        hands_row = ttk.Frame(sidebar)
        hands_row.pack(fill=tk.X, pady=(4, 6))
        ttk.Label(hands_row, text="Max Hands:").pack(side=tk.LEFT)
        ttk.Radiobutton(hands_row, text="1", variable=self.var_max_hands, value=1).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Radiobutton(hands_row, text="2", variable=self.var_max_hands, value=2).pack(side=tk.RIGHT)

        # OS Control (Phase 3 & 5)
        ttk.Label(sidebar, text="OS CONTROL (PHASE 3)", style="Header.TLabel").pack(anchor="w", pady=(6, 2))
        ttk.Checkbutton(
            sidebar,
            text="Arm Desktop Control (Mouse / Scroll / Keys)",
            variable=self.var_arm_control,
        ).pack(anchor="w", pady=2)
        self.var_binding_summary = tk.StringVar(value=self._format_binding_summary())
        ttk.Label(
            sidebar,
            textvariable=self.var_binding_summary,
            style="Muted.TLabel",
            wraplength=305,
        ).pack(anchor="w", pady=(0, 4))
        tk.Button(
            sidebar,
            text="Edit Bindings & Sensitivity...",
            command=self._open_binding_editor,
            bg="#2A303E",
            fg=FG_TEXT,
            relief=tk.FLAT,
            pady=4,
        ).pack(fill=tk.X, pady=(0, 8))

        # Action Buttons
        self.btn_start = tk.Button(
            sidebar,
            text="Start Tracking",
            command=self._toggle_tracking,
            bg=ACCENT_GOLD,
            fg=ACCENT_DARK,
            font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT,
            pady=8,
        )
        self.btn_start.pack(fill=tk.X, pady=(4, 6))

        btn_row = ttk.Frame(sidebar)
        btn_row.pack(fill=tk.X)
        tk.Button(
            btn_row, text="Snapshot", command=self._save_snapshot, bg="#2A303E", fg=FG_TEXT, relief=tk.FLAT, pady=5
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        tk.Button(
            btn_row, text="Save Config", command=self._save_current_config, bg="#2A303E", fg=FG_TEXT, relief=tk.FLAT, pady=5
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

        # Bottom Status Bar
        status_bar = tk.Frame(self, bg=BG_PANEL, padx=12, pady=6)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        self.lbl_status = tk.Label(status_bar, textvariable=self.var_status, bg=BG_PANEL, fg=FG_MUTED, font=("Segoe UI", 9))
        self.lbl_status.pack(side=tk.LEFT)
        tk.Label(status_bar, textvariable=self.var_metrics, bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(
            side=tk.RIGHT
        )

    def _toggle_source_fields(self) -> None:
        is_scrcpy = self.var_source.get() == "scrcpy"
        scrcpy_state = tk.NORMAL if is_scrcpy else tk.DISABLED
        for widget in (self.ent_scrcpy_path, self.btn_browse, self.ent_cam_id, self.ent_extra, self.btn_detect):
            widget.configure(state=scrcpy_state)
        for combo in (self.cmb_facing, self.cmb_size, self.cmb_fps):
            combo.configure(state="readonly" if (is_scrcpy and combo is self.cmb_facing) else scrcpy_state)

    def _browse_scrcpy(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select scrcpy.exe",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
        )
        if chosen:
            self.var_scrcpy_path.set(chosen)

    def _set_detect_text(self, text: str) -> None:
        self.txt_detect.configure(state=tk.NORMAL)
        self.txt_detect.delete("1.0", tk.END)
        self.txt_detect.insert("1.0", text)
        self.txt_detect.configure(state=tk.DISABLED)

    def _detect_scrcpy_cameras(self) -> None:
        path = Path(self.var_scrcpy_path.get().strip())
        self.btn_detect.configure(state=tk.DISABLED)
        self._set_detect_text("Querying connected Android device...")

        def worker() -> None:
            ok, output = list_scrcpy_cameras(path)
            lines = [
                ln.strip()
                for ln in output.splitlines()
                if any(tok in ln for tok in ("--camera-id", "Device:", "ERROR:", "scrcpy executable"))
            ]
            summary = "\n".join(lines) if lines else output or ("No output" if ok else "Failed")
            self.after(0, lambda: self._on_detect_done(summary))

        threading.Thread(target=worker, daemon=True).start()

    def _on_detect_done(self, summary: str) -> None:
        self._set_detect_text(summary)
        if self.var_source.get() == "scrcpy":
            self.btn_detect.configure(state=tk.NORMAL)

    def _current_config(self) -> AppConfig:
        size_val = self.var_scrcpy_size.get().strip()
        cam_id_val = self.var_scrcpy_id.get().strip()
        return AppConfig(
            source_mode=self.var_source.get(),  # type: ignore[arg-type]
            local_camera_index=int(self.var_local_cam.get()),
            mirror=bool(self.var_mirror.get()),
            max_hands=int(self.var_max_hands.get()),
            show_rig=bool(self.var_show_rig.get()),
            show_hud=bool(self.var_show_hud.get()),
            scrcpy=ScrcpyConfig(
                scrcpy_path=self.var_scrcpy_path.get().strip(),
                camera_facing=self.var_scrcpy_facing.get(),  # type: ignore[arg-type]
                camera_id=cam_id_val or None,
                camera_size=None if size_val in ("", "auto") else size_val,
                camera_fps=int(self.var_scrcpy_fps.get()),
                extra_args=self.var_scrcpy_extra.get().strip(),
            ),
            actions=ActionConfig(
                enabled=bool(self.var_arm_control.get()),
                cursor_smoothing=self._cfg.actions.cursor_smoothing,
                active_margin=self._cfg.actions.active_margin,
                scroll_speed=self._cfg.actions.scroll_speed,
                action_cooldown_s=self._cfg.actions.action_cooldown_s,
                bindings=dict(self._cfg.actions.bindings),
            ),
        )

    def _format_binding_summary(self) -> str:
        b = self._cfg.actions.bindings
        return " | ".join(
            f"{g}: {b.get(g, 'neutral')}" for g in ("POINT", "PINCH", "PEACE", "OK")
        )

    def _open_binding_editor(self) -> None:
        BindingEditorDialog(self, self._cfg.actions, on_apply=self._apply_action_config)

    def _apply_action_config(self, new_actions: ActionConfig) -> None:
        new_actions.enabled = bool(self.var_arm_control.get())
        self._cfg.actions = new_actions
        self.var_binding_summary.set(self._format_binding_summary())
        if self._active_controller is not None:
            self._active_controller.update_config(new_actions)
        save_config(self._current_config())
        self._set_status("Updated gesture bindings & sensitivity.", ok=True)

    def _save_current_config(self) -> None:
        cfg = self._current_config()
        saved = save_config(cfg)
        self._set_status(f"Saved configuration to {saved.name}", ok=True)

    def _set_status(self, message: str, *, ok: bool | None = None) -> None:
        self.var_status.set(message)
        color = FG_MUTED if ok is None else (STATUS_OK if ok else STATUS_ERR)
        self.lbl_status.configure(fg=color)

    def _toggle_tracking(self) -> None:
        if self._running:
            self._stop_tracking()
        else:
            self._start_tracking()

    def _start_tracking(self) -> None:
        cfg = self._current_config()
        save_config(cfg)
        self._running = True
        self._stop_event.clear()
        self.btn_start.configure(text="Stop Tracking", bg=STATUS_ERR, fg="#FFFFFF")
        self._set_status("Connecting to camera...", ok=None)

        self._worker = threading.Thread(target=self._tracking_loop, args=(cfg,), daemon=True)
        self._worker.start()

    def _stop_tracking(self) -> None:
        self._running = False
        self._stop_event.set()
        self.btn_start.configure(text="Start Tracking", bg=ACCENT_GOLD, fg=ACCENT_DARK)
        self._set_status("Stopped.", ok=None)

    def _tracking_loop(self, cfg: AppConfig) -> None:
        source: CameraSource | None = None
        try:
            if cfg.source_mode == "scrcpy":
                source = ScrcpyCamera(
                    scrcpy_path=Path(cfg.scrcpy.scrcpy_path),
                    camera_facing=cfg.scrcpy.camera_facing,
                    camera_id=cfg.scrcpy.camera_id,
                    camera_size=cfg.scrcpy.camera_size,
                    camera_fps=cfg.scrcpy.camera_fps,
                    extra_args=cfg.scrcpy.extra_args,
                )
                label = f"scrcpy ({cfg.scrcpy.camera_id or cfg.scrcpy.camera_facing})"
            else:
                source = LocalCamera(cfg.local_camera_index)
                label = f"Local Webcam #{cfg.local_camera_index}"

            self.after(0, lambda: self._set_status(f"Streaming from {label}", ok=True))
            renderer = RigRenderer()
            classifier = GestureClassifier()
            debouncer = GestureDebouncer(min_frames=4)
            hud = HUDRenderer()
            controller = ActionController(config=cfg.actions)
            self._active_controller = controller
            prev_time = time.perf_counter()

            try:
                with HandTracker(running_mode="VIDEO", max_num_hands=cfg.max_hands) as tracker:
                    while not self._stop_event.is_set():
                        ok, frame = source.read()
                        if not ok or frame is None:
                            time.sleep(0.01)
                            continue

                        is_mirrored = bool(self.var_mirror.get())
                        if is_mirrored:
                            frame = cv2.flip(frame, 1)

                        hands = tracker.detect(
                            frame,
                            timestamp_ms=int(time.perf_counter() * 1000),
                            mirrored=is_mirrored,
                        )
                        gestures = [
                            debouncer.update(h.handedness, classifier.classify(h))
                            for h in hands
                        ]
                        debouncer.prune({h.handedness for h in hands})

                        controller.set_armed(bool(self.var_arm_control.get()))
                        action_status = controller.process(hands, gestures)

                        rendered = renderer.draw(frame, hands) if self.var_show_rig.get() else frame
                        if self.var_show_hud.get():
                            rendered = hud.draw(rendered, hands, gestures, action_status=action_status)

                        with self._frame_lock:
                            self._latest_bgr = rendered.copy()

                        now = time.perf_counter()
                        fps = 1.0 / max(1e-6, now - prev_time)
                        prev_time = now

                        rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
                        pil_img = Image.fromarray(rgb)
                        hand_summary = (
                            ", ".join(f"{h.handedness}: {g.name}" for h, g in zip(hands, gestures))
                            or "None"
                        )
                        if controller.armed:
                            hand_summary = f"{hand_summary} | OS: {action_status}"
                        self.after(0, lambda img=pil_img, f=fps, n=len(hands), hs=hand_summary: self._update_frame(img, f, n, hs))
            finally:
                self._active_controller = None
                controller.release_all()
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc).splitlines()[0] if str(exc) else "Unknown camera error"
            self.after(0, lambda m=err_msg: self._on_worker_error(m))
        finally:
            if source is not None:
                source.release()

    def _on_worker_error(self, message: str) -> None:
        self._stop_tracking()
        self._set_status(f"Error: {message}", ok=False)

    def _update_frame(self, pil_img: Image.Image, fps: float, hand_count: int, hand_summary: str) -> None:
        if not self._running:
            return
        w = max(320, self.canvas_label.winfo_width())
        h = max(240, self.canvas_label.winfo_height())
        img_copy = pil_img.copy()
        img_copy.thumbnail((w, h), Image.Resampling.BILINEAR)
        photo = ImageTk.PhotoImage(img_copy)
        self._photo_ref = photo
        self.canvas_label.configure(image=photo, text="")
        self.var_metrics.set(f"FPS: {fps:.1f}  |  Hands: {hand_count} ({hand_summary})")

    def _save_snapshot(self) -> None:
        with self._frame_lock:
            frame = None if self._latest_bgr is None else self._latest_bgr.copy()
        if frame is None:
            messagebox.showinfo("PalmRig", "No active frame to save yet.")
            return
        snap_dir = app_dir() / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        out_path = snap_dir / f"palmrig_{int(time.time())}.png"
        cv2.imwrite(str(out_path), frame)
        self._set_status(f"Saved snapshot: snapshots/{out_path.name}", ok=True)

    def _on_close(self) -> None:
        self._stop_tracking()
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=1.5)
        self.destroy()


class BindingEditorDialog(tk.Toplevel):
    """Modal dialog for editing gesture-to-OS bindings and cursor sensitivity."""

    def __init__(
        self,
        parent: tk.Misc,
        current: ActionConfig,
        *,
        on_apply: object,
    ) -> None:
        super().__init__(parent)
        self.title("Gesture Bindings & Sensitivity")
        self.geometry("460x560")
        self.resizable(False, False)
        self.configure(bg=BG_PANEL)
        self.transient(parent)
        self.grab_set()

        self._on_apply = on_apply
        self._binding_vars: dict[str, tk.StringVar] = {}
        self.var_smooth = tk.DoubleVar(value=current.cursor_smoothing)
        self.var_margin = tk.DoubleVar(value=current.active_margin)
        self.var_scroll = tk.IntVar(value=current.scroll_speed)
        self.var_cooldown = tk.DoubleVar(value=current.action_cooldown_s)

        body = tk.Frame(self, bg=BG_PANEL, padx=16, pady=14)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(body, text="GESTURE BINDINGS", style="Header.TLabel").pack(anchor="w", pady=(0, 6))
        grid = ttk.Frame(body)
        grid.pack(fill=tk.X, pady=(0, 12))
        grid.columnconfigure(1, weight=1)

        for row_idx, gesture_name in enumerate(GESTURE_KEYS):
            ttk.Label(grid, text=gesture_name).grid(row=row_idx, column=0, sticky="w", pady=4)
            var = tk.StringVar(value=current.bindings.get(gesture_name, "neutral"))
            self._binding_vars[gesture_name] = var
            cmb = ttk.Combobox(grid, textvariable=var, values=AVAILABLE_ACTIONS)
            cmb.grid(row=row_idx, column=1, sticky="ew", padx=(12, 0), pady=4)

        ttk.Label(body, text="SENSITIVITY & DEADZONE", style="Header.TLabel").pack(anchor="w", pady=(4, 6))
        self._add_slider(body, "Cursor Smoothing (EMA)", self.var_smooth, 0.05, 1.00, 0.05)
        self._add_slider(body, "Active Margin (Edge Deadzone)", self.var_margin, 0.00, 0.35, 0.05)
        self._add_slider(body, "Scroll Speed", self.var_scroll, 1, 10, 1)
        self._add_slider(body, "Action Cooldown (s)", self.var_cooldown, 0.10, 1.50, 0.05)

        btn_row = tk.Frame(body, bg=BG_PANEL)
        btn_row.pack(fill=tk.X, pady=(14, 0))
        tk.Button(
            btn_row, text="Reset Defaults", command=self._reset_defaults, bg="#2A303E", fg=FG_TEXT, relief=tk.FLAT, pady=6
        ).pack(side=tk.LEFT)
        tk.Button(
            btn_row,
            text="Apply & Save",
            command=self._apply,
            bg=ACCENT_GOLD,
            fg=ACCENT_DARK,
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=14,
            pady=6,
        ).pack(side=tk.RIGHT)
        tk.Button(
            btn_row, text="Cancel", command=self.destroy, bg="#2A303E", fg=FG_TEXT, relief=tk.FLAT, padx=12, pady=6
        ).pack(side=tk.RIGHT, padx=(0, 8))

    def _add_slider(
        self,
        parent: tk.Frame,
        label: str,
        var: tk.Variable,
        from_: float,
        to: float,
        resolution: float,
    ) -> None:
        row = tk.Frame(parent, bg=BG_PANEL)
        row.pack(fill=tk.X, pady=3)
        ttk.Label(row, text=label).pack(side=tk.LEFT)
        tk.Scale(
            row,
            variable=var,
            from_=from_,
            to=to,
            resolution=resolution,
            orient=tk.HORIZONTAL,
            length=180,
            bg=BG_PANEL,
            fg=ACCENT_GOLD,
            troughcolor=BG_INPUT,
            highlightthickness=0,
            bd=0,
        ).pack(side=tk.RIGHT)

    def _reset_defaults(self) -> None:
        for gesture_name, var in self._binding_vars.items():
            var.set(DEFAULT_BINDINGS.get(gesture_name, "neutral"))
        self.var_smooth.set(0.35)
        self.var_margin.set(0.15)
        self.var_scroll.set(3)
        self.var_cooldown.set(0.55)

    def _apply(self) -> None:
        bindings = {g: v.get().strip() or "neutral" for g, v in self._binding_vars.items()}
        new_cfg = ActionConfig(
            cursor_smoothing=float(self.var_smooth.get()),
            active_margin=float(self.var_margin.get()),
            scroll_speed=int(self.var_scroll.get()),
            action_cooldown_s=float(self.var_cooldown.get()),
            bindings=bindings,
        )
        self._on_apply(new_cfg)  # type: ignore[operator]
        self.destroy()


def launch_gui() -> int:
    app = PalmRigGUI()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_gui())
