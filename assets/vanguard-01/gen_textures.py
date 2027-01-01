"""
gen_textures.py — Procedural UV decal texture generator for Vanguard-01 (runs inside Blender Python using numpy).

Generates assets/vanguard-01/textures/shoulder_07_orange.png (1024x1024 RGBA)
matching Mat_Armor_Orange linear (0.48, 0.160, 0.042) with crisp distressed
military stencil "07" centered on the plate.
"""

import os
import bpy
import numpy as np


def _lin_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)


def _value_noise(h, w, scale, seed=0):
    rng = np.random.default_rng(seed)
    gh = max(2, h // scale)
    gw = max(2, w // scale)
    grid = rng.random((gh + 1, gw + 1), dtype=np.float32)
    yy = np.linspace(0, gh, h, endpoint=False, dtype=np.float32)
    xx = np.linspace(0, gw, w, endpoint=False, dtype=np.float32)
    yi = yy.astype(np.int32)
    xi = xx.astype(np.int32)
    yf = (yy - yi)[:, None]
    xf = (xx - xi)[None, :]
    # smoothstep
    yf = yf * yf * (3.0 - 2.0 * yf)
    xf = xf * xf * (3.0 - 2.0 * xf)
    v00 = grid[yi[:, None], xi[None, :]]
    v10 = grid[yi[:, None], xi[None, :] + 1]
    v01 = grid[yi[:, None] + 1, xi[None, :]]
    v11 = grid[yi[:, None] + 1, xi[None, :] + 1]
    return (v00 * (1 - xf) + v10 * xf) * (1 - yf) + (v01 * (1 - xf) + v11 * xf) * yf


def _rounded_box_sdf(px, py, cx, cy, hw, hh, r=0.0):
    qx = np.abs(px - cx) - (hw - r)
    qy = np.abs(py - cy) - (hh - r)
    return np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0) - r


def _segment_sdf(px, py, ax, ay, bx, by, radius):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    denom = vx * vx + vy * vy
    t = np.clip((wx * vx + wy * vy) / max(denom, 1e-8), 0.0, 1.0)
    dx = wx - vx * t
    dy = wy - vy * t
    return np.hypot(dx, dy) - radius


def generate_shoulder_07_texture(out_path, size=1024):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    # Coordinate grid: u in [0, 1] left-to-right, v in [0, 1] bottom-to-top (Blender image row 0 is bottom!)
    u = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]

    # Exact base armor orange matching Mat_Armor_Orange linear (0.360, 0.092, 0.018)
    base_lin = np.array([0.360, 0.092, 0.018], dtype=np.float32)
    base_srgb = _lin_to_srgb(base_lin)

    # Subtle painted-metal mottling (multi-scale value noise)
    n_lo = _value_noise(size, size, 128, seed=11)
    n_mid = _value_noise(size, size, 32, seed=23)
    n_hi = _value_noise(size, size, 8, seed=37)
    mottle = (n_lo * 0.55 + n_mid * 0.30 + n_hi * 0.15) - 0.5  # [-0.5, 0.5]

    img = np.ones((size, size, 4), dtype=np.float32)
    # Keep subtle brightness variation centered around exact orange sRGB (no edge vignette so fallback UVs blend seamlessly)
    shade = 1.0 + mottle * 0.07
    img[:, :, 0] = np.clip(base_srgb[0] * shade, 0.0, 1.0)
    img[:, :, 1] = np.clip(base_srgb[1] * shade, 0.0, 1.0)
    img[:, :, 2] = np.clip(base_srgb[2] * shade, 0.0, 1.0)

    # --- Construct Bold Military Stencil "07" centered around (0.50, 0.50) ---
    # Digit '0': tall bold chamfered ring minus inner hole, with crisp top/bottom stencil cut
    c0x, c0y = 0.335, 0.50
    outer0 = _rounded_box_sdf(u, v, c0x, c0y, hw=0.132, hh=0.255, r=0.056)
    inner0 = _rounded_box_sdf(u, v, c0x, c0y, hw=0.060, hh=0.172, r=0.024)
    d0 = np.maximum(outer0, -inner0)
    cut_top = np.maximum(np.abs(u - c0x) - 0.015, -(v - (c0y + 0.13)))
    cut_bot = np.maximum(np.abs(u - c0x) - 0.015, (v - (c0y - 0.13)))
    d0 = np.maximum(d0, -cut_top)
    d0 = np.maximum(d0, -cut_bot)

    # Digit '7': bold flat top bar + angled diagonal leg + downward serif
    c7x, c7y = 0.665, 0.50
    top7 = _rounded_box_sdf(u, v, c7x, c7y + 0.217, hw=0.134, hh=0.038, r=0.009)
    diag7 = _segment_sdf(u, v, c7x + 0.095, c7y + 0.198, c7x - 0.052, c7y - 0.220, radius=0.040)
    serif7 = _rounded_box_sdf(u, v, c7x - 0.112, c7y + 0.180, hw=0.024, hh=0.042, r=0.007)
    diag7 = np.maximum(diag7, np.maximum((c7y - 0.255) - v, v - (c7y + 0.255)))
    notch7 = _rounded_box_sdf(u, v, c7x + 0.062, c7y + 0.168, hw=0.108, hh=0.009, r=0.001)
    d7 = np.minimum(np.minimum(top7, serif7), diag7)
    d7 = np.maximum(d7, -notch7)

    sdf = np.minimum(d0, d7)
    # Soft anti-aliased edge
    aa = 2.0 / size
    mask = np.clip(0.5 - sdf / aa, 0.0, 1.0)

    # Subtle distressed military paint weathering (light micro-chips on stencil)
    chip_noise = _value_noise(size, size, 12, seed=91) * 0.6 + _value_noise(size, size, 4, seed=105) * 0.4
    wear = np.clip((chip_noise - 0.18) / 0.14, 0.0, 1.0)
    # Stronger paint integrity inside, slight chipping near edges
    edge_band = np.clip(-sdf / 0.014, 0.0, 1.0)
    alpha_paint = mask * (0.68 + 0.32 * edge_band) * (0.86 + 0.14 * wear)
    alpha_paint = np.where(chip_noise < 0.22, alpha_paint * 0.45, alpha_paint)
    alpha_paint = np.clip(alpha_paint, 0.0, 0.96)

    stencil_srgb = np.array([0.855, 0.825, 0.765], dtype=np.float32) * (0.95 + mottle * 0.06)[:, :, None]
    stencil_srgb = np.clip(stencil_srgb, 0.0, 1.0)

    img[:, :, :3] = img[:, :, :3] * (1.0 - alpha_paint[:, :, None]) + stencil_srgb * alpha_paint[:, :, None]
    img[:, :, 3] = 1.0

    # Save via Blender Image API (linear/sRGB PNG)
    bl_img = bpy.data.images.new("shoulder_07_orange", width=size, height=size, alpha=True)
    bl_img.colorspace_settings.name = 'sRGB'
    bl_img.pixels.foreach_set(img.ravel())
    bl_img.filepath_raw = out_path
    bl_img.file_format = 'PNG'
    bl_img.save()
    bl_img.pack()
    print(f"[gen_textures] Generated & packed {out_path} ({size}x{size})")
    return bl_img


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", "shoulder_07_orange.png")
    generate_shoulder_07_texture(out)
