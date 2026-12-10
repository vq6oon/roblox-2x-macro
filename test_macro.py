import ctypes
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw
from pynput import keyboard

from detector import compute_roi, detect_purple_button_in_rgb, is_point_in_safe_zone
from macro import _jittered_point, _matches_hotkey, load_config, run_test_image, save_config
from win_input import INPUT, _to_absolute_virtual, get_virtual_screen_rect, match_target_window


def make_synthetic_frame(
    w: int,
    h: int,
    button_center: tuple[int, int] | None = None,
    include_distractors: bool = True,
) -> np.ndarray:
    scale = h / 576.0
    img = Image.new("RGB", (w, h), (35, 160, 45))  # green grass background
    draw = ImageDraw.Draw(img)

    if include_distractors:
        # Left HUD: Shop (pink/red) & Index (blue)
        draw.rectangle([int(8 * scale), int(180 * scale), int(85 * scale), int(260 * scale)], fill=(235, 45, 95))
        draw.rectangle([int(8 * scale), int(275 * scale), int(85 * scale), int(355 * scale)], fill=(45, 120, 240))
        # Bottom center: LEAVE (coral red)
        draw.rectangle([int(w * 0.40), int(h * 0.85), int(w * 0.60), int(h * 0.95)], fill=(245, 85, 85))
        # Right HUD: LUCKY SNIPE purple header + 1 READY purple pill + x2 RANGE red/orange
        draw.rectangle([int(w * 0.78), int(h * 0.02), int(w * 0.98), int(h * 0.14)], fill=(180, 105, 240))
        draw.rounded_rectangle(
            [int(w * 0.85), int(h * 0.21), int(w * 0.94), int(h * 0.25)],
            radius=int(8 * scale),
            fill=(183, 111, 243),
        )
        draw.rectangle([int(w * 0.80), int(h * 0.72), int(w * 0.98), int(h * 0.84)], fill=(235, 95, 40))

        # Inside playfield: blue leaderboard strip and pure yellow effect (no purple circle)
        draw.rectangle([int(w * 0.52), int(h * 0.28), int(w * 0.68), int(h * 0.34)], fill=(40, 130, 245))
        draw.ellipse([int(w * 0.44), int(h * 0.35), int(w * 0.51), int(h * 0.48)], fill=(250, 225, 90))

    if button_center is not None:
        cx, cy = button_center
        r = int(round(41 * scale))
        # Dark border + purple circle + yellow hand icon
        draw.ellipse([cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3], fill=(25, 15, 40))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(183, 111, 243))
        hr_x = max(5, int(round(12 * scale)))
        hr_y = max(7, int(round(17 * scale)))
        draw.ellipse([cx - hr_x, cy - hr_y, cx + hr_x, cy + hr_y], fill=(250, 215, 100))

    return np.asarray(img)


class TestDetectorAndMacro(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = load_config(Path(__file__).resolve().parent / "config.json")

    def test_moving_button_detected_across_resolutions_and_positions(self) -> None:
        cases = [
            (1024, 576, (260, 187)),
            (1024, 576, (540, 360)),
            (1024, 576, (680, 210)),
            (1920, 1080, (480, 350)),
            (1920, 1080, (1250, 720)),
            (2560, 1440, (900, 500)),
        ]
        for w, h, (tx, ty) in cases:
            with self.subTest(w=w, h=h, tx=tx, ty=ty):
                arr = make_synthetic_frame(w, h, button_center=(tx, ty), include_distractors=True)
                roi = compute_roi((0, 0, w, h), self.config, mode_override="safe_zone")
                self.assertIsNotNone(roi)
                rx, ry, rw, rh = roi
                crop = arr[ry : ry + rh, rx : rx + rw]
                res = detect_purple_button_in_rgb(crop, (rx, ry), h, self.config, mode_override="safe_zone")
                self.assertTrue(res.found, msg=f"Failed at {(w, h, tx, ty)}: {res.reason}")
                dist = math.hypot(res.center_x - tx, res.center_y - ty)
                self.assertLessEqual(dist, 5.0, msg=f"Center drift {dist:.2f}px too large")

    def test_distractors_alone_never_trigger(self) -> None:
        arr = make_synthetic_frame(1024, 576, button_center=None, include_distractors=True)
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        res = detect_purple_button_in_rgb(arr[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
        self.assertFalse(res.found, msg=f"False positive: {res}")

    def test_purple_without_yellow_hand_rejected(self) -> None:
        arr = make_synthetic_frame(1024, 576, button_center=None, include_distractors=False)
        img = Image.fromarray(arr)
        draw = ImageDraw.Draw(img)
        # Draw solid purple circle WITHOUT yellow hand
        draw.ellipse([260 - 41, 187 - 41, 260 + 41, 187 + 41], fill=(183, 111, 243))
        arr2 = np.asarray(img)
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        res = detect_purple_button_in_rgb(arr2[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
        self.assertFalse(res.found)

    def test_huge_purple_wall_rejected(self) -> None:
        arr = make_synthetic_frame(1024, 576, button_center=None, include_distractors=False)
        img = Image.fromarray(arr)
        draw = ImageDraw.Draw(img)
        draw.rectangle([200, 120, 620, 420], fill=(183, 111, 243))
        draw.ellipse([390, 240, 430, 300], fill=(250, 215, 100))
        arr2 = np.asarray(img)
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        res = detect_purple_button_in_rgb(arr2[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
        self.assertFalse(res.found)

    def test_hud_margin_button_excluded_in_safe_zone(self) -> None:
        # Even if a purple+yellow object sits in right HUD (x=88%), safe_zone excludes it
        arr = make_synthetic_frame(1024, 576, button_center=(900, 200), include_distractors=True)
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        res = detect_purple_button_in_rgb(arr[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
        self.assertFalse(res.found)

    def test_local_roi_radius_enforced(self) -> None:
        arr = make_synthetic_frame(1024, 576, button_center=(450, 250), include_distractors=False)
        cfg = json.loads(json.dumps(self.config))
        cfg["mode"] = "local_roi"
        cfg["search_radius_px"] = 75

        # Anchor far from button -> must NOT find
        cfg["anchor_x"], cfg["anchor_y"] = 200, 200
        roi = compute_roi((0, 0, 1024, 576), cfg)
        rx, ry, rw, rh = roi
        res_far = detect_purple_button_in_rgb(arr[ry : ry + rh, rx : rx + rw], (rx, ry), 576, cfg)
        self.assertFalse(res_far.found)

        # Anchor near button -> MUST find
        cfg["anchor_x"], cfg["anchor_y"] = 430, 245
        roi2 = compute_roi((0, 0, 1024, 576), cfg)
        rx2, ry2, rw2, rh2 = roi2
        res_near = detect_purple_button_in_rgb(arr[ry2 : ry2 + rh2, rx2 : rx2 + rw2], (rx2, ry2), 576, cfg)
        self.assertTrue(res_near.found)

    def test_empty_and_tiny_roi_safe(self) -> None:
        tiny = np.zeros((4, 4, 3), dtype=np.uint8)
        res = detect_purple_button_in_rgb(tiny, (0, 0), 576, self.config)
        self.assertFalse(res.found)

        empty = np.zeros((300, 400, 3), dtype=np.uint8)
        res2 = detect_purple_button_in_rgb(empty, (0, 0), 576, self.config)
        self.assertFalse(res2.found)

    def test_jitter_stays_within_radius_and_bbox(self) -> None:
        bbox = (200, 140, 282, 222)
        cx, cy = 241, 181
        for _ in range(200):
            tx, ty = _jittered_point(cx, cy, bbox, 5)
            self.assertLessEqual(math.hypot(tx - cx, ty - cy), 5.8)
            self.assertGreaterEqual(tx, bbox[0] + 4)
            self.assertLess(tx, bbox[2] - 4)
            self.assertGreaterEqual(ty, bbox[1] + 4)
            self.assertLess(ty, bbox[3] - 4)

    def test_hotkey_matching(self) -> None:
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_vk(0x48), "h"))
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_char("H"), "h"))
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_vk(0x4B), "k"))
        self.assertTrue(_matches_hotkey(keyboard.Key.backspace, "backspace"))
        self.assertFalse(_matches_hotkey(keyboard.KeyCode.from_char("w"), "h"))

    def test_cli_test_image_roundtrip(self) -> None:
        arr = make_synthetic_frame(1280, 720, button_center=(480, 320), include_distractors=True)
        arr_neg = make_synthetic_frame(1280, 720, button_center=None, include_distractors=True)
        with tempfile.TemporaryDirectory() as tmp:
            pos_path = Path(tmp) / "pos.png"
            neg_path = Path(tmp) / "neg.png"
            Image.fromarray(arr).save(pos_path)
            Image.fromarray(arr_neg).save(neg_path)
            self.assertEqual(run_test_image(pos_path, self.config), 0)
            self.assertEqual(run_test_image(neg_path, self.config, expect_none=True), 0)

    def test_win_input_struct_and_coords(self) -> None:
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(INPUT), 40)
        vx, vy, vw, vh = get_virtual_screen_rect()
        nx0, ny0 = _to_absolute_virtual(vx, vy)
        nx1, ny1 = _to_absolute_virtual(vx + vw - 1, vy + vh - 1)
        self.assertGreaterEqual(nx0, 0)
        self.assertLessEqual(nx1, 65535)
        self.assertGreater(nx1, nx0)
        self.assertGreater(ny1, ny0)

    def test_hover_brightened_and_dimmed_button_detected(self) -> None:
        # 40% white hover blend and 70% dim lighting must still detect reliably
        variants = [
            (
                tuple(int(c + (255 - c) * 0.40) for c in (183, 111, 243)),
                tuple(int(c + (255 - c) * 0.40) for c in (250, 215, 100)),
            ),
            (
                tuple(int(c * 0.70) for c in (183, 111, 243)),
                tuple(int(c * 0.70) for c in (250, 215, 100)),
            ),
        ]
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        for p_col, y_col in variants:
            img = Image.new("RGB", (1024, 576), (35, 160, 45))
            draw = ImageDraw.Draw(img)
            draw.ellipse([260 - 41, 187 - 41, 260 + 41, 187 + 41], fill=p_col)
            draw.ellipse([260 - 12, 187 - 17, 260 + 12, 187 + 17], fill=y_col)
            arr = np.asarray(img)
            res = detect_purple_button_in_rgb(arr[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
            self.assertTrue(res.found, msg=f"Failed for variant {(p_col, y_col)}: {res.reason}")

    def test_adjacent_purple_wall_separated(self) -> None:
        img = Image.new("RGB", (1024, 576), (35, 160, 45))
        draw = ImageDraw.Draw(img)
        draw.ellipse([260 - 41, 187 - 41, 260 + 41, 187 + 41], fill=(183, 111, 243))
        draw.ellipse([260 - 12, 187 - 17, 260 + 12, 187 + 17], fill=(250, 215, 100))
        # Large purple object only 4px away from button edge
        draw.rectangle([305, 140, 460, 240], fill=(183, 111, 243))
        arr = np.asarray(img)
        roi = compute_roi((0, 0, 1024, 576), self.config, mode_override="safe_zone")
        rx, ry, rw, rh = roi
        res = detect_purple_button_in_rgb(arr[ry : ry + rh, rx : rx + rw], (rx, ry), 576, self.config)
        self.assertTrue(res.found, msg=f"Failed with 4px-gap purple wall: {res.reason}")
        self.assertLessEqual(math.hypot(res.center_x - 260, res.center_y - 187), 3.0)

    def test_hotkey_matching_digits_and_special(self) -> None:
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_vk(0x31), "1"))
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_char("1"), "1"))
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_vk(0x30), "0"))
        self.assertTrue(_matches_hotkey(keyboard.Key.esc, "esc"))
        self.assertTrue(_matches_hotkey(keyboard.KeyCode.from_vk(0x08), "backspace"))

    def test_match_target_window_process_and_title(self) -> None:
        kw = self.config["target_window_keywords"]
        procs = self.config["target_process_names"]
        self.assertTrue(match_target_window("Roblox", "RobloxPlayerBeta.exe", kw, procs))
        self.assertTrue(match_target_window("Roblox", "ApplicationFrameHost.exe", kw, procs))
        self.assertFalse(match_target_window("Calculator", "ApplicationFrameHost.exe", kw, procs))
        self.assertFalse(match_target_window("macro.py - roblox-purple-macro - Visual Studio Code", "Code.exe", kw, procs))
        self.assertFalse(match_target_window("roblox-purple-macro", "explorer.exe", kw, procs))
        self.assertFalse(match_target_window("Roblox - YouTube - Google Chrome", "chrome.exe", kw, procs))
        # Fallback when OpenProcess denied (elevated Roblox)
        self.assertTrue(match_target_window("Roblox", "", kw, procs))
        self.assertFalse(match_target_window("Roblox - Google Chrome", "", kw, procs))

    def test_safe_zone_point_check_and_save_config(self) -> None:
        self.assertTrue(is_point_in_safe_zone(260, 187, (0, 0, 1024, 576), self.config))
        self.assertFalse(is_point_in_safe_zone(50, 200, (0, 0, 1024, 576), self.config))
        self.assertFalse(is_point_in_safe_zone(900, 200, (0, 0, 1024, 576), self.config))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cfg.json"
            save_config(p, self.config)
            loaded = load_config(p)
            self.assertEqual(loaded["hotkeys"]["toggle"], "h")
            self.assertEqual(loaded["hotkeys"]["calibrate"], "k")
            self.assertEqual(loaded["hotkeys"]["quit"], "backspace")


if __name__ == "__main__":
    unittest.main(verbosity=2)
