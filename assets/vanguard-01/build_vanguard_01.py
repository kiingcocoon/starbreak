"""
Vanguard-01 (一号机「先锋」) — True Hard-Surface Polygon Model (v3)
Built with Blender 4.0+ multi-station lofts, revolved mechanical assemblies,
chamfered multi-sided extruded plates with carved recesses & louvers,
SUBSURF + edge creasing, BEVEL + WEIGHTED_NORMAL shading, and flush UV "07" decal.

Reference: docs/icarus/art/vanguard-01.png
Coordinate convention:
  - Blender scene: +Z up, -Y front, +X mech's left.
  - Feet grounded cleanly at Z = 0.000 m; helmet crown ~2.00 m (antennas ~2.10 m).
  - glTF 2.0 (.glb) export: Y-up (+Z forward in Three.js), clean glTF-native PBR materials.

CLI flags (after `--`):
  --fast          Lower Cycles sample counts for quicker preview
  --skip-renders  Build, export .blend/.glb only
"""

import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import hs_mesh as hs
import gen_textures

TEX_DIR = os.path.join(SCRIPT_DIR, "textures")
RENDER_DIR = os.path.join(SCRIPT_DIR, "renders")
BLEND_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.blend")
GLB_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.glb")
TEX_07_PATH = os.path.join(TEX_DIR, "shoulder_07_orange.png")

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FAST_MODE = "--fast" in ARGS
SKIP_RENDERS = "--skip-renders" in ARGS


# ---------------------------------------------------------------------------
# Color Palette (Sampled linear PBR values from docs/icarus/art/vanguard-01.png)
# ---------------------------------------------------------------------------
PALETTE = {
    "orange":        ((0.360, 0.092, 0.018), 0.14, 0.46),
    "orange_dark":   ((0.220, 0.055, 0.011), 0.18, 0.50),
    "gunmetal":      ((0.044, 0.042, 0.040), 0.62, 0.46),
    "dark_steel":    ((0.018, 0.018, 0.019), 0.76, 0.38),
    "steel_mid":     ((0.115, 0.112, 0.110), 0.80, 0.34),
    "tan":           ((0.260, 0.195, 0.110), 0.10, 0.52),
    "visor":         ((0.220, 0.800, 0.920), 0.05, 0.10),
    "thruster_core": ((0.380, 0.120, 0.024), 0.35, 0.34),
}


# ---------------------------------------------------------------------------
# Scene Helpers
# ---------------------------------------------------------------------------
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0


def ensure_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def create_empty(name, location=(0, 0, 0), rotation=(0, 0, 0), parent=None, col=None):
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'PLAIN_AXES'
    emp.empty_display_size = 0.08
    emp.location = location
    emp.rotation_euler = rotation
    if col is not None:
        col.objects.link(emp)
    else:
        bpy.context.scene.collection.objects.link(emp)
    if parent is not None:
        emp.parent = parent
    return emp


def mirror_ring(half_pts_right_negx):
    """
    Build a symmetric closed CCW-ish ring from the mech's RIGHT (-X) front-to-back points.
    Input points go from front centerline (x=0, y<0) -> -X outer side -> back centerline (x=0, y>0).
    Returns ordered ring without duplicating centerline x=0 endpoints.
    """
    ring = list(half_pts_right_negx)
    # Mirror interior points in reverse back toward front (+X side)
    for (x, y, z) in reversed(half_pts_right_negx[1:-1]):
        ring.append((-x, y, z))
    return ring


def ellipse_ring(cx, cy, z, rx, ry, count=12, y_front_flat=1.0, y_back_flat=1.0, rot_z=0.0):
    pts = []
    cr, sr = math.cos(rot_z), math.sin(rot_z)
    for i in range(count):
        a = -math.pi * 0.5 + 2.0 * math.pi * i / count
        lx = math.cos(a) * rx
        ly = math.sin(a) * ry
        if ly < 0:
            ly *= y_front_flat
        else:
            ly *= y_back_flat
        px = cx + lx * cr - ly * sr
        py = cy + lx * sr + ly * cr
        pts.append((px, py, z))
    return pts


def chamfer_rect_ring(cx, cy, z, wx, dy, c_f=0.025, c_b=0.025, front_bulge=0.0, back_bulge=0.0):
    """12-vertex chamfered rounded-octagonal cross-section (good for hard-surface armor lofts)."""
    hx, hy = wx * 0.5, dy * 0.5
    cf = min(c_f, hx * 0.6, hy * 0.6)
    cb = min(c_b, hx * 0.6, hy * 0.6)
    # Start front-center (-Y) and go clockwise/CCW consistently
    return [
        (cx - hx + cf * 0.45, cy - hy - front_bulge, z),  # 0 front-mid-R
        (cx - hx + cf,        cy - hy, z),                # 1 front-corner-R
        (cx - hx,             cy - hy + cf, z),           # 2 side-front-R
        (cx - hx,             cy, z),                     # 3 side-mid-R
        (cx - hx,             cy + hy - cb, z),           # 4 side-back-R
        (cx - hx + cb,        cy + hy, z),                # 5 back-corner-R
        (cx - hx + cb * 0.45, cy + hy + back_bulge, z),   # 6 back-mid-R
        (cx + hx - cb * 0.45, cy + hy + back_bulge, z),   # 7 back-mid-L
        (cx + hx - cb,        cy + hy, z),                # 8 back-corner-L
        (cx + hx,             cy + hy - cb, z),           # 9 side-back-L
        (cx + hx,             cy, z),                     # 10 side-mid-L
        (cx + hx,             cy - hy + cf, z),           # 11 side-front-L
        (cx + hx - cf,        cy - hy, z),                # 12 front-corner-L
        (cx + hx - cf * 0.45, cy - hy - front_bulge, z),  # 13 front-mid-L
    ]


# ---------------------------------------------------------------------------
# Dual Material Pipeline: Rich Cycles Studio + Clean glTF-Native Export Materials
# ---------------------------------------------------------------------------
def _make_cycles_mat(name, base_color, metallic, roughness,
                     emission_color=None, emission_strength=0.0,
                     image=None, edge_wear=0.08, ao_dark=0.45, bump_strength=0.035):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.52

    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return mat

    # Base color source (either procedural constant or UV decal texture)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-860, -80)

    noise_big = nt.nodes.new("ShaderNodeTexNoise")
    noise_big.location = (-600, -140)
    noise_big.inputs["Scale"].default_value = 18.0
    noise_big.inputs["Detail"].default_value = 6.0
    noise_big.inputs["Roughness"].default_value = 0.62
    nt.links.new(tex_coord.outputs["Object"], noise_big.inputs["Vector"])

    noise_micro = nt.nodes.new("ShaderNodeTexNoise")
    noise_micro.location = (-600, -340)
    noise_micro.inputs["Scale"].default_value = 85.0
    noise_micro.inputs["Detail"].default_value = 5.0
    noise_micro.inputs["Roughness"].default_value = 0.70
    nt.links.new(tex_coord.outputs["Object"], noise_micro.inputs["Vector"])

    # AO crevice darkening
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.085
    ao.location = (-360, 260)

    # Subtle edge highlight via Geometry Pointiness
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-600, 420)
    ramp_edge = nt.nodes.new("ShaderNodeMapRange")
    ramp_edge.location = (-360, 420)
    ramp_edge.inputs["From Min"].default_value = 0.505
    ramp_edge.inputs["From Max"].default_value = 0.585
    ramp_edge.inputs["To Min"].default_value = 0.0
    ramp_edge.inputs["To Max"].default_value = edge_wear
    nt.links.new(geom.outputs["Pointiness"], ramp_edge.inputs["Value"])

    if image is not None:
        tex_img = nt.nodes.new("ShaderNodeTexImage")
        tex_img.image = image
        tex_img.extension = 'EXTEND'
        tex_img.location = (-600, 140)
        nt.links.new(tex_coord.outputs["UV"], tex_img.inputs["Vector"])
        col_src_socket = tex_img.outputs["Color"]
    else:
        mix_mottle = nt.nodes.new("ShaderNodeMix")
        mix_mottle.data_type = 'RGBA'
        mix_mottle.location = (-340, 60)
        mix_mottle.inputs["A"].default_value = (*base_color, 1.0)
        mix_mottle.inputs["B"].default_value = (
            base_color[0] * 0.78,
            base_color[1] * 0.78,
            base_color[2] * 0.78,
            1.0,
        )
        map_m = nt.nodes.new("ShaderNodeMapRange")
        map_m.location = (-440, -110)
        map_m.inputs["To Min"].default_value = 0.0
        map_m.inputs["To Max"].default_value = 0.42
        nt.links.new(noise_big.outputs["Fac"], map_m.inputs["Value"])
        nt.links.new(map_m.outputs["Result"], mix_mottle.inputs["Factor"])
        col_src_socket = mix_mottle.outputs["Result"]

    # Multiply subtle AO crevice shadow
    ao_range = nt.nodes.new("ShaderNodeMapRange")
    ao_range.location = (-160, 260)
    ao_range.inputs["To Min"].default_value = 1.0 - ao_dark
    ao_range.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], ao_range.inputs["Value"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 1.0
    mix_ao.location = (40, 180)
    nt.links.new(col_src_socket, mix_ao.inputs["A"])
    nt.links.new(ao_range.outputs["Result"], mix_ao.inputs["B"])

    # Slight light metallic edge wear
    mix_wear = nt.nodes.new("ShaderNodeMix")
    mix_wear.data_type = 'RGBA'
    mix_wear.location = (220, 180)
    mix_wear.inputs["B"].default_value = (
        min(1.0, base_color[0] * 1.45 + 0.06),
        min(1.0, base_color[1] * 1.45 + 0.06),
        min(1.0, base_color[2] * 1.45 + 0.06),
        1.0,
    )
    nt.links.new(ramp_edge.outputs["Result"], mix_wear.inputs["Factor"])
    nt.links.new(mix_ao.outputs["Result"], mix_wear.inputs["A"])
    nt.links.new(mix_wear.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness variation
    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (120, -60)
    map_r.inputs["To Min"].default_value = max(0.16, roughness - 0.09)
    map_r.inputs["To Max"].default_value = min(0.88, roughness + 0.09)
    nt.links.new(noise_big.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Dual-scale micro bump
    math_b = nt.nodes.new("ShaderNodeMath")
    math_b.operation = 'MULTIPLY_ADD'
    math_b.inputs[1].default_value = 0.65
    math_b.location = (-220, -280)
    nt.links.new(noise_big.outputs["Fac"], math_b.inputs[0])
    nt.links.new(noise_micro.outputs["Fac"], math_b.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.0025
    bump.location = (140, -240)
    nt.links.new(math_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_gltf_mat(name, base_color, metallic, roughness,
                   emission_color=None, emission_strength=0.0, image=None):
    """Clean glTF 2.0 compatible Principled BSDF (direct constants or packed Image Texture)."""
    mat = bpy.data.materials.new(name=name + "_GLTF")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.extension = 'EXTEND'
        tex.location = (-220, 60)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if emission_color is not None and emission_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_materials():
    img_07 = gen_textures.generate_shoulder_07_texture(TEX_07_PATH, size=1024)

    cycles_mats = {}
    gltf_mats = {}

    for key, (col, met, rgh) in PALETTE.items():
        if key == "visor":
            mat_name = "Mat_Visor_Cyan"
            cycles_mats[key] = _make_cycles_mat(
                mat_name, col, met, rgh,
                emission_color=(0.24, 0.84, 0.96), emission_strength=2.6,
            )
            gltf_mats[key] = _make_gltf_mat(
                mat_name, col, met, rgh,
                emission_color=(0.24, 0.84, 0.96), emission_strength=2.6,
            )
        elif key == "thruster_core":
            mat_name = "Mat_Thruster_Core"
            cycles_mats[key] = _make_cycles_mat(
                mat_name, col, met, rgh,
                emission_color=(0.80, 0.26, 0.04), emission_strength=1.5,
            )
            gltf_mats[key] = _make_gltf_mat(
                mat_name, col, met, rgh,
                emission_color=(0.80, 0.26, 0.04), emission_strength=1.5,
            )
        else:
            name_map = {
                "orange": "Mat_Armor_Orange",
                "orange_dark": "Mat_Armor_OrangeDark",
                "gunmetal": "Mat_Frame_Gunmetal",
                "dark_steel": "Mat_Mech_DarkSteel",
                "steel_mid": "Mat_Mech_SteelMid",
                "tan": "Mat_Accent_Tan",
            }
            wear = 0.22 if key in ("gunmetal", "dark_steel", "steel_mid") else 0.14
            bump = 0.025 if key == "steel_mid" else 0.036
            ao_d = 0.50 if key in ("orange", "tan", "orange_dark") else 0.42
            cycles_mats[key] = _make_cycles_mat(
                name_map[key], col, met, rgh, edge_wear=wear, ao_dark=ao_d, bump_strength=bump
            )
            gltf_mats[key] = _make_gltf_mat(name_map[key], col, met, rgh)

    # Flush UV-mapped orange armor with military stencil "07"
    o_col, o_met, o_rgh = PALETTE["orange"]
    cycles_mats["orange_07"] = _make_cycles_mat(
        "Mat_Armor_Orange_07", o_col, o_met, o_rgh,
        image=img_07, edge_wear=0.12, ao_dark=0.45, bump_strength=0.032,
    )
    gltf_mats["orange_07"] = _make_gltf_mat(
        "Mat_Armor_Orange_07", o_col, o_met, o_rgh, image=img_07
    )

    # Build lookup map from Cycles material -> glTF material (preserving exact material name on export)
    return cycles_mats, gltf_mats


# ---------------------------------------------------------------------------
# Sculpted Polygonal Mecha Sub-Assemblies
# ---------------------------------------------------------------------------
def build_head(parent, col, mats):
    """
    Contoured domed combat helmet (Z = 1.75 – 2.00 m), curved cyan visor (Z = 1.835 – 1.868 m),
    recessed face mask, stepped ear actuator drums, ribbed neck bellows + dual pistons.
    """
    head = create_empty("Head", location=(0.0, -0.015, 1.75), parent=parent, col=col)

    # Ribbed revolved neck bellows
    neck_prof = [
        (0.068, -0.01), (0.072, 0.005), (0.058, 0.016), (0.070, 0.030),
        (0.056, 0.042), (0.066, 0.056), (0.055, 0.070), (0.064, 0.088),
        (0.0, 0.088),
    ]
    hs.create_revolved("Head_NeckBellows", neck_prof, mats["dark_steel"],
                       segments=24, axis='Z', cap_start=True,
                       location=(0.0, 0.01, 0.0), parent=head, col=col, bevel_w=0.001)
    for sx, tag in ((1, "L"), (-1, "R")):
        pist_prof = [(0.013, 0.0), (0.013, 0.045), (0.018, 0.048), (0.018, 0.058),
                     (0.010, 0.060), (0.010, 0.115), (0.0, 0.115)]
        hs.create_revolved(f"Head_NeckPiston_{tag}", pist_prof, mats["steel_mid"],
                           segments=14, axis='Z', cap_start=True,
                           location=(sx * 0.068, -0.025, 0.0),
                           rotation=(math.radians(-12), sx * math.radians(14), 0),
                           parent=head, col=col, bevel_w=0.001)

    # Recessed dark inner helmet shell (behind visor & jaw)
    inner_rings = [
        ellipse_ring(0.0, 0.010, 0.068, 0.088, 0.105, count=12, y_front_flat=0.92),
        ellipse_ring(0.0, 0.008, 0.110, 0.098, 0.116, count=12, y_front_flat=0.88),
        ellipse_ring(0.0, 0.010, 0.158, 0.094, 0.112, count=12, y_front_flat=0.90),
    ]
    hs.create_loft("Head_InnerMask", inner_rings, mats["dark_steel"],
                   start_inset=0.12, end_inset=0.12, subsurf_lvl=1,
                   bevel_w=0.0, parent=head, col=col)

    # Sculpted domed orange helmet shell (multi-station 12-vert loft with crease ridges!)
    # Local Z: 0.098 (brow line) -> 0.250 (crown = world 2.00 m!)
    dome_rings = [
        # Lower skirt wrapping back & sides, dipping down at front brow
        [
            (0.0,    -0.114, 0.130),  # 0 brow center overhang
            (-0.060, -0.104, 0.132),  # 1 brow R
            (-0.096, -0.062, 0.122),  # 2 temple R
            (-0.112, -0.005, 0.078),  # 3 ear arch R
            (-0.108,  0.060, 0.068),  # 4 back-cheek R
            (-0.068,  0.116, 0.066),  # 5 nape R
            (0.0,     0.128, 0.065),  # 6 nape center
            (0.068,   0.116, 0.066),
            (0.108,   0.060, 0.068),
            (0.112,  -0.005, 0.078),
            (0.096,  -0.062, 0.122),
            (0.060,  -0.104, 0.132),
        ],
        # Mid brow / temple band
        [
            (0.0,    -0.120, 0.165),
            (-0.064, -0.108, 0.165),
            (-0.100, -0.062, 0.160),
            (-0.114,  0.002, 0.155),
            (-0.108,  0.072, 0.152),
            (-0.072,  0.122, 0.150),
            (0.0,     0.134, 0.150),
            (0.072,   0.122, 0.150),
            (0.108,   0.072, 0.152),
            (0.114,   0.002, 0.155),
            (0.100,  -0.062, 0.160),
            (0.064,  -0.108, 0.165),
        ],
        # Upper slope curving inward toward crown (wider & lower-slung heavy armor)
        [
            (0.0,    -0.102, 0.206),
            (-0.060, -0.092, 0.204),
            (-0.092, -0.052, 0.202),
            (-0.103,  0.006, 0.200),
            (-0.096,  0.068, 0.198),
            (-0.064,  0.110, 0.196),
            (0.0,     0.120, 0.196),
            (0.064,   0.110, 0.196),
            (0.096,   0.068, 0.198),
            (0.103,   0.006, 0.200),
            (0.092,  -0.052, 0.202),
            (0.060,  -0.092, 0.204),
        ],
        # Crown rim (Z = 0.232 -> world 1.982 m)
        [
            (0.0,    -0.072, 0.232),
            (-0.046, -0.062, 0.232),
            (-0.068, -0.032, 0.233),
            (-0.074,  0.010, 0.233),
            (-0.068,  0.054, 0.232),
            (-0.046,  0.084, 0.230),
            (0.0,     0.092, 0.230),
            (0.046,   0.084, 0.230),
            (0.068,   0.054, 0.232),
            (0.074,   0.010, 0.233),
            (0.068,  -0.032, 0.233),
            (0.046,  -0.062, 0.232),
        ],
    ]
    # Widen lower helmet slightly (scale X by 1.07)
    dome_rings = [[(x * 1.07, y, z) for (x, y, z) in ring] for ring in dome_rings]
    hs.create_loft("Head_HelmetDome", dome_rings, mats["orange"],
                   cap_start=True, cap_end=True, start_inset=0.14, end_inset=0.35,
                   crease_rings={0: 0.80, 1: 0.65, 2: 0.65, 3: 0.78},
                   crease_cols={0, 6},
                   subsurf_lvl=1, bevel_w=0.0, parent=head, col=col)

    # Proud dark gunmetal top sensor ridge strip running cleanly above dome (no clipping!)
    crest_rings = [
        [(-0.030, -0.106, 0.214), (0.030, -0.106, 0.214), (0.032, 0.114, 0.210), (-0.032, 0.114, 0.210)],
        [(-0.026, -0.082, 0.244), (0.026, -0.082, 0.244), (0.028, 0.096, 0.242), (-0.028, 0.096, 0.242)],
        [(-0.019, -0.068, 0.258), (0.019, -0.068, 0.258), (0.021, 0.084, 0.256), (-0.021, 0.084, 0.256)],
    ]
    hs.create_loft("Head_TopCrest", crest_rings, mats["gunmetal"],
                   start_inset=0.06, end_inset=0.10, bevel_w=0.0025, bevel_seg=1, parent=head, col=col)

    # Subtle recessed dark forehead vent strip above orange brow overhang
    fvent_arc = [(-0.044, -0.114), (-0.020, -0.123), (0.0, -0.126), (0.020, -0.123), (0.044, -0.114)]
    hs.build_curved_strip("Head_ForeheadVent", fvent_arc, z_bottom=0.156, z_top=0.168,
                          thickness=0.014, mat=mats["dark_steel"], taper_ends=0.82,
                          bevel_w=0.001, bevel_seg=1, parent=head, col=col)

    # Curved dark forehead recess rim hugging visor
    brow_arc = [
        (-0.082, -0.082), (-0.056, -0.104), (-0.026, -0.114),
        (0.0, -0.117),
        (0.026, -0.114), (0.056, -0.104), (0.082, -0.082),
    ]
    hs.build_curved_strip("Head_BrowRim", brow_arc, z_bottom=0.116, z_top=0.132,
                          thickness=0.022, mat=mats["gunmetal"], taper_ends=0.80,
                          bevel_w=0.0018, parent=head, col=col)

    # Curved horizontal ice-cyan visor (Z = 1.835 – 1.868 m -> local 0.085 – 0.118 m, width ~0.146 m)
    visor_arc = [
        (-0.073, -0.085), (-0.052, -0.103), (-0.026, -0.112),
        (0.0, -0.115),
        (0.026, -0.112), (0.052, -0.103), (0.073, -0.085),
    ]
    hs.build_curved_strip("Head_Visor", visor_arc, z_bottom=0.085, z_top=0.117,
                          thickness=0.016, mat=mats["visor"], taper_ends=0.76,
                          bevel_w=0.0015, bevel_seg=1, parent=head, col=col)

    # Sculpted armored chin/cheek jaw (curved front guard + recessed dark respirator vent)
    jaw_arc = [
        (-0.094, -0.052), (-0.072, -0.094), (-0.036, -0.114),
        (0.0, -0.118),
        (0.036, -0.114), (0.072, -0.094), (0.094, -0.052),
    ]
    hs.build_curved_strip("Head_CheekJaw", jaw_arc, z_bottom=0.044, z_top=0.087,
                          thickness=0.028, mat=mats["orange"], taper_ends=0.72,
                          bevel_w=0.0025, parent=head, col=col)

    # Front chin guard plate with real recessed mouth vent
    chin_poly = [
        (-0.038, -0.026), (0.038, -0.026), (0.050, 0.010),
        (0.042, 0.028), (-0.042, 0.028), (-0.050, 0.010),
    ]
    hs.create_extruded_plate(
        "Head_ChinGuard", chin_poly, thickness=0.030, mat=mats["gunmetal"],
        axis='Y', front_sign=-1, front_scale=0.88,
        recess_front=(0.30, 0.012), mat_recess=mats["dark_steel"],
        location=(0.0, -0.112, 0.056), rotation=(math.radians(8), 0, 0),
        parent=head, col=col, bevel_w=0.002,
    )

    # Stepped revolved ear actuator drums (±X) with hex bolts
    ear_prof = [
        (0.0, 0.0), (0.050, 0.0), (0.050, 0.016), (0.042, 0.022),
        (0.042, 0.032), (0.028, 0.036), (0.028, 0.040), (0.0, 0.040),
    ]
    for sx, tag in ((1, "L"), (-1, "R")):
        hs.create_revolved(
            f"Head_EarDrum_{tag}", ear_prof, mats["gunmetal"],
            segments=24, axis='X' if sx > 0 else '-X',
            location=(sx * 0.095, 0.008, 0.104), parent=head, col=col, bevel_w=0.0015,
        )
        hs.create_revolved(
            f"Head_EarCap_{tag}",
            [(0.0, 0.0), (0.027, 0.0), (0.027, 0.010), (0.018, 0.014), (0.0, 0.014)],
            mats["orange"], segments=20, axis='X' if sx > 0 else '-X',
            location=(sx * 0.125, 0.008, 0.104), parent=head, col=col, bevel_w=0.001,
        )
        hs.add_bolt_ring(
            f"Head_EarBolts_{tag}", radius=0.034, count=6, bolt_r=0.0032, bolt_h=0.004,
            mat=mats["steel_mid"], axis='X' if sx > 0 else '-X',
            location=(sx * 0.126, 0.008, 0.104), parent=head, col=col,
        )

    return head


def build_torso(parent, col, mats):
    """
    Broad muscular heavy torso (Z = 1.20 – 1.78 m):
      - Narrowed articulated abdomen with 3 curved armored ribs & angled waist pistons
      - Broad dark gunmetal chest hull with sculpted louvered pectoral intakes
      - Bold forward-jutting faceted orange breastplate (reaches Y = -0.27 m)
      - Wrap-around armored collar & heavy revolved shoulder axles
    """
    torso = create_empty("Torso", location=(0.0, 0.0, 1.18), parent=parent, col=col)

    # ---- Inner dark spine core (local Z: 0.00 to 0.48) ----
    core_rings = [
        chamfer_rect_ring(0.0, 0.01, 0.00, 0.28, 0.23, c_f=0.04, c_b=0.04),
        chamfer_rect_ring(0.0, 0.01, 0.18, 0.30, 0.26, c_f=0.04, c_b=0.04),
        chamfer_rect_ring(0.0, 0.01, 0.34, 0.50, 0.34, c_f=0.05, c_b=0.05),
        chamfer_rect_ring(0.0, 0.01, 0.52, 0.52, 0.33, c_f=0.06, c_b=0.05),
    ]
    hs.create_loft("Torso_InnerCore", core_rings, mats["dark_steel"],
                   bevel_w=0.004, parent=torso, col=col)

    # ---- Articulated Abdomen: 3 Curved Overlapping Armored Bands (Z = 1.22 – 1.40 m) ----
    for i, (zb, zt, rx, ry) in enumerate([
        (0.025, 0.072, 0.140, 0.130),
        (0.082, 0.130, 0.148, 0.138),
        (0.140, 0.190, 0.158, 0.146),
    ]):
        arc = [
            (-rx, -0.02), (-rx * 0.78, -ry * 0.78), (-rx * 0.36, -ry),
            (0.0, -ry - 0.012),
            (rx * 0.36, -ry), (rx * 0.78, -ry * 0.78), (rx, -0.02),
        ]
        hs.build_curved_strip(f"Torso_AbSeg_{i}", arc, z_bottom=zb, z_top=zt,
                              thickness=0.026, mat=mats["gunmetal"], taper_ends=0.78,
                              bevel_w=0.0025, parent=torso, col=col)

    # Side waist hydraulic pistons (angled outward up to chest)
    for sx, tag in ((1, "L"), (-1, "R")):
        w_cyl = [
            (0.0, 0.0), (0.026, 0.0), (0.028, 0.016), (0.022, 0.020),
            (0.022, 0.115), (0.027, 0.120), (0.027, 0.134),
            (0.014, 0.136), (0.014, 0.215), (0.0, 0.215),
        ]
        hs.create_revolved(
            f"Torso_WaistPiston_{tag}", w_cyl, mats["steel_mid"],
            segments=18, axis='Z', cap_start=True,
            location=(sx * 0.142, -0.045, 0.02),
            rotation=(math.radians(8), sx * math.radians(-16), 0),
            parent=torso, col=col, bevel_w=0.0012,
        )

    # ---- Sculpted Main Chest Hull (dark gunmetal, local Z: 0.20 – 0.56 -> world 1.40 – 1.76) ----
    chest_rings = [
        chamfer_rect_ring(0.0, 0.02, 0.20, 0.44, 0.30, c_f=0.06, c_b=0.05, front_bulge=0.020),
        chamfer_rect_ring(0.0, 0.01, 0.29, 0.54, 0.36, c_f=0.07, c_b=0.06, front_bulge=0.028),
        chamfer_rect_ring(0.0, 0.01, 0.43, 0.56, 0.38, c_f=0.07, c_b=0.06, front_bulge=0.024),
        chamfer_rect_ring(0.0, 0.02, 0.54, 0.50, 0.33, c_f=0.07, c_b=0.05, front_bulge=0.010),
    ]
    hs.create_loft("Torso_ChestHull", chest_rings, mats["gunmetal"],
                   crease_rings={1, 2}, bevel_w=0.004, parent=torso, col=col)

    # ---- Bold Central Faceted Orange Breastplate (reaches Y = -0.27 m!) ----
    # 6-station sculpted hull: narrow keel at bottom, wide vertical chest cockpit, sloped upper glacis
    bp_rings = [
        # Bottom sternum lip (local Z = 0.205 -> world 1.405)
        [
            (-0.072, -0.175, 0.205), (-0.095, -0.145, 0.205), (-0.098, -0.110, 0.205),
            (0.098, -0.110, 0.205),  (0.095, -0.145, 0.205),  (0.072, -0.175, 0.205),
        ],
        # Lower angled glacis edge
        [
            (-0.092, -0.245, 0.268), (-0.122, -0.210, 0.268), (-0.128, -0.115, 0.268),
            (0.128, -0.115, 0.268),  (0.122, -0.210, 0.268),  (0.092, -0.245, 0.268),
        ],
        # Prominent flat-faceted cockpit mid-lower
        [
            (-0.098, -0.270, 0.335), (-0.128, -0.238, 0.335), (-0.132, -0.118, 0.335),
            (0.132, -0.118, 0.335),  (0.128, -0.238, 0.335),  (0.098, -0.270, 0.335),
        ],
        # Prominent cockpit mid-upper
        [
            (-0.098, -0.268, 0.425), (-0.128, -0.236, 0.425), (-0.132, -0.118, 0.425),
            (0.132, -0.118, 0.425),  (0.128, -0.236, 0.425),  (0.098, -0.268, 0.425),
        ],
        # Upper sloped glacis break
        [
            (-0.092, -0.236, 0.492), (-0.122, -0.202, 0.492), (-0.125, -0.115, 0.492),
            (0.125, -0.115, 0.492),  (0.122, -0.202, 0.492),  (0.092, -0.236, 0.492),
        ],
        # Top collar tuck (local Z = 0.538 -> world 1.738)
        [
            (-0.078, -0.175, 0.538), (-0.104, -0.145, 0.538), (-0.106, -0.105, 0.538),
            (0.106, -0.105, 0.538),  (0.104, -0.145, 0.538),  (0.078, -0.175, 0.538),
        ],
    ]
    hs.create_loft("Torso_Breastplate", bp_rings, mats["orange"],
                   start_inset=0.08, end_inset=0.08,
                   bevel_w=0.005, bevel_seg=2, parent=torso, col=col)

    # Two clean stacked chamfered orange breastplate panels separated by a crisp narrow dark seam strip
    hatch_upper = [
        (-0.082, -0.032), (0.082, -0.032), (0.090, -0.014),
        (0.088, 0.042), (0.072, 0.056), (-0.072, 0.056),
        (-0.088, 0.042), (-0.090, -0.014),
    ]
    hs.create_extruded_plate(
        "Torso_CockpitHatchUpper", hatch_upper, thickness=0.022, mat=mats["orange"],
        axis='Y', front_sign=-1, front_scale=0.88,
        location=(0.0, -0.266, 0.422), rotation=(math.radians(-8), 0, 0),
        parent=torso, col=col, bevel_w=0.003, bevel_seg=1,
    )
    seam_strip = [(-0.070, -0.008), (0.070, -0.008), (0.074, 0.008), (-0.074, 0.008)]
    hs.create_extruded_plate(
        "Torso_CockpitSeam", seam_strip, thickness=0.020, mat=mats["dark_steel"],
        axis='Y', front_sign=-1, front_scale=0.90,
        location=(0.0, -0.274, 0.376),
        parent=torso, col=col, bevel_w=0.0015, bevel_seg=1,
    )
    hatch_lower = [
        (-0.074, -0.034), (0.074, -0.034), (0.086, -0.010),
        (0.086, 0.028), (-0.086, 0.028), (-0.086, -0.010),
    ]
    hs.create_extruded_plate(
        "Torso_CockpitHatchLower", hatch_lower, thickness=0.022, mat=mats["orange"],
        axis='Y', front_sign=-1, front_scale=0.88,
        location=(0.0, -0.268, 0.336), rotation=(math.radians(8), 0, 0),
        parent=torso, col=col, bevel_w=0.003, bevel_seg=1,
    )
    # Crisp lower sternum latch bar
    slot_poly = [(-0.048, -0.012), (0.048, -0.012), (0.054, 0.010), (-0.054, 0.010)]
    hs.create_extruded_plate(
        "Torso_SternumLatch", slot_poly, thickness=0.018, mat=mats["gunmetal"],
        axis='Y', front_sign=-1, recess_front=(0.30, 0.009), mat_recess=mats["dark_steel"],
        location=(0.0, -0.246, 0.272), rotation=(math.radians(24), 0, 0),
        parent=torso, col=col, bevel_w=0.0015, bevel_seg=1,
    )

    # ---- Sculpted Flanking Pectoral Housings with Real Recessed Louvered Intakes ----
    for sx, tag in ((1, "L"), (-1, "R")):
        pec_poly = [
            (-0.062, -0.115), (0.052, -0.125), (0.076, -0.065),
            (0.076, 0.078), (0.044, 0.122), (-0.058, 0.112),
            (-0.072, 0.055), (-0.072, -0.075),
        ]
        # Mirror x order for left side to keep CCW winding
        if sx < 0:
            pec_poly = [(-u, v) for (u, v) in reversed(pec_poly)]
        hs.create_extruded_plate(
            f"Torso_PecHousing_{tag}", pec_poly, thickness=0.088, mat=mats["gunmetal"],
            axis='Y', front_sign=-1, front_scale=0.88,
            location=(sx * 0.212, -0.165, 0.380),
            rotation=(0.0, 0.0, sx * math.radians(-14)),
            parent=torso, col=col, bevel_w=0.004,
        )
        # Carved louvered intake bay nested on front face of each pectoral
        hs.create_slotted_housing(
            f"Torso_PecIntake_{tag}",
            width=0.095, height=0.118, depth=0.036, slot_count=4,
            mat_outer=mats["gunmetal"], mat_inner=mats["dark_steel"], mat_slat=mats["steel_mid"],
            axis='Y', front_sign=-1, chamfer=0.016, border=0.018, slat_tilt_deg=22.0,
            location=(sx * 0.212, -0.205, 0.390),
            rotation=(0.0, 0.0, sx * math.radians(-14)),
            parent=torso, col=col,
        )
        # Contoured side rib orange accent strip
        rib_poly = [(-0.078, -0.058), (0.078, -0.058), (0.096, 0.018), (0.068, 0.062), (-0.068, 0.062), (-0.096, 0.018)]
        hs.create_extruded_plate(
            f"Torso_SideArmor_{tag}", rib_poly, thickness=0.032, mat=mats["orange_dark"],
            axis='X', front_sign=sx, front_scale=0.86,
            location=(sx * 0.268, 0.015, 0.275),
            parent=torso, col=col, bevel_w=0.003,
        )

    # ---- Sculpted U-Shaped Armored Collar Cradling the Head ----
    collar_arc = [
        (-0.225, 0.055), (-0.210, -0.055), (-0.155, -0.140),
        (-0.088, -0.175), (0.0, -0.180), (0.088, -0.175),
        (0.155, -0.140), (0.210, -0.055), (0.225, 0.055),
    ]
    hs.build_curved_strip("Torso_CollarRim", collar_arc, z_bottom=0.515, z_top=0.578,
                          thickness=0.048, mat=mats["gunmetal"], taper_ends=0.88,
                          bevel_w=0.004, parent=torso, col=col)
    for sx, tag in ((1, "L"), (-1, "R")):
        # Chamfered shoulder-bridge collar guards with orange accent plates
        cp_poly = [(-0.052, -0.085), (0.052, -0.085), (0.062, 0.068), (0.036, 0.095), (-0.036, 0.095), (-0.062, 0.068)]
        hs.create_extruded_plate(
            f"Torso_CollarBridge_{tag}", cp_poly, thickness=0.058, mat=mats["gunmetal"],
            axis='Z', front_sign=1, front_scale=0.86,
            location=(sx * 0.195, -0.008, 0.562),
            rotation=(0.0, sx * math.radians(10), 0.0),
            parent=torso, col=col, bevel_w=0.0035,
        )
        tab_poly = [(-0.028, -0.032), (0.028, -0.032), (0.034, 0.028), (-0.034, 0.028)]
        hs.create_extruded_plate(
            f"Torso_CollarTab_{tag}", tab_poly, thickness=0.024, mat=mats["orange"],
            axis='Y', front_sign=-1, front_scale=0.85,
            location=(sx * 0.192, -0.100, 0.565),
            rotation=(math.radians(-18), 0.0, sx * math.radians(-10)),
            parent=torso, col=col, bevel_w=0.002,
        )

    # Heavy revolved shoulder socket axle bridging torso directly into arms
    axle_prof = [
        (0.0, -0.355), (0.072, -0.355), (0.082, -0.320), (0.082, -0.240),
        (0.068, -0.220), (0.068, 0.220), (0.082, 0.240), (0.082, 0.320),
        (0.072, 0.355), (0.0, 0.355),
    ]
    hs.create_revolved("Torso_ShoulderAxle", axle_prof, mats["dark_steel"],
                       segments=26, axis='X', location=(0.0, 0.0, 0.435),
                       parent=torso, col=col, bevel_w=0.002)

    return torso


def build_backpack(parent, col, mats):
    """
    Heavy industrial thruster pack (Z = 1.24 – 1.80 m, Y = +0.18 – +0.41 m):
      - Chamfered octagonal central radiator bay with 9 horizontal louvers
      - Lower trapezoidal maintenance plate with tan chevron badge
      - Flanking side pods (X = ±0.31 m) with recessed khaki/tan canisters (rear & outer sides)
      - Twin revolved angled exhaust bells with internal turbine cones & amber core
      - Twin whip antennas on left upper back (+X = 0.23 m, reaching Z = 2.10 m & 2.02 m)
    """
    pack = create_empty("Backpack", location=(0.0, 0.20, 1.54), parent=parent, col=col)

    # Sculpted tapered rear main hull
    hull_rings = [
        chamfer_rect_ring(0.0, 0.065, -0.175, 0.46, 0.19, c_f=0.04, c_b=0.045),
        chamfer_rect_ring(0.0, 0.075, -0.050, 0.50, 0.21, c_f=0.045, c_b=0.050),
        chamfer_rect_ring(0.0, 0.072,  0.115, 0.48, 0.20, c_f=0.045, c_b=0.050),
        chamfer_rect_ring(0.0, 0.060,  0.190, 0.42, 0.17, c_f=0.045, c_b=0.045),
    ]
    hs.create_loft("Pack_MainHull", hull_rings, mats["gunmetal"],
                   bevel_w=0.004, parent=pack, col=col)

    # Chamfered octagonal central radiator housing with 9 horizontal louvers!
    hs.create_slotted_housing(
        "Pack_Radiator",
        width=0.255, height=0.295, depth=0.110, slot_count=9,
        mat_outer=mats["gunmetal"], mat_inner=mats["dark_steel"], mat_slat=mats["steel_mid"],
        axis='Y', front_sign=1, chamfer=0.036, border=0.036, slat_tilt_deg=18.0,
        location=(0.0, 0.155, 0.062), parent=pack, col=col,
    )

    # Lower trapezoidal maintenance plate with tan chevron accent
    badge_poly = [
        (-0.078, -0.038), (0.078, -0.038), (0.095, 0.024),
        (0.074, 0.040), (-0.074, 0.040), (-0.095, 0.024),
    ]
    hs.create_extruded_plate(
        "Pack_LowerPlate", badge_poly, thickness=0.038, mat=mats["steel_mid"],
        axis='Y', front_sign=1, front_scale=0.88,
        recess_front=(0.24, 0.012), mat_recess=mats["dark_steel"],
        location=(0.0, 0.188, -0.115), parent=pack, col=col, bevel_w=0.0025,
    )
    chev_poly = [(-0.028, 0.008), (0.0, -0.016), (0.028, 0.008), (0.016, 0.014), (0.0, -0.002), (-0.016, 0.014)]
    hs.create_extruded_plate(
        "Pack_Chevron", chev_poly, thickness=0.014, mat=mats["tan"],
        axis='Y', front_sign=1, front_scale=0.92,
        location=(0.0, 0.200, -0.112), parent=pack, col=col, bevel_w=0.001,
    )
    hs.add_bolt_ring("Pack_RadiatorBolts", radius=0.145, count=4, bolt_r=0.006, bolt_h=0.008,
                     mat=mats["steel_mid"], axis='Y', start_angle=math.pi * 0.25,
                     location=(0.0, 0.208, 0.062), parent=pack, col=col)

    # Flanking side equipment pods (outer X reaches ±0.32 m) with recessed khaki/tan canisters
    for sx, tag in ((1, "L"), (-1, "R")):
        pod_rings = [
            chamfer_rect_ring(0.0, 0.0, -0.135, 0.140, 0.175, c_f=0.024, c_b=0.026),
            chamfer_rect_ring(0.0, 0.0,  0.000, 0.152, 0.190, c_f=0.026, c_b=0.028),
            chamfer_rect_ring(0.0, 0.0,  0.135, 0.138, 0.172, c_f=0.024, c_b=0.026),
        ]
        hs.create_loft(f"Pack_SidePod_{tag}", pod_rings, mats["gunmetal"],
                       location=(sx * 0.242, 0.072, 0.015),
                       bevel_w=0.0035, parent=pack, col=col)

        # Rear khaki/tan canister panel with recessed dark strap
        can_poly = [(-0.044, -0.068), (0.044, -0.068), (0.052, -0.054),
                    (0.052, 0.054), (0.044, 0.068), (-0.044, 0.068),
                    (-0.052, 0.054), (-0.052, -0.054)]
        hs.create_extruded_plate(
            f"Pack_TanRear_{tag}", can_poly, thickness=0.026, mat=mats["tan"],
            axis='Y', front_sign=1, front_scale=0.88,
            location=(sx * 0.242, 0.168, 0.015),
            parent=pack, col=col, bevel_w=0.002,
        )
        # Crisp thin symmetric X-cross marking inside rear tan canister panel
        x_bar = [(-0.036, -0.003), (0.036, -0.003), (0.036, 0.003), (-0.036, 0.003)]
        for ang, xtag in ((42.0, "A"), (-42.0, "B")):
            hs.create_extruded_plate(
                f"Pack_TanX_{tag}_{xtag}", x_bar, thickness=0.005, mat=mats["dark_steel"],
                axis='Y', front_sign=1, front_scale=0.95,
                location=(sx * 0.242, 0.181, 0.015),
                rotation=(0, math.radians(ang), 0),
                parent=pack, col=col, bevel_w=0.0005, weighted_normal=False,
            )

        # Outer-side khaki/tan canister panel (clearly visible in Side view!)
        can_s_poly = [(-0.054, -0.068), (0.054, -0.068), (0.064, -0.052),
                      (0.064, 0.052), (0.054, 0.068), (-0.054, 0.068),
                      (-0.064, 0.052), (-0.064, -0.052)]
        hs.create_extruded_plate(
            f"Pack_TanSide_{tag}", can_s_poly, thickness=0.024, mat=mats["tan"],
            axis='X', front_sign=sx, front_scale=0.88,
            location=(sx * 0.318, 0.072, 0.015),
            parent=pack, col=col, bevel_w=0.002,
        )
        for ang, xtag in ((42.0, "A"), (-42.0, "B")):
            hs.create_extruded_plate(
                f"Pack_TanSideX_{tag}_{xtag}", x_bar, thickness=0.005, mat=mats["dark_steel"],
                axis='X', front_sign=sx, front_scale=0.95,
                location=(sx * 0.330, 0.072, 0.015),
                rotation=(math.radians(ang), 0, 0),
                parent=pack, col=col, bevel_w=0.0005, weighted_normal=False,
            )

    # Twin Revolved Angled Thruster Exhaust Bells (Z = 1.24 – 1.38 m -> local -0.30 to -0.16)
    bell_prof = [
        (0.052, 0.052), (0.068, 0.044), (0.068, 0.020), (0.078, 0.012),
        (0.086, -0.042), (0.090, -0.056), (0.080, -0.062),
        # Return inside bell wall
        (0.066, -0.058), (0.058, -0.010), (0.042, 0.022), (0.042, 0.052),
    ]
    cone_prof = [(0.0, -0.036), (0.018, -0.020), (0.038, 0.014), (0.044, 0.024), (0.0, 0.024)]
    for sx, tag in ((1, "L"), (-1, "R")):
        noz = create_empty(
            f"Pack_Thruster_{tag}",
            location=(sx * 0.105, 0.072, -0.205),
            rotation=(math.radians(24), sx * math.radians(-8), 0),
            parent=pack, col=col,
        )
        hs.create_revolved(f"Pack_NozzleBell_{tag}", bell_prof, mats["dark_steel"],
                           segments=28, axis='Z', close_loop=True,
                           parent=noz, col=col, bevel_w=0.0015)
        hs.create_revolved(f"Pack_NozzleRing_{tag}",
                           [(0.068, 0.010), (0.080, 0.010), (0.084, -0.008), (0.070, -0.008)],
                           mats["steel_mid"], segments=24, axis='Z', close_loop=True,
                           parent=noz, col=col, bevel_w=0.001)
        hs.create_revolved(f"Pack_NozzleCore_{tag}", cone_prof, mats["thruster_core"],
                           segments=20, axis='Z', parent=noz, col=col, bevel_w=0.0)

    # Twin Whip Antennas on Mech's LEFT upper back (+X ≈ 0.23 m; reaching Z=2.10 m outer & 2.02 m inner)
    ant_base = create_empty("Pack_Antennas_L", location=(0.230, 0.040, 0.185), parent=pack, col=col)
    collar_prof = [(0.0, 0.0), (0.020, 0.0), (0.020, 0.018), (0.014, 0.024), (0.014, 0.048), (0.0, 0.048)]
    for dx, dy, h_rod, tag in ((0.016, 0.0, 0.360, "Outer"), (-0.016, 0.010, 0.280, "Inner")):
        # Base height world = 1.54 + 0.185 = 1.725 m; +0.360 -> 2.085 (+tip = ~2.10 m), inner ~2.02 m
        hs.create_revolved(f"Pack_AntCollar_{tag}", collar_prof, mats["dark_steel"],
                           segments=16, axis='Z', cap_start=True,
                           location=(dx, dy, 0.0), parent=ant_base, col=col, bevel_w=0.001)
        rod_prof = [(0.0068, 0.036), (0.0046, h_rod - 0.015), (0.0, h_rod - 0.015)]
        hs.create_revolved(f"Pack_AntRod_{tag}", rod_prof, mats["steel_mid"],
                           segments=12, axis='Z', cap_start=True,
                           location=(dx, dy, 0.0), parent=ant_base, col=col, bevel_w=0.0)
        tip_prof = [(0.0072, h_rod - 0.025), (0.0072, h_rod + 0.012), (0.0038, h_rod + 0.020), (0.0, h_rod + 0.020)]
        hs.create_revolved(f"Pack_AntTip_{tag}", tip_prof, mats["orange"],
                           segments=12, axis='Z', cap_start=True,
                           location=(dx, dy, 0.0), parent=ant_base, col=col, bevel_w=0.0)

    return pack


def build_pelvis(parent, col, mats):
    """
    Sculpted pelvis (Z = 0.96 – 1.22 m):
      - Tapered hexagonal orange codpiece + dark lower bumper
      - Contoured orange rear pelvic skirt with dark center ridge
      - Wrap-around angled orange hip-belt flank plates (Z = 1.13 – 1.22 m)
      - Revolved hip axle & ball-joint sockets
    """
    pelvis = create_empty("Pelvis", location=(0.0, 0.0, 1.115), parent=parent, col=col)

    # Inner gunmetal pelvis block
    p_rings = [
        chamfer_rect_ring(0.0, 0.005, -0.095, 0.28, 0.20, c_f=0.04, c_b=0.04),
        chamfer_rect_ring(0.0, 0.005,  0.000, 0.36, 0.25, c_f=0.05, c_b=0.05),
        chamfer_rect_ring(0.0, 0.005,  0.095, 0.35, 0.24, c_f=0.05, c_b=0.05),
    ]
    hs.create_loft("Pelvis_Core", p_rings, mats["gunmetal"], bevel_w=0.004, parent=pelvis, col=col)

    # Heavy revolved hip axle spanning between thighs
    hip_prof = [
        (0.0, -0.245), (0.064, -0.245), (0.072, -0.215), (0.072, -0.155),
        (0.056, -0.145), (0.056, 0.145), (0.072, 0.155), (0.072, 0.215),
        (0.064, 0.245), (0.0, 0.245),
    ]
    hs.create_revolved("Pelvis_HipAxle", hip_prof, mats["dark_steel"],
                       segments=24, axis='X', location=(0.0, 0.0, -0.015),
                       parent=pelvis, col=col, bevel_w=0.002)

    # Sculpted Hexagonal Tapered Orange Codpiece (Z = 0.96 – 1.18 m -> local -0.14 to +0.08)
    cod_rings = [
        # Narrow bottom keel (local Z = -0.125)
        [(-0.042, -0.125, -0.125), (-0.060, -0.085, -0.125), (0.060, -0.085, -0.125),
         (0.042, -0.125, -0.125), (0.020, -0.132, -0.125), (-0.020, -0.132, -0.125)],
        # Mid bulge
        [(-0.068, -0.152, -0.020), (-0.095, -0.095, -0.020), (0.095, -0.095, -0.020),
         (0.068, -0.152, -0.020), (0.036, -0.162, -0.020), (-0.036, -0.162, -0.020)],
        # Wide waist top (local Z = +0.095)
        [(-0.076, -0.142, 0.095), (-0.104, -0.088, 0.095), (0.104, -0.088, 0.095),
         (0.076, -0.142, 0.095), (0.042, -0.150, 0.095), (-0.042, -0.150, 0.095)],
    ]
    hs.create_loft("Pelvis_Codpiece", cod_rings, mats["orange"],
                   start_inset=0.08, end_inset=0.08, bevel_w=0.004, parent=pelvis, col=col)
    # Dark lower guard bumper
    hs.create_extruded_plate(
        "Pelvis_LowerGuard",
        [(-0.040, -0.048), (0.040, -0.048), (0.056, 0.028), (-0.056, 0.028)],
        thickness=0.090, mat=mats["gunmetal"], axis='Y', front_sign=-1, front_scale=0.84,
        location=(0.0, -0.085, -0.132), rotation=(math.radians(16), 0, 0),
        parent=pelvis, col=col, bevel_w=0.003,
    )

    # Rear contoured orange pelvic armor plate
    rear_rings = [
        [(-0.056, 0.085, -0.100), (0.056, 0.085, -0.100), (0.068, 0.140, -0.100),
         (0.0, 0.154, -0.100), (-0.068, 0.140, -0.100)],
        [(-0.095, 0.088, 0.005), (0.095, 0.088, 0.005), (0.102, 0.152, 0.005),
         (0.0, 0.165, 0.005), (-0.102, 0.152, 0.005)],
        [(-0.106, 0.085, 0.095), (0.106, 0.085, 0.095), (0.110, 0.144, 0.095),
         (0.0, 0.155, 0.095), (-0.110, 0.144, 0.095)],
    ]
    hs.create_loft("Pelvis_RearArmor", rear_rings, mats["orange"],
                   bevel_w=0.004, parent=pelvis, col=col)
    hs.create_extruded_plate(
        "Pelvis_RearSpine",
        [(-0.022, -0.082), (0.022, -0.082), (0.032, 0.078), (-0.032, 0.078)],
        thickness=0.028, mat=mats["gunmetal"], axis='Y', front_sign=1, front_scale=0.82,
        location=(0.0, 0.156, 0.002), parent=pelvis, col=col, bevel_w=0.002,
    )

    # Wrap-around angled orange hip-belt skirts (Z = 1.13 – 1.22 m -> local +0.03 to +0.12)
    for sx, tag in ((1, "L"), (-1, "R")):
        belt_arc = [
            (sx * 0.098, -0.135), (sx * 0.178, -0.118),
            (sx * 0.214, -0.045), (sx * 0.214, 0.048),
            (sx * 0.178, 0.118),  (sx * 0.098, 0.132),
        ]
        if sx < 0:
            belt_arc = list(reversed(belt_arc))
        # Ensure arc points wrap outward around ±X correctly by using extruded angled side skirts
        skirt_poly = [
            (-0.125, -0.048), (0.125, -0.048), (0.140, -0.022),
            (0.140, 0.036), (0.118, 0.052), (-0.118, 0.052),
            (-0.140, 0.036), (-0.140, -0.022),
        ]
        hs.create_extruded_plate(
            f"Pelvis_HipBelt_{tag}", skirt_poly, thickness=0.072, mat=mats["orange"],
            axis='X', front_sign=sx, front_scale=0.86,
            recess_front=(0.24, 0.008), mat_recess=mats["orange_dark"],
            location=(sx * 0.188, 0.0, 0.074),
            rotation=(0.0, sx * math.radians(16), 0.0),
            parent=pelvis, col=col, bevel_w=0.003,
        )

    return pelvis


def build_arm(parent, col, mats, side="L"):
    """
    Sculpted heavy arm + layered pauldron + forward-canted forearm + dual 6-barrel rotary gatling.
    Arm_L (+X) receives flush UV-mapped military stencil '07' on its front-outer pauldron face.
    """
    sx = 1.0 if side == "L" else -1.0

    arm = create_empty(
        f"Arm_{side}",
        location=(sx * 0.355, 0.0, 1.645),
        rotation=(0.0, -sx * math.radians(11.5), 0.0),
        parent=parent, col=col,
    )

    # ---- Inner Structural Shoulder Frame ----
    sf_rings = [
        chamfer_rect_ring(sx * 0.075, 0.0, -0.105, 0.20, 0.23, c_f=0.035, c_b=0.035),
        chamfer_rect_ring(sx * 0.080, 0.0,  0.025, 0.23, 0.26, c_f=0.040, c_b=0.040),
        chamfer_rect_ring(sx * 0.075, 0.0,  0.145, 0.20, 0.23, c_f=0.040, c_b=0.040),
    ]
    hs.create_loft(f"Shoulder_Frame_{side}", sf_rings, mats["gunmetal"],
                   bevel_w=0.0035, parent=arm, col=col)

    # ---- Sculpted Layered Orange Pauldron (curved dome top, 45° chamfers, thick outer cheek, flared skirt) ----
    # Total shoulder width reaches X = ±0.57 m (W = 1.14 m)
    def pauldron_ring(z_val, x_in, x_out, y_half, corner_c, dome_bulge=0.0):
        # 10-point chamfered armor shell around local shoulder axis
        x_a = sx * x_in
        x_b = sx * x_out
        lo_x, hi_x = min(x_a, x_b), max(x_a, x_b)
        pts = [
            (lo_x + corner_c, -y_half, z_val),
            (hi_x - corner_c, -y_half - dome_bulge * 0.4, z_val),
            (hi_x,            -y_half + corner_c, z_val),
            (hi_x + sx * dome_bulge if sx > 0 else hi_x, -y_half * 0.35, z_val),
            (hi_x + sx * dome_bulge if sx > 0 else hi_x,  y_half * 0.35, z_val),
            (hi_x,             y_half - corner_c, z_val),
            (hi_x - corner_c,  y_half + dome_bulge * 0.4, z_val),
            (lo_x + corner_c,  y_half, z_val),
            (lo_x,             y_half - corner_c, z_val),
            (lo_x,            -y_half + corner_c, z_val),
        ]
        if sx < 0:
            # Keep outward face bulge on -X side symmetrically
            pts = [
                (hi_x - corner_c, -y_half, z_val),
                (lo_x + corner_c, -y_half - dome_bulge * 0.4, z_val),
                (lo_x,            -y_half + corner_c, z_val),
                (lo_x - dome_bulge, -y_half * 0.35, z_val),
                (lo_x - dome_bulge,  y_half * 0.35, z_val),
                (lo_x,             y_half - corner_c, z_val),
                (lo_x + corner_c,  y_half + dome_bulge * 0.4, z_val),
                (hi_x - corner_c,  y_half, z_val),
                (hi_x,             y_half - corner_c, z_val),
                (hi_x,            -y_half + corner_c, z_val),
            ]
        return pts

    # Crisp flat-topped angular chamfered pauldron (zero marshmallow subsurf!)
    p_rings = [
        pauldron_ring(-0.112, -0.012, 0.236, 0.148, 0.032, dome_bulge=0.002),  # crisp lower skirt
        pauldron_ring(-0.025, -0.012, 0.236, 0.148, 0.032, dome_bulge=0.003),  # flat vertical lower-mid
        pauldron_ring( 0.095, -0.010, 0.232, 0.146, 0.032, dome_bulge=0.002),  # broad flat upper wall
        pauldron_ring( 0.144,  0.006, 0.214, 0.130, 0.030, dome_bulge=0.000),  # sharp chamfered shoulder plateau
        pauldron_ring( 0.162,  0.026, 0.186, 0.106, 0.026, dome_bulge=0.000),  # flat heavy top cap
    ]
    pauldron_mat = mats["orange_07"] if side == "L" else mats["orange"]
    pauldron_obj = hs.create_loft(
        f"Shoulder_Pauldron_{side}", p_rings, pauldron_mat,
        start_inset=0.04, end_inset=0.08,
        subsurf_lvl=0, bevel_w=0.005, bevel_seg=1, weighted_normal=True,
        parent=arm, col=col,
    )

    # Flush UV-mapped military stencil "07" DIRECTLY onto Shoulder_Pauldron_L front flat armor faces!
    if side == "L":
        hs.assign_planar_uv(
            pauldron_obj,
            normal_dir=(0.0, -1.0, 0.0),
            u_axis=(1.0, 0.0, 0.0),
            v_axis=(0.0, 0.0, 1.0),
            min_dot=0.78,
            pad=0.14,
            center_filter=lambda c: -0.08 <= c.z <= 0.13 and 0.01 <= c.x <= 0.21,
            fallback_uv=(0.03, 0.03),
        )

    # Top dark gunmetal armor vent cap on pauldron (lowered to match flatter plateau)
    top_poly = [(-0.062, -0.084), (0.062, -0.084), (0.078, -0.056),
                (0.078, 0.056), (0.062, 0.084), (-0.062, 0.084),
                (-0.078, 0.056), (-0.078, -0.056)]
    hs.create_extruded_plate(
        f"Shoulder_TopVent_{side}", top_poly, thickness=0.026, mat=mats["gunmetal"],
        axis='Z', front_sign=1, front_scale=0.86,
        recess_front=(0.28, 0.011), mat_recess=mats["dark_steel"],
        location=(sx * 0.106, 0.0, 0.160), parent=arm, col=col, bevel_w=0.0025,
    )
    # Front/back dark lower trim lips on pauldron skirt
    for sy_b, tag in ((-1, "F"), (1, "B")):
        lip_poly = [(-0.076, -0.015), (0.076, -0.015), (0.084, 0.013), (-0.084, 0.013)]
        hs.create_extruded_plate(
            f"Shoulder_SkirtLip_{side}_{tag}", lip_poly, thickness=0.022, mat=mats["gunmetal"],
            axis='Y', front_sign=sy_b, front_scale=0.86,
            location=(sx * 0.115, sy_b * 0.148, -0.088),
            parent=arm, col=col, bevel_w=0.002,
        )

    # ---- Articulated Tapered Bicep with 3 Overlapping Flex Bands ----
    bicep_rings = [
        ellipse_ring(sx * 0.105, 0.0, -0.255, 0.072, 0.078, count=14),
        ellipse_ring(sx * 0.105, 0.0, -0.170, 0.082, 0.088, count=14),
        ellipse_ring(sx * 0.105, 0.0, -0.095, 0.078, 0.082, count=14),
    ]
    hs.create_loft(f"UpperArm_Core_{side}", bicep_rings, mats["dark_steel"],
                   bevel_w=0.002, parent=arm, col=col)
    for i, dz in enumerate((-0.125, -0.172, -0.218)):
        band_rings = [
            chamfer_rect_ring(sx * 0.105, 0.0, dz - 0.017, 0.168, 0.176, c_f=0.036, c_b=0.036),
            chamfer_rect_ring(sx * 0.105, 0.0, dz + 0.017, 0.168, 0.176, c_f=0.036, c_b=0.036),
        ]
        hs.create_loft(f"UpperArm_Band_{side}_{i}", band_rings, mats["gunmetal"],
                       bevel_w=0.0025, parent=arm, col=col)

    # ---- Revolved Concentric Elbow Actuator Drum (bent forward -32 deg around X!) ----
    elbow = create_empty(
        f"Elbow_{side}",
        location=(sx * 0.105, 0.0, -0.275),
        rotation=(math.radians(-32.0), 0.0, 0.0),
        parent=arm, col=col,
    )
    elbow_prof = [
        (0.0, -0.098), (0.048, -0.098), (0.056, -0.088), (0.072, -0.084),
        (0.082, -0.068), (0.082, 0.068), (0.072, 0.084),
        (0.056, 0.088), (0.048, 0.098), (0.0, 0.098),
    ]
    hs.create_revolved(f"Elbow_Drum_{side}", elbow_prof, mats["dark_steel"],
                       segments=28, axis='X', parent=elbow, col=col, bevel_w=0.0018)
    hs.create_revolved(
        f"Elbow_SteelRing_{side}",
        [(0.042, -0.100), (0.062, -0.100), (0.062, -0.088), (0.042, -0.088)],
        mats["steel_mid"], segments=24, axis='X', close_loop=True,
        parent=elbow, col=col, bevel_w=0.001,
    )
    hs.create_revolved(
        f"Elbow_SteelRingIn_{side}",
        [(0.042, 0.088), (0.062, 0.088), (0.062, 0.100), (0.042, 0.100)],
        mats["steel_mid"], segments=24, axis='X', close_loop=True,
        parent=elbow, col=col, bevel_w=0.001,
    )
    hs.add_bolt_ring(f"Elbow_Bolts_{side}", radius=0.052, count=6, bolt_r=0.0045, bolt_h=0.006,
                     mat=mats["steel_mid"], axis='X', double_sided=True, spread_offset=0.099,
                     parent=elbow, col=col)
    # Rear elbow armor guard cap
    hs.create_extruded_plate(
        f"Elbow_Guard_{side}",
        [(-0.054, -0.040), (0.054, -0.040), (0.068, 0.015), (0.048, 0.052), (-0.048, 0.052), (-0.068, 0.015)],
        thickness=0.042, mat=mats["gunmetal"], axis='Y', front_sign=1, front_scale=0.84,
        location=(0.0, 0.078, 0.010), parent=elbow, col=col, bevel_w=0.003,
    )

    # ---- Sculpted Forearm Gauntlet (orange inner-front shell + gunmetal outer weapon receiver) ----
    fg_rings = [
        chamfer_rect_ring(0.0, -0.005, -0.295, 0.185, 0.195, c_f=0.042, c_b=0.040),
        chamfer_rect_ring(0.0, -0.005, -0.175, 0.210, 0.220, c_f=0.046, c_b=0.044),
        chamfer_rect_ring(0.0, -0.005, -0.065, 0.190, 0.200, c_f=0.042, c_b=0.040),
    ]
    hs.create_loft(f"Forearm_Chassis_{side}", fg_rings, mats["gunmetal"],
                   bevel_w=0.0035, parent=elbow, col=col)

    # Contoured orange forearm armor gauntlet wrapping front & inner side
    gaunt_rings = [
        chamfer_rect_ring(-sx * 0.018, -0.046, -0.285, 0.168, 0.145, c_f=0.036, c_b=0.032, front_bulge=0.018),
        chamfer_rect_ring(-sx * 0.018, -0.050, -0.165, 0.188, 0.162, c_f=0.042, c_b=0.034, front_bulge=0.024),
        chamfer_rect_ring(-sx * 0.018, -0.042, -0.062, 0.172, 0.148, c_f=0.036, c_b=0.032, front_bulge=0.014),
    ]
    hs.create_loft(f"Forearm_Gauntlet_{side}", gaunt_rings, mats["orange"],
                   crease_rings={1: 0.45}, bevel_w=0.004, parent=elbow, col=col)

    # Heavy 8-sided chamfered dark-gunmetal outer weapon receiver with 3 carved cooling channels!
    rec_poly = [
        (-0.088, -0.132), (0.088, -0.132), (0.116, -0.095),
        (0.116, 0.082), (0.084, 0.128), (-0.084, 0.128),
        (-0.116, 0.082), (-0.116, -0.095),
    ]
    hs.create_extruded_plate(
        f"Forearm_Receiver_{side}", rec_poly, thickness=0.115, mat=mats["gunmetal"],
        axis='X', front_sign=sx, front_scale=0.86,
        recess_front=(0.24, 0.018), mat_recess=mats["dark_steel"],
        location=(sx * 0.108, 0.012, -0.195), parent=elbow, col=col, bevel_w=0.0035,
    )
    # 3 recessed cooling louver fins along outer receiver face
    for i, dy in enumerate((-0.052, 0.0, 0.052)):
        fin_poly = [(-0.014, -0.072), (0.014, -0.072), (0.018, 0.072), (-0.018, 0.072)]
        hs.create_extruded_plate(
            f"Forearm_RecFin_{side}_{i}", fin_poly, thickness=0.022, mat=mats["steel_mid"],
            axis='X', front_sign=sx, front_scale=0.78,
            location=(sx * 0.156, 0.012 + dy, -0.195), parent=elbow, col=col, bevel_w=0.0015,
        )
    # Revolved ribbed cylindrical ammo drum tucked neatly under rear outer receiver
    drum_prof = [
        (0.0, -0.058), (0.062, -0.058), (0.072, -0.048), (0.072, -0.022),
        (0.065, -0.016), (0.065, 0.016), (0.072, 0.022), (0.072, 0.048),
        (0.062, 0.058), (0.0, 0.058),
    ]
    hs.create_revolved(f"Forearm_AmmoDrum_{side}", drum_prof, mats["dark_steel"],
                       segments=24, axis='X',
                       location=(sx * 0.078, 0.095, -0.258), parent=elbow, col=col, bevel_w=0.0015)

    # Angled ammo-feed chute linking ammo drum into gatling breech
    chute_rings = [
        chamfer_rect_ring(sx * 0.065, 0.052, -0.275, 0.068, 0.058, c_f=0.012, c_b=0.012),
        chamfer_rect_ring(sx * 0.036, 0.005, -0.320, 0.064, 0.054, c_f=0.012, c_b=0.012),
    ]
    hs.create_loft(f"Forearm_FeedChute_{side}", chute_rings, mats["steel_mid"],
                   bevel_w=0.002, parent=elbow, col=col)

    # ---- Detailed 6-Barrel Rotary Gatling Cannon (Muzzle Z ~ 0.72 m, forward reach Y ~ -0.45 m) ----
    gatling = create_empty(
        f"Gatling_{side}",
        location=(sx * 0.028, -0.022, -0.325),
        parent=elbow, col=col,
    )
    # Revolved stepped breech collar + gear shroud
    breech_prof = [
        (0.0, 0.045), (0.078, 0.045), (0.088, 0.032), (0.088, -0.015),
        (0.092, -0.020), (0.092, -0.038), (0.078, -0.048), (0.078, -0.062),
        (0.064, -0.066), (0.0, -0.066),
    ]
    hs.create_revolved(f"Gatling_Breech_{side}", breech_prof, mats["dark_steel"],
                       segments=28, axis='Z', parent=gatling, col=col, bevel_w=0.0015)

    # Spinning barrel cluster (independent pivot empty for game engine!)
    barrels = create_empty(f"Gatling_Barrels_{side}", location=(0.0, 0.0, -0.055),
                           parent=gatling, col=col)
    barrel_len = 0.395
    ring_r = 0.052

    # Central revolved drive spindle
    spindle_prof = [
        (0.0, 0.0), (0.022, 0.0), (0.022, -0.045), (0.018, -0.050),
        (0.018, -barrel_len + 0.03), (0.025, -barrel_len + 0.025),
        (0.025, -barrel_len + 0.010), (0.0, -barrel_len + 0.010),
    ]
    hs.create_revolved(f"Gatling_Spindle_{side}", spindle_prof, mats["dark_steel"],
                       segments=16, axis='Z', parent=barrels, col=col, bevel_w=0.001)

    # 6 revolved hollow machined barrels (beefier stepped breech jacket + hollow muzzle bore)
    barrel_prof = [
        (0.0105, 0.0), (0.0230, 0.0), (0.0230, -0.068), (0.0195, -0.076),
        (0.0195, -barrel_len + 0.024), (0.0220, -barrel_len + 0.018),
        (0.0220, -barrel_len), (0.0115, -barrel_len),
        # Return inner bore
        (0.0105, -barrel_len + 0.038), (0.0105, 0.0),
    ]
    for b_idx in range(6):
        ang = b_idx * (math.pi / 3.0)
        bx = math.cos(ang) * ring_r
        by = math.sin(ang) * ring_r
        hs.create_revolved(
            f"Gatling_Barrel_{side}_{b_idx}", barrel_prof, mats["gunmetal"],
            segments=16, axis='Z', close_loop=True,
            location=(bx, by, 0.0), parent=barrels, col=col, bevel_w=0.0008,
        )

    # Two stepped bolted clamp rings + slotted muzzle stabilizer ring
    clamp_prof = [
        (0.062, 0.018), (0.080, 0.018), (0.084, 0.009),
        (0.084, -0.009), (0.080, -0.018), (0.062, -0.018),
    ]
    for c_idx, cz in enumerate((-0.148, -0.300)):
        hs.create_revolved(f"Gatling_Clamp_{side}_{c_idx}", clamp_prof, mats["steel_mid"],
                           segments=24, axis='Z', close_loop=True,
                           location=(0.0, 0.0, cz), parent=barrels, col=col, bevel_w=0.001)
    muzzle_prof = [
        (0.060, 0.014), (0.078, 0.014), (0.080, 0.005),
        (0.080, -0.011), (0.074, -0.016), (0.060, -0.016),
    ]
    hs.create_revolved(f"Gatling_MuzzleRing_{side}", muzzle_prof, mats["dark_steel"],
                       segments=24, axis='Z', close_loop=True,
                       location=(0.0, 0.0, -barrel_len + 0.020), parent=barrels, col=col, bevel_w=0.001)

    return arm


def build_leg(parent, col, mats, side="L"):
    """
    Sculpted heavy armored leg (Z = 0.00 – 1.12 m):
      - Splayed sculpted 6-station lofted thigh (outer X ~ ±0.37 m)
      - Revolved concentric knee drum + khaki/tan patella plate + curved gunmetal shield
      - 7-station muscular bulging shin/calf greave (swells out to X ±0.47 m & back at Z=0.54 m, tapers to ankle)
      - Split rear orange calf shells framing dark gunmetal hydraulic spine + twin chrome pistons
      - Revolved ankle drum + multi-segmented sculpted boot grounded cleanly at Z = 0.000 m
    """
    sx = 1.0 if side == "L" else -1.0

    leg = create_empty(f"Leg_{side}", location=(sx * 0.20, 0.0, 1.08), parent=parent, col=col)

    # ---- Hip Ball/Drum Socket ----
    hip_sock = [
        (0.0, -0.068), (0.070, -0.068), (0.080, -0.050),
        (0.080, 0.050), (0.070, 0.068), (0.0, 0.068),
    ]
    hs.create_revolved(f"Leg_HipSocket_{side}", hip_sock, mats["dark_steel"],
                       segments=24, axis='X', location=(0.0, 0.0, -0.015),
                       parent=leg, col=col, bevel_w=0.0015)

    # ---- Splayed Sculpted Thigh (Z = 0.76 – 1.12 m -> local -0.32 to +0.04) ----
    # Inner dark structural thigh frame
    t_core = [
        chamfer_rect_ring(sx * 0.042, 0.008, -0.33, 0.160, 0.185, c_f=0.036, c_b=0.036),
        chamfer_rect_ring(sx * 0.025, 0.005, -0.02, 0.175, 0.195, c_f=0.040, c_b=0.040),
    ]
    hs.create_loft(f"Thigh_Core_{side}", t_core, mats["dark_steel"],
                   bevel_w=0.003, parent=leg, col=col)

    # 6-station crisp faceted angular orange thigh armor shell (no subsurf puff!)
    def thigh_ring(z_val, cx, cy, wx, dy, bulge_f=0.010):
        return chamfer_rect_ring(cx, cy, z_val, wx, dy, c_f=0.036, c_b=0.036,
                                 front_bulge=bulge_f, back_bulge=bulge_f * 0.65)

    thigh_rings = [
        thigh_ring(-0.305, sx * 0.054, 0.008, 0.184, 0.202, 0.008),  # above knee
        thigh_ring(-0.225, sx * 0.046, 0.006, 0.206, 0.224, 0.012),  # lower-mid thigh
        thigh_ring(-0.125, sx * 0.038, 0.004, 0.215, 0.230, 0.014),  # mid thigh facet
        thigh_ring(-0.040, sx * 0.030, 0.004, 0.210, 0.224, 0.010),  # upper thigh
        thigh_ring( 0.018, sx * 0.022, 0.006, 0.192, 0.205, 0.006),  # hip tuck
        thigh_ring( 0.040, sx * 0.018, 0.008, 0.174, 0.186, 0.004),  # top bevel
    ]
    hs.create_loft(f"Thigh_Armor_{side}", thigh_rings, mats["orange"],
                   start_inset=0.05, end_inset=0.06,
                   subsurf_lvl=0, bevel_w=0.005, bevel_seg=1, weighted_normal=True,
                   parent=leg, col=col)

    # Stepped chamfered outer thigh armor plate (darker orange accent)
    ot_poly = [
        (-0.068, -0.105), (0.068, -0.105), (0.092, -0.065),
        (0.092, 0.082), (0.060, 0.118), (-0.060, 0.118),
        (-0.088, 0.082), (-0.088, -0.065),
    ]
    hs.create_extruded_plate(
        f"Thigh_OuterPlate_{side}", ot_poly, thickness=0.036, mat=mats["orange_dark"],
        axis='X', front_sign=sx, front_scale=0.84,
        recess_front=(0.24, 0.009), mat_recess=mats["gunmetal"],
        location=(sx * 0.146, 0.005, -0.145),
        rotation=(0.0, sx * math.radians(-6), 0.0),
        parent=leg, col=col, bevel_w=0.003,
    )

    # ---- Articulated Knee Assembly (Z = 0.62 – 0.85 m -> local -0.46 to -0.23) ----
    kx, kz = sx * 0.072, -0.350
    knee_prof = [
        (0.0, -0.118), (0.056, -0.118), (0.064, -0.104), (0.084, -0.098),
        (0.092, -0.078), (0.092, 0.078), (0.084, 0.098),
        (0.064, 0.104), (0.056, 0.118), (0.0, 0.118),
    ]
    hs.create_revolved(f"Knee_Drum_{side}", knee_prof, mats["dark_steel"],
                       segments=28, axis='X', location=(kx, 0.010, kz),
                       parent=leg, col=col, bevel_w=0.002)
    hs.create_revolved(
        f"Knee_SteelRing_{side}",
        [(0.048, -0.120), (0.072, -0.120), (0.072, -0.106), (0.048, -0.106)],
        mats["steel_mid"], segments=24, axis='X', close_loop=True,
        location=(kx, 0.010, kz), parent=leg, col=col, bevel_w=0.001,
    )
    hs.create_revolved(
        f"Knee_SteelRing2_{side}",
        [(0.048, 0.106), (0.072, 0.106), (0.072, 0.120), (0.048, 0.120)],
        mats["steel_mid"], segments=24, axis='X', close_loop=True,
        location=(kx, 0.010, kz), parent=leg, col=col, bevel_w=0.001,
    )
    hs.add_bolt_ring(f"Knee_Bolts_{side}", radius=0.060, count=6, bolt_r=0.0052, bolt_h=0.006,
                     mat=mats["steel_mid"], axis='X', double_sided=True, spread_offset=0.119,
                     location=(kx, 0.010, kz), parent=leg, col=col)

    # Prominent Chamfered Trapezoidal Khaki/Tan Patella Plate (Z = 0.76 – 0.84 m -> local -0.32 to -0.24)
    pat_poly = [
        (-0.072, -0.042), (0.072, -0.042), (0.082, -0.010),
        (0.064, 0.042), (-0.064, 0.042), (-0.082, -0.010),
    ]
    hs.create_extruded_plate(
        f"Knee_TanPatella_{side}", pat_poly, thickness=0.044, mat=mats["tan"],
        axis='Y', front_sign=-1, front_scale=0.86,
        location=(kx, -0.128, -0.282),
        rotation=(math.radians(-16), 0, 0),
        parent=leg, col=col, bevel_w=0.003,
    )

    # Contoured wrap-around dark gunmetal knee shield (Z = 0.62 – 0.77 m -> local -0.46 to -0.31)
    kshield_arc = [
        (kx - 0.105, -0.068), (kx - 0.076, -0.130), (kx - 0.036, -0.156),
        (kx, -0.162),
        (kx + 0.036, -0.156), (kx + 0.076, -0.130), (kx + 0.105, -0.068),
    ]
    hs.build_curved_strip(f"Knee_Shield_{side}", kshield_arc, z_bottom=-0.455, z_top=-0.315,
                          thickness=0.040, mat=mats["gunmetal"], taper_ends=0.82,
                          bevel_w=0.0035, parent=leg, col=col)
    # Recessed dark vent slot in knee shield front
    hs.create_extruded_plate(
        f"Knee_ShieldVent_{side}",
        [(-0.048, -0.036), (0.048, -0.036), (0.056, 0.036), (-0.056, 0.036)],
        thickness=0.026, mat=mats["gunmetal"], axis='Y', front_sign=-1,
        recess_front=(0.30, 0.014), mat_recess=mats["dark_steel"],
        location=(kx, -0.164, -0.388), parent=leg, col=col, bevel_w=0.002,
    )

    # Rear knee mechanical damper cylinder
    damper_prof = [(0.0, 0.0), (0.028, 0.0), (0.028, 0.065), (0.016, 0.070), (0.016, 0.155), (0.0, 0.155)]
    hs.create_revolved(f"Knee_RearDamper_{side}", damper_prof, mats["steel_mid"],
                       segments=16, axis='Z', cap_start=True,
                       location=(kx, 0.115, -0.43), rotation=(math.radians(-6), 0, 0),
                       parent=leg, col=col, bevel_w=0.001)

    # ---- Muscular Bulging Shin & Calf Greave (7-station contoured loft! Z = 0.24 – 0.68 m) ----
    # Local Z: -0.84 (ankle) up to -0.40 (below knee).
    # Swells boldly outward (world X -> ±0.47 m) and backward at Z=0.54 m (local -0.54 m)!
    def calf_ring(z_val, cx, cy, wx, dy, front_b=0.022, back_b=0.026):
        return chamfer_rect_ring(cx, cy, z_val, wx, dy, c_f=0.048, c_b=0.052,
                                 front_bulge=front_b, back_bulge=back_b)

    shin_core_rings = [
        chamfer_rect_ring(sx * 0.130, 0.015, -0.84, 0.170, 0.180, c_f=0.036, c_b=0.036),
        chamfer_rect_ring(sx * 0.110, 0.025, -0.56, 0.205, 0.240, c_f=0.042, c_b=0.042),
        chamfer_rect_ring(sx * 0.088, 0.015, -0.40, 0.180, 0.210, c_f=0.038, c_b=0.038),
    ]
    hs.create_loft(f"Shin_InnerCore_{side}", shin_core_rings, mats["dark_steel"],
                   bevel_w=0.003, parent=leg, col=col)

    # Crisp 7-station angular chamfered shin/calf shell (no subsurf puff, rear cleared for spine!)
    greave_rings = [
        calf_ring(-0.835, sx * 0.132, 0.005, 0.205, 0.198, front_b=0.012, back_b=0.006),  # narrow ankle taper
        calf_ring(-0.760, sx * 0.128, 0.008, 0.236, 0.218, front_b=0.016, back_b=0.008),  # lower shin flare
        calf_ring(-0.665, sx * 0.125, 0.012, 0.278, 0.242, front_b=0.020, back_b=0.014),  # expanding calf
        calf_ring(-0.545, sx * 0.122, 0.015, 0.296, 0.255, front_b=0.018, back_b=0.018),  # angular peak bulge (rear y <= 0.160)
        calf_ring(-0.465, sx * 0.106, 0.012, 0.268, 0.238, front_b=0.014, back_b=0.014),  # upper calf taper
        calf_ring(-0.415, sx * 0.088, 0.008, 0.228, 0.212, front_b=0.010, back_b=0.008),  # knee collar tuck
        calf_ring(-0.392, sx * 0.082, 0.005, 0.206, 0.196, front_b=0.008, back_b=0.006),  # top bevel
    ]
    hs.create_loft(f"Shin_GreaveArmor_{side}", greave_rings, mats["orange"],
                   start_inset=0.04, end_inset=0.06,
                   subsurf_lvl=0, bevel_w=0.005, bevel_seg=1, weighted_normal=True,
                   parent=leg, col=col)

    # Solid sculpted front orange shin ridge guard + crisp narrow dark horizontal trim strip
    front_shin_poly = [
        (-0.072, -0.175), (0.072, -0.175), (0.092, -0.020),
        (0.080, 0.155), (0.0, 0.176), (-0.080, 0.155), (-0.092, -0.020),
    ]
    hs.create_extruded_plate(
        f"Shin_FrontRidge_{side}", front_shin_poly, thickness=0.040, mat=mats["orange"],
        axis='Y', front_sign=-1, front_scale=0.82,
        location=(sx * 0.120, -0.126, -0.618),
        rotation=(math.radians(-4), 0, 0),
        parent=leg, col=col, bevel_w=0.003, bevel_seg=1,
    )
    hs.create_extruded_plate(
        f"Shin_FrontTrim_{side}", [(-0.068, -0.009), (0.068, -0.009), (0.072, 0.009), (-0.072, 0.009)],
        thickness=0.016, mat=mats["gunmetal"], axis='Y', front_sign=-1, front_scale=0.88,
        location=(sx * 0.124, -0.146, -0.715),
        rotation=(math.radians(-4), 0, 0),
        parent=leg, col=col, bevel_w=0.0015, bevel_seg=1,
    )

    # Contoured outer calf pod armor (orange dark accent + recessed latch)
    oc_poly = [
        (-0.074, -0.120), (0.074, -0.120), (0.104, -0.038),
        (0.104, 0.072), (0.068, 0.128), (-0.068, 0.128),
        (-0.096, 0.072), (-0.096, -0.038),
    ]
    hs.create_extruded_plate(
        f"Shin_OuterPod_{side}", oc_poly, thickness=0.034, mat=mats["orange_dark"],
        axis='X', front_sign=sx, front_scale=0.82,
        recess_front=(0.24, 0.009), mat_recess=mats["gunmetal"],
        location=(sx * 0.258, 0.018, -0.575),
        rotation=(0.0, sx * math.radians(-10), 0.0),
        parent=leg, col=col, bevel_w=0.003,
    )

    # Exposed rear calf dark gunmetal mechanical spine channel (proud from knee to ankle, y back ~0.176!)
    hs.create_extruded_plate(
        f"Shin_RearSpine_{side}",
        [(-0.052, -0.235), (0.052, -0.235), (0.064, 0.235), (-0.064, 0.235)],
        thickness=0.056, mat=mats["gunmetal"], axis='Y', front_sign=1, front_scale=0.86,
        location=(sx * 0.122, 0.148, -0.608),
        rotation=(0.0, 0.0, 0.0),
        parent=leg, col=col, bevel_w=0.003, bevel_seg=1,
    )
    # Upper knee-back dark gunmetal shroud linking Knee_Drum cleanly into Shin_RearSpine
    hs.create_extruded_plate(
        f"Knee_RearShroud_{side}",
        [(-0.072, -0.068), (0.072, -0.068), (0.084, 0.048), (-0.084, 0.048)],
        thickness=0.064, mat=mats["gunmetal"], axis='Y', front_sign=1, front_scale=0.86,
        location=(kx + sx * 0.028, 0.118, -0.375),
        rotation=(math.radians(8), 0, 0),
        parent=leg, col=col, bevel_w=0.003, bevel_seg=1,
    )
    # Twin exposed chrome hydraulic pistons running cleanly along back of Shin_RearSpine (y = 0.184)
    for px_off, ptag in ((-0.028, "A"), (0.028, "B")):
        sp_prof = [(0.0, 0.0), (0.015, 0.0), (0.015, 0.145), (0.020, 0.150),
                   (0.020, 0.164), (0.010, 0.167), (0.010, 0.340), (0.0, 0.340)]
        hs.create_revolved(f"Shin_RearPiston_{side}_{ptag}", sp_prof, mats["steel_mid"],
                           segments=14, axis='Z', cap_start=True,
                           location=(sx * 0.122 + px_off, 0.184, -0.780),
                           rotation=(0.0, 0.0, 0.0),
                           parent=leg, col=col, bevel_w=0.001)

    # ---- Revolved Heavy Ankle Drum (Z = 0.14 – 0.25 m -> local -0.94 to -0.83) ----
    fx = sx * 0.165  # Boot center world X = ±0.365 m -> width 0.28 m reaches ±0.505..0.54 m
    az = -0.880
    ankle_prof = [
        (0.0, -0.124), (0.052, -0.124), (0.062, -0.108), (0.084, -0.100),
        (0.090, -0.075), (0.090, 0.075), (0.084, 0.100),
        (0.062, 0.108), (0.052, 0.124), (0.0, 0.124),
    ]
    hs.create_revolved(f"Ankle_Drum_{side}", ankle_prof, mats["dark_steel"],
                       segments=26, axis='X', location=(fx, 0.010, az),
                       parent=leg, col=col, bevel_w=0.002)
    hs.create_revolved(
        f"Ankle_SteelRing_{side}",
        [(0.044, -0.126), (0.068, -0.126), (0.068, -0.112), (0.044, -0.112)],
        mats["steel_mid"], segments=22, axis='X', close_loop=True,
        location=(fx, 0.010, az), parent=leg, col=col, bevel_w=0.001,
    )
    hs.create_revolved(
        f"Ankle_SteelRing2_{side}",
        [(0.044, 0.112), (0.068, 0.112), (0.068, 0.126), (0.044, 0.126)],
        mats["steel_mid"], segments=22, axis='X', close_loop=True,
        location=(fx, 0.010, az), parent=leg, col=col, bevel_w=0.001,
    )
    hs.add_bolt_ring(f"Ankle_Bolts_{side}", radius=0.056, count=6, bolt_r=0.0048, bolt_h=0.005,
                     mat=mats["steel_mid"], axis='X', double_sided=True, spread_offset=0.125,
                     location=(fx, 0.010, az), parent=leg, col=col)

    # Flared armored ankle collar cuff
    cuff_arc = [
        (fx - 0.115, 0.055), (fx - 0.110, -0.055), (fx - 0.065, -0.108),
        (fx, -0.118),
        (fx + 0.065, -0.108), (fx + 0.110, -0.055), (fx + 0.115, 0.055),
    ]
    hs.build_curved_strip(f"Ankle_Cuff_{side}", cuff_arc, z_bottom=-0.895, z_top=-0.805,
                          thickness=0.032, mat=mats["gunmetal"], taper_ends=0.84,
                          bevel_w=0.003, parent=leg, col=col)

    # ---- Multi-Segmented Sculpted Heavy Combat Boot (grounded cleanly at world Z = 0.000 -> local Z = -1.08) ----
    sz_bot = -1.080

    # Arched chamfered instep armor hood
    instep_rings = [
        chamfer_rect_ring(fx, -0.032, sz_bot + 0.052, 0.258, 0.260, c_f=0.048, c_b=0.045),
        chamfer_rect_ring(fx, -0.025, sz_bot + 0.115, 0.238, 0.235, c_f=0.046, c_b=0.042),
        chamfer_rect_ring(fx, -0.008, sz_bot + 0.175, 0.200, 0.195, c_f=0.040, c_b=0.038),
    ]
    hs.create_loft(f"Foot_InstepHood_{side}", instep_rings, mats["gunmetal"],
                   bevel_w=0.004, parent=leg, col=col)

    # Split sculpted left/right chamfered armored toe shells with crisp center mechanical gap!
    for tx, ttag in ((-0.070, "In"), (0.070, "Out")):
        toe_rings = [
            chamfer_rect_ring(fx + tx, -0.155, sz_bot + 0.024, 0.122, 0.165, c_f=0.026, c_b=0.022),
            chamfer_rect_ring(fx + tx, -0.145, sz_bot + 0.068, 0.116, 0.150, c_f=0.026, c_b=0.022),
            chamfer_rect_ring(fx + tx, -0.115, sz_bot + 0.110, 0.098, 0.115, c_f=0.024, c_b=0.020),
        ]
        hs.create_loft(f"Foot_ToeShell_{side}_{ttag}", toe_rings, mats["gunmetal"],
                       bevel_w=0.0035, parent=leg, col=col)
        # Toe sole lug cleat flat at world Z = 0.000
        lug_rings = [
            chamfer_rect_ring(fx + tx, -0.168, sz_bot + 0.000, 0.128, 0.150, c_f=0.024, c_b=0.020),
            chamfer_rect_ring(fx + tx, -0.162, sz_bot + 0.030, 0.122, 0.145, c_f=0.024, c_b=0.020),
        ]
        hs.create_loft(f"Foot_ToeCleat_{side}_{ttag}", lug_rings, mats["dark_steel"],
                       bevel_w=0.0025, parent=leg, col=col)

    # Sculpted rear heel armor spur + grounded heel sole cleat (Z = 0.000)
    heel_rings = [
        chamfer_rect_ring(fx, 0.105, sz_bot + 0.022, 0.236, 0.130, c_f=0.032, c_b=0.036),
        chamfer_rect_ring(fx, 0.100, sz_bot + 0.088, 0.218, 0.122, c_f=0.030, c_b=0.034),
        chamfer_rect_ring(fx, 0.088, sz_bot + 0.138, 0.188, 0.104, c_f=0.028, c_b=0.030),
    ]
    hs.create_loft(f"Foot_HeelSpur_{side}", heel_rings, mats["gunmetal"],
                   bevel_w=0.0035, parent=leg, col=col)
    heel_cleat = [
        chamfer_rect_ring(fx, 0.108, sz_bot + 0.000, 0.244, 0.126, c_f=0.030, c_b=0.034),
        chamfer_rect_ring(fx, 0.105, sz_bot + 0.030, 0.238, 0.122, c_f=0.030, c_b=0.034),
    ]
    hs.create_loft(f"Foot_HeelCleat_{side}", heel_cleat, mats["dark_steel"],
                   bevel_w=0.0025, parent=leg, col=col)

    # Thick arched mid-sole block tying toe & heel together (bottom raised slightly for authentic tread silhouette)
    mid_sole = [
        chamfer_rect_ring(fx, -0.022, sz_bot + 0.012, 0.246, 0.195, c_f=0.036, c_b=0.036),
        chamfer_rect_ring(fx, -0.022, sz_bot + 0.056, 0.256, 0.215, c_f=0.038, c_b=0.038),
    ]
    hs.create_loft(f"Foot_MidSole_{side}", mid_sole, mats["dark_steel"],
                   bevel_w=0.003, parent=leg, col=col)

    # Side ankle stabilizer pads reaching outer stance X ≈ ±0.52 m
    for psx, ptag in ((1, "A"), (-1, "B")):
        pad_poly = [(-0.072, -0.038), (0.072, -0.038), (0.088, 0.018), (0.058, 0.046), (-0.058, 0.046), (-0.088, 0.018)]
        hs.create_extruded_plate(
            f"Foot_SidePad_{side}_{ptag}", pad_poly, thickness=0.032, mat=mats["gunmetal"],
            axis='X', front_sign=psx, front_scale=0.82,
            location=(fx + psx * 0.132, -0.018, sz_bot + 0.068),
            rotation=(0.0, psx * math.radians(14), 0.0),
            parent=leg, col=col, bevel_w=0.0025,
        )

    return leg


def build_vanguard_01(mats):
    col = ensure_collection("Vanguard_01")
    root = create_empty("Vanguard_01_Root", location=(0.0, 0.0, 0.0), col=col)

    build_head(root, col, mats)
    build_torso(root, col, mats)
    build_backpack(root, col, mats)
    build_pelvis(root, col, mats)
    build_arm(root, col, mats, side="L")
    build_arm(root, col, mats, side="R")
    build_leg(root, col, mats, side="L")
    build_leg(root, col, mats, side="R")

    return root, col


# ---------------------------------------------------------------------------
# Studio Lighting, Cameras & Verification Render Pipeline
# ---------------------------------------------------------------------------
def setup_studio(col_studio):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        scene.cycles.use_denoising = False

    scene.view_settings.view_transform = 'AgX' if 'AgX' in [
        i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items
    ] else 'Filmic'
    look_items = [i.identifier for i in scene.view_settings.bl_rna.properties['look'].enum_items]
    scene.view_settings.look = 'AgX - Medium High Contrast' if 'AgX - Medium High Contrast' in look_items else 'None'
    scene.view_settings.exposure = 0.0

    # Neutral warm-grey studio background matching docs/icarus/art/vanguard-01.png (sRGB ~ 183,172,168)
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.48, 0.42, 0.39, 1.0)
        bg.inputs["Strength"].default_value = 0.92

    # Shadow catcher studio floor at exact Z = 0.000
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=14.0)
    floor_mat = _make_gltf_mat("Mat_StudioFloor", (0.46, 0.41, 0.38), 0.0, 0.92)
    floor = hs.finish_mesh("Studio_Floor", bm, floor_mat, col=col_studio,
                           location=(0, 0, -0.001), bevel_w=0.0, weighted_normal=False)
    floor.is_shadow_catcher = True

    def add_area_light(name, loc, target, energy, size, color=(1.0, 0.98, 0.95)):
        ldata = bpy.data.lights.new(name, type='AREA')
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        col_studio.objects.link(lobj)
        return lobj

    add_area_light("Key_FrontLeft", (3.2, -3.6, 3.4), (0, 0, 1.05), energy=280, size=2.4, color=(1.0, 0.97, 0.93))
    add_area_light("Fill_FrontRight", (-3.6, -2.8, 2.2), (0, 0, 1.0), energy=130, size=3.2, color=(0.90, 0.95, 1.0))
    add_area_light("Key_Back", (-2.6, 3.8, 3.2), (0, 0, 1.05), energy=260, size=2.6, color=(1.0, 0.98, 0.95))
    add_area_light("Rim_BackRight", (3.0, 3.2, 2.4), (0, 0, 1.0), energy=125, size=2.4, color=(0.92, 0.96, 1.0))
    add_area_light("Top_Soft", (0.0, 0.0, 4.8), (0, 0, 1.0), energy=125, size=3.5, color=(1.0, 1.0, 1.0))


def create_camera(name, location, target, ortho=True, ortho_scale=2.46, lens=42.0, col=None):
    cdata = bpy.data.cameras.new(name)
    if ortho:
        cdata.type = 'ORTHO'
        cdata.ortho_scale = ortho_scale
    else:
        cdata.type = 'PERSP'
        cdata.lens = lens
    cobj = bpy.data.objects.new(name, cdata)
    cobj.location = location
    direction = Vector(target) - Vector(location)
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    if col is not None:
        col.objects.link(cobj)
    else:
        bpy.context.scene.collection.objects.link(cobj)
    return cobj


def _stitch_images_horizontal(paths, out_path):
    imgs = [bpy.data.images.load(p) for p in paths]
    w, h = imgs[0].size[0], imgs[0].size[1]
    arrs = []
    for im in imgs:
        buf = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        arrs.append(buf.reshape((h, w, 4)))
    stitched = np.concatenate(arrs, axis=1)
    out = bpy.data.images.new(os.path.basename(out_path), width=w * len(imgs), height=h, alpha=True)
    out.pixels.foreach_set(stitched.ravel())
    out.filepath_raw = out_path
    out.file_format = 'PNG'
    out.save()


def render_clay_and_wireframe(col_mech, col_studio, cam_hero):
    """Render side-by-side matte AO clay sculpt (with Bevel) + clean quad wireframe (Bevel muted)."""
    scene = bpy.context.scene
    scene.render.resolution_x = 960
    scene.render.resolution_y = 960
    scene.cycles.samples = 12 if FAST_MODE else 20

    # Neutral studio matte clay material with AO shading + crisp dark wireframe material
    clay_mat = _make_cycles_mat("Mat_Clay_Preview", (0.56, 0.54, 0.51),
                                metallic=0.0, roughness=0.68, edge_wear=0.06, ao_dark=0.58, bump_strength=0.0)
    wire_mat = bpy.data.materials.new("Mat_Wire_Overlay")
    wire_mat.use_nodes = True
    nt = wire_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.04, 0.045, 0.055, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85

    # Backup original materials and apply clay mat
    mesh_objs = [o for o in col_mech.all_objects if o.type == 'MESH']
    orig_mats = {}
    for o in mesh_objs:
        orig_mats[o.name] = list(o.data.materials)
        o.data.materials.clear()
        o.data.materials.append(clay_mat)

    scene.camera = cam_hero
    clay_path = os.path.join(RENDER_DIR, "_tmp_clay.png")
    scene.render.filepath = clay_path
    bpy.ops.render.render(write_still=True)

    # Wireframe pass: mute BEVEL modifiers so true loft/revolve quad topology reads cleanly!
    muted_bevels = []
    wf_mods = []
    for o in mesh_objs:
        for mod in o.modifiers:
            if mod.type == 'BEVEL':
                muted_bevels.append((mod, mod.show_render))
                mod.show_render = False
        # Skip dense micro-bolts for clean visual readability
        if "Bolts" in o.name:
            continue
        # Ensure slot 1 holds wire_mat
        if len(o.data.materials) < 2:
            o.data.materials.append(wire_mat)
        else:
            o.data.materials[1] = wire_mat
        wf = o.modifiers.new("_PreviewWire", 'WIREFRAME')
        wf.thickness = 0.0022
        wf.use_replace = False
        wf.material_offset = 1
        wf.use_even_offset = True
        wf_mods.append((o, wf))

    wire_path = os.path.join(RENDER_DIR, "_tmp_wire.png")
    scene.render.filepath = wire_path
    bpy.ops.render.render(write_still=True)

    # Restore original materials & modifiers immediately
    for o, wf in wf_mods:
        o.modifiers.remove(wf)
    for mod, prev in muted_bevels:
        mod.show_render = prev
    for o in mesh_objs:
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)

    out_cw = os.path.join(RENDER_DIR, "vanguard-01-clay-wireframe.png")
    _stitch_images_horizontal([clay_path, wire_path], out_cw)
    for tmp in (clay_path, wire_path):
        if os.path.exists(tmp):
            os.remove(tmp)
    print(f"[Vanguard-01] Saved {out_cw}")


def render_suite(col_mech, col_studio):
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = False

    ortho_s = 14 if FAST_MODE else 24
    hero_s = 16 if FAST_MODE else 28

    scene.render.resolution_x = 800
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.cycles.samples = ortho_s

    center_z = 1.04
    ortho_views = [
        ("Cam_Front", (0.0, -5.0, center_z), (0.0, 0.0, center_z), 2.48,
         os.path.join(RENDER_DIR, "vanguard-01-front.png")),
        ("Cam_Side", (5.0, 0.0, center_z), (0.0, 0.0, center_z), 2.48,
         os.path.join(RENDER_DIR, "vanguard-01-side.png")),
        ("Cam_Back", (0.0, 5.0, center_z), (0.0, 0.0, center_z), 2.48,
         os.path.join(RENDER_DIR, "vanguard-01-back.png")),
    ]
    ortho_paths = []
    for cname, loc, tgt, oscale, out_path in ortho_views:
        cam = create_camera(cname, loc, tgt, ortho=True, ortho_scale=oscale, col=col_studio)
        scene.camera = cam
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        ortho_paths.append(out_path)

    _stitch_images_horizontal(
        ortho_paths, os.path.join(RENDER_DIR, "vanguard-01-orthographic-sheet.png")
    )

    # 3/4 Front Hero Perspective
    scene.render.resolution_x = 1152
    scene.render.resolution_y = 900
    scene.cycles.samples = hero_s
    cam_front_3q = create_camera(
        "Cam_Front3Q",
        location=(2.20, -3.10, 1.56),
        target=(0.0, -0.05, 1.02),
        ortho=False, lens=42.0, col=col_studio,
    )
    scene.camera = cam_front_3q
    scene.render.filepath = os.path.join(RENDER_DIR, "vanguard-01-front-3q.png")
    bpy.ops.render.render(write_still=True)

    # 3/4 Rear Launch Combat Perspective
    cam_rear = create_camera(
        "Cam_RearLaunch",
        location=(1.65, 3.25, 1.98),
        target=(0.0, -0.10, 1.00),
        ortho=False, lens=40.0, col=col_studio,
    )
    scene.camera = cam_rear
    scene.render.filepath = os.path.join(RENDER_DIR, "vanguard-01-rear-launch.png")
    bpy.ops.render.render(write_still=True)

    # Side-by-side Clay + Clean Quad Wireframe
    render_clay_and_wireframe(col_mech, col_studio, cam_front_3q)


# ---------------------------------------------------------------------------
# Diagnostics, .blend Save & Clean glTF 2.0 Export Swap
# ---------------------------------------------------------------------------
def print_stats(col_mech):
    total_verts = 0
    total_tris = 0
    min_co = Vector((1e9, 1e9, 1e9))
    max_co = Vector((-1e9, -1e9, -1e9))

    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in col_mech.all_objects:
        if obj.type != 'MESH':
            continue
        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        me.calc_loop_triangles()
        total_verts += len(me.vertices)
        total_tris += len(me.loop_triangles)
        for corner in eval_obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_co.x = min(min_co.x, wc.x)
            min_co.y = min(min_co.y, wc.y)
            min_co.z = min(min_co.z, wc.z)
            max_co.x = max(max_co.x, wc.x)
            max_co.y = max(max_co.y, wc.y)
            max_co.z = max(max_co.z, wc.z)
        eval_obj.to_mesh_clear()

    dims = max_co - min_co
    print(f"[Vanguard-01 v3] Verts: {total_verts}, Tris: {total_tris}")
    print(f"[Vanguard-01 v3] Bounds X:[{min_co.x:.3f},{max_co.x:.3f}] "
          f"Y:[{min_co.y:.3f},{max_co.y:.3f}] Z:[{min_co.z:.3f},{max_co.z:.3f}]")
    print(f"[Vanguard-01 v3] Dims W={dims.x:.3f}m D={dims.y:.3f}m H={dims.z:.3f}m")


def export_blend_and_glb(col_mech, cycles_mats, gltf_mats):
    # Save rich Cycles .blend first
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[Vanguard-01 v3] Saved {BLEND_PATH}")

    # Map Cycles mat -> (gltf mat, original name)
    swap_map = {}
    for k in cycles_mats:
        swap_map[cycles_mats[k]] = (gltf_mats[k], cycles_mats[k].name)

    mesh_objs = [o for o in col_mech.all_objects if o.type == 'MESH']
    orig_slots = {}
    for o in mesh_objs:
        orig_slots[o.name] = list(o.data.materials)
        for idx, m in enumerate(o.data.materials):
            if m in swap_map:
                gm, orig_name = swap_map[m]
                # Temporarily rename glTF mat cleanly for GLB export
                o.data.materials[idx] = gm

    # Rename glTF mats to clean names during export (suffixing Cycles mats briefly)
    temp_names = []
    for k in cycles_mats:
        cm, gm = cycles_mats[k], gltf_mats[k]
        orig_n = cm.name
        cm.name = orig_n + "_CYCLES_TMP"
        gm.name = orig_n
        temp_names.append((cm, gm, orig_n))

    bpy.ops.object.select_all(action='DESELECT')
    for obj in col_mech.all_objects:
        obj.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
    )
    print(f"[Vanguard-01 v3] Exported {GLB_PATH}")

    # Restore exact names and Cycles materials
    for cm, gm, orig_n in temp_names:
        gm.name = orig_n + "_GLTF"
        cm.name = orig_n
    for o in mesh_objs:
        for idx, m in enumerate(orig_slots[o.name]):
            o.data.materials[idx] = m


def main():
    reset_scene()
    cycles_mats, gltf_mats = create_materials()
    root, col_mech = build_vanguard_01(cycles_mats)
    col_studio = ensure_collection("Studio")
    setup_studio(col_studio)

    bpy.context.view_layer.update()
    print_stats(col_mech)
    export_blend_and_glb(col_mech, cycles_mats, gltf_mats)

    if not SKIP_RENDERS:
        render_suite(col_mech, col_studio)
        print("[Vanguard-01 v3] All renders completed successfully.")


if __name__ == "__main__":
    main()
