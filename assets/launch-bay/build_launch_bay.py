"""
Build the Starbreak Stage-1 Launch Bay modular 3D asset in Blender:
  - Version-1 industrial indoor-to-open-space aesthetic
  - Monumental ~2x grand scale relative to Vanguard-01 (5.3m tall -> mech occupies ~1/4 of bay height)
  - NO side mechanical arms (clean heavy armored ribs, upper maintenance catwalks, bulkhead portal)
  - Articulated movable `LaunchSled` platform directly under the mech's feet (+ `MechAnchor` empty)
  - Extra-long cantilevered outdoor catapult runway (Y = +14m to -168m, 146m outdoor span)
  - 4 widely spaced (38m interval) monumental electromagnetic accelerator rings (`GateRing_1..4`)
    with structural steel pylons anchored to the runway curbs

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
BLEND_PATH = os.path.join(OUT_DIR, "launch-bay.blend")
GLB_PATH = os.path.join(OUT_DIR, "launch-bay.glb")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# PBR Materials (Clean, game-ready Principled BSDF for glTF 2.0 + Cycles)
# ---------------------------------------------------------------------------
def make_pbr_mat(name, base_color, metallic=0.85, roughness=0.30, emissive=None, emissive_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emissive is not None and emissive_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emissive_strength
    return mat


def create_materials():
    return {
        "deck_dark": make_pbr_mat("Bay_Deck_Titanium", (0.045, 0.052, 0.066), metallic=0.82, roughness=0.28),
        "deck_plate": make_pbr_mat("Bay_Deck_Plate", (0.072, 0.080, 0.098), metallic=0.86, roughness=0.24),
        "rib_steel": make_pbr_mat("Bay_Rib_Gunmetal", (0.058, 0.066, 0.082), metallic=0.88, roughness=0.32),
        "wall_armor": make_pbr_mat("Bay_Wall_Armor", (0.036, 0.042, 0.055), metallic=0.76, roughness=0.38),
        "truss_dark": make_pbr_mat("Bay_Truss_Iron", (0.030, 0.035, 0.044), metallic=0.85, roughness=0.40),
        "rail_chrome": make_pbr_mat("Bay_Rail_Steel", (0.16, 0.18, 0.22), metallic=0.94, roughness=0.18),
        "sled_armor": make_pbr_mat("Bay_Sled_Armor", (0.095, 0.108, 0.130), metallic=0.90, roughness=0.23),
        "hazard_orange": make_pbr_mat("Bay_Hazard_Orange", (0.68, 0.26, 0.04), metallic=0.28, roughness=0.34),
        "ring_frame": make_pbr_mat("Bay_Ring_Frame", (0.075, 0.086, 0.105), metallic=0.90, roughness=0.24),
        "emissive_cyan": make_pbr_mat("Bay_Emissive_Cyan", (0.10, 0.85, 1.0), metallic=0.0, roughness=0.15, emissive=(0.12, 0.88, 1.0), emissive_strength=14.0),
        "emissive_ring": make_pbr_mat("Bay_Emissive_Ring", (0.16, 0.88, 1.0), metallic=0.0, roughness=0.12, emissive=(0.16, 0.88, 1.0), emissive_strength=20.0),
        "emissive_amber": make_pbr_mat("Bay_Emissive_Amber", (1.0, 0.48, 0.08), metallic=0.0, roughness=0.20, emissive=(1.0, 0.46, 0.08), emissive_strength=8.0),
        "emissive_white": make_pbr_mat("Bay_Emissive_Strip", (0.90, 0.96, 1.0), metallic=0.0, roughness=0.15, emissive=(0.88, 0.95, 1.0), emissive_strength=11.0),
    }


# ---------------------------------------------------------------------------
# Fast BMesh Hard-Surface Helpers (Beveled Boxes, Sloped Ribs, Rings)
# ---------------------------------------------------------------------------
class MeshBuilder:
    """Collects geometry per material slot cleanly and outputs a single optimized mesh object."""
    def __init__(self, name, mats_dict):
        self.name = name
        self.mats_dict = mats_dict
        self.bm = bmesh.new()
        self.mat_keys = []
        self.mat_index = {}

    def _get_mat_idx(self, key):
        if key not in self.mat_index:
            self.mat_index[key] = len(self.mat_keys)
            self.mat_keys.append(key)
        return self.mat_index[key]

    def add_box(self, center, size, mat_key, rot_euler=(0.0, 0.0, 0.0), bevel=0.0):
        idx = self._get_mat_idx(mat_key)
        sx, sy, sz = size
        mat_s = Matrix.Diagonal((sx, sy, sz, 1.0))
        mat_r = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        mat_t = Matrix.Translation(center)
        xform = mat_t @ mat_r @ mat_s

        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=xform)
        verts = ret["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        if bevel > 0.0:
            edges = list({e for v in verts for e in v.link_edges})
            bev = bmesh.ops.bevel(
                self.bm,
                geom=edges,
                offset=bevel,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            faces = list({f for f in faces if f.is_valid} | set(bev.get("faces", [])))
        for f in faces:
            if f.is_valid:
                f.material_index = idx
                f.smooth = False

    def add_cylinder(self, center, radius1, radius2, depth, mat_key, segments=20, rot_euler=(0.0, 0.0, 0.0)):
        idx = self._get_mat_idx(mat_key)
        mat_r = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        mat_t = Matrix.Translation(center)
        xform = mat_t @ mat_r
        ret = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            cap_tris=False,
            segments=segments,
            radius1=radius1,
            radius2=radius2,
            depth=depth,
            matrix=xform,
        )
        verts = ret["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        for f in faces:
            if f.is_valid:
                f.material_index = idx
                f.smooth = True

    def add_torus_ring(self, center, major_r, minor_r, mat_key, major_seg=48, minor_seg=10, arc_start=0.0, arc_end=2 * math.pi):
        """Build a torus ring lying in the XZ plane (axis along Y, facing forward -Y)."""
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
                x = cx + r * ct
                y = cy + minor_r * sp
                z = cz + r * st
                ring_verts.append(self.bm.verts.new((x, y, z)))
            rings.append(ring_verts)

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
                    f.smooth = True
                except ValueError:
                    pass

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
# 1. Movable Launch Sled (`LaunchSled` + `MechAnchor` at origin)
# ---------------------------------------------------------------------------
def build_launch_sled(root, mats):
    sled_empty = bpy.data.objects.new("LaunchSled", None)
    sled_empty.empty_display_type = "PLAIN_AXES"
    sled_empty.empty_display_size = 1.5
    sled_empty.location = (0.0, 0.0, 0.0)
    sled_empty.parent = root
    bpy.context.scene.collection.objects.link(sled_empty)

    # MechAnchor sits right on top of the sled deck surface (Z = 0.0 so mech feet touch Z = 0.0)
    anchor = bpy.data.objects.new("MechAnchor", None)
    anchor.empty_display_type = "ARROWS"
    anchor.empty_display_size = 1.0
    anchor.location = (0.0, 0.0, 0.0)
    anchor.parent = sled_empty
    bpy.context.scene.collection.objects.link(anchor)

    mb = MeshBuilder("LaunchSled_Mesh", mats)
    # Main low-profile armored deck plate (top surface flush at Z = 0.0 so mech stands cleanly on it)
    mb.add_box((0.0, 0.0, -0.18), (6.4, 7.2, 0.36), "sled_armor", bevel=0.06)
    # Inner recessed magnetic foot-lock plate
    mb.add_box((0.0, 0.0, -0.02), (4.6, 5.2, 0.06), "deck_plate", bevel=0.02)
    # Front & rear sloped armored blast deflectors / wedge bumpers
    mb.add_box((0.0, -3.85, -0.22), (5.8, 0.75, 0.24), "rib_steel", rot_euler=(math.radians(18), 0, 0), bevel=0.03)
    mb.add_box((0.0, 3.85, -0.22), (5.8, 0.75, 0.24), "rib_steel", rot_euler=(math.radians(-18), 0, 0), bevel=0.03)

    # Left & right heavy side rails, magnetic bogies, hazard strips, and cyan guide strips
    for sx in (-1.0, 1.0):
        # Outer bumper rail
        mb.add_box((sx * 3.35, 0.0, -0.08), (0.45, 7.4, 0.42), "rail_chrome", bevel=0.04)
        # Orange hazard trim blocks along sled side
        for hy in (-2.4, 0.0, 2.4):
            mb.add_box((sx * 3.35, hy, 0.145), (0.24, 1.4, 0.04), "hazard_orange", bevel=0.01)
        # Glowing cyan magnetic lock strip along inner sled edge
        mb.add_box((sx * 2.55, 0.0, 0.015), (0.10, 6.2, 0.03), "emissive_cyan")
        # Foot clamp chocks (low-profile, flanking mech feet without blocking movement)
        mb.add_box((sx * 1.95, 0.25, 0.10), (0.36, 2.2, 0.22), "rib_steel", bevel=0.03)
        # Under-carriage bogie shoes riding on the twin catapult rails (at X = ±2.8m)
        for by in (-2.3, 2.3):
            mb.add_box((sx * 2.80, by, -0.46), (0.72, 1.65, 0.34), "truss_dark", bevel=0.04)
        # Corner amber beacon lights
        for by in (-3.4, 3.4):
            mb.add_box((sx * 3.35, by, 0.16), (0.22, 0.26, 0.06), "emissive_amber")

    mb.finalize(parent=sled_empty)
    return sled_empty


# ---------------------------------------------------------------------------
# 2. Monumental Indoor Hangar Bay (`Hangar_Structure` — ~2x grand scale, NO arms!)
# ---------------------------------------------------------------------------
def build_hangar_structure(root, mats):
    mb = MeshBuilder("Hangar_Structure", mats)

    # Hangar spans Y = +18m (rear bulkhead) to Y = -22m (hangar mouth opening to space)
    # Interior clear width: 30m (X = -15 to +15), clear ceiling height: 22m (Z = 0 to 22)
    # Vanguard-01 (5.3m) is less than 1/4 of the ceiling height and ~1/9 of the width -> EPIC scale!

    # Rear armored hangar bulkhead wall (Y = +18.5m) with recessed blast bay & upper control window
    mb.add_box((0.0, 19.0, 11.0), (34.0, 1.5, 24.0), "wall_armor")
    mb.add_box((0.0, 18.0, 10.5), (14.0, 0.8, 17.0), "rib_steel", bevel=0.12)
    # Rear recessed service bay glow strip
    mb.add_box((0.0, 17.55, 16.5), (11.0, 0.18, 0.45), "emissive_amber")

    # Continuous outer side armored hull walls & roof shell (Y = +18 to -22, length = 40m)
    for sx in (-1.0, 1.0):
        # Main vertical lower & mid wall cladding
        mb.add_box((sx * 16.2, -2.0, 11.0), (1.4, 41.0, 23.0), "wall_armor")
        # Angled upper chamfer wall panels (gives classic sci-fi octagonal hangar silhouette!)
        mb.add_box(
            (sx * 13.6, -2.0, 19.6),
            (1.2, 41.0, 8.2),
            "wall_armor",
            rot_euler=(0.0, -sx * math.radians(38), 0.0),
        )
        # Upper maintenance catwalk gallery at Z = 9.5m (clean architectural scale cue, NO mechanical arms!)
        mb.add_box((sx * 13.9, -2.0, 9.5), (2.8, 39.0, 0.35), "deck_plate", bevel=0.04)
        mb.add_box((sx * 12.6, -2.0, 10.45), (0.12, 39.0, 0.14), "rail_chrome")
        mb.add_box((sx * 12.6, -2.0, 9.95), (0.10, 39.0, 0.08), "rail_chrome")
        # Subtle warm amber walkway guide strip under catwalk
        mb.add_box((sx * 12.55, -2.0, 9.25), (0.14, 38.0, 0.14), "emissive_amber")

        # Lower wall armored dado / baseboard with recessed orange warning band
        mb.add_box((sx * 15.1, -2.0, 1.8), (1.0, 40.0, 3.6), "rib_steel", bevel=0.08)
        mb.add_box((sx * 14.55, -2.0, 3.2), (0.12, 38.0, 0.32), "hazard_orange")

    # Main roof deck slab (Y = +18 to -22, Z = 22.8m)
    mb.add_box((0.0, -2.0, 22.8), (24.0, 41.0, 1.4), "wall_armor")

    # 6 Monumental Structural Arched Hangar Ribs (Y = +14, +7, 0, -7, -14, -21.5)
    # Clean, massive, cathedral-like ribs with ZERO mechanical arms!
    rib_ys = (14.0, 7.0, 0.0, -7.0, -14.0, -21.5)
    for idx_r, gy in enumerate(rib_ys):
        is_mouth = (idx_r == len(rib_ys) - 1)
        thick_y = 2.1 if is_mouth else 1.35
        depth_x = 1.9 if is_mouth else 1.45

        for sx in (-1.0, 1.0):
            # Vertical main rib column
            mb.add_box((sx * 14.8, gy, 8.2), (depth_x, thick_y, 16.8), "rib_steel", bevel=0.10)
            # Sloped upper haunch rib (true inward-sloping octagonal arch connecting wall to ceiling!)
            mb.add_box(
                (sx * 12.4, gy, 18.8),
                (depth_x, thick_y, 8.6),
                "rib_steel",
                rot_euler=(0.0, -sx * math.radians(38), 0.0),
                bevel=0.10,
            )
            # Heavy sloped buttress foot at base of each rib
            mb.add_box(
                (sx * 13.7, gy, 2.2),
                (1.2, thick_y * 0.82, 4.6),
                "truss_dark",
                rot_euler=(0.0, sx * math.radians(-16), 0.0),
                bevel=0.06,
            )
            # Vertical recessed industrial light/accent strip on inner rib face
            if is_mouth:
                # Hangar mouth portal gets bright cyan exit framing strips!
                mb.add_box((sx * 13.75, gy, 8.5), (0.16, 0.36, 13.5), "emissive_cyan")
            else:
                mb.add_box((sx * 13.98, gy, 5.2), (0.14, 0.28, 6.2), "emissive_amber")

        # Massive overhead ceiling cross-girder
        mb.add_box((0.0, gy, 21.5), (21.5, thick_y, 1.65), "rib_steel", bevel=0.10)
        # Longitudinal overhead linear white-blue hangar strip light mounted under girder
        mb.add_box((0.0, gy, 20.55), (15.5, 0.42, 0.16), "emissive_white")
        # Twin flanking cyan status accents on ceiling girder
        for sx in (-1.0, 1.0):
            mb.add_box((sx * 9.0, gy, 20.58), (1.4, 0.32, 0.14), "emissive_cyan")

    # Longitudinal ceiling spine trusses running full length of indoor bay
    for sx in (-5.5, 0.0, 5.5):
        mb.add_box((sx, -2.0, 22.0), (0.75, 40.0, 0.85), "truss_dark")

    # Hangar mouth exterior armored visor / brow overhang (Y = -22.5m to -26m)
    mb.add_box((0.0, -23.5, 22.2), (26.0, 4.2, 2.4), "rib_steel", bevel=0.14)
    mb.add_box((0.0, -25.65, 21.4), (20.0, 0.22, 0.38), "emissive_cyan")

    return mb.finalize(parent=root)


# ---------------------------------------------------------------------------
# 3. Extra-Long Cantilevered Runway Deck (`Runway_Deck`: Y = +16m to -168m!)
# ---------------------------------------------------------------------------
def build_runway_deck(root, mats):
    mb = MeshBuilder("Runway_Deck", mats)

    # Indoor full-width hangar floor (Y = +18 to -22, width = 32m, top at Z = -0.58m so sled rides above it)
    mb.add_box((0.0, -2.0, -1.18), (32.0, 40.0, 1.2), "deck_dark")

    # Raised central catapult track bed running continuously from indoor (+16m) to far outdoor tip (-168m)
    # Total length = 184m (over 34x Vanguard-01 height!)
    track_len = 184.0
    track_cy = -76.0  # spans +16 to -168
    mb.add_box((0.0, track_cy, -0.82), (14.4, track_len, 0.72), "deck_dark", bevel=0.08)

    # Center recessed electromagnetic trench plate
    mb.add_box((0.0, track_cy, -0.44), (5.0, track_len - 2.0, 0.08), "deck_plate")

    # Twin heavy raised armored side curbs along the ENTIRE outdoor runway (Y = -22 to -168, length = 146m)
    out_len = 146.0
    out_cy = -95.0
    for sx in (-1.0, 1.0):
        # Armored outer runway curb
        mb.add_box((sx * 7.85, out_cy, -0.35), (1.55, out_len, 1.45), "rib_steel", bevel=0.10)
        # Outer orange safety trim line along top of curb
        mb.add_box((sx * 7.85, out_cy, 0.40), (0.32, out_len - 2.0, 0.06), "hazard_orange")
        # Low-profile side containment rail (clean, NO mechanical arms!)
        mb.add_box((sx * 8.45, out_cy, 0.75), (0.28, out_len - 2.0, 0.35), "truss_dark", bevel=0.04)

    # Heavy cantilevered under-deck structural keel girders & cross-ribs beneath the outdoor runway
    for sx in (-5.6, 0.0, 5.6):
        mb.add_box((sx, out_cy, -2.35), (1.25, out_len - 4.0, 2.4), "truss_dark")
    for gy in range(-26, -166, -12):
        mb.add_box((0.0, float(gy), -2.25), (15.8, 1.1, 2.2), "rib_steel", bevel=0.06)
        # Subtle amber runway edge strobe beacons every 12m along both outdoor curbs
        for sx in (-1.0, 1.0):
            mb.add_box((sx * 7.35, float(gy), 0.44), (0.28, 0.75, 0.10), "emissive_amber")

    # Twin heavy chrome catapult rails + glowing cyan magnetic induction strips (full 184m length)
    for sx in (-1.0, 1.0):
        # Main steel rail beam (sled bogies grip X = ±2.80m)
        mb.add_box((sx * 2.80, track_cy, -0.40), (0.58, track_len - 2.0, 0.24), "rail_chrome", bevel=0.03)
        # Primary glowing cyan rail strip (inner edge)
        mb.add_box((sx * 2.38, track_cy, -0.27), (0.14, track_len - 2.0, 0.06), "emissive_cyan")
        # Secondary outer track guide line
        mb.add_box((sx * 5.60, track_cy, -0.44), (0.16, track_len - 4.0, 0.05), "emissive_cyan")

    # Repeating glowing cyan electromagnetic accelerator bars / distance chevrons down the runway
    for ry in range(-8, -166, -7):
        mb.add_box((0.0, float(ry), -0.39), (4.2, 0.26, 0.04), "emissive_cyan")

    # Dramatic beveled launch ramp tip at far end (Y = -168m)
    mb.add_box((0.0, -169.2, -0.68), (15.6, 2.8, 0.95), "rib_steel", rot_euler=(math.radians(8), 0, 0), bevel=0.10)
    mb.add_box((0.0, -170.5, -0.42), (14.2, 0.24, 0.24), "emissive_cyan")

    return mb.finalize(parent=root)


# ---------------------------------------------------------------------------
# 4. Four Widely Spaced Monumental Accelerator Energy Rings (`GateRing_1..4`)
# ---------------------------------------------------------------------------
def build_gate_rings(root, mats):
    """4 monumental electromagnetic accelerator rings spaced 38m apart along the 146m outdoor runway.
    Each ring is an independent named node (`GateRing_1` .. `GateRing_4`) so game code can
    sequentially charge/pulse them during launch!"""
    ring_ys = (-42.0, -80.0, -118.0, -156.0)
    ring_center_z = 11.2
    ring_radius = 14.2

    ring_objs = []
    for i, ry in enumerate(ring_ys, start=1):
        mb = MeshBuilder(f"GateRing_{i}", mats)

        # Outer structural armored steel torus frame (upper ~255-degree arch anchored into runway curbs!)
        # Bottom gap sits cleanly over the 15m runway deck
        mb.add_torus_ring(
            center=(0.0, ry, ring_center_z),
            major_r=ring_radius + 0.72,
            minor_r=0.58,
            mat_key="ring_frame",
            major_seg=44,
            minor_seg=8,
            arc_start=math.radians(-38.0),
            arc_end=math.radians(218.0),
        )
        # Inner continuous 360-degree (or 265-degree) glowing cyan plasma accelerator ring!
        mb.add_torus_ring(
            center=(0.0, ry, ring_center_z),
            major_r=ring_radius,
            minor_r=0.26,
            mat_key="emissive_ring",
            major_seg=56,
            minor_seg=10,
            arc_start=math.radians(-42.0),
            arc_end=math.radians(222.0),
        )

        # Heavy left & right structural anchor pylons bolting each ring down to the runway deck curbs
        for sx in (-1.0, 1.0):
            # Angled pylon leg from runway curb (X=±8.0, Z=0.0) out to ring base (X=±11.4, Z=2.4)
            mb.add_box(
                (sx * 9.8, ry, 1.6),
                (1.4, 2.2, 5.2),
                "rib_steel",
                rot_euler=(0.0, sx * math.radians(-34), 0.0),
                bevel=0.08,
            )
            # Heavy reinforced anchor housing on the runway curb
            mb.add_box((sx * 8.2, ry, 0.35), (2.2, 3.2, 2.0), "truss_dark", bevel=0.08)
            # Outer wing stabilizer fin on the ring frame at 3 o'clock / 9 o'clock
            mb.add_box((sx * (ring_radius + 1.55), ry, ring_center_z), (1.8, 1.4, 2.8), "rib_steel", bevel=0.08)
            mb.add_box((sx * (ring_radius + 2.45), ry, ring_center_z), (0.18, 0.40, 1.8), "emissive_amber")

        # Top crown capacitor block at 12 o'clock on the ring
        mb.add_box((0.0, ry, ring_center_z + ring_radius + 1.25), (3.8, 1.8, 1.3), "rib_steel", bevel=0.08)
        mb.add_box((0.0, ry, ring_center_z + ring_radius + 1.92), (1.8, 0.42, 0.16), "emissive_cyan")

        obj = mb.finalize(parent=root)
        ring_objs.append(obj)
    return ring_objs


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

    # Stats
    total_verts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
    total_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[LaunchBay] Built modular Launch Bay: objects={len(bpy.data.objects)}, verts={total_verts}, tris={total_tris}")
    for o in bpy.data.objects:
        if o.type == "MESH":
            t = sum(len(p.vertices) - 2 for p in o.data.polygons)
            print(f"  - {o.name:20s} : {t:6d} tris")

    # Save .blend
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[LaunchBay] Saved {BLEND_PATH}")

    # Export .glb (glTF 2.0 binary, Y-up standard for Three.js)
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )
    print(f"[LaunchBay] Exported {GLB_PATH} ({os.path.getsize(GLB_PATH) // 1024} KB)")


if __name__ == "__main__":
    main()
