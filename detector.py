from collections import deque
from dataclasses import dataclass
import math
import numpy as np


@dataclass
class DetectionResult:
    found: bool
    center_x: int = 0
    center_y: int = 0
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    purple_pixels: int = 0
    yellow_pixels: int = 0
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
    fx, fy, fw, fh = frame_rect
    if fw <= 0 or fh <= 0:
        return None

    mode = mode_override or config.get("mode", "safe_zone")
    scale = max(0.4, fh / 576.0)

    if mode == "local_roi":
        ax = int(config.get("anchor_x", fx + fw // 2))
        ay = int(config.get("anchor_y", fy + fh // 2))
        radius = max(20, int(config.get("search_radius_px", 75)))
        pad = int(round(55 * scale))
        half = radius + pad
        roi = (ax - half, ay - half, half * 2, half * 2)
        return clamp_rect(roi, frame_rect)

    box = config.get("safe_zone_box", {})
    left_f = float(box.get("left", 0.10))
    top_f = float(box.get("top", 0.11))
    right_f = float(box.get("right", 0.77))
    bottom_f = float(box.get("bottom", 0.84))

    x1 = fx + int(round(fw * max(0.0, min(0.95, left_f))))
    y1 = fy + int(round(fh * max(0.0, min(0.95, top_f))))
    x2 = fx + int(round(fw * max(left_f + 0.05, min(1.0, right_f))))
    y2 = fy + int(round(fh * max(top_f + 0.05, min(1.0, bottom_f))))
    return clamp_rect((x1, y1, x2 - x1, y2 - y1), frame_rect)


def _find_coarse_clusters(
    mask: np.ndarray, cell: int
) -> list[tuple[int, int, int, int, np.ndarray]]:
    h, w = mask.shape
    if h < cell or w < cell:
        if not mask.any():
            return []
        return [(0, 0, h, w, mask)]

    gh = h // cell
    gw = w // cell
    trimmed = mask[: gh * cell, : gw * cell]
    counts = trimmed.reshape(gh, cell, gw, cell).sum(axis=(1, 3))
    min_cell_hits = max(2, (cell * cell) // 2)
    active = counts >= min_cell_hits

    if not active.any():
        return []

    visited = np.zeros_like(active, dtype=bool)
    clusters: list[tuple[int, int, int, int, np.ndarray]] = []
    ys, xs = np.where(active)

    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        visited[sy, sx] = True
        q = deque([(sy, sx)])
        comp_cells: list[tuple[int, int]] = []
        min_y = max_y = sy
        min_x = max_x = sx

        while q:
            cy, cx = q.popleft()
            comp_cells.append((cy, cx))
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx

            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny = cy + dy
                nx = cx + dx
                if 0 <= ny < gh and 0 <= nx < gw and active[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))

        g_y1 = max(0, min_y - 1)
        g_x1 = max(0, min_x - 1)
        g_y2 = min(gh, max_y + 2)
        g_x2 = min(gw, max_x + 2)

        sub_grid = np.zeros((g_y2 - g_y1, g_x2 - g_x1), dtype=bool)
        for cy, cx in comp_cells:
            sub_grid[cy - g_y1, cx - g_x1] = True

        # Expand 1 cell into non-active cells to recover circle rim without merging adjacent clusters
        dilated = sub_grid.copy()
        dilated[1:, :] |= sub_grid[:-1, :]
        dilated[:-1, :] |= sub_grid[1:, :]
        dilated[:, 1:] |= sub_grid[:, :-1]
        dilated[:, :-1] |= sub_grid[:, 1:]
        sub_active = active[g_y1:g_y2, g_x1:g_x2]
        allowed_grid = sub_grid | (dilated & ~sub_active)

        py1 = g_y1 * cell
        px1 = g_x1 * cell
        py2 = h if g_y2 == gh else g_y2 * cell
        px2 = w if g_x2 == gw else g_x2 * cell

        pix_allow = np.repeat(np.repeat(allowed_grid, cell, axis=0), cell, axis=1)
        if py2 - py1 > pix_allow.shape[0] or px2 - px1 > pix_allow.shape[1]:
            full_allow = np.zeros((py2 - py1, px2 - px1), dtype=bool)
            ah = min(full_allow.shape[0], pix_allow.shape[0])
            aw = min(full_allow.shape[1], pix_allow.shape[1])
            full_allow[:ah, :aw] = pix_allow[:ah, :aw]
            if py2 - py1 > ah:
                full_allow[ah:, :aw] = full_allow[ah - 1 : ah, :aw]
            if px2 - px1 > aw:
                full_allow[:, aw:] = full_allow[:, aw - 1 : aw]
            pix_allow = full_allow

        sub_mask = mask[py1:py2, px1:px2] & pix_allow
        clusters.append((py1, px1, py2, px2, sub_mask))

    return clusters


def detect_purple_button_in_rgb(
    rgb: np.ndarray,
    roi_origin: tuple[int, int],
    frame_height: int,
    config: dict,
    mode_override: str | None = None,
    anchor_override: tuple[int, int] | None = None,
    radius_override: int | None = None,
) -> DetectionResult:
    if rgb.ndim != 3 or rgb.shape[2] < 3 or rgb.shape[0] < 8 or rgb.shape[1] < 8:
        return DetectionResult(found=False, reason="ROI too small")

    roi_x, roi_y = roi_origin
    mode = mode_override or config.get("mode", "safe_zone")
    det_cfg = config.get("detector", {})
    scale = max(0.4, frame_height / 576.0)
    area_scale = scale * scale

    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)

    purple_mask = (
        (r >= 100)
        & (r <= 248)
        & (g >= 30)
        & (g <= 205)
        & (b >= 145)
        & (b <= 255)
        & (b > r)
        & (r > g)
        & ((b - g) >= 45)
        & ((b - r) >= 16)
    )

    total_purple = int(purple_mask.sum())
    min_purple = int(round(float(det_cfg.get("min_purple_area_at_576p", 1500)) * area_scale))
    max_purple = int(round(float(det_cfg.get("max_purple_area_at_576p", 12000)) * area_scale))

    if total_purple < min_purple:
        return DetectionResult(found=False, reason="Not enough purple pixels")

    cell = max(3, int(round(4 * scale)))
    clusters = _find_coarse_clusters(purple_mask, cell)
    if not clusters:
        return DetectionResult(found=False, reason="No solid purple cluster found")

    min_dim = max(20, int(round(40 * scale)))
    max_dim = max(80, int(round(170 * scale)))
    min_aspect = float(det_cfg.get("min_aspect_ratio", 0.55))
    max_aspect = float(det_cfg.get("max_aspect_ratio", 1.60))
    min_fill = float(det_cfg.get("min_fill_ratio", 0.25))
    require_yellow = bool(det_cfg.get("require_yellow_hand", True))
    min_yellow = int(round(float(det_cfg.get("min_yellow_area_at_576p", 120)) * area_scale))

    anchor_x = int(anchor_override[0] if anchor_override is not None else config.get("anchor_x", 0))
    anchor_y = int(anchor_override[1] if anchor_override is not None else config.get("anchor_y", 0))
    search_radius = int(radius_override if radius_override is not None else config.get("search_radius_px", 75))

    best: DetectionResult | None = None
    last_reject = "No cluster passed validation"

    for py1, px1, py2, px2, sub_p in clusters:
        p_count = int(sub_p.sum())
        if p_count < min_purple or p_count > max_purple:
            last_reject = f"Purple area ({p_count}) out of range [{min_purple}, {max_purple}]"
            continue

        pys, pxs = np.where(sub_p)
        bx1 = int(pxs.min())
        bx2 = int(pxs.max())
        by1 = int(pys.min())
        by2 = int(pys.max())

        bw = bx2 - bx1 + 1
        bh = by2 - by1 + 1
        if bw < min_dim or bh < min_dim or bw > max_dim or bh > max_dim:
            last_reject = f"Cluster size ({bw}x{bh}) out of range"
            continue

        aspect = bw / max(1, bh)
        if aspect < min_aspect or aspect > max_aspect:
            last_reject = f"Aspect ratio ({aspect:.2f}) is not circular"
            continue

        fill_ratio = p_count / float(bw * bh)
        if fill_ratio < min_fill:
            last_reject = f"Fill ratio ({fill_ratio:.2f}) too low"
            continue

        # Slice exact tight bbox in ROI
        gx1 = px1 + bx1
        gy1 = py1 + by1
        gx2 = px1 + bx2 + 1
        gy2 = py1 + by2 + 1

        sr = r[gy1:gy2, gx1:gx2]
        sg = g[gy1:gy2, gx1:gx2]
        sb = b[gy1:gy2, gx1:gx2]

        yellow_mask = (
            (sr >= 175)
            & (sg >= 135)
            & (sb <= 190)
            & (sr >= sg - 10)
            & ((sr - sb) >= 40)
            & ((sg - sb) >= 20)
        )

        # Check inner 75% of bbox for yellow hand icon to avoid adjacent world yellow objects
        pad_x = max(1, bw // 8)
        pad_y = max(1, bh // 8)
        inner_y = yellow_mask[pad_y : max(pad_y + 1, bh - pad_y), pad_x : max(pad_x + 1, bw - pad_x)]
        y_count = int(inner_y.sum())

        if require_yellow:
            if y_count < min_yellow:
                last_reject = f"Yellow icon too small ({y_count} < {min_yellow})"
                continue
            if y_count > p_count * 0.75:
                last_reject = "Yellow area too dominant"
                continue

        # Compute centroid from isolated cluster purple + inner yellow
        tight_purple = sub_p[by1 : by2 + 1, bx1 : bx2 + 1]
        combined = tight_purple.copy()
        combined[pad_y : max(pad_y + 1, bh - pad_y), pad_x : max(pad_x + 1, bw - pad_x)] |= inner_y
        cys, cxs = np.where(combined)
        cx = roi_x + gx1 + int(round(float(cxs.mean())))
        cy = roi_y + gy1 + int(round(float(cys.mean())))

        if mode == "local_roi":
            dist = math.hypot(cx - anchor_x, cy - anchor_y)
            if dist > search_radius:
                last_reject = f"Outside local radius ({dist:.1f} > {search_radius}px)"
                continue

        aspect_penalty = abs(1.0 - aspect)
        score = float(p_count) + (2.0 * y_count) - (aspect_penalty * 500.0)
        if best is None or score > best.score:
            best = DetectionResult(
                found=True,
                center_x=cx,
                center_y=cy,
                bbox=(roi_x + gx1, roi_y + gy1, roi_x + gx2, roi_y + gy2),
                purple_pixels=p_count,
                yellow_pixels=y_count,
                score=score,
                reason="OK",
            )

    if best is not None:
        return best
    return DetectionResult(found=False, reason=last_reject)


def grab_rgb(sct, roi: tuple[int, int, int, int]) -> np.ndarray:
    left, top, width, height = roi
    shot = sct.grab({"left": int(left), "top": int(top), "width": int(width), "height": int(height)})
    return np.asarray(shot)[:, :, 2::-1]


def detect_live(
    sct,
    frame_rect: tuple[int, int, int, int],
    config: dict,
) -> DetectionResult:
    roi = compute_roi(frame_rect, config)
    if roi is None:
        return DetectionResult(found=False, reason="Invalid ROI")
    rgb = grab_rgb(sct, roi)
    return detect_purple_button_in_rgb(
        rgb=rgb,
        roi_origin=(roi[0], roi[1]),
        frame_height=frame_rect[3],
        config=config,
    )


def is_point_in_safe_zone(
    x: int,
    y: int,
    frame_rect: tuple[int, int, int, int],
    config: dict,
) -> bool:
    roi = compute_roi(frame_rect, config, mode_override="safe_zone")
    if roi is None:
        return False
    rx, ry, rw, rh = roi
    return rx <= x < (rx + rw) and ry <= y < (ry + rh)


def calibrate_near_cursor(
    sct,
    cursor_xy: tuple[int, int],
    frame_rect: tuple[int, int, int, int],
    config: dict,
) -> tuple[bool, DetectionResult]:
    cx, cy = cursor_xy
    scale = max(0.4, frame_rect[3] / 576.0)
    cal_radius = int(round(120 * scale))
    half = cal_radius + int(round(55 * scale))
    roi = clamp_rect((cx - half, cy - half, half * 2, half * 2), frame_rect)
    if roi is None:
        return False, DetectionResult(found=False, reason="Cursor outside window bounds")
    rgb = grab_rgb(sct, roi)
    res = detect_purple_button_in_rgb(
        rgb=rgb,
        roi_origin=(roi[0], roi[1]),
        frame_height=frame_rect[3],
        config=config,
        mode_override="local_roi",
        anchor_override=(cx, cy),
        radius_override=cal_radius,
    )
    return res.found, res
