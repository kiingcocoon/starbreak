"""
process_vanguard_01.py — Process uploaded Hunyuan3D 一号机.fbx into a full-body
articulated, Starbreak-rig-compatible, PBR-repaired Vanguard-01 (.blend & .glb).

Pipeline:
  1. Import 一号机.fbx, strip C4D camera, bake transforms (+Z up, -Y front, +X left),
     triangulate only n-gons (keeping all 11,229 clean quads & UVs), center X, ground Z=0.
  2. Fix C4D gamma-crushed 4K diffuse + mis-wired shininess/alpha/normal maps into
     clean compressed 2K/1K PBR textures (baseColor JPEG, ORM metallicRoughness, cyan emissive).
  3. Bisect central body (waist & backpack seam) and thigh/shin shells (knee crease) with
     solid dark-UV interior caps; classify all 76 loose components into Starbreak joint tree.
  4. Align Barrel_L/R local +Z down exact barrel axis (for clean rotation.z spin) with subtle
     proportion match (X/Y * 1.08, Z * 0.86) and place Thruster_L/R & Muzzle_L/R empties.
  5. Bake uniform scale (~5.26x so Pelvis Z = 2.84 m, matching index.html uK loader).
  6. Export vanguard-01.blend, vanguard-01.glb, and render full verification suite.
"""

import math
import os
import subprocess
import sys
import bpy
import numpy as np
from mathutils import Matrix, Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")
if ASSETS_DIR not in sys.path:
    sys.path.insert(0, ASSETS_DIR)

import mech_rig_utils as mru

FBX_PATH = os.path.join(REPO_ROOT, "一号机.fbx")
REF_IMG = os.path.join(REPO_ROOT, "docs", "icarus", "art", "vanguard-01.png")
TEX_DIR = os.path.join(SCRIPT_DIR, "textures")
RENDER_DIR = os.path.join(SCRIPT_DIR, "renders")
BLEND_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.blend")
GLB_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.glb")

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

TARGET_PELVIS_Z = 2.84  # matches orig_vanguard.glb & index.html uK (+2.84)


# ---------------------------------------------------------------------------
# Texture Repair & PBR Packing (C4D gamma lift + ORM + cyan visor emissive)
# ---------------------------------------------------------------------------
def _img_to_np(bl_img):
    w, h = bl_img.size[0], bl_img.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    bl_img.pixels.foreach_get(buf)
    return buf.reshape((h, w, 4))


def _save_np_image(arr, out_path, colorspace='Non-Color', size=None):
    h, w, _ = arr.shape
    bl = bpy.data.images.new(os.path.basename(out_path), width=w, height=h, alpha=True)
    bl.colorspace_settings.name = colorspace
    bl.pixels.foreach_set(np.clip(arr, 0.0, 1.0).ravel())
    if size is not None and (w, h) != size:
        bl.scale(size[0], size[1])
    bl.filepath_raw = out_path
    bl.file_format = 'PNG'
    bl.save()
    return bl


def _pil_png_to_jpeg(png_path, jpg_path, size=(2048, 2048), quality=90):
    code = (
        f"from PIL import Image; "
        f"im=Image.open({png_path!r}).convert('RGB').resize({size!r}, Image.LANCZOS); "
        f"im.save({jpg_path!r}, 'JPEG', quality={quality}, optimize=True)"
    )
    subprocess.run(["python3", "-c", code], check=True)


def build_repaired_material():
    raw_diff = None
    raw_shin = None
    for im in bpy.data.images:
        nm = im.name.lower()
        if "diffuse" in nm and not nm.endswith(".001") and raw_diff is None:
            raw_diff = im
        elif "shininess" in nm and raw_shin is None:
            raw_shin = im
    assert raw_diff is not None, "Missing Material_diffuse.png inside 一号机.fbx!"

    # Ensure raw diffuse is read as raw sRGB byte values without double-transform
    diff_srgb = _img_to_np(raw_diff)
    if diff_srgb.shape[0] > 2048:
        # Downsample inside Blender first for speed & memory
        raw_diff.scale(2048, 2048)
        diff_srgb = _img_to_np(raw_diff)

    # Note: Blender loads sRGB PNG into float pixels in sRGB-encoded space when colorspace='sRGB' via pixels?
    # Let's check mean value to avoid double gamma!
    rgb = diff_srgb[:, :, :3].copy()
    mean_lum = float(np.mean(rgb))
    print(f"[Vanguard-01] Raw diffuse mean={mean_lum:.4f}, p95={np.percentile(rgb, 95):.4f}")

    # Lift crushed C4D linear-saved gamma so orange matches vanguard-01.png & gunmetal lifts to charcoal
    rgb_lift = np.clip(np.power(np.clip(rgb, 0.0, 1.0), 1.0 / 1.58) * 1.12, 0.0, 1.0)
    print(f"[Vanguard-01] Lifted diffuse mean={np.mean(rgb_lift):.4f}, p95={np.percentile(rgb_lift, 95):.4f}")

    rgba_bc = np.ones((rgb_lift.shape[0], rgb_lift.shape[1], 4), dtype=np.float32)
    rgba_bc[:, :, :3] = rgb_lift

    bc_png_tmp = os.path.join(TEX_DIR, "_tmp_vanguard_bc.png")
    bc_jpg = os.path.join(TEX_DIR, "vanguard_basecolor.jpg")
    _save_np_image(rgba_bc, bc_png_tmp, colorspace='sRGB', size=(2048, 2048))
    _pil_png_to_jpeg(bc_png_tmp, bc_jpg, size=(2048, 2048), quality=90)
    os.remove(bc_png_tmp)

    # Compute 1024x1024 ORM (G=Roughness, B=Metallic) & Cyan Emissive
    raw_diff.scale(1024, 1024)
    d1k_raw = _img_to_np(raw_diff)[:, :, :3]
    d1k = np.clip(np.power(np.clip(d1k_raw, 0.0, 1.0), 1.0 / 1.58) * 1.12, 0.0, 1.0)

    cmax = np.max(d1k, axis=2)
    cmin = np.min(d1k, axis=2)
    sat = cmax - cmin

    if raw_shin is not None:
        raw_shin.scale(1024, 1024)
        shin = _img_to_np(raw_shin)[:, :, 0]
        shin_mod = (shin - np.mean(shin)) * 0.14
    else:
        shin_mod = 0.0

    # Crisp metallic PBR: gunmetal/steel high metallic (0.90) & glossy-satin roughness (0.24),
    # painted orange/tan armor metallic satin lacquer (0.30 metallic, 0.32 roughness)
    is_metal = np.clip((0.16 - sat) / 0.08, 0.0, 1.0)
    metallic = 0.30 * (1.0 - is_metal) + 0.90 * is_metal
    roughness = np.clip((0.33 * (1.0 - is_metal) + 0.23 * is_metal) + shin_mod, 0.16, 0.50)

    orm = np.ones((1024, 1024, 4), dtype=np.float32)
    orm[:, :, 0] = 1.0        # AO placeholder
    orm[:, :, 1] = roughness  # glTF G = Roughness
    orm[:, :, 2] = metallic   # glTF B = Metallic
    orm_path = os.path.join(TEX_DIR, "vanguard_orm.png")
    _save_np_image(orm, orm_path, colorspace='Non-Color')

    # Emissive cyan visor mask (from lifted diffuse where blue & green dominate strongly over red)
    r, g, b = d1k[:, :, 0], d1k[:, :, 1], d1k[:, :, 2]
    em_mask = ((b > 0.45) & (g > 0.40) & ((b - r) > 0.16)).astype(np.float32)
    print(f"[Vanguard-01] Visor emissive masked pixels (1024^2): {int(np.sum(em_mask))}")

    em = np.zeros((1024, 1024, 4), dtype=np.float32)
    em[:, :, 0] = em_mask * 0.25
    em[:, :, 1] = em_mask * 0.90
    em[:, :, 2] = em_mask * 1.00
    em[:, :, 3] = 1.0
    em_path = os.path.join(TEX_DIR, "vanguard_emissive.png")
    _save_np_image(em, em_path, colorspace='sRGB')

    # Load clean packed images into Blender and wire a single glTF-native Principled BSDF
    img_bc = bpy.data.images.load(bc_jpg, check_existing=False)
    img_bc.colorspace_settings.name = 'sRGB'
    img_bc.pack()

    img_orm = bpy.data.images.load(orm_path, check_existing=False)
    img_orm.colorspace_settings.name = 'Non-Color'
    img_orm.pack()

    img_em = bpy.data.images.load(em_path, check_existing=False)
    img_em.colorspace_settings.name = 'sRGB'
    img_em.pack()

    mat = bpy.data.materials.new("Vanguard Alloy")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)

    tex_bc = nt.nodes.new("ShaderNodeTexImage")
    tex_bc.image = img_bc
    tex_bc.location = (-260, 220)

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    tex_orm.location = (-440, -60)

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-140, -60)

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.image = img_em
    tex_em.location = (-260, -340)

    nt.links.new(tex_bc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 3.5
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Remove old imported material & raw images so GLB stays super clean & small
    for m in list(bpy.data.materials):
        if m != mat:
            bpy.data.materials.remove(m, do_unlink=True)
    keep_imgs = {img_bc, img_orm, img_em}
    for im in list(bpy.data.images):
        if im not in keep_imgs:
            bpy.data.images.remove(im, do_unlink=True)

    return mat


# ---------------------------------------------------------------------------
# Full-Body Component Classification & Surgical Cuts (All 76 parts!)
# ---------------------------------------------------------------------------
def classify_and_rig(mesh_obj, mat):
    parts = mru.extract_loose_parts(mesh_obj)
    print(f"[Vanguard-01] Extracted {len(parts)} loose components.")

    buckets = {
        "Pelvis": [], "Torso": [], "Head": [], "Backpack": [],
        "Shoulder_L": [], "Shoulder_R": [],
        "Elbow_L": [], "Elbow_R": [],
        "Gun_L": [], "Gun_R": [],
        "Barrel_L": [], "Barrel_R": [],
        "Hip_L": [], "Hip_R": [],
        "Knee_L": [], "Knee_R": [],
        "Ankle_L": [], "Ankle_R": [],
    }
    breech_centers = {"L": [], "R": []}
    muzzle_centers = {"L": [], "R": []}

    for p in parts:
        bm = p["bm"]
        nv = p["verts"]
        c = p["center"]
        mn, mx = p["min"], p["max"]
        side = "L" if c.x >= 0 else "R"

        # 1. Central body (v > 1000): waist cut -> Pelvis vs upper; back cut -> Backpack vs Torso
        if nv > 1000:
            upper, lower = mru.bisect_bmesh_clean(bm, (0.0, 0.0, 0.622), (0.0, 0.0, 1.0))
            rear, front = mru.bisect_bmesh_clean(upper, (0.0, 0.132, 0.750), (0.0, 1.0, 0.0))
            buckets["Pelvis"].append(lower)
            buckets["Torso"].append(front)
            buckets["Backpack"].append(rear)
            upper.free()
            bm.free()
            print(f"  [CUT] Central body v={nv} -> Pelvis + Torso + Backpack")
            continue

        # 2. Long thigh+shin leg shells spanning knee (Z<0.25 and Z>0.45)
        if mn.z < 0.25 and mx.z > 0.45 and abs(c.x) < 0.25:
            upper_l, lower_l = mru.bisect_bmesh_clean(bm, (0.0, 0.0, 0.368), (0.0, 0.0, 1.0))
            buckets[f"Hip_{side}"].append(upper_l)
            buckets[f"Knee_{side}"].append(lower_l)
            bm.free()
            print(f"  [CUT] Leg shell {side} v={nv} -> Hip_{side} + Knee_{side}")
            continue

        # 3. Remaining loose components
        if c.y > 0.155 and c.z > 0.65:
            buckets["Backpack"].append(bm)
        elif abs(c.x) < 0.095 and c.z > 0.835 and c.y <= 0.155:
            buckets["Head"].append(bm)
        elif abs(c.x) < 0.145 and 0.625 <= c.z <= 0.875 and c.y <= 0.155:
            buckets["Torso"].append(bm)
        elif abs(c.x) > 0.22 and c.y < -0.18:
            buckets[f"Barrel_{side}"].append(bm)
            if c.y < -0.35:
                muzzle_centers[side].append(c)
        elif abs(c.x) > 0.22 and -0.18 <= c.y < -0.105:
            buckets[f"Gun_{side}"].append(bm)
            breech_centers[side].append(c)
        elif abs(c.x) > 0.21 and c.z < 0.665 and c.y >= -0.105:
            buckets[f"Elbow_{side}"].append(bm)
        elif abs(c.x) > 0.145 and c.z >= 0.665:
            buckets[f"Shoulder_{side}"].append(bm)
        elif c.z < 0.165:
            buckets[f"Ankle_{side}"].append(bm)
        elif 0.165 <= c.z < 0.415 and abs(c.x) <= 0.22:
            buckets[f"Knee_{side}"].append(bm)
        elif 0.415 <= c.z < 0.625 and abs(c.x) <= 0.22:
            buckets[f"Hip_{side}"].append(bm)
        else:
            # Safety fallback (should never trigger!)
            print(f"  [WARN] Fallback Pelvis for v={nv} c={tuple(round(x,3) for x in c)}")
            buckets["Pelvis"].append(bm)

    for k, v in buckets.items():
        print(f"  Bucket {k:12s}: {len(v)} parts")
        assert len(v) > 0, f"Empty bucket {k}!"

    # Remove original unsplit FBX mesh
    bpy.data.objects.remove(mesh_obj, do_unlink=True)

    # Compute exact barrel direction & breech/muzzle pivots
    def barrel_frame(side_tag):
        b_pts = breech_centers[side_tag]
        m_pts = muzzle_centers[side_tag]
        # Exact breech exit plane from barrel components' rear max_y
        all_b_verts = [v.co for bm in buckets[f"Barrel_{side_tag}"] for v in bm.verts]
        # Average muzzle ring centroid
        m_cen = sum(m_pts, Vector((0, 0, 0))) / len(m_pts)
        # Breech centroid from Gun cluster
        g_cen = sum(b_pts, Vector((0, 0, 0))) / len(b_pts)
        b_dir = (m_cen - g_cen).normalized()
        # Project all barrel verts onto b_dir relative to g_cen to find exact rear start & front tip
        projs = [(co - g_cen).dot(b_dir) for co in all_b_verts]
        t_start = min(projs)
        t_end = max(projs)
        breech_pivot = g_cen + b_dir * t_start
        # Account for barrel Z scale 0.86 anchored at breech_pivot
        raw_len = t_end - t_start
        new_muzzle = breech_pivot + b_dir * (raw_len * 0.86)
        return breech_pivot, new_muzzle, b_dir

    rb = mru.RigBuilder("Vanguard_01")
    root = rb.add_node("Vanguard", (0.0, 0.0, 0.0))

    pelvis = rb.add_node("Pelvis", (0.0, 0.045, 0.540), parent=root, bmeshes=buckets["Pelvis"], mat=mat)

    for sgn, s in ((1.0, "L"), (-1.0, "R")):
        hip = rb.add_node(f"Hip_{s}", (sgn * 0.115, 0.045, 0.540), parent=pelvis, bmeshes=buckets[f"Hip_{s}"], mat=mat)
        knee = rb.add_node(f"Knee_{s}", (sgn * 0.145, 0.015, 0.365), parent=hip, bmeshes=buckets[f"Knee_{s}"], mat=mat)
        rb.add_node(f"Ankle_{s}", (sgn * 0.185, 0.030, 0.125), parent=knee, bmeshes=buckets[f"Ankle_{s}"], mat=mat)

    torso = rb.add_node("Torso", (0.0, 0.055, 0.625), parent=pelvis, bmeshes=buckets["Torso"], mat=mat)
    rb.add_node("Head", (0.0, 0.045, 0.840), parent=torso, bmeshes=buckets["Head"], mat=mat)

    pack = rb.add_node("Backpack", (0.0, 0.140, 0.735), parent=torso, bmeshes=buckets["Backpack"], mat=mat)
    rb.add_node("Thruster_L", (0.054, 0.222, 0.668), parent=pack)
    rb.add_node("Thruster_R", (-0.054, 0.222, 0.668), parent=pack)

    for sgn, s in ((1.0, "L"), (-1.0, "R")):
        sh = rb.add_node(f"Shoulder_{s}", (sgn * 0.175, 0.075, 0.800), parent=torso, bmeshes=buckets[f"Shoulder_{s}"], mat=mat)
        el = rb.add_node(f"Elbow_{s}", (sgn * 0.255, 0.068, 0.646), parent=sh, bmeshes=buckets[f"Elbow_{s}"], mat=mat)
        b_piv, m_tip, b_dir = barrel_frame(s)
        gun = rb.add_node(f"Gun_{s}", b_piv, parent=el, bmeshes=buckets[f"Gun_{s}"], mat=mat)
        rot_b = mru.basis_from_z_axis(b_dir, hint_x=(1.0, 0.0, 0.0))
        # Subtle proportion refinement: thicken slightly (1.08) and shorten slightly (0.86) anchored at breech
        barrel_scl = Matrix.Diagonal((1.08, 1.08, 0.86, 1.0))
        rb.add_node(f"Barrel_{s}", b_piv, parent=gun, bmeshes=buckets[f"Barrel_{s}"], mat=mat,
                    rot_mat3=rot_b, local_transform=barrel_scl)
        rb.add_node(f"Muzzle_{s}", m_tip, parent=gun)

    # Free all consumed bmeshes
    for bm_list in buckets.values():
        for bm in bm_list:
            bm.free()

    # Uniformly scale so Pelvis pivot sits cleanly at Z = 2.84 m (matches index.html uK!)
    scale_f = TARGET_PELVIS_Z / 0.540
    rb.apply_uniform_scale(scale_f)
    print(f"[Vanguard-01] Applied uniform scale {scale_f:.4f} (Pelvis Z={TARGET_PELVIS_Z}m)")
    return rb


def pose_action(nodes):
    nodes["Head"].rotation_euler = (0.0, 0.0, math.radians(-18))
    nodes["Torso"].rotation_euler = (0.0, 0.0, math.radians(10))
    nodes["Shoulder_L"].rotation_euler = (math.radians(-30), math.radians(-12), 0.0)
    nodes["Elbow_L"].rotation_euler = (math.radians(-22), 0.0, 0.0)
    nodes["Barrel_L"].rotation_euler.z += math.radians(30)
    nodes["Shoulder_R"].rotation_euler = (math.radians(18), math.radians(14), 0.0)
    nodes["Elbow_R"].rotation_euler = (math.radians(-15), 0.0, 0.0)
    nodes["Hip_L"].rotation_euler = (math.radians(-18), 0.0, 0.0)
    nodes["Knee_L"].rotation_euler = (math.radians(24), 0.0, 0.0)
    nodes["Ankle_L"].rotation_euler = (math.radians(-8), 0.0, 0.0)
    nodes["Hip_R"].rotation_euler = (math.radians(14), 0.0, 0.0)
    nodes["Knee_R"].rotation_euler = (math.radians(12), 0.0, 0.0)


JOINT_COLORS = {
    "Pelvis":     (0.95, 0.80, 0.15, 1.0),
    "Torso":      (0.95, 0.35, 0.12, 1.0),
    "Head":       (0.15, 0.90, 0.95, 1.0),
    "Backpack":   (0.55, 0.25, 0.88, 1.0),
    "Shoulder_L": (0.20, 0.80, 0.35, 1.0),
    "Shoulder_R": (0.15, 0.60, 0.25, 1.0),
    "Elbow_L":    (0.18, 0.45, 0.95, 1.0),
    "Elbow_R":    (0.12, 0.32, 0.72, 1.0),
    "Gun_L":      (0.95, 0.20, 0.60, 1.0),
    "Gun_R":      (0.75, 0.15, 0.45, 1.0),
    "Barrel_L":   (0.98, 0.55, 0.78, 1.0),
    "Barrel_R":   (0.82, 0.42, 0.65, 1.0),
    "Hip_L":      (0.95, 0.58, 0.18, 1.0),
    "Hip_R":      (0.78, 0.45, 0.12, 1.0),
    "Knee_L":     (0.20, 0.72, 0.80, 1.0),
    "Knee_R":     (0.15, 0.55, 0.65, 1.0),
    "Ankle_L":    (0.65, 0.90, 0.25, 1.0),
    "Ankle_R":    (0.48, 0.70, 0.18, 1.0),
}


def build_comparison_png(ref_path, sheet_path, out_path):
    code = (
        "from PIL import Image; "
        f"ref=Image.open({ref_path!r}).convert('RGB'); "
        f"rnd=Image.open({sheet_path!r}).convert('RGB'); "
        "tw=ref.width; rh=int(rnd.height*(tw/rnd.width)); "
        "rnd_s=rnd.resize((tw,rh), Image.LANCZOS); "
        "c=Image.new('RGB',(tw,ref.height+rh),(180,170,165)); "
        "c.paste(ref,(0,0)); c.paste(rnd_s,(0,ref.height)); "
        f"c.save({out_path!r})"
    )
    subprocess.run(["python3", "-c", code], check=True)
    print(f"[Vanguard-01] Saved comparison sheet -> {out_path}")


def main():
    raw_obj = mru.import_fbx_clean(FBX_PATH)
    mat = build_repaired_material()
    rb = classify_and_rig(raw_obj, mat)

    # Save .blend and export clean GLB
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[Vanguard-01] Saved {BLEND_PATH}")

    bpy.ops.object.select_all(action='DESELECT')
    for o in rb.col.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
    )
    print(f"[Vanguard-01] Exported {GLB_PATH}")

    # Verification renders + comparison vs docs/icarus/art/vanguard-01.png
    sheet_path = mru.render_verification_suite(
        rb.col, rb.nodes, RENDER_DIR, "vanguard-01", pose_action, JOINT_COLORS
    )
    build_comparison_png(REF_IMG, sheet_path, os.path.join(RENDER_DIR, "vanguard-01-comparison.png"))


if __name__ == "__main__":
    main()
