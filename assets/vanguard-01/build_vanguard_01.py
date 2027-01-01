"""
Vanguard-01 (一号机「先锋」) — Heavy Orange/Gunmetal Dual-Gatling Mecha
Procedural Blender 4.0+ modeling, material, GLB export & verification render script.

Reference: docs/icarus/art/vanguard-01.png
Coordinate convention:
  - Blender scene: +Z up, -Y front (facing front camera at -Y), +X mech's left.
  - Feet grounded cleanly at Z = 0.0; total helmet height ~ 2.00 m (antennas reach ~2.18 m).
  - glTF 2.0 (.glb) export: Y-up (+Z forward in Three.js).

Usage:
  blender --background --python assets/vanguard-01/build_vanguard_01.py
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RENDER_DIR = os.path.join(SCRIPT_DIR, "renders")
BLEND_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.blend")
GLB_PATH = os.path.join(SCRIPT_DIR, "vanguard-01.glb")

os.makedirs(RENDER_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Scene Reset & Collection Helpers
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
    emp.empty_display_size = 0.12
    emp.location = location
    emp.rotation_euler = rotation
    if col is not None:
        col.objects.link(emp)
    else:
        bpy.context.scene.collection.objects.link(emp)
    if parent is not None:
        emp.parent = parent
    return emp


# ---------------------------------------------------------------------------
# Materials (Blender 4.0 Principled BSDF + glTF PBR safe)
# ---------------------------------------------------------------------------
def make_pbr_material(name, base_color, metallic=0.2, roughness=0.45,
                      emission_color=None, emission_strength=0.0,
                      noise_scale=28.0, noise_strength=0.04, bump_strength=0.04):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.5

    if emission_color is not None and emission_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    if noise_strength > 0.0 and emission_strength == 0.0:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-680, 0)

        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-460, 120)
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 6.0
        noise.inputs["Roughness"].default_value = 0.65

        map_r = nt.nodes.new("ShaderNodeMapRange")
        map_r.location = (-200, -40)
        map_r.inputs["To Min"].default_value = max(0.18, roughness - 0.09)
        map_r.inputs["To Max"].default_value = min(0.92, roughness + 0.09)

        mix_c = nt.nodes.new("ShaderNodeMix")
        mix_c.data_type = 'RGBA'
        mix_c.location = (-160, 180)
        mix_c.inputs["A"].default_value = (*base_color, 1.0)
        dark_c = (base_color[0] * 0.65, base_color[1] * 0.65, base_color[2] * 0.65, 1.0)
        mix_c.inputs["B"].default_value = dark_c

        map_f = nt.nodes.new("ShaderNodeMapRange")
        map_f.location = (-300, 160)
        map_f.inputs["To Min"].default_value = 0.0
        map_f.inputs["To Max"].default_value = noise_strength * 2.5

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-80, -220)
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.004

        nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], map_f.inputs["Value"])
        nt.links.new(map_f.outputs["Result"], mix_c.inputs["Factor"])
        nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])
        nt.links.new(noise.outputs["Fac"], map_r.inputs["Value"])
        nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_materials():
    mats = {}
    # Deep burnt industrial tactical orange matching vanguard-01.png under AgX
    mats["orange"] = make_pbr_material(
        "Mat_Armor_Orange",
        base_color=(0.56, 0.135, 0.022),
        metallic=0.14,
        roughness=0.48,
        noise_scale=20.0,
        noise_strength=0.18,
        bump_strength=0.05,
    )
    mats["orange_dark"] = make_pbr_material(
        "Mat_Armor_OrangeDark",
        base_color=(0.36, 0.085, 0.015),
        metallic=0.18,
        roughness=0.52,
        noise_scale=24.0,
        noise_strength=0.15,
        bump_strength=0.04,
    )
    # Heavy charcoal gunmetal armor & frame
    mats["gunmetal"] = make_pbr_material(
        "Mat_Frame_Gunmetal",
        base_color=(0.048, 0.050, 0.053),
        metallic=0.68,
        roughness=0.44,
        noise_scale=28.0,
        noise_strength=0.16,
        bump_strength=0.04,
    )
    # Deep recessed mechanical dark steel
    mats["dark_steel"] = make_pbr_material(
        "Mat_Mech_DarkSteel",
        base_color=(0.022, 0.024, 0.026),
        metallic=0.78,
        roughness=0.38,
        noise_scale=34.0,
        noise_strength=0.12,
        bump_strength=0.03,
    )
    # Mid-grey structural steel for pistons, clamp rings, bolts
    mats["steel_mid"] = make_pbr_material(
        "Mat_Mech_SteelMid",
        base_color=(0.135, 0.140, 0.148),
        metallic=0.80,
        roughness=0.36,
        noise_scale=32.0,
        noise_strength=0.12,
        bump_strength=0.03,
    )
    # Khaki / olive-tan accent plates (knee cap top plates, backpack side panels)
    mats["tan"] = make_pbr_material(
        "Mat_Accent_Tan",
        base_color=(0.30, 0.25, 0.15),
        metallic=0.12,
        roughness=0.54,
        noise_scale=24.0,
        noise_strength=0.14,
        bump_strength=0.03,
    )
    # Glowing ice-cyan horizontal visor
    mats["visor"] = make_pbr_material(
        "Mat_Visor_Cyan",
        base_color=(0.20, 0.90, 1.0),
        metallic=0.1,
        roughness=0.10,
        emission_color=(0.26, 0.92, 1.0),
        emission_strength=5.5,
        noise_strength=0.0,
    )
    # Subtle warm amber-orange inner thruster nozzle core
    mats["thruster_glow"] = make_pbr_material(
        "Mat_Thruster_Core",
        base_color=(0.75, 0.24, 0.04),
        metallic=0.2,
        roughness=0.32,
        emission_color=(0.88, 0.32, 0.05),
        emission_strength=1.8,
        noise_strength=0.0,
    )
    # Stencil off-white paint for "07"
    mats["stencil"] = make_pbr_material(
        "Mat_Stencil_White",
        base_color=(0.82, 0.79, 0.73),
        metallic=0.04,
        roughness=0.58,
        noise_scale=38.0,
        noise_strength=0.10,
        bump_strength=0.01,
    )
    return mats


# ---------------------------------------------------------------------------
# Hard-Surface Geometry Primitives (bmesh with crisp chamfers)
# ---------------------------------------------------------------------------
def finish_mesh_obj(name, bm, mat, parent=None, col=None, location=(0, 0, 0),
                    rotation=(0, 0, 0), smooth_angle=35.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(smooth_angle)

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if mat is not None:
        obj.data.materials.append(mat)
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def add_beveled_box(name, size, location=(0, 0, 0), rotation=(0, 0, 0),
                    bevel=0.014, segments=2, taper_top=(1.0, 1.0),
                    taper_front=(1.0, 1.0), mat=None, parent=None, col=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        x, y, z = v.co.x * sx, v.co.y * sy, v.co.z * sz
        if v.co.z > 0:
            x *= taper_top[0]
            y *= taper_top[1]
        if v.co.y < 0:
            x *= taper_front[0]
            z *= taper_front[1]
        v.co = Vector((x, y, z))

    if bevel > 0.0:
        max_b = min(sx, sy, sz) * 0.36
        b = min(bevel, max_b)
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=b,
            segments=segments,
            affect='EDGES',
            clamp_overlap=True,
        )
    return finish_mesh_obj(name, bm, mat, parent=parent, col=col,
                           location=location, rotation=rotation)


def add_cylinder(name, radius, depth, segments=24, location=(0, 0, 0),
                 rotation=(0, 0, 0), bevel=0.005, radius_top=None,
                 mat=None, parent=None, col=None):
    bm = bmesh.new()
    r2 = radius if radius_top is None else radius_top
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=r2,
        depth=depth,
    )
    if bevel > 0.0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and
                     abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
        if cap_edges:
            bmesh.ops.bevel(
                bm,
                geom=cap_edges,
                offset=min(bevel, min(radius, r2, depth) * 0.3),
                segments=1,
                affect='EDGES',
                clamp_overlap=True,
            )
    return finish_mesh_obj(name, bm, mat, parent=parent, col=col,
                           location=location, rotation=rotation)


def add_hollow_tube(name, r_outer, r_inner, depth, segments=20,
                    location=(0, 0, 0), rotation=(0, 0, 0),
                    mat=None, parent=None, col=None):
    bm = bmesh.new()
    half = depth * 0.5
    ring_bo, ring_to, ring_bi, ring_ti = [], [], [], []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        ring_bo.append(bm.verts.new((r_outer * ca, r_outer * sa, -half)))
        ring_to.append(bm.verts.new((r_outer * ca, r_outer * sa, half)))
        ring_bi.append(bm.verts.new((r_inner * ca, r_inner * sa, -half)))
        ring_ti.append(bm.verts.new((r_inner * ca, r_inner * sa, half)))

    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new((ring_bo[i], ring_bo[j], ring_to[j], ring_to[i]))
        bm.faces.new((ring_ti[i], ring_ti[j], ring_bi[j], ring_bi[i]))
        bm.faces.new((ring_to[i], ring_to[j], ring_ti[j], ring_ti[i]))
        bm.faces.new((ring_bi[i], ring_bi[j], ring_bo[j], ring_bo[i]))

    return finish_mesh_obj(name, bm, mat, parent=parent, col=col,
                           location=location, rotation=rotation)


def add_wedge_plate(name, width, depth, height, front_top_inset=0.04,
                    front_bot_inset=0.0, top_width_scale=0.92,
                    bevel=0.010, location=(0, 0, 0), rotation=(0, 0, 0),
                    mat=None, parent=None, col=None):
    bm = bmesh.new()
    hw = width * 0.5
    hd = depth * 0.5
    hh = height * 0.5
    htw = hw * top_width_scale

    v0 = bm.verts.new((-hw, -hd + front_bot_inset, -hh))
    v1 = bm.verts.new((hw, -hd + front_bot_inset, -hh))
    v2 = bm.verts.new((hw, hd, -hh))
    v3 = bm.verts.new((-hw, hd, -hh))
    v4 = bm.verts.new((-htw, -hd + front_top_inset, hh))
    v5 = bm.verts.new((htw, -hd + front_top_inset, hh))
    v6 = bm.verts.new((htw, hd, hh))
    v7 = bm.verts.new((-htw, hd, hh))

    bm.faces.new((v0, v1, v2, v3))
    bm.faces.new((v7, v6, v5, v4))
    bm.faces.new((v0, v4, v5, v1))
    bm.faces.new((v1, v5, v6, v2))
    bm.faces.new((v2, v6, v7, v3))
    bm.faces.new((v3, v7, v4, v0))

    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=min(bevel, min(width, depth, height) * 0.25),
            segments=2,
            affect='EDGES',
            clamp_overlap=True,
        )
    return finish_mesh_obj(name, bm, mat, parent=parent, col=col,
                           location=location, rotation=rotation)


# ---------------------------------------------------------------------------
# Stencil "07" Geometry (both Front face -Y and Side face +X of Left Shoulder)
# ---------------------------------------------------------------------------
def build_stencil_07_plane(name, parent, col, mat_stencil, location, rotation, scale=1.0):
    """
    Build crisp military stencil '07' in local XZ plane (normal = -Y, facing viewer when rot=0):
      local +X = screen right, local +Z = screen up, thickness along local Y.
    """
    root = create_empty(name, location=location, rotation=rotation, parent=parent, col=col)
    t = 0.004

    def bar(bname, dx, dz, lx, lz, rot_y=0.0):
        add_beveled_box(
            bname,
            size=(lx * scale, t, lz * scale),
            location=(dx * scale, 0.0, dz * scale),
            rotation=(0.0, rot_y, 0.0),
            bevel=0.001,
            segments=1,
            mat=mat_stencil,
            parent=root,
            col=col,
        )

    w = 0.015  # stroke width
    # Digit '0' (left side, dx = -0.040)
    x0 = -0.040
    bar(f"{name}_0_Top", x0, 0.048, 0.046, w)
    bar(f"{name}_0_Bot", x0, -0.048, 0.046, w)
    bar(f"{name}_0_L", x0 - 0.023, 0.0, w, 0.086)
    bar(f"{name}_0_R", x0 + 0.023, 0.0, w, 0.086)

    # Digit '7' (right side, dx = +0.038)
    # Top bar + diagonal going from top-right (x7+0.022, +0.048) to bottom-left (x7-0.010, -0.048)
    # In XZ plane: rotating a vertical bar around +Y by +20 deg tilts +Z toward +X (top-right)!
    x7 = 0.038
    bar(f"{name}_7_Top", x7, 0.048, 0.056, w)
    bar(f"{name}_7_Diag", x7 + 0.004, -0.002, w, 0.104, rot_y=math.radians(19.0))

    return root


# ---------------------------------------------------------------------------
# Modular Mecha Builders
# ---------------------------------------------------------------------------
def build_head(parent, col, mats):
    # Slightly larger, heavy armored combat helmet nestled in collar
    head = create_empty("Head", location=(0.0, -0.015, 1.71), parent=parent, col=col)

    add_cylinder("Head_NeckPost", 0.064, 0.09, segments=16,
                 location=(0.0, 0.01, -0.02), mat=mats["dark_steel"], parent=head, col=col)

    # Inner helmet core
    add_beveled_box("Head_Core", (0.20, 0.23, 0.185), location=(0.0, 0.01, 0.10),
                    bevel=0.032, segments=2, mat=mats["gunmetal"], parent=head, col=col)

    # Rounded-beveled orange helmet crown / dome
    add_beveled_box("Head_Crown", (0.195, 0.24, 0.085), location=(0.0, 0.01, 0.182),
                    bevel=0.030, segments=2, taper_top=(0.80, 0.82),
                    mat=mats["orange"], parent=head, col=col)

    # Forehead brow overhang
    add_beveled_box("Head_Brow", (0.172, 0.082, 0.046), location=(0.0, -0.098, 0.145),
                    rotation=(math.radians(10), 0, 0),
                    bevel=0.010, segments=2, mat=mats["orange"], parent=head, col=col)

    # Top sensor crest
    add_beveled_box("Head_Crest", (0.072, 0.16, 0.026), location=(0.0, 0.02, 0.222),
                    bevel=0.007, segments=1, mat=mats["gunmetal"], parent=head, col=col)

    # Recessed glowing horizontal cyan visor
    add_beveled_box("Head_Visor", (0.155, 0.034, 0.030), location=(0.0, -0.110, 0.104),
                    bevel=0.004, segments=1, mat=mats["visor"], parent=head, col=col)

    # Armored orange cheek/chin jaw
    add_beveled_box("Head_Chin", (0.150, 0.092, 0.062), location=(0.0, -0.085, 0.050),
                    bevel=0.012, segments=2, taper_top=(1.08, 1.0),
                    mat=mats["orange"], parent=head, col=col)
    add_beveled_box("Head_MouthVent", (0.058, 0.032, 0.034), location=(0.0, -0.122, 0.042),
                    bevel=0.005, segments=1, mat=mats["gunmetal"], parent=head, col=col)

    # Armored side ear pods
    for sx, side in ((1, "L"), (-1, "R")):
        add_beveled_box(f"Head_EarBase_{side}", (0.040, 0.115, 0.105),
                        location=(sx * 0.106, 0.01, 0.102),
                        bevel=0.010, segments=1, mat=mats["gunmetal"], parent=head, col=col)
        add_cylinder(f"Head_EarDrum_{side}", 0.038, 0.026, segments=16,
                     location=(sx * 0.124, 0.01, 0.102),
                     rotation=(0, math.pi * 0.5, 0),
                     mat=mats["orange"], parent=head, col=col)

    # Rear helmet armor
    add_beveled_box("Head_BackPlate", (0.185, 0.062, 0.125), location=(0.0, 0.115, 0.110),
                    bevel=0.016, segments=2, mat=mats["orange"], parent=head, col=col)

    return head


def build_torso(parent, col, mats):
    # Compact, thick, muscular heavy torso (world Z 1.20 to 1.74)
    torso = create_empty("Torso", location=(0.0, 0.0, 1.20), parent=parent, col=col)

    # ---- Compact Heavy Waist / Abdomen (local Z 0.0 to 0.17) ----
    add_beveled_box("Torso_AbdomenCore", (0.33, 0.29, 0.19), location=(0.0, 0.005, 0.095),
                    bevel=0.016, segments=2, mat=mats["dark_steel"], parent=torso, col=col)
    for i, dz in enumerate((0.04, 0.095, 0.145)):
        add_beveled_box(f"Torso_AbRib_{i}", (0.25 - i * 0.01, 0.075, 0.042),
                        location=(0.0, -0.132, dz),
                        bevel=0.006, segments=1, mat=mats["gunmetal"], parent=torso, col=col)
    for sx, side in ((1, "L"), (-1, "R")):
        add_cylinder(f"Torso_WaistPiston_{side}", 0.026, 0.16, segments=12,
                     location=(sx * 0.165, -0.04, 0.095),
                     rotation=(math.radians(8), sx * math.radians(-10), 0),
                     mat=mats["steel_mid"], parent=torso, col=col)

    # ---- Thick Broad Heavy Chest Block (local Z 0.16 to 0.52) ----
    add_beveled_box("Torso_ChestCore", (0.56, 0.39, 0.36), location=(0.0, 0.005, 0.34),
                    bevel=0.024, segments=2, taper_top=(1.04, 0.96),
                    mat=mats["gunmetal"], parent=torso, col=col)

    # Prominent central orange breastplate (thick & beveled)
    add_wedge_plate("Torso_ChestCenterMain", width=0.235, depth=0.155, height=0.30,
                    front_top_inset=0.028, front_bot_inset=0.018, top_width_scale=0.95,
                    bevel=0.016, location=(0.0, -0.175, 0.345),
                    mat=mats["orange"], parent=torso, col=col)
    add_beveled_box("Torso_ChestUpperHatch", (0.195, 0.068, 0.12),
                    location=(0.0, -0.230, 0.405),
                    rotation=(math.radians(-10), 0, 0),
                    bevel=0.012, segments=2, mat=mats["orange"], parent=torso, col=col)
    add_beveled_box("Torso_ChestLowerPlate", (0.175, 0.072, 0.10),
                    location=(0.0, -0.218, 0.270),
                    rotation=(math.radians(14), 0, 0),
                    bevel=0.012, segments=2, mat=mats["orange"], parent=torso, col=col)
    add_beveled_box("Torso_ChestLatch", (0.095, 0.032, 0.028),
                    location=(0.0, -0.250, 0.342),
                    bevel=0.004, segments=1, mat=mats["dark_steel"], parent=torso, col=col)

    # Heavy flanking dark-gunmetal pectoral blocks
    for sx, side in ((1, "L"), (-1, "R")):
        add_beveled_box(f"Torso_PecBlock_{side}", (0.165, 0.155, 0.26),
                        location=(sx * 0.212, -0.155, 0.355),
                        rotation=(0, 0, sx * math.radians(8)),
                        bevel=0.014, segments=2, mat=mats["gunmetal"], parent=torso, col=col)
        add_beveled_box(f"Torso_PecVent_{side}", (0.085, 0.042, 0.085),
                        location=(sx * 0.212, -0.220, 0.375),
                        rotation=(0, 0, sx * math.radians(8)),
                        bevel=0.005, segments=1, mat=mats["dark_steel"], parent=torso, col=col)
        add_beveled_box(f"Torso_SideRib_{side}", (0.11, 0.27, 0.16),
                        location=(sx * 0.255, -0.02, 0.235),
                        bevel=0.012, segments=1, mat=mats["gunmetal"], parent=torso, col=col)

    # Armored Collar Ring & Upper Shoulder Struts
    add_beveled_box("Torso_CollarBase", (0.48, 0.32, 0.070), location=(0.0, 0.005, 0.525),
                    bevel=0.014, segments=2, mat=mats["gunmetal"], parent=torso, col=col)
    for sx, side in ((1, "L"), (-1, "R")):
        add_beveled_box(f"Torso_CollarGuard_{side}", (0.135, 0.20, 0.080),
                        location=(sx * 0.195, -0.02, 0.545),
                        bevel=0.012, segments=2, mat=mats["gunmetal"], parent=torso, col=col)
        add_beveled_box(f"Torso_CollarTrim_{side}", (0.072, 0.060, 0.032),
                        location=(sx * 0.195, -0.105, 0.562),
                        bevel=0.005, segments=1, mat=mats["orange"], parent=torso, col=col)

    # Heavy shoulder mount blocks bridging torso to pauldrons (no thin gap!)
    add_cylinder("Torso_ShoulderAxle", 0.085, 0.68, segments=20,
                 location=(0.0, 0.0, 0.41), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=torso, col=col)

    return torso


def build_backpack(parent, col, mats):
    """Heavy industrial thruster pack matching back & side views of vanguard-01.png."""
    pack = create_empty("Backpack", location=(0.0, 0.215, 1.53), parent=parent, col=col)

    add_beveled_box("Pack_MainCore", (0.48, 0.23, 0.36), location=(0.0, 0.045, 0.02),
                    bevel=0.018, segments=2, mat=mats["gunmetal"], parent=pack, col=col)

    # Central raised radiator frame
    add_beveled_box("Pack_CenterFrame", (0.25, 0.145, 0.38), location=(0.0, 0.115, 0.03),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=pack, col=col)
    add_beveled_box("Pack_RadiatorRecess", (0.178, 0.042, 0.255), location=(0.0, 0.174, 0.055),
                    bevel=0.004, segments=1, mat=mats["dark_steel"], parent=pack, col=col)
    for i in range(7):
        dz = -0.040 + i * 0.032
        add_beveled_box(f"Pack_GrilleSlat_{i}", (0.172, 0.026, 0.014),
                        location=(0.0, 0.190, dz),
                        bevel=0.002, segments=1, mat=mats["steel_mid"], parent=pack, col=col)
    add_beveled_box("Pack_CenterBadge", (0.14, 0.028, 0.058), location=(0.0, 0.182, -0.112),
                    bevel=0.004, segments=1, mat=mats["steel_mid"], parent=pack, col=col)
    add_beveled_box("Pack_CenterAccent", (0.048, 0.012, 0.020), location=(0.0, 0.196, -0.112),
                    bevel=0.002, segments=1, mat=mats["tan"], parent=pack, col=col)

    # Flanking side equipment pods with tan/khaki panels
    for sx, side in ((1, "L"), (-1, "R")):
        add_beveled_box(f"Pack_SidePod_{side}", (0.14, 0.18, 0.28),
                        location=(sx * 0.240, 0.065, 0.02),
                        bevel=0.014, segments=2, mat=mats["gunmetal"], parent=pack, col=col)
        add_beveled_box(f"Pack_TanRear_{side}", (0.090, 0.026, 0.132),
                        location=(sx * 0.240, 0.150, 0.015),
                        bevel=0.004, segments=1, mat=mats["tan"], parent=pack, col=col)
        add_beveled_box(f"Pack_TanSide_{side}", (0.026, 0.122, 0.132),
                        location=(sx * 0.308, 0.068, 0.015),
                        bevel=0.004, segments=1, mat=mats["tan"], parent=pack, col=col)
        add_beveled_box(f"Pack_TanStrap_{side}", (0.094, 0.010, 0.015),
                        location=(sx * 0.240, 0.163, 0.015),
                        bevel=0.001, segments=1, mat=mats["gunmetal"], parent=pack, col=col)

    # Lower Twin Thruster Nozzles
    for sx, side in ((1, "L"), (-1, "R")):
        noz_root = create_empty(
            f"Pack_Thruster_{side}",
            location=(sx * 0.100, 0.075, -0.185),
            rotation=(math.radians(24), sx * math.radians(-8), 0),
            parent=pack,
            col=col,
        )
        add_cylinder(f"Pack_NozzleBase_{side}", 0.074, 0.078, segments=20,
                     radius_top=0.060, location=(0, 0, 0.025),
                     mat=mats["gunmetal"], parent=noz_root, col=col)
        add_hollow_tube(f"Pack_NozzleBell_{side}", 0.074, 0.052, 0.068, segments=20,
                        location=(0, 0, -0.028), mat=mats["dark_steel"], parent=noz_root, col=col)
        add_cylinder(f"Pack_NozzleCore_{side}", 0.046, 0.024, segments=16,
                     location=(0, 0, -0.020), mat=mats["thruster_glow"], parent=noz_root, col=col)

    # Twin Whip Antennas on Mech's LEFT upper backpack (+X side)
    ant_base = create_empty("Pack_Antennas_L", location=(0.225, 0.03, 0.19), parent=pack, col=col)
    add_beveled_box("Pack_AntMount", (0.064, 0.064, 0.042), location=(0.0, 0.0, 0.0),
                    bevel=0.005, segments=1, mat=mats["dark_steel"], parent=ant_base, col=col)
    add_cylinder("Pack_AntOuter_Rod", 0.006, 0.34, segments=10,
                 location=(0.018, 0.0, 0.18), mat=mats["steel_mid"], parent=ant_base, col=col)
    add_cylinder("Pack_AntOuter_Tip", 0.009, 0.034, segments=10,
                 location=(0.018, 0.0, 0.356), mat=mats["orange"], parent=ant_base, col=col)
    add_cylinder("Pack_AntInner_Rod", 0.0055, 0.24, segments=10,
                 location=(-0.018, 0.01, 0.13), mat=mats["steel_mid"], parent=ant_base, col=col)
    add_cylinder("Pack_AntInner_Tip", 0.0085, 0.028, segments=10,
                 location=(-0.018, 0.01, 0.256), mat=mats["orange"], parent=ant_base, col=col)

    return pack


def build_pelvis(parent, col, mats):
    pelvis = create_empty("Pelvis", location=(0.0, 0.0, 1.11), parent=parent, col=col)

    add_beveled_box("Pelvis_Core", (0.37, 0.26, 0.19), location=(0.0, 0.0, 0.02),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=pelvis, col=col)
    add_cylinder("Pelvis_HipAxle", 0.062, 0.46, segments=18,
                 location=(0.0, 0.0, -0.02), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=pelvis, col=col)

    # Front central orange codpiece
    add_beveled_box("Pelvis_FrontCodpiece", (0.155, 0.115, 0.215), location=(0.0, -0.110, -0.01),
                    bevel=0.014, segments=2, taper_top=(1.15, 0.95),
                    mat=mats["orange"], parent=pelvis, col=col)
    add_beveled_box("Pelvis_FrontLowerGuard", (0.110, 0.082, 0.088), location=(0.0, -0.105, -0.120),
                    bevel=0.008, segments=1, mat=mats["gunmetal"], parent=pelvis, col=col)

    # Rear orange armored plate
    add_beveled_box("Pelvis_RearPlate", (0.180, 0.095, 0.190), location=(0.0, 0.110, 0.0),
                    bevel=0.014, segments=2, taper_top=(1.12, 0.95),
                    mat=mats["orange"], parent=pelvis, col=col)

    # Orange waist belt segments left & right
    for sx, side in ((1, "L"), (-1, "R")):
        add_beveled_box(f"Pelvis_SideBelt_{side}", (0.135, 0.28, 0.095),
                        location=(sx * 0.170, 0.0, 0.095),
                        rotation=(0, sx * math.radians(10), 0),
                        bevel=0.012, segments=2, mat=mats["orange"], parent=pelvis, col=col)

    return pelvis


def build_arm(parent, col, mats, side="L"):
    """
    Build heavy armored arm + forward-canted forearm + 6-barrel rotary gatling cannon.
    side='L' -> +X (mech's left, carries '07' stencil on front & side of pauldron)
    side='R' -> -X (mech's right)
    """
    sx = 1.0 if side == "L" else -1.0

    # Tucked closer into torso for heavy broad-shouldered silhouette (no thin gap)
    arm = create_empty(
        f"Arm_{side}",
        location=(sx * 0.345, 0.0, 1.62),
        rotation=(0.0, sx * math.radians(-11.0), 0.0),
        parent=parent,
        col=col,
    )

    # ---- Heavy Chunky Pauldron ----
    add_beveled_box(f"Shoulder_Frame_{side}", (0.21, 0.255, 0.255),
                    location=(sx * 0.055, 0.0, 0.01),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=arm, col=col)
    add_beveled_box(f"Shoulder_Armor_{side}", (0.245, 0.285, 0.285),
                    location=(sx * 0.095, 0.0, 0.025),
                    bevel=0.022, segments=2, taper_top=(0.94, 0.94),
                    mat=mats["orange"], parent=arm, col=col)
    add_beveled_box(f"Shoulder_TopCap_{side}", (0.18, 0.22, 0.040),
                    location=(sx * 0.095, 0.0, 0.172),
                    bevel=0.010, segments=1, mat=mats["gunmetal"], parent=arm, col=col)
    for sy_b, tag in ((-1, "F"), (1, "B")):
        add_beveled_box(f"Shoulder_Trim_{side}_{tag}", (0.175, 0.026, 0.046),
                        location=(sx * 0.095, sy_b * 0.142, -0.075),
                        bevel=0.005, segments=1, mat=mats["gunmetal"], parent=arm, col=col)

    # Left shoulder '07' military stencil on BOTH Front (-Y) and Side (+X) faces!
    if side == "L":
        # Front face (-Y): Shoulder_Armor_L front is at y = -0.1425
        build_stencil_07_plane(
            "Stencil_07_Front", arm, col, mats["stencil"],
            location=(0.095, -0.144, 0.032),
            rotation=(0.0, 0.0, 0.0),
            scale=0.95,
        )
        # Side face (+X): Shoulder_Armor_L outer +X is at x = 0.095 + 0.1225 = 0.2175
        # Local -Y normal rotated +90 deg around Z -> points along +X!
        # Verify: local +X -> +Y (screen-right when viewed from +X!). So '0' is on left (-Y), '7' on right (+Y)!
        build_stencil_07_plane(
            "Stencil_07_Side", arm, col, mats["stencil"],
            location=(0.219, 0.0, 0.032),
            rotation=(0.0, 0.0, math.pi * 0.5),
            scale=1.0,
        )

    # ---- Compact Heavy Bicep ----
    add_beveled_box(f"UpperArm_Core_{side}", (0.165, 0.175, 0.18),
                    location=(sx * 0.088, 0.0, -0.175),
                    bevel=0.014, segments=2, mat=mats["gunmetal"], parent=arm, col=col)
    for i, dz in enumerate((-0.135, -0.180, -0.225)):
        add_beveled_box(f"UpperArm_Band_{side}_{i}", (0.180, 0.185, 0.026),
                        location=(sx * 0.088, 0.0, dz),
                        bevel=0.005, segments=1, mat=mats["dark_steel"], parent=arm, col=col)

    # ---- Elbow Drum Joint (BENT FORWARD -28 deg around X so gatling points forward-down!) ----
    elbow = create_empty(
        f"Elbow_{side}",
        location=(sx * 0.088, 0.0, -0.275),
        rotation=(math.radians(-28.0), 0.0, 0.0),
        parent=arm,
        col=col,
    )
    add_cylinder(f"Elbow_Drum_{side}", 0.078, 0.180, segments=20,
                 location=(0.0, 0.0, 0.0), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=elbow, col=col)
    add_cylinder(f"Elbow_Cap_{side}", 0.056, 0.198, segments=18,
                 location=(0.0, 0.0, 0.0), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["steel_mid"], parent=elbow, col=col)

    # ---- Heavy Forearm Armor & Integrated Weapon Housing ----
    add_beveled_box(f"Forearm_Core_{side}", (0.195, 0.215, 0.275),
                    location=(sx * 0.005, -0.01, -0.175),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=elbow, col=col)
    add_beveled_box(f"Forearm_Armor_{side}", (0.185, 0.175, 0.255),
                    location=(sx * -0.015, -0.048, -0.165),
                    bevel=0.016, segments=2, taper_top=(0.94, 0.94),
                    mat=mats["orange"], parent=elbow, col=col)
    add_beveled_box(f"Forearm_GunMount_{side}", (0.145, 0.240, 0.265),
                    location=(sx * 0.100, 0.015, -0.195),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=elbow, col=col)
    for i, dy in enumerate((-0.055, 0.0, 0.055)):
        add_beveled_box(f"Forearm_MountRib_{side}_{i}", (0.026, 0.024, 0.17),
                        location=(sx * 0.172, 0.015 + dy, -0.195),
                        bevel=0.004, segments=1, mat=mats["steel_mid"], parent=elbow, col=col)
    add_cylinder(f"Forearm_AmmoDrum_{side}", 0.072, 0.115, segments=18,
                 location=(sx * 0.070, 0.092, -0.255),
                 rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=elbow, col=col)

    # ---- Dual 6-Barrel Rotary Gatling Cannon ----
    gatling = create_empty(
        f"Gatling_{side}",
        location=(sx * 0.028, -0.025, -0.325),
        parent=elbow,
        col=col,
    )
    add_cylinder(f"Gatling_Breech_{side}", 0.086, 0.090, segments=20,
                 location=(0.0, 0.0, -0.02), mat=mats["dark_steel"], parent=gatling, col=col)

    barrels = create_empty(f"Gatling_Barrels_{side}", location=(0.0, 0.0, -0.05),
                           parent=gatling, col=col)
    barrel_len = 0.37
    ring_r = 0.046
    add_cylinder(f"Gatling_Shaft_{side}", 0.017, barrel_len * 0.96, segments=12,
                 location=(0.0, 0.0, -barrel_len * 0.5),
                 mat=mats["dark_steel"], parent=barrels, col=col)
    for b_idx in range(6):
        ang = b_idx * (math.pi / 3.0)
        bx = math.cos(ang) * ring_r
        by = math.sin(ang) * ring_r
        add_hollow_tube(
            f"Gatling_Barrel_{side}_{b_idx}",
            r_outer=0.017,
            r_inner=0.010,
            depth=barrel_len,
            segments=12,
            location=(bx, by, -barrel_len * 0.5),
            mat=mats["gunmetal"],
            parent=barrels,
            col=col,
        )
    for c_idx, cz in enumerate((-0.14, -0.30)):
        add_cylinder(f"Gatling_Clamp_{side}_{c_idx}", 0.072, 0.032, segments=20,
                     location=(0.0, 0.0, cz), mat=mats["steel_mid"], parent=barrels, col=col)
    add_cylinder(f"Gatling_MuzzleRing_{side}", 0.068, 0.020, segments=20,
                 location=(0.0, 0.0, -barrel_len + 0.020),
                 mat=mats["dark_steel"], parent=barrels, col=col)

    return arm


def build_leg(parent, col, mats, side="L"):
    """
    Build heavy grounded armored leg with muscular A-stance silhouette.
    """
    sx = 1.0 if side == "L" else -1.0

    leg = create_empty(f"Leg_{side}", location=(sx * 0.195, 0.0, 1.07), parent=parent, col=col)

    # ---- Thigh ----
    add_cylinder(f"Thigh_HipJoint_{side}", 0.076, 0.115, segments=18,
                 location=(0.0, 0.0, -0.01), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=leg, col=col)
    thigh_x = sx * 0.038
    add_beveled_box(f"Thigh_Core_{side}", (0.190, 0.225, 0.34),
                    location=(thigh_x, 0.0, -0.170),
                    rotation=(0, sx * math.radians(-6.5), 0),
                    bevel=0.018, segments=2, mat=mats["gunmetal"], parent=leg, col=col)
    add_beveled_box(f"Thigh_ArmorFront_{side}", (0.205, 0.135, 0.320),
                    location=(thigh_x + sx * 0.01, -0.070, -0.170),
                    rotation=(0, sx * math.radians(-6.5), 0),
                    bevel=0.018, segments=2, taper_top=(1.06, 0.96),
                    mat=mats["orange"], parent=leg, col=col)
    add_beveled_box(f"Thigh_ArmorRear_{side}", (0.192, 0.115, 0.310),
                    location=(thigh_x + sx * 0.005, 0.072, -0.170),
                    rotation=(0, sx * math.radians(-6.5), 0),
                    bevel=0.016, segments=2, mat=mats["orange"], parent=leg, col=col)
    add_beveled_box(f"Thigh_SidePlate_{side}", (0.052, 0.160, 0.23),
                    location=(thigh_x + sx * 0.108, 0.0, -0.170),
                    rotation=(0, sx * math.radians(-6.5), 0),
                    bevel=0.010, segments=1, mat=mats["orange_dark"], parent=leg, col=col)

    # ---- Knee Assembly ----
    knee_x = sx * 0.070
    knee_z = -0.350
    add_cylinder(f"Knee_Drum_{side}", 0.088, 0.230, segments=22,
                 location=(knee_x, 0.01, knee_z), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=leg, col=col)
    add_cylinder(f"Knee_DrumHub_{side}", 0.060, 0.248, segments=20,
                 location=(knee_x, 0.01, knee_z), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["steel_mid"], parent=leg, col=col)
    # Prominent TAN/KHAKI upper knee cap plate
    add_beveled_box(f"Knee_TanCap_{side}", (0.148, 0.080, 0.088),
                    location=(knee_x, -0.125, knee_z + 0.052),
                    rotation=(math.radians(-14), 0, 0),
                    bevel=0.010, segments=2, mat=mats["tan"], parent=leg, col=col)
    # Heavy dark gunmetal lower knee guard
    add_beveled_box(f"Knee_Guard_{side}", (0.180, 0.115, 0.155),
                    location=(knee_x, -0.128, knee_z - 0.050),
                    bevel=0.014, segments=2, mat=mats["gunmetal"], parent=leg, col=col)
    add_beveled_box(f"Knee_Vent_{side}", (0.100, 0.042, 0.070),
                    location=(knee_x, -0.174, knee_z - 0.054),
                    bevel=0.005, segments=1, mat=mats["dark_steel"], parent=leg, col=col)

    # ---- Heavy Flared Lower Leg / Shin & Calf ----
    shin_x = sx * 0.095
    add_beveled_box(f"Shin_Core_{side}", (0.190, 0.240, 0.42),
                    location=(shin_x, 0.01, -0.615),
                    bevel=0.016, segments=2, mat=mats["gunmetal"], parent=leg, col=col)
    add_wedge_plate(f"Shin_FrontArmor_{side}", width=0.215, depth=0.145, height=0.35,
                    front_top_inset=0.030, front_bot_inset=0.0, top_width_scale=0.86,
                    bevel=0.016, location=(shin_x, -0.092, -0.635),
                    mat=mats["orange"], parent=leg, col=col)
    # Bulky sculpted outer calf armor (prominent side profile)
    add_beveled_box(f"Shin_OuterCalf_{side}", (0.115, 0.255, 0.34),
                    location=(shin_x + sx * 0.105, 0.035, -0.600),
                    rotation=(0, sx * math.radians(-8), 0),
                    bevel=0.018, segments=2, taper_top=(0.92, 0.92),
                    mat=mats["orange"], parent=leg, col=col)
    # Bulky rear calf orange armor + dark gunmetal center spine
    add_beveled_box(f"Shin_RearCalf_{side}", (0.225, 0.125, 0.31),
                    location=(shin_x, 0.125, -0.585),
                    bevel=0.016, segments=2, taper_top=(1.08, 0.95),
                    mat=mats["orange"], parent=leg, col=col)
    add_beveled_box(f"Shin_RearSpine_{side}", (0.095, 0.068, 0.35),
                    location=(shin_x, 0.162, -0.615),
                    bevel=0.010, segments=1, mat=mats["gunmetal"], parent=leg, col=col)
    add_beveled_box(f"Shin_InnerPlate_{side}", (0.075, 0.19, 0.29),
                    location=(shin_x - sx * 0.092, 0.01, -0.625),
                    bevel=0.012, segments=1, mat=mats["orange"], parent=leg, col=col)

    # ---- Heavy Ankle Drum ----
    foot_x = sx * 0.115
    ankle_z = -0.865
    add_cylinder(f"Ankle_Drum_{side}", 0.082, 0.235, segments=20,
                 location=(foot_x, 0.01, ankle_z), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["dark_steel"], parent=leg, col=col)
    add_cylinder(f"Ankle_Hub_{side}", 0.056, 0.254, segments=18,
                 location=(foot_x, 0.01, ankle_z), rotation=(0, math.pi * 0.5, 0),
                 mat=mats["steel_mid"], parent=leg, col=col)
    add_beveled_box(f"Ankle_Collar_{side}", (0.215, 0.195, 0.115),
                    location=(foot_x, -0.02, ankle_z + 0.032),
                    bevel=0.012, segments=2, mat=mats["gunmetal"], parent=leg, col=col)

    # ---- Wide Planted Heavy Boot (grounded cleanly at world Z = 0.0 -> local Z = -1.07) ----
    sole_z = -1.07
    add_beveled_box(f"Foot_Sole_{side}", (0.280, 0.395, 0.058),
                    location=(foot_x, -0.048, sole_z + 0.029),
                    bevel=0.009, segments=1, mat=mats["dark_steel"], parent=leg, col=col)
    add_wedge_plate(f"Foot_Instep_{side}", width=0.245, depth=0.27, height=0.135,
                    front_top_inset=0.060, front_bot_inset=0.0, top_width_scale=0.86,
                    bevel=0.014, location=(foot_x, -0.068, sole_z + 0.110),
                    mat=mats["gunmetal"], parent=leg, col=col)
    for tx, ttag in ((-0.068, "In"), (0.068, "Out")):
        add_wedge_plate(f"Foot_Toe_{side}_{ttag}", width=0.124, depth=0.168, height=0.102,
                        front_top_inset=0.044, front_bot_inset=0.0, top_width_scale=0.88,
                        bevel=0.010, location=(foot_x + tx, -0.182, sole_z + 0.075),
                        mat=mats["gunmetal"], parent=leg, col=col)
    add_beveled_box(f"Foot_Heel_{side}", (0.240, 0.145, 0.122),
                    location=(foot_x, 0.112, sole_z + 0.085),
                    bevel=0.012, segments=2, mat=mats["gunmetal"], parent=leg, col=col)
    add_beveled_box(f"Foot_ToePad_{side}", (0.260, 0.085, 0.032),
                    location=(foot_x, -0.220, sole_z + 0.016),
                    bevel=0.005, segments=1, mat=mats["dark_steel"], parent=leg, col=col)

    return leg


def build_vanguard_01():
    mats = create_materials()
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
# Studio Lighting, Ground Shadow Catcher & Rendering
# ---------------------------------------------------------------------------
def setup_studio(col_studio):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 36
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        scene.cycles.use_denoising = False

    scene.view_settings.view_transform = 'AgX' if 'AgX' in [
        i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items
    ] else 'Filmic'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.56, 0.51, 0.47, 1.0)
        bg.inputs["Strength"].default_value = 0.90

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=14.0)
    floor_mat = make_pbr_material("Mat_StudioFloor", (0.54, 0.49, 0.45),
                                  metallic=0.0, roughness=0.90, noise_strength=0.0)
    floor = finish_mesh_obj("Studio_Floor", bm, floor_mat, col=col_studio, location=(0, 0, -0.001))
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

    add_area_light("Key_FrontLeft", (3.2, -3.6, 3.4), (0, 0, 1.05), energy=260, size=2.4, color=(1.0, 0.97, 0.93))
    add_area_light("Fill_FrontRight", (-3.4, -2.8, 2.2), (0, 0, 1.0), energy=150, size=3.0, color=(0.90, 0.95, 1.0))
    add_area_light("Key_Back", (-2.6, 3.8, 3.2), (0, 0, 1.05), energy=240, size=2.6, color=(1.0, 0.98, 0.95))
    add_area_light("Rim_BackRight", (3.0, 3.2, 2.4), (0, 0, 1.0), energy=140, size=2.4, color=(0.92, 0.96, 1.0))
    add_area_light("Top_Soft", (0.0, 0.0, 4.8), (0, 0, 1.0), energy=120, size=3.5, color=(1.0, 1.0, 1.0))


def create_camera(name, location, target, ortho=True, ortho_scale=2.50, lens=50.0, col=None):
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


def render_views(col_studio):
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = False

    scene.render.resolution_x = 900
    scene.render.resolution_y = 1120
    scene.render.resolution_percentage = 100

    center_z = 1.05
    views = [
        ("Cam_Front", (0.0, -5.0, center_z), (0.0, 0.0, center_z), True, 2.50, 50.0,
         os.path.join(RENDER_DIR, "vanguard-01-front.png")),
        ("Cam_Side", (5.0, 0.0, center_z), (0.0, 0.0, center_z), True, 2.50, 50.0,
         os.path.join(RENDER_DIR, "vanguard-01-side.png")),
        ("Cam_Back", (0.0, 5.0, center_z), (0.0, 0.0, center_z), True, 2.50, 50.0,
         os.path.join(RENDER_DIR, "vanguard-01-back.png")),
    ]

    for cname, loc, tgt, is_ortho, oscale, lens, out_path in views:
        cam = create_camera(cname, loc, tgt, ortho=is_ortho, ortho_scale=oscale, lens=lens, col=col_studio)
        scene.camera = cam
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)

    # Full-body Rear Launch / Combat Perspective View (背后出击机位)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 900
    cam_launch = create_camera(
        "Cam_RearLaunch",
        location=(1.55, 3.25, 1.98),
        target=(0.0, -0.15, 0.98),
        ortho=False,
        lens=38.0,
        col=col_studio,
    )
    scene.camera = cam_launch
    scene.render.filepath = os.path.join(RENDER_DIR, "vanguard-01-rear-launch.png")
    bpy.ops.render.render(write_still=True)


def stitch_turnaround_sheet():
    paths = [
        os.path.join(RENDER_DIR, "vanguard-01-front.png"),
        os.path.join(RENDER_DIR, "vanguard-01-side.png"),
        os.path.join(RENDER_DIR, "vanguard-01-back.png"),
    ]
    imgs = [bpy.data.images.load(p) for p in paths]
    w, h = imgs[0].size[0], imgs[0].size[1]
    total_w = w * 3
    out_img = bpy.data.images.new("TurnaroundSheet", width=total_w, height=h, alpha=True)

    out_pixels = [0.0] * (total_w * h * 4)
    src_arrays = [list(im.pixels[:]) for im in imgs]
    row_floats = w * 4
    total_row_floats = total_w * 4

    for y in range(h):
        dst_row = y * total_row_floats
        src_row = y * row_floats
        for idx in range(3):
            out_pixels[dst_row + idx * row_floats : dst_row + (idx + 1) * row_floats] = (
                src_arrays[idx][src_row : src_row + row_floats]
            )

    out_img.pixels[:] = out_pixels
    out_img.filepath_raw = os.path.join(RENDER_DIR, "vanguard-01-orthographic-sheet.png")
    out_img.file_format = 'PNG'
    out_img.save()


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
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_co.x = min(min_co.x, wc.x)
            min_co.y = min(min_co.y, wc.y)
            min_co.z = min(min_co.z, wc.z)
            max_co.x = max(max_co.x, wc.x)
            max_co.y = max(max_co.y, wc.y)
            max_co.z = max(max_co.z, wc.z)
        eval_obj.to_mesh_clear()

    dims = max_co - min_co
    print(f"[Vanguard-01] Verts: {total_verts}, Tris: {total_tris}")
    print(f"[Vanguard-01] Bounds X:[{min_co.x:.3f},{max_co.x:.3f}] "
          f"Y:[{min_co.y:.3f},{max_co.y:.3f}] Z:[{min_co.z:.3f},{max_co.z:.3f}]")
    print(f"[Vanguard-01] Dims W={dims.x:.3f}m D={dims.y:.3f}m H={dims.z:.3f}m")


def export_assets(col_mech, col_studio):
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[Vanguard-01] Saved {BLEND_PATH}")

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
    print(f"[Vanguard-01] Exported {GLB_PATH}")


def main():
    reset_scene()
    root, col_mech = build_vanguard_01()
    col_studio = ensure_collection("Studio")
    setup_studio(col_studio)

    bpy.context.view_layer.update()
    print_stats(col_mech)
    export_assets(col_mech, col_studio)
    render_views(col_studio)
    stitch_turnaround_sheet()
    print("[Vanguard-01] All renders completed successfully.")


if __name__ == "__main__":
    main()
