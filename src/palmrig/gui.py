"""Minimal, responsive floating-HUD Tkinter GUI for PalmRig."""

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
from .paths import app_dir, bundle_dir
from .rig_renderer import RigRenderer
from .tracker import HandTracker
from .xray_portal import XRayPortalRenderer

BG_DARK = "#0E1015"
BG_GLASS = "#161A23"
BG_ELEVATED = "#202634"
BORDER_SUBTLE = "#2B3242"
FG_TEXT = "#F0F3F8"
FG_MUTED = "#94A0B4"
ACCENT_GOLD = "#FFC800"
ACCENT_DARK = "#111318"
STATUS_OK = "#3CCB7F"
STATUS_ERR = "#F97066"


class PalmRigGUI(tk.Tk):
    """Minimal, responsive desktop GUI with full-bleed canvas and collapsible drawer."""

    def __init__(self) -> None:
        super().__init__()
        self.title("PalmRiG — Hand Tracker & Holographic Rig HUD")
        self.geometry("1220x740")
        self.minsize(820, 560)
        self.configure(bg=BG_DARK)
        ico_path = bundle_dir() / "brand-assets" / "palmrig.ico"
        if ico_path.exists():
            try:
                self.iconbitmap(str(ico_path))
            except Exception:  # noqa: BLE001
                pass

        self._cfg = load_config()
        self._running = False
        self._drawer_open = True
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._photo_ref: ImageTk.PhotoImage | None = None
        self._latest_bgr: np.ndarray | None = None
        self._frame_lock = threading.Lock()
        self._active_controller: ActionController | None = None

        self._init_styles()
        self._init_vars()
        self._build_layout()
        self._refresh_source_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _init_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Glass.TFrame", background=BG_GLASS)
        style.configure("TLabel", background=BG_GLASS, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("Header.TLabel", background=BG_GLASS, foreground=ACCENT_GOLD, font=("Segoe UI", 9, "bold"))
        style.configure("Muted.TLabel", background=BG_GLASS, foreground=FG_MUTED, font=("Segoe UI", 8))
        style.configure("TCheckbutton", background=BG_GLASS, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("TRadiobutton", background=BG_GLASS, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure(
            "TCombobox",
            fieldbackground=BG_ELEVATED,
            background=BG_ELEVATED,
            foreground=FG_TEXT,
        )

    def _init_vars(self) -> None:
        self.var_source = tk.StringVar(value=self._cfg.source_mode)
        self.var_local_cam = tk.IntVar(value=self._cfg.local_camera_index)
        self.var_mirror = tk.BooleanVar(value=self._cfg.mirror)
        self.var_show_rig = tk.BooleanVar(value=self._cfg.show_rig)
        self.var_show_hud = tk.BooleanVar(value=self._cfg.show_hud)
        self.var_arm_control = tk.BooleanVar(value=self._cfg.actions.enabled)
        self.var_xray = tk.BooleanVar(value=self._cfg.xray_enabled)
        self.var_xray_filter = tk.StringVar(value=self._cfg.xray_filter)
        self.var_xray_shape = tk.StringVar(value=self._cfg.xray_shape)
        self.var_max_hands = tk.IntVar(value=self._cfg.max_hands)

        self.var_scrcpy_path = tk.StringVar(value=self._cfg.scrcpy.scrcpy_path)
        self.var_scrcpy_facing = tk.StringVar(value=self._cfg.scrcpy.camera_facing)
        self.var_scrcpy_id = tk.StringVar(value=self._cfg.scrcpy.camera_id or "")
        self.var_scrcpy_size = tk.StringVar(value=self._cfg.scrcpy.camera_size or "auto")
        self.var_scrcpy_fps = tk.IntVar(value=self._cfg.scrcpy.camera_fps)
        self.var_scrcpy_extra = tk.StringVar(value=self._cfg.scrcpy.extra_args)

        self.var_pill_meta = tk.StringVar(value="Idle  ·  0.0 FPS")
        self.var_pill_os = tk.StringVar(value="OS: ARMED" if self._cfg.actions.enabled else "OS: DISARMED")
        self.var_detect_msg = tk.StringVar(value="Ready to detect Android cameras.")
        self.var_binding_summary = tk.StringVar(value=self._format_binding_summary())

    def _build_layout(self) -> None:
        # 1. Full-bleed responsive camera viewport
        self.canvas_label = tk.Label(
            self,
            bg=BG_DARK,
            fg=FG_MUTED,
            text="PalmRiG\n\nClick Start below to begin tracking",
            font=("Segoe UI", 13),
        )
        self.canvas_label.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)

        # 2. Top-left floating status pill
        self.top_pill = tk.Frame(
            self,
            bg=BG_GLASS,
            highlightbackground=ACCENT_GOLD,
            highlightthickness=1,
            padx=14,
            pady=7,
        )
        self.top_pill.place(x=16, y=16, anchor="nw")

        tk.Label(self.top_pill, text="●", bg=BG_GLASS, fg=ACCENT_GOLD, font=("Segoe UI", 10)).pack(side=tk.LEFT)
        tk.Label(self.top_pill, text=" PalmRiG", bg=BG_GLASS, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(
            side=tk.LEFT, padx=(2, 10)
        )
        self.lbl_meta = tk.Label(self.top_pill, textvariable=self.var_pill_meta, bg=BG_GLASS, fg=FG_MUTED, font=("Segoe UI", 9))
        self.lbl_meta.pack(side=tk.LEFT, padx=(0, 10))
        self.lbl_os = tk.Label(
            self.top_pill,
            textvariable=self.var_pill_os,
            bg=BG_GLASS,
            fg=STATUS_OK if self.var_arm_control.get() else FG_MUTED,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_os.pack(side=tk.LEFT)

        # 3. Bottom-center compact floating control dock
        self.dock = tk.Frame(
            self,
            bg=BG_GLASS,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=8,
            pady=6,
        )
        self.dock.place(relx=0.5, rely=1.0, y=-18, anchor="s")

        self.btn_dock_source = tk.Button(
            self.dock,
            text="Source: Webcam",
            command=self._cycle_source,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            activebackground="#2B3242",
            activeforeground=FG_TEXT,
            font=("Segoe UI", 9),
            relief=tk.FLAT,
            padx=12,
            pady=6,
            cursor="hand2",
        )
        self.btn_dock_source.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_start = tk.Button(
            self.dock,
            text="Start",
            command=self._toggle_tracking,
            bg=ACCENT_GOLD,
            fg=ACCENT_DARK,
            activebackground="#FFD633",
            activeforeground=ACCENT_DARK,
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=18,
            pady=6,
            cursor="hand2",
        )
        self.btn_start.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_dock_arm = tk.Button(
            self.dock,
            text="Arm OS",
            command=self._toggle_arm_from_dock,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            activebackground="#2B3242",
            activeforeground=FG_TEXT,
            font=("Segoe UI", 9),
            relief=tk.FLAT,
            padx=12,
            pady=6,
            cursor="hand2",
        )
        self.btn_dock_arm.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_dock_xray = tk.Button(
            self.dock,
            text="X-Ray",
            command=self._toggle_xray_from_dock,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            activebackground="#2B3242",
            activeforeground=FG_TEXT,
            font=("Segoe UI", 9),
            relief=tk.FLAT,
            padx=12,
            pady=6,
            cursor="hand2",
        )
        self.btn_dock_xray.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            self.dock,
            text="Bindings",
            command=self._open_binding_editor,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            activebackground="#2B3242",
            activeforeground=FG_TEXT,
            font=("Segoe UI", 9),
            relief=tk.FLAT,
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side=tk.LEFT)

        # 4. Top-right collapsed pill (shown when drawer is collapsed)
        self.collapsed_btn = tk.Button(
            self,
            text="Controls <",
            command=self._toggle_drawer,
            bg=BG_GLASS,
            fg=ACCENT_GOLD,
            activebackground=BG_ELEVATED,
            activeforeground=ACCENT_GOLD,
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=6,
            cursor="hand2",
        )

        # 5. Right collapsible floating drawer
        self.drawer = tk.Frame(
            self,
            bg=BG_GLASS,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            width=308,
            padx=14,
            pady=12,
        )
        self.drawer.place(relx=1.0, rely=0.0, x=-16, y=16, anchor="ne")
        self._build_drawer_contents()

    def _build_drawer_contents(self) -> None:
        header = tk.Frame(self.drawer, bg=BG_GLASS)
        header.pack(fill=tk.X, pady=(0, 10))
        tk.Label(header, text="CONTROLS", bg=BG_GLASS, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        tk.Button(
            header,
            text=">",
            command=self._toggle_drawer,
            bg=BG_ELEVATED,
            fg=FG_MUTED,
            relief=tk.FLAT,
            width=3,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        # Segmented Source Selector
        ttk.Label(self.drawer, text="Camera Source", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        seg = tk.Frame(self.drawer, bg=BG_ELEVATED, padx=3, pady=3)
        seg.pack(fill=tk.X, pady=(0, 10))
        self.btn_seg_local = tk.Button(
            seg,
            text="Webcam",
            command=lambda: self._set_source("local"),
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            pady=4,
            cursor="hand2",
        )
        self.btn_seg_local.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_seg_scrcpy = tk.Button(
            seg,
            text="scrcpy",
            command=lambda: self._set_source("scrcpy"),
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            pady=4,
            cursor="hand2",
        )
        self.btn_seg_scrcpy.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # Source-specific compact settings container
        self.source_opts = ttk.Frame(self.drawer, style="Glass.TFrame")
        self.source_opts.pack(fill=tk.X, pady=(0, 8))

        self.local_opts = ttk.Frame(self.source_opts, style="Glass.TFrame")
        ttk.Label(self.local_opts, text="Camera Index:").pack(side=tk.LEFT)
        tk.Spinbox(
            self.local_opts,
            from_=0,
            to=9,
            width=5,
            textvariable=self.var_local_cam,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            buttonbackground=BG_ELEVATED,
            relief=tk.FLAT,
        ).pack(side=tk.RIGHT)

        self.scrcpy_opts = ttk.Frame(self.source_opts, style="Glass.TFrame")
        grid = ttk.Frame(self.scrcpy_opts, style="Glass.TFrame")
        grid.pack(fill=tk.X)
        grid.columnconfigure(1, weight=1)

        ttk.Label(grid, text="Facing:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Combobox(
            grid, textvariable=self.var_scrcpy_facing, values=("front", "back", "external"), state="readonly"
        ).grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=2)

        ttk.Label(grid, text="Size / FPS:").grid(row=1, column=0, sticky="w", pady=2)
        sf_row = ttk.Frame(grid, style="Glass.TFrame")
        sf_row.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=2)
        ttk.Combobox(sf_row, textvariable=self.var_scrcpy_size, values=("auto", "1280x720", "1920x1080", "640x480"), width=10).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        ttk.Combobox(sf_row, textvariable=self.var_scrcpy_fps, values=(30, 24, 15, 60), width=4).pack(
            side=tk.RIGHT, padx=(4, 0)
        )

        ttk.Label(grid, text="Cam ID:").grid(row=2, column=0, sticky="w", pady=2)
        tk.Entry(
            grid, textvariable=self.var_scrcpy_id, bg=BG_ELEVATED, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        ).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=2, ipady=2)

        ttk.Label(grid, text="scrcpy:").grid(row=3, column=0, sticky="w", pady=2)
        path_row = ttk.Frame(grid, style="Glass.TFrame")
        path_row.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=2)
        tk.Entry(
            path_row, textvariable=self.var_scrcpy_path, bg=BG_ELEVATED, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=2)
        tk.Button(
            path_row, text="...", width=3, command=self._browse_scrcpy, bg=BG_ELEVATED, fg=FG_TEXT, relief=tk.FLAT
        ).pack(side=tk.RIGHT, padx=(4, 0))

        ttk.Label(grid, text="Extra:").grid(row=4, column=0, sticky="w", pady=2)
        tk.Entry(
            grid, textvariable=self.var_scrcpy_extra, bg=BG_ELEVATED, fg=FG_TEXT, insertbackground=FG_TEXT, relief=tk.FLAT
        ).grid(row=4, column=1, sticky="ew", padx=(8, 0), pady=2, ipady=2)

        self.btn_detect = tk.Button(
            self.scrcpy_opts,
            text="Detect Android Cameras",
            command=self._detect_scrcpy_cameras,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            relief=tk.FLAT,
            pady=4,
            cursor="hand2",
        )
        self.btn_detect.pack(fill=tk.X, pady=(6, 2))
        ttk.Label(self.scrcpy_opts, textvariable=self.var_detect_msg, style="Muted.TLabel", wraplength=275).pack(anchor="w")

        # Divider
        tk.Frame(self.drawer, bg=BORDER_SUBTLE, height=1).pack(fill=tk.X, pady=8)

        # Display & Tracking Toggles
        ttk.Checkbutton(self.drawer, text="Mirror Video", variable=self.var_mirror).pack(anchor="w", pady=2)
        ttk.Checkbutton(self.drawer, text="Golden Wireframe Rig", variable=self.var_show_rig).pack(anchor="w", pady=2)
        ttk.Checkbutton(self.drawer, text="Gesture HUD", variable=self.var_show_hud).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            self.drawer,
            text="Arm OS Control",
            variable=self.var_arm_control,
            command=self._sync_arm_ui,
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            self.drawer,
            text="X-Ray Portal Mode",
            variable=self.var_xray,
            command=self._sync_arm_ui,
        ).pack(anchor="w", pady=2)

        xray_row = ttk.Frame(self.drawer, style="Glass.TFrame")
        xray_row.pack(fill=tk.X, pady=(2, 4))
        ttk.Label(xray_row, text="X-Ray:").pack(side=tk.LEFT)
        ttk.Combobox(
            xray_row,
            textvariable=self.var_xray_filter,
            values=("hybrid", "thermal", "xray"),
            state="readonly",
            width=8,
        ).pack(side=tk.RIGHT)
        ttk.Combobox(
            xray_row,
            textvariable=self.var_xray_shape,
            values=("auto", "rect", "circle"),
            state="readonly",
            width=7,
        ).pack(side=tk.RIGHT, padx=(0, 4))

        hands_row = ttk.Frame(self.drawer, style="Glass.TFrame")
        hands_row.pack(fill=tk.X, pady=(4, 6))
        ttk.Label(hands_row, text="Max Hands:").pack(side=tk.LEFT)
        ttk.Radiobutton(hands_row, text="1", variable=self.var_max_hands, value=1).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Radiobutton(hands_row, text="2", variable=self.var_max_hands, value=2).pack(side=tk.RIGHT)

        ttk.Label(
            self.drawer,
            textvariable=self.var_binding_summary,
            style="Muted.TLabel",
            wraplength=275,
        ).pack(anchor="w", pady=(2, 8))

        # Drawer Footer Actions
        tk.Button(
            self.drawer,
            text="Edit Bindings & Sensitivity...",
            command=self._open_binding_editor,
            bg=BG_ELEVATED,
            fg=FG_TEXT,
            relief=tk.FLAT,
            pady=5,
            cursor="hand2",
        ).pack(fill=tk.X, pady=(0, 5))

        row_btns = ttk.Frame(self.drawer, style="Glass.TFrame")
        row_btns.pack(fill=tk.X)
        tk.Button(
            row_btns, text="Snapshot", command=self._save_snapshot, bg=BG_ELEVATED, fg=FG_MUTED, relief=tk.FLAT, pady=5
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        tk.Button(
            row_btns, text="Save Config", command=self._save_current_config, bg=BG_ELEVATED, fg=FG_MUTED, relief=tk.FLAT, pady=5
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(3, 0))

    def _toggle_drawer(self) -> None:
        self._drawer_open = not self._drawer_open
        if self._drawer_open:
            self.collapsed_btn.place_forget()
            self.drawer.place(relx=1.0, rely=0.0, x=-16, y=16, anchor="ne")
        else:
            self.drawer.place_forget()
            self.collapsed_btn.place(relx=1.0, rely=0.0, x=-16, y=16, anchor="ne")

    def _set_source(self, mode: str) -> None:
        if self._running:
            return
        self.var_source.set(mode)
        self._refresh_source_ui()

    def _cycle_source(self) -> None:
        if self._running:
            return
        next_mode = "scrcpy" if self.var_source.get() == "local" else "local"
        self.var_source.set(next_mode)
        self._refresh_source_ui()

    def _refresh_source_ui(self) -> None:
        is_scrcpy = self.var_source.get() == "scrcpy"
        if is_scrcpy:
            self.btn_seg_scrcpy.configure(bg=ACCENT_GOLD, fg=ACCENT_DARK)
            self.btn_seg_local.configure(bg=BG_ELEVATED, fg=FG_MUTED)
            self.local_opts.pack_forget()
            self.scrcpy_opts.pack(fill=tk.X)
            self.btn_dock_source.configure(text="Source: scrcpy")
        else:
            self.btn_seg_local.configure(bg=ACCENT_GOLD, fg=ACCENT_DARK)
            self.btn_seg_scrcpy.configure(bg=BG_ELEVATED, fg=FG_MUTED)
            self.scrcpy_opts.pack_forget()
            self.local_opts.pack(fill=tk.X)
            self.btn_dock_source.configure(text="Source: Webcam")
        self._sync_arm_ui()

    def _toggle_arm_from_dock(self) -> None:
        self.var_arm_control.set(not self.var_arm_control.get())
        self._sync_arm_ui()

    def _toggle_xray_from_dock(self) -> None:
        self.var_xray.set(not self.var_xray.get())
        self._sync_arm_ui()

    def _sync_arm_ui(self) -> None:
        armed = bool(self.var_arm_control.get())
        if armed:
            self.var_pill_os.set("OS: ARMED")
            self.lbl_os.configure(fg=STATUS_OK)
            self.btn_dock_arm.configure(text="OS Armed", bg="#1C3A2C", fg=STATUS_OK)
        else:
            self.var_pill_os.set("OS: DISARMED")
            self.lbl_os.configure(fg=FG_MUTED)
            self.btn_dock_arm.configure(text="Arm OS", bg=BG_ELEVATED, fg=FG_TEXT)

        if self.var_xray.get():
            self.btn_dock_xray.configure(text="X-Ray On", bg="#163242", fg="#28DCFF")
        else:
            self.btn_dock_xray.configure(text="X-Ray", bg=BG_ELEVATED, fg=FG_TEXT)

    def _browse_scrcpy(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select scrcpy.exe",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
        )
        if chosen:
            self.var_scrcpy_path.set(chosen)

    def _detect_scrcpy_cameras(self) -> None:
        path = Path(self.var_scrcpy_path.get().strip())
        self.btn_detect.configure(state=tk.DISABLED)
        self.var_detect_msg.set("Querying connected Android device...")

        def worker() -> None:
            ok, output = list_scrcpy_cameras(path)
            lines = [
                ln.strip()
                for ln in output.splitlines()
                if any(tok in ln for tok in ("--camera-id", "Device:", "ERROR:", "scrcpy executable"))
            ]
            summary = " | ".join(lines) if lines else (output or ("No output" if ok else "Failed"))
            self.after(0, lambda: self._on_detect_done(summary))

        threading.Thread(target=worker, daemon=True).start()

    def _on_detect_done(self, summary: str) -> None:
        self.var_detect_msg.set(summary)
        self.btn_detect.configure(state=tk.NORMAL)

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
        self._set_status("Bindings updated.", ok=True)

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
            xray_enabled=bool(self.var_xray.get()),
            xray_filter=self.var_xray_filter.get(),  # type: ignore[arg-type]
            xray_shape=self.var_xray_shape.get(),  # type: ignore[arg-type]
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

    def _save_current_config(self) -> None:
        saved = save_config(self._current_config())
        self._set_status(f"Saved {saved.name}", ok=True)

    def _set_status(self, message: str, *, ok: bool | None = None) -> None:
        self.var_pill_meta.set(message)
        color = FG_MUTED if ok is None else (STATUS_OK if ok else STATUS_ERR)
        self.lbl_meta.configure(fg=color)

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
        self.btn_start.configure(text="Stop", bg=STATUS_ERR, fg="#FFFFFF")
        self._set_status("Connecting...", ok=None)

        self._worker = threading.Thread(target=self._tracking_loop, args=(cfg,), daemon=True)
        self._worker.start()

    def _stop_tracking(self) -> None:
        self._running = False
        self._stop_event.set()
        self.btn_start.configure(text="Start", bg=ACCENT_GOLD, fg=ACCENT_DARK)
        self._set_status("Idle  ·  0.0 FPS", ok=None)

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
                label = "scrcpy"
            else:
                source = LocalCamera(cfg.local_camera_index)
                label = f"cam:{cfg.local_camera_index}"

            self.after(0, lambda: self._set_status(f"{label}  ·  0.0 FPS", ok=None))
            renderer = RigRenderer()
            xray_renderer = XRayPortalRenderer()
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
                        raw_gestures = classifier.classify_frame(hands)
                        gestures = [
                            debouncer.update(h.handedness, raw_g)
                            for h, raw_g in zip(hands, raw_gestures)
                        ]
                        debouncer.prune({h.handedness for h in hands})

                        controller.set_armed(bool(self.var_arm_control.get()))
                        action_status = controller.process(hands, gestures)

                        rendered = renderer.draw(frame, hands) if self.var_show_rig.get() else frame
                        if self.var_xray.get():
                            rendered, _ = xray_renderer.draw(
                                rendered,
                                hands,
                                filter_mode=self.var_xray_filter.get(),  # type: ignore[arg-type]
                                shape_mode=self.var_xray_shape.get(),  # type: ignore[arg-type]
                            )
                        if self.var_show_hud.get():
                            rendered = hud.draw(rendered, hands, gestures)

                        with self._frame_lock:
                            self._latest_bgr = rendered.copy()

                        now = time.perf_counter()
                        fps = 1.0 / max(1e-6, now - prev_time)
                        prev_time = now

                        rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
                        pil_img = Image.fromarray(rgb)
                        self.after(0, lambda img=pil_img, f=fps, lb=label, act=action_status: self._update_frame(img, f, lb, act))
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

    def _update_frame(self, pil_img: Image.Image, fps: float, source_label: str, action_status: str) -> None:
        if not self._running:
            return
        w = max(320, self.canvas_label.winfo_width())
        h = max(240, self.canvas_label.winfo_height())
        img_copy = pil_img.copy()
        img_copy.thumbnail((w, h), Image.Resampling.BILINEAR)
        photo = ImageTk.PhotoImage(img_copy)
        self._photo_ref = photo
        self.canvas_label.configure(image=photo, text="")
        self.var_pill_meta.set(f"{source_label}  ·  {fps:.1f} FPS")
        self.lbl_meta.configure(fg=FG_MUTED)
        if self.var_arm_control.get():
            self.var_pill_os.set(f"OS: {action_status}")
            self.lbl_os.configure(fg=STATUS_OK)
        else:
            self.var_pill_os.set("OS: DISARMED")
            self.lbl_os.configure(fg=FG_MUTED)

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
        self._set_status(f"Saved {out_path.name}", ok=True)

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
        self.geometry("460x680")
        self.resizable(False, False)
        self.configure(bg=BG_GLASS)
        self.transient(parent)
        self.grab_set()

        self._on_apply = on_apply
        self._binding_vars: dict[str, tk.StringVar] = {}
        self.var_smooth = tk.DoubleVar(value=current.cursor_smoothing)
        self.var_margin = tk.DoubleVar(value=current.active_margin)
        self.var_scroll = tk.IntVar(value=current.scroll_speed)
        self.var_cooldown = tk.DoubleVar(value=current.action_cooldown_s)

        body = tk.Frame(self, bg=BG_GLASS, padx=16, pady=14)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(body, text="GESTURE BINDINGS", style="Header.TLabel").pack(anchor="w", pady=(0, 6))
        grid = ttk.Frame(body, style="Glass.TFrame")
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

        btn_row = tk.Frame(body, bg=BG_GLASS)
        btn_row.pack(fill=tk.X, pady=(14, 0))
        tk.Button(
            btn_row, text="Reset Defaults", command=self._reset_defaults, bg=BG_ELEVATED, fg=FG_TEXT, relief=tk.FLAT, pady=6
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
            btn_row, text="Cancel", command=self.destroy, bg=BG_ELEVATED, fg=FG_TEXT, relief=tk.FLAT, padx=12, pady=6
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
        row = tk.Frame(parent, bg=BG_GLASS)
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
            bg=BG_GLASS,
            fg=ACCENT_GOLD,
            troughcolor=BG_ELEVATED,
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
