"""Boost-disc detection for Throw for Baddies on Roblox.

The macro targets one UI element: the amber/gold circular boost button that
floats in the playfield and grants 2x training speed. Detection is pure pixel
work -- no memory reads, no OCR.

Disc signature measured from real captures (1920x1080):
  * solid amber fill, dominant colour ~ RGB(245, 199, 86)
  * amber ring with a hole: fill ratio over the tight bbox ~0.52
  * white pointing-hand glyph inside, ~0.16 of the bbox area
  * diameter 128-132 px at 1080p, aspect ratio exactly 1.00

Gold coins and HUD pills share the amber hue but have fill 0.65-0.93 and
almost no white pixels, so the white-glyph test is what separates them.
"""
from collections import deque
from dataclasses import dataclass

import numpy as np

BASE_HEIGHT = 1080.0


@dataclass
class DetectionResult:
    found: bool
    center_x: int = 0
    center_y: int = 0
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    disc_pixels: int = 0
    white_pixels: int = 0
    score: float = 0.0
    reason: str = ""


def clamp_rect(
    rect: tuple[int, int, int, int],
    bounds: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    rx, ry, rw, rh = rect
    bx, by, bw, bh = bounds
    x1 = max(rx, bx)
    y1 = max(ry, by)
    x2 = min(rx + rw, bx + bw)
    y2 = min(ry + rh, by + bh)
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2 - x1, y2 - y1


def compute_roi(
    frame_rect: tuple[int, int, int, int],
    config: dict,
    mode_override: str | None = None,
) -> tuple[int, int, int, int] | None:
    """Return the scan window in absolute screen coordinates."""
    fx, fy, fw, fh = frame_rect
    if fw <= 0 or fh <= 0:
        return None

    mode = mode_override or config.get("mode", "full")
    box = config.get("playfield_box", {}) or {}

    if mode == "local_roi":
        ax = int(config.get("anchor_x", fx + fw // 2))
        ay = int(config.get("anchor_y", fy + fh // 2))
        radius = max(40, int(config.get("search_radius_px", 110)))
        side = radius * 2
        return clamp_rect((ax - radius, ay - radius, side, side), frame_rect)

    left_f = max(0.0, min(0.95, float(box.get("left", 0.02))))
    top_f = max(0.0, min(0.95, float(box.get("top", 0.02))))
    right_f = max(left_f + 0.05, min(1.0, float(box.get("right", 1.0))))
    bottom_f = max(top_f + 0.05, min(1.0, float(box.get("bottom", 1.0))))

    x1 = fx + int(round(fw * left_f))
    y1 = fy + int(round(fh * top_f))
    x2 = fx + int(round(fw * right_f))
    y2 = fy + int(round(fh * bottom_f))
    return clamp_rect((x1, y1, x2 - x1, y2 - y1), frame_rect)


def _connected_components(mask: np.ndarray, min_area: int) -> list[tuple[int, int, int, int, int]]:
    """8-connected labelling. Returns (x1, y1, x2, y2, area) per blob."""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=bool)
    out: list[tuple[int, int, int, int, int]] = []
    ys, xs = np.where(mask)

    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if labels[sy, sx]:
            continue
        labels[sy, sx] = True
        queue = deque([(sy, sx)])
        area = 0
        y1 = y2 = sy
        x1 = x2 = sx

        while queue:
            cy, cx = queue.popleft()
            area += 1
            if cy < y1:
                y1 = cy
            elif cy > y2:
                y2 = cy
            if cx < x1:
                x1 = cx
            elif cx > x2:
                x2 = cx

            ylo = cy - 1 if cy > 0 else 0
            yhi = cy + 2 if cy + 1 < h else h
            xlo = cx - 1 if cx > 0 else 0
            xhi = cx + 2 if cx + 1 < w else w
            for ny in range(ylo, yhi):
                row = mask[ny]
                lrow = labels[ny]
                for nx in range(xlo, xhi):
                    if row[nx] and not lrow[nx]:
                        lrow[nx] = True
                        queue.append((ny, nx))

        if area >= min_area:
            out.append((x1, y1, x2, y2, area))

    return out


def _gold_mask(rgb: np.ndarray, det_cfg: dict) -> np.ndarray:
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    return (
        (r >= int(det_cfg.get("gold_min_red", 200)))
        & (g >= int(det_cfg.get("gold_min_green", 145)))
        & ((r - b) >= int(det_cfg.get("gold_min_blue_gap", 85)))
        & ((g - b) >= int(det_cfg.get("gold_min_green_gap", 55)))
    )


def detect_boost_disc_in_rgb(
    rgb: np.ndarray,
    frame_height: int = 1080,
    config: dict | None = None,
    roi_origin: tuple[int, int] = (0, 0),
    mode_override: str | None = None,
) -> DetectionResult:
    """Find the amber boost disc. Returned coordinates are absolute screen pixels."""
    if rgb is None or rgb.ndim != 3 or rgb.shape[2] < 3 or rgb.shape[0] < 16 or rgb.shape[1] < 16:
        return DetectionResult(found=False, reason="ROI too small")

    cfg = config or {}
    det_cfg = cfg.get("detector", {}) or {}
    scale = max(0.4, float(frame_height) / BASE_HEIGHT)
    area_scale = scale * scale
    roi_x, roi_y = roi_origin

    gold = _gold_mask(rgb, det_cfg)
    min_area = int(round(float(det_cfg.get("min_disc_area_at_1080p", 3200)) * area_scale))
    if int(gold.sum()) < min_area:
        return DetectionResult(found=False, reason="No amber region large enough")

    min_dim = int(round(float(det_cfg.get("min_minor_dim_at_1080p", 92)) * scale))
    max_dim = int(round(float(det_cfg.get("max_major_dim_at_1080p", 186)) * scale))
    min_aspect = float(det_cfg.get("min_aspect_ratio", 0.80))
    max_aspect = float(det_cfg.get("max_aspect_ratio", 1.25))
    min_fill = float(det_cfg.get("min_fill_ratio", 0.42))
    max_fill = float(det_cfg.get("max_fill_ratio", 0.72))
    min_white = float(det_cfg.get("min_white_ratio", 0.10))
    max_white = float(det_cfg.get("max_white_ratio", 0.26))
    min_cov = float(det_cfg.get("min_circle_coverage", 0.50))
    max_cov = float(det_cfg.get("max_circle_coverage", 0.80))

    blobs = _connected_components(gold, min_area)
    if not blobs:
        return DetectionResult(found=False, reason="No amber blob large enough")

    best: DetectionResult | None = None
    last_reject = "No blob passed validation"

    for x1, y1, x2, y2, area in blobs:
        bw = x2 - x1 + 1
        bh = y2 - y1 + 1
        minor = min(bw, bh)
        major = max(bw, bh)

        if minor < min_dim or major > max_dim:
            last_reject = f"Disc size ({bw}x{bh}) out of range"
            continue

        aspect = bw / float(bh)
        if aspect < min_aspect or aspect > max_aspect:
            last_reject = f"Aspect ratio ({aspect:.2f}) is not circular"
            continue

        fill = area / float(bw * bh)
        if fill < min_fill or fill > max_fill:
            last_reject = f"Fill ratio ({fill:.2f}) outside [{min_fill}, {max_fill}]"
            continue

        sub = rgb[y1:y2 + 1, x1:x2 + 1].astype(np.int16)
        sr, sg, sb = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        white = (sr >= 195) & (sg >= 195) & (sb >= 195)
        white_pixels = int(white.sum())
        white_ratio = white_pixels / float(bw * bh)

        if white_ratio < min_white:
            last_reject = f"White glyph too small ({white_ratio:.3f} < {min_white})"
            continue
        if white_ratio > max_white:
            last_reject = f"White glyph too dominant ({white_ratio:.3f} > {max_white})"
            continue

        # Amber must hug an inscribed circle: kills rounded rectangles and pills.
        yy, xx = np.mgrid[0:bh, 0:bw]
        cy_f = (bh - 1) / 2.0
        cx_f = (bw - 1) / 2.0
        radius = min(cy_f, cx_f) * 0.92
        inside = ((yy - cy_f) ** 2 + (xx - cx_f) ** 2) <= radius * radius
        blob = gold[y1:y2 + 1, x1:x2 + 1]
        coverage = float(blob[inside].mean())
        if coverage < min_cov or coverage > max_cov:
            last_reject = f"Inscribed-circle coverage ({coverage:.2f}) outside range"
            continue

        # Click point: geometric centre of the disc. The white glyph sits low in
        # the circle, so its centroid is a biased target.
        cx = roi_x + x1 + bw // 2
        cy = roi_y + y1 + bh // 2

        if (mode_override or cfg.get("mode", "full")) == "local_roi":
            ax = int(cfg.get("anchor_x", cx))
            ay = int(cfg.get("anchor_y", cy))
            radius_px = int(cfg.get("search_radius_px", 110))
            if float(np.hypot(cx - ax, cy - ay)) > radius_px:
                last_reject = "Outside configured search radius"
                continue

        aspect_penalty = abs(1.0 - aspect)
        score = float(area) * coverage * (1.0 + white_ratio * 3.0) - aspect_penalty * 4000.0
        if best is None or score > best.score:
            best = DetectionResult(
                found=True,
                center_x=cx,
                center_y=cy,
                bbox=(roi_x + x1, roi_y + y1, roi_x + x2 + 1, roi_y + y2 + 1),
                disc_pixels=area,
                white_pixels=white_pixels,
                score=float(score),
                reason="OK",
            )

    if best is not None:
        return best
    return DetectionResult(found=False, reason=last_reject)


def detect_in_frame(
    rgb: np.ndarray,
    frame_rect: tuple[int, int, int, int],
    config: dict,
    mode_override: str | None = None,
) -> DetectionResult:
    """Scan the configured region of a full frame."""
    roi = compute_roi(frame_rect, config, mode_override=mode_override)
    if roi is None:
        return DetectionResult(found=False, reason="Invalid ROI")
    x, y, w, h = roi
    return detect_boost_disc_in_rgb(
        rgb[y:y + h, x:x + w],
        frame_height=frame_rect[3],
        config=config,
        roi_origin=(x, y),
        mode_override=mode_override,
    )
