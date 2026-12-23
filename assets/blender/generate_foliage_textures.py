"""Procedural painterly botanical Alpha-Card texture generator (pure Python + NumPy + Blender bpy).
Produces crisp, halo-free RGBA leaf-cluster and grass-tuft textures with alpha-bleed dilation
and matching tangent-space normal maps for organic trees, bushes, and meadow details.
"""

import math
import os
import random
import numpy as np
import bpy


OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")


def _dilate_alpha_rgb(rgba: np.ndarray, iterations: int = 12) -> np.ndarray:
    """Bleed opaque RGB colors outward into transparent pixels to prevent dark/white mipmap halos."""
    out = rgba.copy()
    rgb = out[:, :, :3].copy()
    valid = out[:, :, 3] > 0.05
    for _ in range(iterations):
        if np.all(valid):
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(valid.shape, dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                shifted_valid = np.roll(np.roll(valid, dy, axis=0), dx, axis=1)
                shifted_rgb = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
                if dy == 1:
                    shifted_valid[0, :] = False
                elif dy == -1:
                    shifted_valid[-1, :] = False
                if dx == 1:
                    shifted_valid[:, 0] = False
                elif dx == -1:
                    shifted_valid[:, -1] = False
                mask = (~valid) & shifted_valid
                acc += shifted_rgb * mask[:, :, None]
                cnt += mask.astype(np.float32)
        fill = cnt > 0.0
        rgb[fill] = acc[fill] / cnt[fill, None]
        valid = valid | fill
    out[:, :, :3] = rgb
    return out


def _save_rgba_png(filepath: str, rgba: np.ndarray, is_srgb: bool = True) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    h, w, c = rgba.shape
    img_name = os.path.basename(filepath)
    if img_name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[img_name])
    img = bpy.data.images.new(img_name, width=w, height=h, alpha=(c == 4), float_buffer=False)
    img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
    # Flip Y so row 0 is bottom (Blender convention)
    flipped = np.flipud(np.clip(rgba, 0.0, 1.0)).astype(np.float32)
    img.pixels.foreach_set(flipped.ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def _draw_segment(rgba: np.ndarray, height_buf: np.ndarray, p0, p1, r0, r1, color_rgb):
    """Draw a tapered woody twig segment into the canvas."""
    h, w, _ = rgba.shape
    x0, y0 = p0[0] * w, p0[1] * h
    x1, y1 = p1[0] * w, p1[1] * h
    pad = max(r0, r1) * w + 4.0
    min_x = max(0, int(min(x0, x1) - pad))
    max_x = min(w - 1, int(max(x0, x1) + pad))
    min_y = max(0, int(min(y0, y1) - pad))
    max_y = min(h - 1, int(max(y0, y1) + pad))
    if max_x <= min_x or max_y <= min_y:
        return

    yy, xx = np.mgrid[min_y:max_y + 1, min_x:max_x + 1].astype(np.float32)
    vx, vy = x1 - x0, y1 - y0
    seg_len_sq = max(vx * vx + vy * vy, 1e-4)
    t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / seg_len_sq, 0.0, 1.0)
    px = x0 + t * vx
    py = y0 + t * vy
    dist = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
    rad = (r0 * (1.0 - t) + r1 * t) * w
    alpha = np.clip((rad - dist) * 1.4 + 0.5, 0.0, 1.0)
    mask = alpha > 0.01
    if not np.any(mask):
        return

    cyl_h = np.sqrt(np.clip(1.0 - (dist / np.maximum(rad, 1e-3)) ** 2, 0.0, 1.0))
    shade = 0.72 + 0.32 * cyl_h
    src_rgb = np.array(color_rgb, dtype=np.float32)[None, None, :] * shade[:, :, None]

    dst = rgba[min_y:max_y + 1, min_x:max_x + 1]
    a = alpha[:, :, None]
    dst[:, :, :3] = dst[:, :, :3] * (1.0 - a) + src_rgb * a
    dst[:, :, 3] = np.clip(dst[:, :, 3] + alpha * (1.0 - dst[:, :, 3]), 0.0, 1.0)
    hb = height_buf[min_y:max_y + 1, min_x:max_x + 1]
    height_buf[min_y:max_y + 1, min_x:max_x + 1] = np.where(alpha > 0.4, np.maximum(hb, 0.35 + 0.25 * cyl_h), hb)


def _draw_leaf(
    rgba: np.ndarray,
    height_buf: np.ndarray,
    cx: float,
    cy: float,
    length: float,
    width: float,
    angle: float,
    base_rgb,
    tip_rgb,
    serration: float = 0.08,
    serr_freq: float = 6.0,
    z_layer: float = 0.5,
):
    """Draw an organic veined broadleaf with serrated edges, central midrib, and lateral veins."""
    h, w, _ = rgba.shape
    px_cx, px_cy = cx * w, cy * h
    px_len = length * w
    px_wid = width * w
    reach = max(px_len, px_wid) * 1.25 + 4.0
    min_x = max(0, int(px_cx - reach))
    max_x = min(w - 1, int(px_cx + reach))
    min_y = max(0, int(px_cy - reach))
    max_y = min(h - 1, int(px_cy + reach))
    if max_x <= min_x or max_y <= min_y:
        return

    yy, xx = np.mgrid[min_y:max_y + 1, min_x:max_x + 1].astype(np.float32)
    dx = xx - px_cx
    dy = yy - px_cy
    ca, sa = math.cos(-angle), math.sin(-angle)
    # Local coordinates: u along leaf length [0..1], v across width [-1..1]
    u = (dx * ca - dy * sa) / max(px_len, 1.0)
    v = (dx * sa + dy * ca) / max(px_wid, 1.0)

    # Organic slight curve along leaf spine
    v_bent = v - 0.08 * np.sin(np.clip(u, 0.0, 1.0) * math.pi)
    u_clamped = np.clip(u, 0.0, 1.0)

    # Leaf silhouette width profile: plump bottom-middle, pointed tip, strictly zero outside u in [0, 1]
    in_u = (u >= 0.0) & (u <= 1.0)
    profile = np.sin(np.power(u_clamped, 0.78) * math.pi)
    profile *= (1.0 + serration * np.sin(u_clamped * math.pi * serr_freq))
    # Taper smoothly at exact u=0 and u=1
    u_cap = np.minimum(u / 0.04, (1.0 - u) / 0.04)
    profile = np.where(in_u, profile * np.clip(u_cap, 0.0, 1.0), -1.0)

    edge_dist = profile - np.abs(v_bent)
    # Crisp anti-aliased edge, strictly masked to u in [0, 1]
    aa = max(1.8 / max(px_wid, 1.0), 0.025)
    alpha = np.where(in_u, np.clip(edge_dist / aa + 0.5, 0.0, 1.0), 0.0)
    mask = alpha > 0.01
    if not np.any(mask):
        return

    # Midrib & chevron lateral veins
    midrib = np.exp(-((v_bent / 0.055) ** 2)) * (1.0 - 0.55 * u_clamped)
    chevron = np.sin((u_clamped * 7.5 - np.abs(v_bent) * 3.6) * math.pi)
    vein = np.clip((chevron - 0.65) / 0.35, 0.0, 1.0) * 0.25 * (1.0 - np.abs(v_bent) / np.maximum(profile, 0.1))

    # Color gradient from stem base to sunlit leaf tip + subtle half-fold shading
    base_arr = np.array(base_rgb, dtype=np.float32)
    tip_arr = np.array(tip_rgb, dtype=np.float32)
    grad = np.clip(u_clamped * 0.85 + (1.0 - np.abs(v_bent) / np.maximum(profile, 0.15)) * 0.15, 0.0, 1.0)
    leaf_rgb = base_arr[None, None, :] * (1.0 - grad[:, :, None]) + tip_arr[None, None, :] * grad[:, :, None]

    # Subtle fold lighting across midrib + brighter vein highlight + darker contact near stem
    fold_shade = np.where(v_bent >= 0.0, 1.06, 0.91)
    stem_ao = 0.78 + 0.22 * np.clip(u_clamped * 3.0, 0.0, 1.0)
    vein_hl = (midrib * 0.16 + vein * 0.10)[:, :, None]
    leaf_rgb = leaf_rgb * (fold_shade * stem_ao)[:, :, None] + np.array([0.08, 0.12, 0.04], dtype=np.float32)[None, None, :] * vein_hl
    leaf_rgb = np.clip(leaf_rgb, 0.0, 1.0)

    # Height for normal map
    pillow = np.clip(edge_dist / np.maximum(profile, 0.2), 0.0, 1.0)
    leaf_h = z_layer * 0.45 + 0.35 * np.sqrt(pillow) + 0.10 * midrib + 0.05 * vein

    dst = rgba[min_y:max_y + 1, min_x:max_x + 1]
    a = alpha[:, :, None]
    dst[:, :, :3] = dst[:, :, :3] * (1.0 - a) + leaf_rgb * a
    dst[:, :, 3] = np.clip(dst[:, :, 3] + alpha * (1.0 - dst[:, :, 3]), 0.0, 1.0)

    hb = height_buf[min_y:max_y + 1, min_x:max_x + 1]
    height_buf[min_y:max_y + 1, min_x:max_x + 1] = np.where(alpha > 0.35, leaf_h, hb)


def _height_to_normal(height_buf: np.ndarray, strength: float = 3.0) -> np.ndarray:
    """Convert scalar heightfield [0..1] to OpenGL tangent-space RGBA normal map."""
    gx = (np.roll(height_buf, -1, axis=1) - np.roll(height_buf, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(height_buf, -1, axis=0) - np.roll(height_buf, 1, axis=0)) * 0.5 * strength
    nx = -gx
    ny = gy
    nz = np.ones_like(height_buf)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx /= norm
    ny /= norm
    nz /= norm
    out = np.zeros((height_buf.shape[0], height_buf.shape[1], 4), dtype=np.float32)
    out[:, :, 0] = nx * 0.5 + 0.5
    out[:, :, 1] = ny * 0.5 + 0.5
    out[:, :, 2] = nz * 0.5 + 0.5
    out[:, :, 3] = 1.0
    return out


def generate_broadleaf_cluster(size: int = 512, seed: int = 101):
    """Generates an organic broadleaf oak/beech branch cluster for 3D tree alpha-cards."""
    rng = random.Random(seed)
    rgba = np.zeros((size, size, 4), dtype=np.float32)
    hbuf = np.zeros((size, size), dtype=np.float32)

    bark = (0.20, 0.14, 0.09)
    # Main forked twig skeleton (bottom center upward)
    branches = [
        ((0.50, 0.96), (0.50, 0.56), 0.015, 0.010),
        ((0.50, 0.56), (0.48, 0.18), 0.010, 0.004),
        ((0.50, 0.72), (0.24, 0.48), 0.009, 0.004),
        ((0.50, 0.68), (0.76, 0.46), 0.009, 0.004),
        ((0.49, 0.46), (0.26, 0.24), 0.007, 0.003),
        ((0.49, 0.44), (0.74, 0.24), 0.007, 0.003),
    ]
    for p0, p1, r0, r1 in branches:
        _draw_segment(rgba, hbuf, p0, p1, r0, r1, bark)

    # Rich layered leaves: back darker leaves first, then bright outer sunlit leaves
    leaf_specs = []
    # Anchor leaves along all twigs + lush fullness around center
    for b_idx, (p0, p1, _, _) in enumerate(branches):
        count = 6 if b_idx < 2 else 5
        for i in range(count):
            t = 0.25 + 0.72 * (i / max(count - 1, 1))
            bx = p0[0] + (p1[0] - p0[0]) * t + rng.uniform(-0.03, 0.03)
            by = p0[1] + (p1[1] - p0[1]) * t + rng.uniform(-0.03, 0.03)
            twig_ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            for side in (-1, 1):
                if i == count - 1 and side == 1:
                    ang = twig_ang + rng.uniform(-0.22, 0.22)
                else:
                    ang = twig_ang + side * rng.uniform(0.45, 1.05)
                length = rng.uniform(0.15, 0.22)
                width = length * rng.uniform(0.42, 0.56)
                layer = rng.uniform(0.15, 1.0)
                leaf_specs.append((layer, bx, by, length, width, ang))

    # Extra central filler leaves for lush silhouette without solid blobbiness
    for _ in range(12):
        bx = rng.uniform(0.30, 0.70)
        by = rng.uniform(0.24, 0.70)
        ang = rng.uniform(-math.pi, math.pi)
        length = rng.uniform(0.14, 0.20)
        width = length * rng.uniform(0.44, 0.56)
        leaf_specs.append((rng.uniform(0.2, 0.95), bx, by, length, width, ang))

    leaf_specs.sort(key=lambda s: s[0])
    for layer, bx, by, length, width, ang in leaf_specs:
        # Neutral-warm lush botanical green; vertex colors in Blender will add macro crown shading
        v = rng.uniform(-0.04, 0.05)
        base_rgb = (
            max(0.06, 0.14 + 0.08 * layer + v * 0.6),
            max(0.14, 0.28 + 0.14 * layer + v),
            max(0.05, 0.10 + 0.04 * layer + v * 0.4),
        )
        tip_rgb = (
            min(0.95, base_rgb[0] + 0.14 + 0.05 * layer),
            min(0.95, base_rgb[1] + 0.18 + 0.06 * layer),
            min(0.95, base_rgb[2] + 0.05),
        )
        _draw_leaf(
            rgba, hbuf, bx, by, length, width, ang,
            base_rgb=base_rgb, tip_rgb=tip_rgb,
            serration=0.09, serr_freq=6.0, z_layer=layer,
        )

    rgba = _dilate_alpha_rgb(rgba, iterations=14)
    normal = _height_to_normal(hbuf, strength=3.4)
    albedo_path = os.path.join(OUT_DIR, "leaf_broadleaf_albedo.png")
    normal_path = os.path.join(OUT_DIR, "leaf_broadleaf_normal.png")
    _save_rgba_png(albedo_path, rgba, is_srgb=True)
    _save_rgba_png(normal_path, normal, is_srgb=False)
    return albedo_path, normal_path


def generate_bush_cluster(size: int = 512, seed: int = 202):
    """Generates a dense pointed-leaf moss-bush cluster card matching deko-props.png."""
    rng = random.Random(seed)
    rgba = np.zeros((size, size, 4), dtype=np.float32)
    hbuf = np.zeros((size, size), dtype=np.float32)

    bark = (0.22, 0.15, 0.10)
    # Fan of woody twigs radiating from bottom-center
    for ang_deg in (-52, -24, 0, 26, 54):
        rad = math.radians(-90 + ang_deg)
        ln = rng.uniform(0.36, 0.56)
        p1 = (0.50 + math.cos(rad) * ln, 0.90 + math.sin(rad) * ln)
        _draw_segment(rgba, hbuf, (0.50, 0.92), p1, 0.012, 0.004, bark)

    leaves = []
    for _ in range(52):
        r = rng.uniform(0.06, 0.38)
        theta = rng.uniform(-math.pi * 0.92, -math.pi * 0.08)
        bx = 0.50 + math.cos(theta) * r * 1.05
        by = 0.80 + math.sin(theta) * r * 1.35
        ang = theta + rng.uniform(-0.55, 0.55)
        length = rng.uniform(0.13, 0.22)
        width = length * rng.uniform(0.36, 0.50)
        layer = rng.uniform(0.0, 1.0)
        leaves.append((layer, bx, by, length, width, ang))

    leaves.sort(key=lambda s: s[0])
    for layer, bx, by, length, width, ang in leaves:
        v = rng.uniform(-0.04, 0.04)
        base_rgb = (
            max(0.04, 0.10 + 0.07 * layer + v * 0.5),
            max(0.12, 0.24 + 0.14 * layer + v),
            max(0.06, 0.12 + 0.05 * layer + v * 0.5),
        )
        tip_rgb = (
            min(0.95, base_rgb[0] + 0.12 + 0.05 * layer),
            min(0.95, base_rgb[1] + 0.17 + 0.06 * layer),
            min(0.95, base_rgb[2] + 0.06),
        )
        _draw_leaf(
            rgba, hbuf, bx, by, length, width, ang,
            base_rgb=base_rgb, tip_rgb=tip_rgb,
            serration=0.06, serr_freq=5.0, z_layer=layer,
        )

    rgba = _dilate_alpha_rgb(rgba, iterations=14)
    normal = _height_to_normal(hbuf, strength=3.2)
    albedo_path = os.path.join(OUT_DIR, "leaf_bush_albedo.png")
    normal_path = os.path.join(OUT_DIR, "leaf_bush_normal.png")
    _save_rgba_png(albedo_path, rgba, is_srgb=True)
    _save_rgba_png(normal_path, normal, is_srgb=False)
    return albedo_path, normal_path


def generate_grass_tuft_card(size: int = 256, seed: int = 303):
    """Generates a crisp multi-blade arched meadow grass tuft alpha-card."""
    rng = random.Random(seed)
    rgba = np.zeros((size, size, 4), dtype=np.float32)
    hbuf = np.zeros((size, size), dtype=np.float32)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    blades = []
    for i in range(24):
        u_base = 0.24 + 0.52 * (i / 23.0) + rng.uniform(-0.025, 0.025)
        lean = (u_base - 0.50) * 0.95 + rng.uniform(-0.18, 0.18)
        height = rng.uniform(0.38, 0.84) * (1.0 - 0.30 * abs(u_base - 0.5) * 2.0)
        width = rng.uniform(0.018, 0.032)
        layer = rng.uniform(0.1, 1.0)
        blades.append((layer, u_base, lean, height, width))

    blades.sort(key=lambda b: b[0])
    for layer, u_base, lean, height, width in blades:
        # Parameter t along height from bottom (y=0.98) upward
        t = (0.98 - yy) / max(height, 0.05)
        in_t = (t >= 0.0) & (t <= 1.0)
        tc = np.clip(t, 0.0, 1.0)
        # Parabolic graceful outward arch
        spine_x = u_base + lean * (tc ** 1.65) * height
        half_w = width * (1.0 - tc ** 1.15)
        dist = np.abs(xx - spine_x)
        alpha = np.where(in_t, np.clip((half_w - dist) * size * 0.9 + 0.5, 0.0, 1.0), 0.0)
        base_rgb = np.array([0.13 + 0.03 * layer, 0.22 + 0.07 * layer, 0.07 + 0.02 * layer], dtype=np.float32)
        tip_rgb = np.array([0.36 + 0.14 * layer, 0.50 + 0.14 * layer, 0.16 + 0.05 * layer], dtype=np.float32)
        col = base_rgb[None, None, :] * (1.0 - tc[:, :, None]) + tip_rgb[None, None, :] * tc[:, :, None]
        a = alpha[:, :, None]
        rgba[:, :, :3] = rgba[:, :, :3] * (1.0 - a) + col * a
        rgba[:, :, 3] = np.clip(rgba[:, :, 3] + alpha * (1.0 - rgba[:, :, 3]), 0.0, 1.0)

    rgba = _dilate_alpha_rgb(rgba, iterations=10)
    albedo_path = os.path.join(OUT_DIR, "grass_tuft_albedo.png")
    _save_rgba_png(albedo_path, rgba, is_srgb=True)
    return albedo_path


def generate_all_foliage_textures():
    os.makedirs(OUT_DIR, exist_ok=True)
    b_alb, b_nrm = generate_broadleaf_cluster()
    u_alb, u_nrm = generate_bush_cluster()
    g_alb = generate_grass_tuft_card()
    print("[FoliageGen] Generated:", b_alb, b_nrm, u_alb, u_nrm, g_alb)
    return {
        "broadleaf_albedo": b_alb,
        "broadleaf_normal": b_nrm,
        "bush_albedo": u_alb,
        "bush_normal": u_nrm,
        "grass_albedo": g_alb,
    }


if __name__ == "__main__":
    generate_all_foliage_textures()
