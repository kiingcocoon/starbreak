"""
Build the Starbreak Stage-1 Launch Bay PRODUCTION hard-surface 3D asset in Blender:
  - Full 1K/2K industrial PBR textures (Albedo + Normal + ORM) with clean world-space UVs
  - Monumental ~2x grand scale relative to Vanguard-01 (5.3m tall)
  - NO side mechanical arms — instead rich recessed bulkhead bays, coolant/power pipe bundles,
    warm-lit armored observation control rooms, upper catwalk with brackets & stanchions,
    and open overhead ceiling truss gantries
  - Sculpted sci-fi space-station / carrier exterior hull (stepped armor cowling, radiator fin
    arrays, dorsal sensor/comm masts, ventral keel) — NO black shoebox!
  - Detailed movable `LaunchSled` with angled rear jet-blast deflector shield, magnetic bogies,
    hydraulic foot clamps, and `MechAnchor` empty
  - 184m total / 146m cantilevered outdoor runway with chevron-stenciled PBR deck, twin side
    power-conduit pipelines, triangulated under-deck lattice trusses, and strobe stanchions
  - 4 widely spaced (38m interval) segmented electromagnetic accelerator gates (`GateRing_1..4`)
    with 12 radial copper-coil clamp housings, glowing cyan plasma rings, and triangulated truss pylons

Outputs:
  - assets/launch-bay/launch-bay.blend
  - assets/launch-bay/launch-bay.glb

Run:
    blender --background --python assets/launch-bay/build_launch_bay.py
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "launch-bay")
TEX_DIR = os.path.join(OUT_DIR, "textures")
BLEND_PATH = os.path.join(OUT_DIR, "launch-bay.blend")
GLB_PATH = os.path.join(OUT_DIR, "launch-bay.glb")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# Textured & Metallic PBR Materials (glTF 2.0 + Cycles compatible)
# ---------------------------------------------------------------------------
def make_pbr_mat(name, base_color, metallic=0.85, roughness=0.30, emissive=None, emissive_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emissive is not None and emissive_strength > 0.0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength
    return mat


def make_textured_pbr_mat(name, prefix, normal_strength=1.15):
    """Build a glTF-2.0 compliant Principled BSDF material wired with
    _albedo.jpg, _orm.png (G=Roughness, B=Metallic), and _normal.jpg."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)

    img_alb = bpy.data.images.load(os.path.join(TEX_DIR, f"{prefix}_albedo.jpg"), check_existing=True)
    img_orm = bpy.data.images.load(os.path.join(TEX_DIR, f"{prefix}_orm.png"), check_existing=True)
    img_orm.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(os.path.join(TEX_DIR, f"{prefix}_normal.jpg"), check_existing=True)
    img_nrm.colorspace_settings.name = "Non-Color"

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    t_alb.location = (-320, 260)

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = img_orm
    t_orm.location = (-460, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, -20)

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = img_nrm
    t_nrm.location = (-460, -320)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nmap.location = (-160, -320)

    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_materials():
    return {
        # Textured 1K industrial PBR materials
        "wall_tex": make_textured_pbr_mat("Bay_Wall_Bulkhead", "bay_wall", normal_strength=1.25),
        "deck_tex": make_textured_pbr_mat("Bay_Deck_Grating", "bay_deck", normal_strength=1.20),
        "runway_tex": make_textured_pbr_mat("Bay_Runway_Catapult", "bay_runway", normal_strength=1.15),
        # Hard-surface metallic & accent PBR materials
        "hull_armor": make_pbr_mat("Bay_Hull_Armor", (0.068, 0.078, 0.096), metallic=0.86, roughness=0.30),
        "rib_steel": make_pbr_mat("Bay_Rib_Gunmetal", (0.055, 0.064, 0.080), metallic=0.90, roughness=0.28),
        "truss_dark": make_pbr_mat("Bay_Truss_Iron", (0.032, 0.038, 0.048), metallic=0.86, roughness=0.36),
        "rail_chrome": make_pbr_mat("Bay_Rail_Steel", (0.20, 0.23, 0.28), metallic=0.95, roughness=0.17),
        "pipe_copper": make_pbr_mat("Bay_Coil_Copper", (0.58, 0.32, 0.14), metallic=0.92, roughness=0.24),
        "pipe_steel": make_pbr_mat("Bay_Conduit_Steel", (0.13, 0.15, 0.19), metallic=0.92, roughness=0.22),
        "sled_armor": make_pbr_mat("Bay_Sled_Armor", (0.095, 0.110, 0.135), metallic=0.90, roughness=0.22),
        "hazard_orange": make_pbr_mat("Bay_Hazard_Orange", (0.72, 0.28, 0.04), metallic=0.25, roughness=0.34),
        "ring_frame": make_pbr_mat("Bay_Ring_Frame", (0.078, 0.090, 0.112), metallic=0.90, roughness=0.23),
        # Emissives
        "emissive_cyan": make_pbr_mat("Bay_Emissive_Cyan", (0.10, 0.86, 1.0), 0.0, 0.14, (0.12, 0.88, 1.0), 14.0),
        "emissive_ring": make_pbr_mat("Bay_Emissive_Ring", (0.16, 0.88, 1.0), 0.0, 0.12, (0.16, 0.88, 1.0), 20.0),
        "emissive_amber": make_pbr_mat("Bay_Emissive_Amber", (1.0, 0.50, 0.10), 0.0, 0.18, (1.0, 0.48, 0.09), 8.5),
        "emissive_window": make_pbr_mat("Bay_Control_Window", (1.0, 0.72, 0.32), 0.1, 0.08, (1.0, 0.66, 0.26), 6.5),
        "emissive_white": make_pbr_mat("Bay_Emissive_Strip", (0.90, 0.96, 1.0), 0.0, 0.15, (0.88, 0.95, 1.0), 11.0),
        "emissive_red": make_pbr_mat("Bay_Beacon_Red", (1.0, 0.14, 0.08), 0.0, 0.15, (1.0, 0.12, 0.06), 14.0),
    }


# ---------------------------------------------------------------------------
# Fast BMesh Hard-Surface Builder with World-Space Box-Projected UVs
# ---------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self, name, mats_dict, uv_scale=8.0):
        self.name = name
        self.mats_dict = mats_dict
        self.uv_scale = uv_scale
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
        self.mat_keys = []
        self.mat_index = {}

    def _get_mat_idx(self, key):
        if key not in self.mat_index:
            self.mat_index[key] = len(self.mat_keys)
            self.mat_keys.append(key)
        return self.mat_index[key]

    def _project_uvs(self, faces, uv_mode="box", uv_scale=None, runway_w=14.4, runway_tile_y=16.0):
        sc = uv_scale or self.uv_scale
        for f in faces:
            if not f.is_valid:
                continue
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if uv_mode == "runway" and az >= ax and az >= ay:
                    u = (co.x + runway_w * 0.5) / runway_w
                    v = -co.y / runway_tile_y
                elif az >= ax and az >= ay:
                    u, v = co.x / sc, co.y / sc
                elif ax >= ay and ax >= az:
                    u, v = co.y / sc, co.z / sc
                else:
                    u, v = co.x / sc, co.z / sc
                loop[self.uv_layer].uv = (u, v)

    def add_box(self, center, size, mat_key, rot_euler=(0.0, 0.0, 0.0), bevel=0.0, uv_mode="box", uv_scale=None):
        idx = self._get_mat_idx(mat_key)
        sx, sy, sz = size
        xform = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=xform)
        verts = ret["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        if bevel > 0.0:
            edges = list({e for v in verts for e in v.link_edges})
            bev = bmesh.ops.bevel(
                self.bm, geom=edges, offset=bevel, offset_type="OFFSET",
                segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
            )
            faces = list({f for f in faces if f.is_valid} | set(bev.get("faces", [])))
        for f in faces:
            if f.is_valid:
                f.material_index = idx
                f.smooth = False
        self.bm.normal_update()
        self._project_uvs(faces, uv_mode=uv_mode, uv_scale=uv_scale)

    def add_strut(self, p0, p1, thickness, mat_key, segments=6):
        """Create a hard-surface structural strut/pipe connecting 3D point p0 to p1."""
        v0, v1 = Vector(p0), Vector(p1)
        diff = v1 - v0
        length = diff.length
        if length < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
        xform = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
        idx = self._get_mat_idx(mat_key)
        ret = bmesh.ops.create_cone(
            self.bm, cap_ends=True, cap_tris=False, segments=segments,
            radius1=thickness, radius2=thickness, depth=length, matrix=xform,
        )
        faces = list({f for v in ret["verts"] for f in v.link_faces})
        for f in faces:
            if f.is_valid:
                f.material_index = idx
                f.smooth = (segments >= 10)
        self._project_uvs(faces)

    def add_torus_ring(self, center, major_r, minor_r, mat_key, major_seg=48, minor_seg=10, arc_start=0.0, arc_end=2 * math.pi, smooth=True):
        idx = self._get_mat_idx(mat_key)
        cx, cy, cz = center
        is_full = abs((arc_end - arc_start) - 2 * math.pi) < 1e-4
        rings = []
        steps = major_seg if is_full else major_seg + 1
        for i in range(steps):
            t = arc_start + (arc_end - arc_start) * (i / major_seg)
            ct, st = math.cos(t), math.sin(t)
            ring_verts = []
            for j in range(minor_seg):
                p = 2 * math.pi * (j / minor_seg)
                cp, sp = math.cos(p), math.sin(p)
                r = major_r + minor_r * cp
                ring_verts.append(self.bm.verts.new((cx + r * ct, cy + minor_r * sp, cz + r * st)))
            rings.append(ring_verts)

        faces = []
        n_rings = len(rings)
        seg_count = n_rings if is_full else n_rings - 1
        for i in range(seg_count):
            r0 = rings[i]
            r1 = rings[(i + 1) % n_rings]
            for j in range(minor_seg):
                jn = (j + 1) % minor_seg
                try:
                    f = self.bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
                    f.material_index = idx
                    f.smooth = smooth
                    faces.append(f)
                except ValueError:
                    pass
        self._project_uvs(faces)

    def finalize(self, parent=None):
        mesh = bpy.data.meshes.new(self.name)
        self.bm.normal_update()
        self.bm.to_mesh(mesh)
        self.bm.free()
        for key in self.mat_keys:
            mesh.materials.append(self.mats_dict[key])
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        if parent is not None:
            obj.parent = parent
        return obj


# ---------------------------------------------------------------------------
# 1. Detailed Movable Launch Sled (`LaunchSled` + `MechAnchor` + Blast Shield)
# ---------------------------------------------------------------------------
def build_launch_sled(root, mats):
    sled_empty = bpy.data.objects.new("LaunchSled", None)
    sled_empty.empty_display_type = "PLAIN_AXES"
    sled_empty.empty_display_size = 1.5
    sled_empty.parent = root
    bpy.context.scene.collection.objects.link(sled_empty)

    anchor = bpy.data.objects.new("MechAnchor", None)
    anchor.empty_display_type = "ARROWS"
    anchor.empty_display_size = 1.0
    anchor.parent = sled_empty
    bpy.context.scene.collection.objects.link(anchor)

    mb = MeshBuilder("LaunchSled_Mesh", mats, uv_scale=4.0)
    # Heavy beveled main chassis deck (top flush at Z = 0.0)
    mb.add_box((0.0, 0.0, -0.20), (6.5, 7.6, 0.40), "deck_tex", bevel=0.06)
    # Inner reinforced armor pad
    mb.add_box((0.0, -0.2, -0.015), (4.4, 5.2, 0.05), "sled_armor", bevel=0.02)
    # Front & rear sloped armored wedge bumpers
    mb.add_box((0.0, -4.05, -0.24), (5.8, 0.80, 0.26), "rib_steel", rot_euler=(math.radians(20), 0, 0), bevel=0.03)
    mb.add_box((0.0, 4.05, -0.24), (5.8, 0.80, 0.26), "rib_steel", rot_euler=(math.radians(-20), 0, 0), bevel=0.03)

    # Classic Carrier / Gundam Rear Jet-Blast Deflector Shield (tilted 36 deg behind mech at Y = +3.35m)
    mb.add_box((0.0, 3.45, 0.72), (4.6, 0.22, 1.85), "rib_steel", rot_euler=(math.radians(-36), 0, 0), bevel=0.04)
    # Blast deflector armored louver ribs & heat-shield plate
    for lx in (-1.6, -0.8, 0.0, 0.8, 1.6):
        mb.add_box((lx, 3.38, 0.72), (0.14, 0.28, 1.72), "sled_armor", rot_euler=(math.radians(-36), 0, 0), bevel=0.02)
    # Rear hydraulic piston struts bracing the blast deflector
    for sx in (-1.5, 1.5):
        mb.add_strut((sx, 3.75, 0.0), (sx, 3.92, 1.15), 0.11, "rail_chrome", segments=10)
        mb.add_strut((sx, 3.75, 0.0), (sx, 3.84, 0.60), 0.16, "truss_dark", segments=8)

    # Left & right heavy armored side rails, hydraulic foot clamps, bogies, hazard trims
    for sx in (-1.0, 1.0):
        mb.add_box((sx * 3.42, 0.0, -0.06), (0.50, 7.8, 0.48), "rib_steel", bevel=0.05)
        mb.add_box((sx * 3.72, 0.0, -0.10), (0.18, 6.6, 0.26), "rail_chrome", bevel=0.03)
        # Orange hazard trim blocks + black gaps
        for hy in (-2.7, -0.9, 0.9, 2.7):
            mb.add_box((sx * 3.42, hy, 0.195), (0.28, 1.15, 0.04), "hazard_orange", bevel=0.01)
        # Glowing cyan magnetic lock strip along inner sled edge
        mb.add_box((sx * 2.52, -0.2, 0.015), (0.10, 6.2, 0.03), "emissive_cyan")
        # Articulated hydraulic foot-lock clamp assemblies flanking mech boots
        for fy in (-0.75, 0.95):
            mb.add_box((sx * 2.08, fy, 0.16), (0.52, 0.85, 0.34), "sled_armor", bevel=0.04)
            mb.add_box((sx * 1.80, fy, 0.14), (0.24, 0.50, 0.22), "hazard_orange", bevel=0.02)
        # Magnetic rail bogie shoes gripping twin rails at X = ±2.80m
        for by in (-2.5, 2.5):
            mb.add_box((sx * 2.80, by, -0.48), (0.82, 1.80, 0.36), "truss_dark", bevel=0.04)
            mb.add_box((sx * 2.80, by, -0.58), (0.94, 1.35, 0.14), "pipe_copper", bevel=0.02)
        # Corner amber strobe lights
        for by in (-3.6, 3.6):
            mb.add_box((sx * 3.42, by, 0.22), (0.24, 0.28, 0.07), "emissive_amber")

    mb.finalize(parent=sled_empty)
    return sled_empty


# ---------------------------------------------------------------------------
# 2. High-Detail Indoor Hangar + Sculpted Orbital Station Exterior Hull
# ---------------------------------------------------------------------------
def build_hangar_structure(root, mats):
    mb = MeshBuilder("Hangar_Structure", mats, uv_scale=8.0)

    # --- A. INTERIOR MONUMENTAL HANGAR (30m W x 22m H x 40m D, Y = +18 to -22) ---
    # Rear armored blast bulkhead wall (Y = +18.5m) with twin blast door leaves & upper control bay
    mb.add_box((0.0, 19.2, 11.2), (34.0, 1.6, 24.4), "wall_tex")
    for sx in (-1.0, 1.0):
        mb.add_box((sx * 4.2, 18.1, 7.5), (7.6, 0.9, 15.0), "rib_steel", bevel=0.10)
        mb.add_box((sx * 4.2, 17.6, 7.5), (6.0, 0.3, 12.6), "wall_tex", bevel=0.05)
    mb.add_box((0.0, 17.6, 16.8), (12.5, 0.3, 0.55), "emissive_amber")

    # Continuous textured interior side walls, upper angled chamfer walls, catwalks, pipes, & control rooms
    for sx in (-1.0, 1.0):
        # Main vertical textured bulkhead cladding
        mb.add_box((sx * 16.3, -2.0, 11.0), (1.4, 41.0, 23.0), "wall_tex")
        # True inward-sloping upper octagonal chamfer walls
        mb.add_box(
            (sx * 13.7, -2.0, 19.7), (1.2, 41.0, 8.2), "wall_tex",
            rot_euler=(0.0, -sx * math.radians(38), 0.0),
        )
        # Lower armored dado + recessed service bay trim
        mb.add_box((sx * 15.1, -2.0, 1.7), (1.1, 40.0, 3.4), "rib_steel", bevel=0.08)
        mb.add_box((sx * 14.52, -2.0, 3.1), (0.14, 38.0, 0.30), "hazard_orange")

        # Bundled horizontal industrial coolant & power conduit pipes along mid-lower wall!
        for pz, pr, pmat in ((4.2, 0.24, "pipe_steel"), (4.85, 0.18, "pipe_copper"), (5.35, 0.15, "pipe_steel")):
            mb.add_strut((sx * 15.2, 17.5, pz), (sx * 15.2, -21.0, pz), pr, pmat, segments=10)

        # Upper Maintenance Catwalk Gallery (Z = 9.5m) with safety rails, stanchion posts, & under-brackets
        mb.add_box((sx * 13.8, -2.0, 9.5), (3.0, 39.0, 0.34), "deck_tex", bevel=0.04, uv_scale=4.0)
        mb.add_box((sx * 12.4, -2.0, 10.65), (0.11, 39.0, 0.12), "rail_chrome")
        mb.add_box((sx * 12.4, -2.0, 10.12), (0.09, 39.0, 0.08), "rail_chrome")
        mb.add_box((sx * 12.35, -2.0, 9.25), (0.14, 38.0, 0.14), "emissive_amber")
        for py in range(16, -21, -4):
            # Vertical handrail stanchion post
            mb.add_box((sx * 12.4, float(py), 10.1), (0.09, 0.09, 1.15), "rail_chrome")
            # Diagonal bracket supporting catwalk from main wall
            mb.add_strut((sx * 15.4, float(py), 7.6), (sx * 12.5, float(py), 9.35), 0.12, "truss_dark", segments=6)

        # Armored Launch Control Observation Rooms (Z = 11.4m..14.4m, Y = +5 to -13)
        # Warm glowing interior glass behind angled armored window mullions!
        mb.add_box((sx * 15.1, -3.5, 13.0), (1.3, 18.0, 3.8), "rib_steel", bevel=0.08)
        mb.add_box((sx * 14.38, -3.5, 13.0), (0.18, 15.6, 2.1), "emissive_window")
        # Angled window mullions dividing the observation deck into armored panes
        for wy in (-10.0, -6.8, -3.5, -0.2, 3.0):
            mb.add_box((sx * 14.30, wy, 13.0), (0.28, 0.34, 2.3), "truss_dark", bevel=0.03)
        mb.add_box((sx * 14.30, -3.5, 14.18), (0.45, 16.4, 0.28), "rib_steel", bevel=0.03)
        mb.add_box((sx * 14.30, -3.5, 11.82), (0.45, 16.4, 0.28), "rib_steel", bevel=0.03)

    # Main roof deck slab
    mb.add_box((0.0, -2.0, 22.9), (24.4, 41.0, 1.4), "wall_tex")

    # 6 Monumental Structural Arched Hangar Ribs (NO mechanical arms!)
    rib_ys = (14.0, 7.0, 0.0, -7.0, -14.0, -21.5)
    for idx_r, gy in enumerate(rib_ys):
        is_mouth = (idx_r == len(rib_ys) - 1)
        thick_y = 2.2 if is_mouth else 1.40
        depth_x = 2.0 if is_mouth else 1.50

        for sx in (-1.0, 1.0):
            # Vertical main rib column + stepped inner flange
            mb.add_box((sx * 14.8, gy, 8.2), (depth_x, thick_y, 16.8), "rib_steel", bevel=0.10)
            mb.add_box((sx * 13.9, gy, 8.2), (0.35, thick_y * 0.55, 15.8), "truss_dark", bevel=0.04)
            # True inward-sloping octagonal upper haunch rib
            mb.add_box(
                (sx * 12.4, gy, 18.8), (depth_x, thick_y, 8.6), "rib_steel",
                rot_euler=(0.0, -sx * math.radians(38), 0.0), bevel=0.10,
            )
            # Heavy sloped buttress foot + armored bumper bollard at rib base
            mb.add_box(
                (sx * 13.6, gy, 2.1), (1.3, thick_y * 0.80, 4.4), "truss_dark",
                rot_euler=(0.0, sx * math.radians(-16), 0.0), bevel=0.06,
            )
            if is_mouth:
                mb.add_box((sx * 13.65, gy, 8.5), (0.18, 0.40, 13.5), "emissive_cyan")
            else:
                mb.add_box((sx * 13.72, gy, 5.4), (0.16, 0.30, 5.6), "emissive_amber")

        # Massive overhead ceiling girder + open diagonal web truss bracing
        mb.add_box((0.0, gy, 21.6), (21.6, thick_y, 1.55), "rib_steel", bevel=0.10)
        mb.add_box((0.0, gy, 20.62), (15.5, 0.44, 0.16), "emissive_white")
        for sx in (-1.0, 1.0):
            mb.add_box((sx * 9.0, gy, 20.65), (1.5, 0.34, 0.14), "emissive_cyan")

    # Longitudinal ceiling gantry crane rails & open truss bracing
    for sx in (-6.5, 0.0, 6.5):
        mb.add_box((sx, -2.0, 20.3), (0.55, 39.5, 0.65), "truss_dark", bevel=0.04)
    for ry in range(13, -20, -7):
        for sx in (-6.5, 6.5):
            mb.add_strut((sx, float(ry), 20.3), (0.0, float(ry - 7), 20.3), 0.14, "truss_dark", segments=6)

    # --- B. SCULPTED EXTERIOR ORBITAL STATION / CARRIER HULL (NO BLACK SHOEBOX!) ---
    # Heavy armored beveled launch-mouth cowling framing the exit portal (Y = -22 to -27.5m)
    mb.add_box((0.0, -24.0, 22.8), (28.0, 5.2, 3.2), "hull_armor", bevel=0.22)
    mb.add_box((0.0, -26.6, 21.9), (22.0, 0.28, 0.45), "emissive_cyan")
    for sx in (-1.0, 1.0):
        # Sloped armored cheek cowlings flanking hangar mouth
        mb.add_box((sx * 16.6, -24.2, 10.5), (3.4, 5.0, 21.0), "hull_armor", bevel=0.20)
        mb.add_box(
            (sx * 14.5, -24.2, 20.2), (3.0, 5.0, 9.2), "hull_armor",
            rot_euler=(0.0, -sx * math.radians(38), 0.0), bevel=0.18,
        )
        # Exterior armored hull side sponsons & stepped armor plating along full 40m bay exterior
        mb.add_box((sx * 18.2, -1.5, 10.0), (2.8, 38.0, 16.5), "hull_armor", bevel=0.25)
        mb.add_box((sx * 19.8, -1.5, 9.5), (1.4, 30.0, 9.5), "rib_steel", bevel=0.16)
        mb.add_box((sx * 20.55, -1.5, 9.5), (0.20, 26.0, 0.45), "emissive_amber")
        # 5 Exterior Orbital Radiator / Heat-Sink Fin Arrays projecting from each side hull!
        for fy in (12.0, 5.0, -2.0, -9.0, -16.0):
            mb.add_box((sx * 21.8, fy, 14.2), (4.6, 0.55, 5.2), "rib_steel", rot_euler=(0.0, sx * math.radians(-18), 0.0), bevel=0.06)
            mb.add_box((sx * 23.8, fy, 14.8), (0.45, 0.65, 4.2), "pipe_copper", rot_euler=(0.0, sx * math.radians(-18), 0.0))

    # Dorsal armored superstructure spine & bridge block on top of the hangar roof (Z = 24..31m)
    mb.add_box((0.0, -1.0, 24.8), (19.0, 36.0, 2.8), "hull_armor", bevel=0.28)
    mb.add_box((0.0, 3.0, 27.6), (12.5, 22.0, 3.2), "rib_steel", bevel=0.22)
    # Bridge forward observation strip glowing amber
    mb.add_box((0.0, -8.1, 27.8), (9.5, 0.25, 0.85), "emissive_window")
    # Twin dorsal sensor / communications antenna masts with red aviation beacons
    for sx in (-4.8, 4.8):
        mb.add_strut((sx, 2.0, 29.0), (sx, 4.5, 37.5), 0.22, "rail_chrome", segments=8)
        mb.add_box((sx, 4.5, 37.7), (0.55, 0.55, 0.55), "emissive_red")
        mb.add_strut((sx, -18.0, 24.5), (sx, -18.0, 30.5), 0.16, "rail_chrome", segments=8)
        mb.add_box((sx, -18.0, 30.7), (0.42, 0.42, 0.42), "emissive_red")

    # Ventral structural keel under indoor hangar
    mb.add_box((0.0, -2.0, -3.4), (28.0, 39.0, 3.6), "truss_dark", bevel=0.20)

    return mb.finalize(parent=root)


# ---------------------------------------------------------------------------
# 3. Extra-Long 184m Cantilevered Runway (`Runway_Deck` + Lattice Trusses + Pipes)
# ---------------------------------------------------------------------------
def build_runway_deck(root, mats):
    mb = MeshBuilder("Runway_Deck", mats, uv_scale=8.0)

    # Indoor full-width textured titanium hangar floor (Y = +18 to -22, W = 32m)
    mb.add_box((0.0, -2.0, -1.20), (32.0, 40.0, 1.20), "deck_tex", uv_scale=6.0)

    # Continuous raised catapult track bed (Y = +16 to -168, length = 184m, width = 14.4m)
    # Mapped with `uv_mode="runway"` so painted forward chevrons & central coil grates align perfectly!
    track_len = 184.0
    track_cy = -76.0
    mb.add_box((0.0, track_cy, -0.82), (14.4, track_len, 0.72), "runway_tex", bevel=0.06, uv_mode="runway")

    # Twin heavy raised armored side curbs along the 146m outdoor runway (Y = -22 to -168)
    out_len = 146.0
    out_cy = -95.0
    for sx in (-1.0, 1.0):
        mb.add_box((sx * 7.85, out_cy, -0.35), (1.60, out_len, 1.50), "rib_steel", bevel=0.10)
        mb.add_box((sx * 7.85, out_cy, 0.42), (0.34, out_len - 2.0, 0.06), "hazard_orange")
        # Heavy side electromagnetic power-conduit pipelines running full 146m outdoor length!
        mb.add_strut((sx * 8.65, -22.0, 0.25), (sx * 8.65, -167.0, 0.25), 0.26, "pipe_steel", segments=10)
        mb.add_strut((sx * 8.75, -22.0, -0.35), (sx * 8.75, -167.0, -0.35), 0.18, "pipe_copper", segments=8)

    # Open Triangulated Cantilever Space-Frame Truss Structure beneath the 146m outdoor runway!
    for sx in (-6.2, 0.0, 6.2):
        # Lower main longitudinal keel chord
        mb.add_box((sx, out_cy, -4.4), (0.95, out_len - 6.0, 0.95), "truss_dark", bevel=0.04)
    for gy in range(-26, -164, -12):
        y0, y1 = float(gy), float(gy - 12)
        # Cross-deck heavy rib beam
        mb.add_box((0.0, y0, -1.65), (16.4, 0.95, 1.15), "rib_steel", bevel=0.05)
        mb.add_box((0.0, y0, -4.40), (13.4, 0.75, 0.75), "truss_dark")
        for sx in (-6.2, 6.2):
            # Vertical truss post + diagonal Warren-truss strut
            mb.add_strut((sx, y0, -1.2), (sx, y0, -4.4), 0.22, "truss_dark", segments=6)
            mb.add_strut((sx, y0, -1.2), (sx, y1, -4.4), 0.18, "truss_dark", segments=6)
        # Side strobe light stanchions every 12m along outdoor curbs
        for sx in (-1.0, 1.0):
            mb.add_box((sx * 7.45, y0, 0.72), (0.34, 0.55, 0.68), "rib_steel", bevel=0.04)
            mb.add_box((sx * 7.26, y0, 0.90), (0.14, 0.42, 0.24), "emissive_amber")

    # Twin heavy chrome catapult rails + glowing cyan magnetic induction strips (full 184m)
    for sx in (-1.0, 1.0):
        mb.add_box((sx * 2.80, track_cy, -0.40), (0.60, track_len - 2.0, 0.24), "rail_chrome", bevel=0.03)
        mb.add_box((sx * 2.38, track_cy, -0.27), (0.15, track_len - 2.0, 0.06), "emissive_cyan")
        mb.add_box((sx * 5.65, track_cy, -0.43), (0.16, track_len - 4.0, 0.05), "emissive_cyan")

    # Repeating glowing cyan electromagnetic accelerator bars down the track
    for ry in range(-8, -166, -7):
        mb.add_box((0.0, float(ry), -0.41), (4.2, 0.24, 0.04), "emissive_cyan")

    # Sculpted armored launch ramp prow at far tip (Y = -168..-172m)
    mb.add_box((0.0, -169.5, -0.72), (16.0, 3.4, 1.05), "hull_armor", rot_euler=(math.radians(8), 0, 0), bevel=0.12)
    mb.add_box((0.0, -171.1, -0.44), (14.4, 0.26, 0.26), "emissive_cyan")
    for sx in (-7.6, 7.6):
        mb.add_box((sx, -170.2, 0.35), (0.65, 1.8, 0.95), "rib_steel", bevel=0.06)
        mb.add_box((sx, -171.1, 0.55), (0.40, 0.22, 0.38), "emissive_red")

    return mb.finalize(parent=root)


# ---------------------------------------------------------------------------
# 4. Monumental Segmented Accelerator Rings (`GateRing_1..4`, 38m spacing)
# ---------------------------------------------------------------------------
def build_gate_rings(root, mats):
    ring_ys = (-42.0, -80.0, -118.0, -156.0)
    ring_cz = 11.2
    ring_r = 14.2

    objs = []
    for i, ry in enumerate(ring_ys, start=1):
        mb = MeshBuilder(f"GateRing_{i}", mats, uv_scale=6.0)

        # Outer armored octagonal-profile steel ring housing
        mb.add_torus_ring(
            (0.0, ry, ring_cz), ring_r + 0.92, 0.72, "ring_frame",
            major_seg=48, minor_seg=8, arc_start=math.radians(-38.0), arc_end=math.radians(218.0), smooth=False,
        )
        # Mid dark truss channel
        mb.add_torus_ring(
            (0.0, ry, ring_cz), ring_r + 0.38, 0.36, "truss_dark",
            major_seg=48, minor_seg=6, arc_start=math.radians(-40.0), arc_end=math.radians(220.0), smooth=False,
        )
        # Inner luminous cyan plasma emitter ring
        mb.add_torus_ring(
            (0.0, ry, ring_cz), ring_r - 0.08, 0.28, "emissive_ring",
            major_seg=56, minor_seg=10, arc_start=math.radians(-42.0), arc_end=math.radians(222.0), smooth=True,
        )

        # 11 Chunky Radial Electromagnetic Induction Coil Clamps wrapped around the arch!
        for k in range(11):
            ang_deg = -25.0 + k * (230.0 / 10.0)
            ang = math.radians(ang_deg)
            ca, sa = math.cos(ang), math.sin(ang)
            cx = (ring_r + 0.85) * ca
            cz = ring_cz + (ring_r + 0.85) * sa
            # Rotate radial block to align tangentially with ring
            rot_y = -(ang - math.pi * 0.5)
            mb.add_box((cx, ry, cz), (1.35, 2.25, 2.15), "hull_armor", rot_euler=(0.0, rot_y, 0.0), bevel=0.08)
            # Exposed copper electromagnetic coil winding bands on front & back faces of clamp
            for dy in (-0.95, 0.95):
                mb.add_box((cx, ry + dy, cz), (0.95, 0.42, 1.85), "pipe_copper", rot_euler=(0.0, rot_y, 0.0), bevel=0.04)

        # Heavy left & right triangulated steel truss pylons anchoring ring to runway curbs
        for sx in (-1.0, 1.0):
            # Massive reinforced pier block on runway curb
            mb.add_box((sx * 8.4, ry, 0.45), (2.8, 4.2, 2.6), "hull_armor", bevel=0.10)
            mb.add_box((sx * 9.8, ry, 0.55), (0.28, 3.2, 0.42), "hazard_orange")
            # Twin angled main steel pylon legs from curb pier out to ring lower shoulders
            for dy in (-1.15, 1.15):
                mb.add_strut((sx * 8.5, ry + dy, 0.8), (sx * 11.8, ry + dy * 0.7, 2.9), 0.36, "rib_steel", segments=6)
                mb.add_strut((sx * 8.8, ry + dy, -1.2), (sx * 13.4, ry + dy * 0.5, 5.2), 0.24, "truss_dark", segments=6)
            # Cross X-bracing between twin pylon legs
            mb.add_strut((sx * 8.5, ry - 1.15, 0.8), (sx * 11.8, ry + 0.80, 2.9), 0.14, "truss_dark", segments=6)
            mb.add_strut((sx * 8.5, ry + 1.15, 0.8), (sx * 11.8, ry - 0.80, 2.9), 0.14, "truss_dark", segments=6)

            # Outer radiator stabilizer wing fin at 3 o'clock / 9 o'clock
            mb.add_box((sx * (ring_r + 2.55), ry, ring_cz), (2.8, 1.6, 3.6), "hull_armor", bevel=0.10)
            mb.add_box((sx * (ring_r + 4.00), ry, ring_cz), (0.24, 0.50, 2.4), "emissive_amber")

        # Top crown capacitor module & beacon
        mb.add_box((0.0, ry, ring_cz + ring_r + 1.65), (4.8, 2.6, 1.85), "hull_armor", bevel=0.10)
        mb.add_box((0.0, ry, ring_cz + ring_r + 2.65), (2.4, 0.52, 0.24), "emissive_cyan")

        objs.append(mb.finalize(parent=root))
    return objs


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    clear_scene()
    mats = create_materials()

    root = bpy.data.objects.new("LaunchBay_Root", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 2.0
    bpy.context.scene.collection.objects.link(root)

    build_launch_sled(root, mats)
    build_hangar_structure(root, mats)
    build_runway_deck(root, mats)
    build_gate_rings(root, mats)

    total_verts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
    total_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[LaunchBay v2] Built PRODUCTION Launch Bay: objects={len(bpy.data.objects)}, verts={total_verts}, tris={total_tris}")
    for o in bpy.data.objects:
        if o.type == "MESH":
            t = sum(len(p.vertices) - 2 for p in o.data.polygons)
            print(f"  - {o.name:20s} : {t:6d} tris")

    # Pack all textures into .blend so it's 100% self-contained
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[LaunchBay v2] Saved {BLEND_PATH}")

    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    print(f"[LaunchBay v2] Exported {GLB_PATH} ({os.path.getsize(GLB_PATH) // 1024} KB)")


if __name__ == "__main__":
    main()
