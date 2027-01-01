"""
process_kestrel_02.py — Process uploaded Hunyuan3D 二号机.fbx into a full-body
articulated, Starbreak-rig-compatible, PBR-enhanced Kestrel-02 (.blend & .glb).

Pipeline:
  1. Import 二号机.fbx, bake transforms (+Z up, -Y front, +X left), preserve all
     11,480 quads & 2K UVs, center X around 0.0, ground toes cleanly at Z = 0.000.
  2. Optimize & pack native 4-channel PBR textures (2K Diffuse/Normal JPEG, 1K ORM
     metallicRoughness PNG) plus extracted cyan visor/sensor Emissive map into a
     single clean glTF-native material: `Kestrel Alloy`.
  3. Bisect central torso/pelvis/backpack (waist & back seams) and combined
     forearm+gun shells (angled wrist planes) with solid dark-UV interior caps;
     classify all 103 loose components into the Starbreak `f0` joint hierarchy
     plus independent Upper/Lower wings and Foot/Ankle joints.
  4. Bake uniform scale (~6.50x so Pelvis Z = 3.38 m, matching index.html f0).
  5. Export kestrel-02.blend, kestrel-02.glb, and render full verification suite.
"""

import math
import os
import subprocess
import sys
import bpy
import numpy as np
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")
if ASSETS_DIR not in sys.path:
    sys.path.insert(0, ASSETS_DIR)

import mech_rig_utils as mru

FBX_PATH = os.path.join(REPO_ROOT, "二号机.fbx")
TEX_DIR = os.path.join(SCRIPT_DIR, "textures")
RENDER_DIR = os.path.join(SCRIPT_DIR, "renders")
BLEND_PATH = os.path.join(SCRIPT_DIR, "kestrel-02.blend")
GLB_PATH = os.path.join(SCRIPT_DIR, "kestrel-02.glb")

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

TARGET_PELVIS_Z = 3.38  # matches orig_kestrel.glb & index.html f0 (+3.38)


# ---------------------------------------------------------------------------
# Preserve & Optimize Native 4-Channel PBR Material (`Kestrel Alloy`)
# ---------------------------------------------------------------------------
def _img_to_np(bl_img):
    w, h = bl_img.size[0], bl_img.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    bl_img.pixels.foreach_get(buf)
    return buf.reshape((h, w, 4))


def _save_np_png(arr, out_path, colorspace='Non-Color'):
    h, w, _ = arr.shape
    bl = bpy.data.images.new(os.path.basename(out_path), width=w, height=h, alpha=True)
    bl.colorspace_settings.name = colorspace
    bl.pixels.foreach_set(np.clip(arr, 0.0, 1.0).ravel())
    bl.filepath_raw = out_path
    bl.file_format = 'PNG'
    bl.save()
    return bl


def _pil_png_to_jpeg(png_path, jpg_path, size=(2048, 2048), quality=88):
    code = (
        f"from PIL import Image; "
        f"im=Image.open({png_path!r}).convert('RGB').resize({size!r}, Image.LANCZOS); "
        f"im.save({jpg_path!r}, 'JPEG', quality={quality}, optimize=True)"
    )
    subprocess.run(["python3", "-c", code], check=True)


def build_pbr_material():
    img_diff = img_norm = img_rough = img_metal = None
    for im in bpy.data.images:
        nm = im.name.lower()
        if "normal" in nm:
            img_norm = im
        elif "roughness" in nm:
            img_rough = im
        elif "metallic" in nm:
            img_metal = im
        elif "pbr" in nm or "diffuse" in nm:
            img_diff = im

    assert img_diff is not None, "Missing diffuse texture inside 二号机.fbx!"

    # Grade basecolor: pull washed-out pure white down to sleek tactical titanium-silver alloy
    # and deepen blue armor panels so metallic specular reflections pop cleanly!
    raw_bc = _img_to_np(img_diff)
    rgb_bc = np.clip(raw_bc[:, :, :3], 0.0, 1.0)
    # Deepen luminance/midtones (power 1.38 * 0.86) so white plates become ~0.68-0.74 titanium grey
    rgb_g = np.power(rgb_bc, 1.38) * 0.86
    # Slightly enrich cobalt-cerulean blue panels while keeping titanium panels cool neutral
    blue_mask = np.clip((rgb_bc[:, :, 2] - rgb_bc[:, :, 0] - 0.05) * 3.5, 0.0, 1.0)
    rgb_g[:, :, 0] = np.clip(rgb_g[:, :, 0] * (1.0 - 0.20 * blue_mask), 0.0, 1.0)
    rgb_g[:, :, 1] = np.clip(rgb_g[:, :, 1] * (1.0 - 0.06 * blue_mask), 0.0, 1.0)
    rgb_g[:, :, 2] = np.clip(rgb_g[:, :, 2] * (1.0 + 0.14 * blue_mask), 0.0, 1.0)
    graded_bc = np.ones_like(raw_bc)
    graded_bc[:, :, :3] = rgb_g

    bc_tmp = os.path.join(TEX_DIR, "_tmp_k_bc.png")
    bc_jpg = os.path.join(TEX_DIR, "kestrel_basecolor.jpg")
    _save_np_png(graded_bc, bc_tmp, colorspace='sRGB')
    _pil_png_to_jpeg(bc_tmp, bc_jpg, size=(2048, 2048), quality=88)
    os.remove(bc_tmp)

    nm_jpg = None
    if img_norm is not None:
        nm_tmp = os.path.join(TEX_DIR, "_tmp_k_nm.png")
        nm_jpg = os.path.join(TEX_DIR, "kestrel_normal.jpg")
        _save_np_png(_img_to_np(img_norm), nm_tmp, colorspace='Non-Color')
        _pil_png_to_jpeg(nm_tmp, nm_jpg, size=(2048, 2048), quality=88)
        os.remove(nm_tmp)

    # Pack 1024x1024 ORM (G=Roughness, B=Metallic) — boosted metallic & tighter specular roughness!
    if img_rough is not None:
        img_rough.scale(1024, 1024)
        rough_arr = np.clip(_img_to_np(img_rough)[:, :, 0] * 0.50, 0.15, 0.36)
    else:
        rough_arr = np.full((1024, 1024), 0.26, dtype=np.float32)

    if img_metal is not None:
        img_metal.scale(1024, 1024)
        metal_arr = np.clip(_img_to_np(img_metal)[:, :, 0] * 1.45 + 0.28, 0.32, 0.92)
    else:
        metal_arr = np.full((1024, 1024), 0.65, dtype=np.float32)

    orm = np.ones((1024, 1024, 4), dtype=np.float32)
    orm[:, :, 0] = 1.0
    orm[:, :, 1] = rough_arr
    orm[:, :, 2] = metal_arr
    orm_path = os.path.join(TEX_DIR, "kestrel_orm.png")
    _save_np_png(orm, orm_path, colorspace='Non-Color')

    # Extract subtle cyan visor/sensor emissive map (1024x1024)
    img_diff.scale(1024, 1024)
    d1k = _img_to_np(img_diff)[:, :, :3]
    r, g, b = d1k[:, :, 0], d1k[:, :, 1], d1k[:, :, 2]
    em_mask = ((b > 0.56) & (g > 0.56) & ((b - r) > 0.22)).astype(np.float32)
    print(f"[Kestrel-02] Visor/sensor emissive pixels (1024^2): {int(np.sum(em_mask))}")

    em = np.zeros((1024, 1024, 4), dtype=np.float32)
    em[:, :, 0] = em_mask * 0.28
    em[:, :, 1] = em_mask * 0.88
    em[:, :, 2] = em_mask * 1.00
    em[:, :, 3] = 1.0
    em_path = os.path.join(TEX_DIR, "kestrel_emissive.png")
    _save_np_png(em, em_path, colorspace='sRGB')

    # Load clean packed images and wire glTF-native Principled BSDF
    bl_bc = bpy.data.images.load(bc_jpg, check_existing=False)
    bl_bc.colorspace_settings.name = 'sRGB'
    bl_bc.pack()

    bl_orm = bpy.data.images.load(orm_path, check_existing=False)
    bl_orm.colorspace_settings.name = 'Non-Color'
    bl_orm.pack()

    bl_em = bpy.data.images.load(em_path, check_existing=False)
    bl_em.colorspace_settings.name = 'sRGB'
    bl_em.pack()

    bl_nm = None
    if nm_jpg is not None:
        bl_nm = bpy.data.images.load(nm_jpg, check_existing=False)
        bl_nm.colorspace_settings.name = 'Non-Color'
        bl_nm.pack()

    mat = bpy.data.materials.new("Kestrel Alloy")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)

    tex_bc = nt.nodes.new("ShaderNodeTexImage")
    tex_bc.image = bl_bc
    tex_bc.location = (-280, 260)
    nt.links.new(tex_bc.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = bl_orm
    tex_orm.location = (-460, 0)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, 0)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if bl_nm is not None:
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        tex_nm.image = bl_nm
        tex_nm.location = (-460, -260)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-140, -260)
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(tex_nm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.image = bl_em
    tex_em.location = (-280, -480)
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 3.0

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Clean unused materials & raw images
    for m in list(bpy.data.materials):
        if m != mat:
            bpy.data.materials.remove(m, do_unlink=True)
    keep = {bl_bc, bl_orm, bl_em}
    if bl_nm is not None:
        keep.add(bl_nm)
    for im in list(bpy.data.images):
        if im not in keep:
            bpy.data.images.remove(im, do_unlink=True)

    return mat


# ---------------------------------------------------------------------------
# Full-Body Component Classification & Surgical Cuts (All 103 parts!)
# ---------------------------------------------------------------------------
def classify_and_rig(mesh_obj, mat):
    parts = mru.extract_loose_parts(mesh_obj)
    print(f"[Kestrel-02] Extracted {len(parts)} loose components.")

    buckets = {
        "Pelvis": [], "Torso": [], "Head": [], "Backpack": [],
        "Wing_L": [], "Wing_R": [],
        "Wing_L_Upper": [], "Wing_R_Upper": [],
        "Wing_L_Lower": [], "Wing_R_Lower": [],
        "Arm_L_Shoulder": [], "Arm_R_Shoulder": [],
        "Arm_L_Elbow": [], "Arm_R_Elbow": [],
        "Weapon_Gun_L": [], "Weapon_Gun_R": [],
        "Leg_L_Hip": [], "Leg_R_Hip": [],
        "Leg_L_Knee": [], "Leg_R_Knee": [],
        "Leg_L_Foot": [], "Leg_R_Foot": [],
    }
    muzzle_pts = {"L": [], "R": []}
    thruster_pts = {"L": [], "R": []}
    calfjet_pts = {"L": [], "R": []}

    for p in parts:
        bm = p["bm"]
        nv = p["verts"]
        c = p["center"]
        mn, mx = p["min"], p["max"]
        side = "L" if c.x >= 0 else "R"

        # 1. Central body (v > 900): waist cut -> Pelvis vs upper; back cut -> Backpack vs Torso
        if nv > 900:
            upper, lower = mru.bisect_bmesh_clean(bm, (0.0, 0.0, 0.595), (0.0, 0.0, 1.0))
            rear, front = mru.bisect_bmesh_clean(upper, (0.0, 0.055, 0.700), (0.0, 1.0, 0.0))
            buckets["Pelvis"].append(lower)
            buckets["Torso"].append(front)
            buckets["Backpack"].append(rear)
            upper.free()
            bm.free()
            print(f"  [CUT] Central body v={nv} -> Pelvis + Torso + Backpack")
            continue

        # 2. Combined Forearm + Gun shells (v > 550, |cx| > 0.16, spanning Z < 0.35 and Z > 0.60)
        if nv > 550 and abs(c.x) > 0.16 and mn.z < 0.35 and mx.z > 0.60:
            # Cut cleanly perpendicular to angled forearm at wrist (Z=0.456, Y=-0.080)
            pno = Vector((0.0, 0.35, 0.937)).normalized()
            elbow_part, gun_part = mru.bisect_bmesh_clean(
                bm, (0.23 if c.x >= 0 else -0.23, -0.080, 0.456), pno
            )
            buckets[f"Arm_{side}_Elbow"].append(elbow_part)
            buckets[f"Weapon_Gun_{side}"].append(gun_part)
            bm.free()
            print(f"  [CUT] Forearm+Gun {side} v={nv} -> Arm_{side}_Elbow + Weapon_Gun_{side}")
            continue

        # 3. Remaining loose components
        if abs(c.x) < 0.075 and c.z > 0.775:
            buckets["Head"].append(bm)
        elif c.y > 0.045 and abs(c.x) > 0.095 and c.z > 0.45:
            # Wing assembly: distinguish upper blades, lower swept blades, and root hinges
            if c.z > 0.80 or (nv in (103, 101, 295) and c.z > 0.80) or (c.z > 0.74 and c.y > 0.11 and nv > 70):
                buckets[f"Wing_{side}_Upper"].append(bm)
            elif (mn.z < 0.65 and mx.z > 0.78) or (c.y > 0.11 and c.z <= 0.76 and abs(c.x) > 0.17):
                buckets[f"Wing_{side}_Lower"].append(bm)
            else:
                buckets[f"Wing_{side}"].append(bm)
        elif c.y > 0.050 and abs(c.x) <= 0.105 and c.z > 0.595:
            buckets["Backpack"].append(bm)
            if nv >= 200:
                thruster_pts[side].append(c)
        elif abs(c.x) < 0.15 and 0.47 <= c.z <= 0.595:
            buckets["Pelvis"].append(bm)
        elif abs(c.x) > 0.085 and c.y <= 0.045 and c.z >= 0.635:
            buckets[f"Arm_{side}_Shoulder"].append(bm)
        elif abs(c.x) > 0.18 and 0.455 <= c.z < 0.635:
            buckets[f"Arm_{side}_Elbow"].append(bm)
        elif abs(c.x) > 0.22 and c.z < 0.455:
            buckets[f"Weapon_Gun_{side}"].append(bm)
            if c.z < 0.35:
                muzzle_pts[side].append(c)
        elif c.z < 0.145:
            buckets[f"Leg_{side}_Foot"].append(bm)
        elif 0.145 <= c.z < 0.395 and abs(c.x) <= 0.20:
            buckets[f"Leg_{side}_Knee"].append(bm)
            if c.y > 0.05 and nv >= 200:
                calfjet_pts[side].append(c)
        elif 0.395 <= c.z < 0.525 and abs(c.x) <= 0.16:
            buckets[f"Leg_{side}_Hip"].append(bm)
        else:
            print(f"  [WARN] Fallback Pelvis for v={nv} c={tuple(round(x,3) for x in c)}")
            buckets["Pelvis"].append(bm)

    for k, v in buckets.items():
        print(f"  Bucket {k:16s}: {len(v)} parts")
        assert len(v) > 0, f"Empty bucket {k}!"

    bpy.data.objects.remove(mesh_obj, do_unlink=True)

    rb = mru.RigBuilder("Kestrel_02")
    root = rb.add_node("Kestrel_Root", (0.0, 0.0, 0.0))

    pelvis = rb.add_node("Pelvis", (0.0, -0.025, 0.520), parent=root, bmeshes=buckets["Pelvis"], mat=mat)

    for sgn, s in ((1.0, "L"), (-1.0, "R")):
        hip = rb.add_node(f"Leg_{s}_Hip", (sgn * 0.092, -0.040, 0.510), parent=pelvis, bmeshes=buckets[f"Leg_{s}_Hip"], mat=mat)
        knee = rb.add_node(f"Leg_{s}_Knee", (sgn * 0.106, -0.032, 0.354), parent=hip, bmeshes=buckets[f"Leg_{s}_Knee"], mat=mat)
        rb.add_node(f"CalfJet_{s}", (sgn * 0.1106, 0.113, 0.192), parent=knee)
        rb.add_node(f"Leg_{s}_Foot", (sgn * 0.153, -0.015, 0.120), parent=knee, bmeshes=buckets[f"Leg_{s}_Foot"], mat=mat)

    torso = rb.add_node("Torso", (0.0, -0.025, 0.595), parent=pelvis, bmeshes=buckets["Torso"], mat=mat)
    rb.add_node("Head", (0.0, -0.030, 0.785), parent=torso, bmeshes=buckets["Head"], mat=mat)

    pack = rb.add_node("Backpack", (0.0, 0.060, 0.700), parent=torso, bmeshes=buckets["Backpack"], mat=mat)
    for sgn, s in ((1.0, "L"), (-1.0, "R")):
        rb.add_node(f"Thruster_{s}", (sgn * 0.0709, 0.126, 0.615), parent=pack)
        wing = rb.add_node(f"Wing_{s}", (sgn * 0.120, 0.080, 0.770), parent=pack, bmeshes=buckets[f"Wing_{s}"], mat=mat)
        rb.add_node(f"Wing_{s}_Upper", (sgn * 0.150, 0.105, 0.825), parent=wing, bmeshes=buckets[f"Wing_{s}_Upper"], mat=mat)
        rb.add_node(f"Wing_{s}_Lower", (sgn * 0.165, 0.110, 0.740), parent=wing, bmeshes=buckets[f"Wing_{s}_Lower"], mat=mat)

    for sgn, s in ((1.0, "L"), (-1.0, "R")):
        sh = rb.add_node(f"Arm_{s}_Shoulder", (sgn * 0.160, -0.020, 0.750), parent=torso, bmeshes=buckets[f"Arm_{s}_Shoulder"], mat=mat)
        el = rb.add_node(f"Arm_{s}_Elbow", (sgn * 0.215, -0.015, 0.615), parent=sh, bmeshes=buckets[f"Arm_{s}_Elbow"], mat=mat)
        gun = rb.add_node(f"Weapon_Gun_{s}", (sgn * 0.223, -0.091, 0.456), parent=el, bmeshes=buckets[f"Weapon_Gun_{s}"], mat=mat)
        mz_pos = muzzle_pts[s][0] if muzzle_pts[s] else Vector((sgn * 0.306, -0.219, 0.328))
        rb.add_node(f"Muzzle_{s}", mz_pos, parent=gun)

    for bm_list in buckets.values():
        for bm in bm_list:
            bm.free()

    scale_f = TARGET_PELVIS_Z / 0.520
    rb.apply_uniform_scale(scale_f)
    print(f"[Kestrel-02] Applied uniform scale {scale_f:.4f} (Pelvis Z={TARGET_PELVIS_Z}m)")
    return rb


def pose_action(nodes):
    nodes["Head"].rotation_euler = (0.0, 0.0, math.radians(-16))
    nodes["Torso"].rotation_euler = (0.0, 0.0, math.radians(8))
    nodes["Wing_L_Upper"].rotation_euler = (0.0, math.radians(-18), math.radians(-14))
    nodes["Wing_R_Upper"].rotation_euler = (0.0, math.radians(18), math.radians(14))
    nodes["Wing_L_Lower"].rotation_euler = (math.radians(12), 0.0, math.radians(-22))
    nodes["Wing_R_Lower"].rotation_euler = (math.radians(12), 0.0, math.radians(22))
    nodes["Arm_L_Shoulder"].rotation_euler = (math.radians(-32), math.radians(-14), 0.0)
    nodes["Arm_L_Elbow"].rotation_euler = (math.radians(-20), 0.0, 0.0)
    nodes["Arm_R_Shoulder"].rotation_euler = (math.radians(16), math.radians(16), 0.0)
    nodes["Leg_L_Hip"].rotation_euler = (math.radians(-18), 0.0, 0.0)
    nodes["Leg_L_Knee"].rotation_euler = (math.radians(24), 0.0, 0.0)
    nodes["Leg_L_Foot"].rotation_euler = (math.radians(-10), 0.0, 0.0)
    nodes["Leg_R_Hip"].rotation_euler = (math.radians(16), 0.0, 0.0)


JOINT_COLORS = {
    "Pelvis":         (0.95, 0.80, 0.15, 1.0),
    "Torso":          (0.95, 0.35, 0.12, 1.0),
    "Head":           (0.15, 0.90, 0.95, 1.0),
    "Backpack":       (0.55, 0.25, 0.88, 1.0),
    "Wing_L":         (0.95, 0.20, 0.60, 1.0),
    "Wing_R":         (0.75, 0.15, 0.45, 1.0),
    "Wing_L_Upper":   (0.98, 0.50, 0.75, 1.0),
    "Wing_R_Upper":   (0.82, 0.38, 0.62, 1.0),
    "Wing_L_Lower":   (0.30, 0.90, 0.75, 1.0),
    "Wing_R_Lower":   (0.20, 0.70, 0.58, 1.0),
    "Arm_L_Shoulder": (0.20, 0.80, 0.35, 1.0),
    "Arm_R_Shoulder": (0.14, 0.60, 0.25, 1.0),
    "Arm_L_Elbow":    (0.18, 0.45, 0.95, 1.0),
    "Arm_R_Elbow":    (0.12, 0.32, 0.72, 1.0),
    "Weapon_Gun_L":   (0.98, 0.68, 0.15, 1.0),
    "Weapon_Gun_R":   (0.80, 0.52, 0.10, 1.0),
    "Leg_L_Hip":      (0.92, 0.48, 0.18, 1.0),
    "Leg_R_Hip":      (0.74, 0.38, 0.12, 1.0),
    "Leg_L_Knee":     (0.22, 0.72, 0.82, 1.0),
    "Leg_R_Knee":     (0.15, 0.55, 0.65, 1.0),
    "Leg_L_Foot":     (0.65, 0.90, 0.25, 1.0),
    "Leg_R_Foot":     (0.48, 0.70, 0.18, 1.0),
}


def main():
    raw_obj = mru.import_fbx_clean(FBX_PATH, pitch_level_deg=0.0)
    mat = build_pbr_material()
    rb = classify_and_rig(raw_obj, mat)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[Kestrel-02] Saved {BLEND_PATH}")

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
    print(f"[Kestrel-02] Exported {GLB_PATH}")

    mru.render_verification_suite(
        rb.col, rb.nodes, RENDER_DIR, "kestrel-02", pose_action, JOINT_COLORS
    )


if __name__ == "__main__":
    main()
