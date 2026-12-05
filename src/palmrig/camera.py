"""Camera capture backends for local webcams and scrcpy Android devices."""

from __future__ import annotations

import ctypes
import msvcrt
import os
import shlex
import subprocess
import threading
import time
from pathlib import Path
from typing import Protocol

import av
import cv2
import numpy as np

from .paths import bundle_dir

DEFAULT_SCRCPY_PATH = bundle_dir() / "scrcpy_with_adb" / "scrcpy.exe"


class CameraSource(Protocol):
    """Minimal interface shared by local and scrcpy camera sources."""

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def release(self) -> None: ...


class LocalCamera:
    """OpenCV webcam capture wrapper."""

    def __init__(self, camera_index: int = 0) -> None:
        self._cap = cv2.VideoCapture(camera_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open local camera index {camera_index}")

    def read(self) -> tuple[bool, np.ndarray | None]:
        return self._cap.read()

    def release(self) -> None:
        self._cap.release()


class _PipeStream:
    """Non-seekable binary stream wrapper so PyAV does not attempt fseek on pipes."""

    def __init__(self, file_obj: object) -> None:
        self._f = file_obj

    def read(self, n: int = -1) -> bytes:
        return self._f.read(n)  # type: ignore[no-any-return, attr-defined]

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False


class ScrcpyCamera:
    """Streams an Android device's camera via scrcpy into BGR numpy frames."""

    def __init__(
        self,
        scrcpy_path: Path = DEFAULT_SCRCPY_PATH,
        *,
        camera_facing: str = "front",
        camera_id: str | None = None,
        camera_size: str | None = None,
        camera_fps: int = 30,
        extra_args: str | list[str] | None = None,
        startup_timeout_s: float = 12.0,
    ) -> None:
        if os.name != "nt":
            raise RuntimeError("ScrcpyCamera named-pipe capture is currently implemented for Windows.")
        if not scrcpy_path.exists():
            raise FileNotFoundError(f"scrcpy executable not found at '{scrcpy_path}'")

        self._pipe_name = rf"\\.\pipe\palmrig_scrcpy_{os.getpid()}_{int(time.time() * 1000)}"
        self._lock = threading.Lock()
        self._latest_frame: np.ndarray | None = None
        self._stop_event = threading.Event()
        self._error: Exception | None = None
        self._first_frame_event = threading.Event()

        k32 = ctypes.windll.kernel32
        self._h_pipe = k32.CreateNamedPipeW(
            self._pipe_name,
            0x00000001,  # PIPE_ACCESS_INBOUND
            0x00000000,  # PIPE_TYPE_BYTE | PIPE_WAIT
            1,
            65536,
            65536,
            0,
            None,
        )
        if self._h_pipe == -1:
            raise RuntimeError("Failed to create Windows named pipe for scrcpy stream.")

        cmd = [
            str(scrcpy_path),
            "--video-source=camera",
            "--no-window",
            "--no-audio",
            f"--camera-fps={camera_fps}",
            f"--record={self._pipe_name}",
            "--record-format=mkv",
        ]
        if camera_size:
            cmd.append(f"--camera-size={camera_size}")
        if camera_id is not None:
            cmd.append(f"--camera-id={camera_id}")
        else:
            cmd.append(f"--camera-facing={camera_facing}")
        if extra_args:
            parsed = shlex.split(extra_args) if isinstance(extra_args, str) else list(extra_args)
            cmd.extend(parsed)

        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

        # Poll until first frame arrives or scrcpy exits early.
        deadline = time.monotonic() + startup_timeout_s
        while not self._first_frame_event.wait(timeout=0.15):
            if self._proc.poll() is not None or time.monotonic() >= deadline:
                break

        if not self._first_frame_event.is_set() or self._error is not None:
            scrcpy_out = ""
            self.release()
            if self._proc.stdout is not None:
                try:
                    scrcpy_out = self._proc.stdout.read().decode(errors="replace").strip()
                except Exception:  # noqa: BLE001
                    pass
            detail = str(self._error) if self._error else (scrcpy_out or "Timed out waiting for scrcpy camera stream.")
            raise RuntimeError(f"scrcpy camera failed to start:\n{detail}")

    def _reader_loop(self) -> None:
        k32 = ctypes.windll.kernel32
        f_obj = None
        container = None
        try:
            connected = k32.ConnectNamedPipe(self._h_pipe, None)
            if not connected and k32.GetLastError() != 535:  # ERROR_PIPE_CONNECTED
                raise RuntimeError("Could not connect to scrcpy named pipe.")

            fd = msvcrt.open_osfhandle(self._h_pipe, os.O_RDONLY)
            f_obj = os.fdopen(fd, "rb", buffering=0)
            container = av.open(_PipeStream(f_obj), format="matroska")

            for frame in container.decode(video=0):
                if self._stop_event.is_set():
                    break
                bgr = frame.to_ndarray(format="bgr24")
                with self._lock:
                    self._latest_frame = bgr
                self._first_frame_event.set()
        except Exception as exc:  # noqa: BLE001
            if not self._stop_event.is_set():
                self._error = exc
            self._first_frame_event.set()
        finally:
            if container is not None:
                try:
                    container.close()
                except Exception:  # noqa: BLE001
                    pass
            if f_obj is not None:
                try:
                    f_obj.close()
                except Exception:  # noqa: BLE001
                    pass

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._stop_event.is_set() or (self._proc.poll() is not None and self._latest_frame is None):
            return False, None
        with self._lock:
            if self._latest_frame is None:
                return False, None
            return True, self._latest_frame.copy()

    def release(self) -> None:
        self._stop_event.set()
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._h_pipe != -1:
            try:
                ctypes.windll.kernel32.CancelIoEx(self._h_pipe, None)
                ctypes.windll.kernel32.CloseHandle(self._h_pipe)
            except Exception:  # noqa: BLE001
                pass
            self._h_pipe = -1
        if self._thread.is_alive():
            self._thread.join(timeout=1)


def list_scrcpy_cameras(scrcpy_path: Path = DEFAULT_SCRCPY_PATH, timeout_s: float = 8.0) -> tuple[bool, str]:
    """Query connected Android device cameras via `scrcpy --list-cameras`."""
    if not scrcpy_path.exists():
        return False, f"scrcpy executable not found at '{scrcpy_path}'"
    try:
        proc = subprocess.run(
            [str(scrcpy_path), "--list-cameras"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return proc.returncode == 0, output.strip()
    except subprocess.TimeoutExpired:
        return False, "Timed out running scrcpy --list-cameras."
    except Exception as exc:  # noqa: BLE001
        return False, f"Failed to run scrcpy: {exc}"
