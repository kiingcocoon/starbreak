"""
Generate high-detail 2K procedural industrial sci-fi PBR texture sets
(Albedo, Normal, ORM = Occlusion/Roughness/Metallic) for the Starbreak Launch Bay:
  1. bay_wall_*   : Heavy riveted bulkhead armor panels, ventilation louvers, grime, amber hazard stripe
  2. bay_deck_*   : Brushed dark-titanium hangar floor plates, grating panels, panel seams, oil/wear variation
  3. bay_runway_* : Catapult runway deck with recessed rail trenches, luminous painted chevrons (>>>), wear streaks

Run:
    python3 assets/launch-bay/generate_textures.py
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEX_DIR = os.path.join(REPO_ROOT, "assets", "launch-bay", "textures")


def height_to_normal(height_f32, strength=2.6):
    """Convert [0..1] float32 heightmap into tangent-space RGB normal map (uint8)."""
    # Sobel-like central differences with wrap-around for tileable textures
    dx = (np.roll(height_f32, -1, axis=1) - np.roll(height_f32, 1, axis=1)) * strength
    dy = (np.roll(height_f32, -1, axis=0) - np.roll(height_f32, 1, axis=0)) * strength
    dz = np.ones_like(height_f32)
    norm = np.sqrt(dx * dx + dy * dy + dz * dz) + 1e-6
    nx = (-dx / norm) * 0.5 + 0.5
    ny = (-dy / norm) * 0.5 + 0.5
    nz = (dz / norm) * 0.5 + 0.5
    rgb = np.stack([nx, ny, nz], axis=-1)
    return (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)


def multi_scale_noise(size, seed=42):
    """Tileable multi-octave brushed/grime metal noise in [0..1]."""
    rng = np.random.default_rng(seed)
    out = np.zeros((size, size), dtype=np.float32)
    for scale, weight in ((8, 0.35), (24, 0.30), (64, 0.20), (192, 0.15)):
        grid = rng.random((scale, scale)).astype(np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8), mode="L").resize((size, size), Image.BICUBIC)
        out += (np.asarray(im, dtype=np.float32) / 255.0) * weight
    return np.clip(out, 0.0, 1.0)


def save_pbr_set(prefix, albedo_u8, height_f32, rough_f32, metal_f32, ao_f32, normal_strength=2.8):
    os.makedirs(TEX_DIR, exist_ok=True)
    Image.fromarray(albedo_u8, mode="RGB").save(
        os.path.join(TEX_DIR, f"{prefix}_albedo.jpg"), "JPEG", quality=90, optimize=True
    )
    normal_u8 = height_to_normal(height_f32, strength=normal_strength)
    Image.fromarray(normal_u8, mode="RGB").save(
        os.path.join(TEX_DIR, f"{prefix}_normal.jpg"), "JPEG", quality=90, optimize=True
    )
    orm = np.stack([
        np.clip(ao_f32, 0.0, 1.0),
        np.clip(rough_f32, 0.0, 1.0),
        np.clip(metal_f32, 0.0, 1.0),
    ], axis=-1)
    Image.fromarray((orm * 255.0).astype(np.uint8), mode="RGB").save(
        os.path.join(TEX_DIR, f"{prefix}_orm.png"), "PNG", optimize=True
    )
    print(f"[Textures] Saved {prefix}_albedo.jpg / _normal.jpg / _orm.png")


def build_wall_textures(size=1024):
    """Heavy industrial bulkhead wall panels: armor plates, recessed seams, louvers, rivets, subtle grime."""
    noise = multi_scale_noise(size, seed=101)
    # Vertical brushed-metal & gravity grime streaks
    streak = multi_scale_noise(size, seed=102)
    streak_im = Image.fromarray((streak * 255).astype(np.uint8)).resize((size // 8, size), Image.BICUBIC).resize((size, size), Image.BICUBIC)
    streak = np.asarray(streak_im, dtype=np.float32) / 255.0

    # Base dark gunmetal-slate armor
    albedo = np.zeros((size, size, 3), dtype=np.float32)
    albedo[..., 0] = 0.14 + 0.06 * noise - 0.03 * streak
    albedo[..., 1] = 0.16 + 0.06 * noise - 0.03 * streak
    albedo[..., 2] = 0.20 + 0.07 * noise - 0.03 * streak

    height = np.full((size, size), 0.55, dtype=np.float32) + (noise - 0.5) * 0.04
    rough = np.full((size, size), 0.34, dtype=np.float32) + (noise - 0.5) * 0.14 + streak * 0.08
    metal = np.full((size, size), 0.84, dtype=np.float32) - streak * 0.10
    ao = np.full((size, size), 1.0, dtype=np.float32)

    # Draw modular bulkhead panels & seams onto height/albedo masks
    h_im = Image.fromarray((np.clip(height, 0, 1) * 255).astype(np.uint8), mode="L")
    a_im = Image.fromarray((np.clip(albedo, 0, 1) * 255).astype(np.uint8), mode="RGB")
    ao_im = Image.fromarray((ao * 255).astype(np.uint8), mode="L")
    dh, da, dao = ImageDraw.Draw(h_im), ImageDraw.Draw(a_im), ImageDraw.Draw(ao_im)

    # Grid of armored bulkhead plates (4x4 with varied sub-panels)
    step = size // 4
    for gx in range(4):
        for gy in range(4):
            x0, y0 = gx * step, gy * step
            x1, y1 = x0 + step, y0 + step
            # Subtle per-panel tone shift for authentic riveted steel look
            shade = ((gx * 7 + gy * 13) % 5 - 2) * 5
            base_c = (int(42 + shade), int(48 + shade), int(58 + shade))
            da.rectangle([x0 + 5, y0 + 5, x1 - 5, y1 - 5], fill=None, outline=(72 + shade, 82 + shade, 96 + shade), width=2)
            # Deep recessed panel seam
            dh.rectangle([x0, y0, x1 - 1, y1 - 1], outline=40, width=5)
            dao.rectangle([x0, y0, x1 - 1, y1 - 1], outline=110, width=7)
            da.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(18, 22, 28), width=4)

            # Corner bolts / rivets
            for rx in (x0 + 18, x1 - 18):
                for ry in (y0 + 18, y1 - 18):
                    dh.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=215)
                    da.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=(92, 102, 116))

            # Ventilation louvers on alternating panels
            if (gx + gy) % 3 == 0:
                lx0, lx1 = x0 + 34, x1 - 34
                ly0, ly1 = y0 + 56, y1 - 56
                dh.rectangle([lx0 - 4, ly0 - 4, lx1 + 4, ly1 + 4], fill=70)
                dao.rectangle([lx0 - 4, ly0 - 4, lx1 + 4, ly1 + 4], fill=135)
                da.rectangle([lx0 - 2, ly0 - 2, lx1 + 2, ly1 + 2], fill=(22, 26, 34))
                for ly in range(ly0 + 4, ly1 - 4, 14):
                    dh.rectangle([lx0, ly, lx1, ly + 6], fill=185)
                    da.rectangle([lx0, ly, lx1, ly + 5], fill=(56, 64, 78))

    # Horizontal industrial safety-orange accent stripe band across bottom 8% of tile
    sy0, sy1 = int(size * 0.88), int(size * 0.94)
    da.rectangle([0, sy0, size, sy1], fill=(168, 72, 18))
    dh.rectangle([0, sy0 - 2, size, sy0 + 2], fill=55)
    dh.rectangle([0, sy1 - 2, size, sy1 + 2], fill=55)
    # Diagonal dark hazard stripes inside band
    for hx in range(-size, size * 2, 48):
        da.polygon([(hx, sy1), (hx + 22, sy1), (hx + 42, sy0), (hx + 20, sy0)], fill=(28, 30, 34))

    h_im = h_im.filter(ImageFilter.GaussianBlur(radius=0.8))
    ao_im = ao_im.filter(ImageFilter.GaussianBlur(radius=1.8))

    albedo_u8 = np.asarray(a_im, dtype=np.uint8)
    # Blend subtle procedural grime/noise back into drawn albedo
    albedo_f = albedo_u8.astype(np.float32) / 255.0
    albedo_f = np.clip(albedo_f * (0.88 + 0.24 * noise[..., None] - 0.10 * streak[..., None]), 0.0, 1.0)
    # Painted orange band is less metallic & slightly rougher
    band_mask = np.zeros((size, size), dtype=np.float32)
    band_mask[sy0:sy1, :] = 1.0
    metal = metal * (1.0 - band_mask * 0.65)
    rough = np.clip(rough + band_mask * 0.10, 0.16, 0.62)

    save_pbr_set(
        "bay_wall",
        (albedo_f * 255).astype(np.uint8),
        np.asarray(h_im, dtype=np.float32) / 255.0,
        rough,
        metal,
        np.asarray(ao_im, dtype=np.float32) / 255.0,
        normal_strength=3.0,
    )


def build_deck_textures(size=1024):
    """Dark brushed titanium hangar floor plates with anti-slip grating, bolted seams, & metallic wear."""
    noise = multi_scale_noise(size, seed=202)
    rough = np.full((size, size), 0.26, dtype=np.float32) + (noise - 0.5) * 0.16
    metal = np.full((size, size), 0.88, dtype=np.float32)
    height = np.full((size, size), 0.55, dtype=np.float32)

    h_im = Image.fromarray((height * 255).astype(np.uint8), mode="L")
    a_im = Image.new("RGB", (size, size), (34, 40, 50))
    ao_im = Image.new("L", (size, size), 255)
    dh, da, dao = ImageDraw.Draw(h_im), ImageDraw.Draw(a_im), ImageDraw.Draw(ao_im)

    step = size // 4
    for gx in range(4):
        for gy in range(4):
            x0, y0 = gx * step, gy * step
            x1, y1 = x0 + step, y0 + step
            dv = ((gx * 5 + gy * 11) % 4 - 1) * 4
            da.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=(34 + dv, 40 + dv, 52 + dv), outline=(66, 76, 92), width=2)
            dh.rectangle([x0, y0, x1 - 1, y1 - 1], outline=30, width=5)
            dao.rectangle([x0, y0, x1 - 1, y1 - 1], outline=100, width=8)

            # Anti-slip industrial grating strip inside alternating deck tiles
            if (gx + gy) % 2 == 0:
                gx0, gy0, gx1, gy1 = x0 + 28, y0 + 28, x1 - 28, y1 - 28
                dh.rectangle([gx0, gy0, gx1, gy1], fill=75)
                dao.rectangle([gx0, gy0, gx1, gy1], fill=150)
                da.rectangle([gx0, gy0, gx1, gy1], fill=(20, 24, 32))
                for y in range(gy0 + 6, gy1 - 4, 12):
                    dh.rectangle([gx0 + 4, y, gx1 - 4, y + 4], fill=195)
                    da.rectangle([gx0 + 4, y, gx1 - 4, y + 4], fill=(54, 64, 78))
                for x in range(gx0 + 18, gx1 - 8, 36):
                    dh.rectangle([x, gy0 + 4, x + 5, gy1 - 4], fill=195)
                    da.rectangle([x, gy0 + 4, x + 5, gy1 - 4], fill=(54, 64, 78))

    h_im = h_im.filter(ImageFilter.GaussianBlur(radius=0.7))
    ao_im = ao_im.filter(ImageFilter.GaussianBlur(radius=1.6))

    albedo_f = (np.asarray(a_im, dtype=np.float32) / 255.0) * (0.85 + 0.30 * noise[..., None])
    save_pbr_set(
        "bay_deck",
        (np.clip(albedo_f, 0, 1) * 255).astype(np.uint8),
        np.asarray(h_im, dtype=np.float32) / 255.0,
        np.clip(rough, 0.14, 0.48),
        metal,
        np.asarray(ao_im, dtype=np.float32) / 255.0,
        normal_strength=3.2,
    )


def build_runway_textures(size=1024):
    """Catapult runway deck texture (tiles along Y): dark steel deck, brushed tire/skid tracks,
    painted forward launch chevrons (>>>), amber-black safety margins, & recessed coil grates."""
    noise = multi_scale_noise(size, seed=303)
    # Longitudinal launch-skid wear streaks along Y
    skid = multi_scale_noise(size, seed=304)
    skid_im = Image.fromarray((skid * 255).astype(np.uint8)).resize((size // 12, size), Image.BICUBIC).resize((size, size), Image.BICUBIC)
    skid = np.asarray(skid_im, dtype=np.float32) / 255.0

    h_im = Image.new("L", (size, size), 145)
    a_im = Image.new("RGB", (size, size), (30, 36, 46))
    ao_im = Image.new("L", (size, size), 255)
    dh, da, dao = ImageDraw.Draw(h_im), ImageDraw.Draw(a_im), ImageDraw.Draw(ao_im)

    # Transverse deck plate expansion joints (4 segments per tile)
    for gy in range(0, size, size // 4):
        dh.rectangle([0, gy, size, gy + 5], fill=35)
        dao.rectangle([0, gy, size, gy + 9], fill=110)
        da.rectangle([0, gy, size, gy + 4], fill=(16, 20, 26))

    # Central recessed electromagnetic coil grating channel (middle 28% width)
    cx0, cx1 = int(size * 0.36), int(size * 0.64)
    dh.rectangle([cx0, 0, cx1, size], fill=75)
    dao.rectangle([cx0, 0, cx1, size], fill=150)
    da.rectangle([cx0, 0, cx1, size], fill=(22, 27, 36))
    for y in range(10, size, 24):
        dh.rectangle([cx0 + 10, y, cx1 - 10, y + 8], fill=190)
        da.rectangle([cx0 + 10, y, cx1 - 10, y + 7], fill=(52, 62, 76))

    # Painted forward-pointing launch chevrons (>>>) in subtle bright-cyan/off-white stencil
    for cy in (size // 4, 3 * size // 4):
        pts = [
            (size // 2, cy - 60),
            (size // 2 + 125, cy + 45),
            (size // 2 + 125, cy + 78),
            (size // 2, cy - 26),
            (size // 2 - 125, cy + 78),
            (size // 2 - 125, cy + 45),
        ]
        da.polygon(pts, fill=(145, 195, 215))

    # Left & right yellow-orange industrial warning margins near outer runway edges
    for mx0, mx1 in ((int(size * 0.04), int(size * 0.085)), (int(size * 0.915), int(size * 0.96))):
        da.rectangle([mx0, 0, mx1, size], fill=(176, 86, 20))
        for y in range(-size, size * 2, 64):
            da.polygon([(mx0, y), (mx1, y + 26), (mx1, y + 54), (mx0, y + 28)], fill=(26, 28, 34))

    h_im = h_im.filter(ImageFilter.GaussianBlur(radius=0.8))
    ao_im = ao_im.filter(ImageFilter.GaussianBlur(radius=1.8))

    albedo_f = (np.asarray(a_im, dtype=np.float32) / 255.0) * (0.86 + 0.22 * noise[..., None] - 0.08 * skid[..., None])
    rough = np.clip(0.24 + (noise - 0.5) * 0.14 - 0.06 * skid, 0.13, 0.46)
    metal = np.full((size, size), 0.86, dtype=np.float32)

    save_pbr_set(
        "bay_runway",
        (np.clip(albedo_f, 0, 1) * 255).astype(np.uint8),
        np.asarray(h_im, dtype=np.float32) / 255.0,
        rough,
        metal,
        np.asarray(ao_im, dtype=np.float32) / 255.0,
        normal_strength=3.0,
    )


if __name__ == "__main__":
    build_wall_textures(1024)
    build_deck_textures(1024)
    build_runway_textures(1024)
    print("[Textures] All Launch Bay PBR texture sets generated!")
