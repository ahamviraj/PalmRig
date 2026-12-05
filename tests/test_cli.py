"""Phase 4 end-to-end CLI tests."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cli_help() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "palmrig.main", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--scrcpy" in proc.stdout
    assert "--control" in proc.stdout
    assert "--gui" in proc.stdout


def test_cli_static_image_output(tmp_path: Path) -> None:
    out_file = tmp_path / "rendered.png"
    src_image = ROOT / "palm-clean" / "left-palm.png"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "palmrig.main",
            "--image",
            str(src_image),
            "--output",
            str(out_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert out_file.exists()
    assert out_file.stat().st_size > 0
    assert "OPEN_PALM" in proc.stdout
