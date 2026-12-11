"""Tests for the Linux port. Detector tests use the real captured frames."""
from pathlib import Path
import json
import math
import unittest

import numpy as np
from PIL import Image, ImageDraw

from detector import (
    DetectionResult,
    clamp_rect,
    compute_roi,
    detect_boost_disc_in_rgb,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_frame(name: str) -> np.ndarray:
    return np.asarray(Image.open(FIXTURES / name).convert("RGB"))


def draw_disc(img: Image.Image, cx: int, cy: int, radius: int) -> None:
    """Draw the amber boost disc the way the game renders it."""
    draw = ImageDraw.Draw(img)
    draw.ellipse([cx - radius - 3, cy - radius - 3, cx + radius + 3, cy + radius + 3], fill=(60, 40, 10))
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(245, 199, 86))
    # white pointing-hand glyph, roughly the lower-left half of the disc
    gw = max(2, radius // 4)
    draw.rectangle([cx - gw // 2, cy - radius + 6, cx + gw // 2, cy + radius - 6], fill=(255, 255, 255))
    draw.ellipse([cx - radius // 2, cy + radius // 6, cx + radius // 3, cy + radius - 4], fill=(255, 255, 255))


class TestRealFrameDetection(unittest.TestCase):
    """Every real screenshot must yield exactly one boost disc, at its true position."""

    def test_frame_a_detects_single_disc(self) -> None:
        res = detect_boost_disc_in_rgb(load_frame("frame_a.png"), frame_height=1080)
        self.assertTrue(res.found, msg=res.reason)
        # bbox (661,457)-(791,587) -> geometric centre
        self.assertLessEqual(math.hypot(res.center_x - 726, res.center_y - 522), 4.0)

    def test_frame_b_detects_single_disc(self) -> None:
        res = detect_boost_disc_in_rgb(load_frame("frame_b.png"), frame_height=1080)
        self.assertTrue(res.found, msg=res.reason)
        # bbox (1112,616)-(1240,744)
        self.assertLessEqual(math.hypot(res.center_x - 1176, res.center_y - 680), 4.0)

    def test_frame_c_detects_single_disc(self) -> None:
        res = detect_boost_disc_in_rgb(load_frame("frame_c.png"), frame_height=1080)
        self.assertTrue(res.found, msg=res.reason)
        # bbox (860,317)-(992,449)
        self.assertLessEqual(math.hypot(res.center_x - 926, res.center_y - 383), 4.0)

    def test_detection_is_stable_across_frames(self) -> None:
        """Disc moves between frames; each frame must still give one answer."""
        seen = []
        for name in ("frame_a.png", "frame_b.png", "frame_c.png"):
            res = detect_boost_disc_in_rgb(load_frame(name), frame_height=1080)
            self.assertTrue(res.found, msg=f"{name}: {res.reason}")
            seen.append((res.center_x, res.center_y))
        self.assertEqual(len(set(seen)), 3, msg=f"positions should differ, got {seen}")


class TestRejections(unittest.TestCase):
    def test_plain_scene_without_disc_rejected(self) -> None:
        img = Image.new("RGB", (1920, 1080), (35, 160, 45))
        draw = ImageDraw.Draw(img)
        # HUD clutter: gold coins, amber pill, red button
        for i, (x, y, r) in enumerate([(60, 920, 26), (810, 1005, 30), (1440, 120, 34)]):
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(240, 190, 60))
        draw.rectangle([60, 980, 470, 1060], fill=(235, 150, 40))
        res = detect_boost_disc_in_rgb(np.asarray(img), frame_height=1080)
        self.assertFalse(res.found, msg=f"false positive: {res}")

    def test_disc_without_white_glyph_rejected(self) -> None:
        img = Image.new("RGB", (1920, 1080), (35, 160, 45))
        draw = ImageDraw.Draw(img)
        draw.ellipse([800, 400, 800 + 128, 400 + 128], fill=(245, 199, 86))
        res = detect_boost_disc_in_rgb(np.asarray(img), frame_height=1080)
        self.assertFalse(res.found, msg=f"should need the white hand: {res}")

    def test_oversized_amber_wall_rejected(self) -> None:
        img = Image.new("RGB", (1920, 1080), (35, 160, 45))
        draw = ImageDraw.Draw(img)
        draw.rectangle([300, 200, 900, 700], fill=(245, 199, 86))
        draw.rectangle([560, 380, 600, 520], fill=(255, 255, 255))
        res = detect_boost_disc_in_rgb(np.asarray(img), frame_height=1080)
        self.assertFalse(res.found, msg=f"huge disc must be rejected: {res}")

    def test_tiny_amber_dot_rejected(self) -> None:
        img = Image.new("RGB", (1920, 1080), (35, 160, 45))
        draw = ImageDraw.Draw(img)
        draw.ellipse([900, 500, 930, 530], fill=(245, 199, 86))
        res = detect_boost_disc_in_rgb(np.asarray(img), frame_height=1080)
        self.assertFalse(res.found)

    def test_empty_and_tiny_input_safe(self) -> None:
        self.assertFalse(detect_boost_disc_in_rgb(np.zeros((4, 4, 3), dtype=np.uint8), 1080).found)
        self.assertFalse(detect_boost_disc_in_rgb(np.zeros((300, 400, 3), dtype=np.uint8), 1080).found)


class TestScaleInvariance(unittest.TestCase):
    def test_disc_detected_at_multiple_resolutions(self) -> None:
        for w, h in [(1280, 720), (1920, 1080), (2560, 1440)]:
            with self.subTest(size=(w, h)):
                img = Image.new("RGB", (w, h), (35, 160, 45))
                r = int(round(64 * h / 1080.0))
                cx, cy = w // 2, h // 2
                draw_disc(img, cx, cy, r)
                res = detect_boost_disc_in_rgb(np.asarray(img), frame_height=h)
                self.assertTrue(res.found, msg=f"{(w, h)}: {res.reason}")
                self.assertLessEqual(math.hypot(res.center_x - cx, res.center_y - cy), 6.0)


class TestRoi(unittest.TestCase):
    def test_clamp_rect_intersects(self) -> None:
        self.assertEqual(clamp_rect((10, 10, 50, 50), (0, 0, 100, 100)), (10, 10, 50, 50))
        self.assertIsNone(clamp_rect((200, 200, 10, 10), (0, 0, 100, 100)))

    def test_playfield_roi_excludes_hud(self) -> None:
        cfg = {"playfield_box": {"left": 0.05, "top": 0.05, "right": 0.95, "bottom": 0.95}}
        x, y, w, h = compute_roi((0, 0, 1920, 1080), cfg)
        self.assertGreater(x, 0)
        self.assertGreater(y, 0)
        self.assertLess(x + w, 1920)
        self.assertLess(y + h, 1080)

    def test_roi_origin_offsets_center(self) -> None:
        """Center reported must be in full-frame coordinates, not ROI-local."""
        arr = load_frame("frame_c.png")
        cfg = {"playfield_box": {"left": 0.05, "top": 0.05, "right": 0.95, "bottom": 0.95}}
        x, y, w, h = compute_roi((0, 0, 1920, 1080), cfg)
        res = detect_boost_disc_in_rgb(arr[y:y + h, x:x + w], frame_height=1080, roi_origin=(x, y))
        self.assertTrue(res.found, msg=res.reason)
        self.assertGreater(res.center_x, x)
        self.assertLessEqual(math.hypot(res.center_x - 926, res.center_y - 383), 6.0)


class TestClickTargeting(unittest.TestCase):
    def test_jitter_within_radius_and_bbox(self) -> None:
        from macro import _jittered_point
        bbox = (850, 330, 990, 460)
        cx, cy = 920, 395
        for _ in range(300):
            tx, ty = _jittered_point(cx, cy, bbox, 6)
            self.assertLessEqual(math.hypot(tx - cx, ty - cy), 6.6)
            self.assertTrue(bbox[0] <= tx < bbox[2], msg=f"x {tx} outside {bbox}")
            self.assertTrue(bbox[1] <= ty < bbox[3], msg=f"y {ty} outside {bbox}")

    def test_zero_jitter_returns_center(self) -> None:
        from macro import _jittered_point
        self.assertEqual(_jittered_point(100, 200, (90, 190, 110, 210), 0), (100, 200))


class TestConfig(unittest.TestCase):
    def test_default_config_keys_present(self) -> None:
        cfg = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())
        for key in ("detector", "hotkeys", "click_jitter_radius_px", "click_hold_ms",
                    "click_interval_min_ms", "click_interval_max_ms", "scan_interval_ms",
                    "require_game_focus", "target_window_keywords"):
            self.assertIn(key, cfg, msg=f"missing {key}")
        for key in ("gold_min_red", "gold_min_green", "gold_min_blue_gap",
                    "min_white_ratio", "max_white_ratio", "min_minor_dim_at_1080p"):
            self.assertIn(key, cfg["detector"], msg=f"missing detector.{key}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
