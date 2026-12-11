import csv
import os

import pytest

from clinic_shift import evaluate


def test_evaluation_writes_csv_and_markdown(tmp_path, capsys):
    evaluate.main(["--out", str(tmp_path), "--seeds", "2", "--main-only"])
    for name in ("runs.csv", "summary.csv", "results.md"):
        assert (tmp_path / name).exists()
    with open(tmp_path / "runs.csv") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3 * 2 * 2  # policies x modes x seeds
    assert {r["policy"] for r in rows} == {"fifo", "full", "noclaims"}
    raw = (tmp_path / "results.md").read_bytes()
    assert b"\r\n" not in raw  # same line endings on every OS
    md = raw.decode("utf-8")  # same encoding on every OS, whatever the locale
    assert "±" in md
    assert "Full policy" in md and "No-claims ablation" in md and "FIFO baseline" in md


def test_renderer_draws_frames_headless(tmp_path):
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    pytest.importorskip("pygame")
    from clinic_shift import game

    sim = game.save_frames(game.parse_args(["--frames", str(tmp_path), "--every", "100",
                                            "--seed", "2", "--mode", "burst"]))
    assert sim.done
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["tick_000.png", "tick_100.png", "tick_200.png", "tick_300.png"]
