"""Reproducible Blender 5.3 Generator & Cycles PBR Baker for all 6 Steampunk 3D DecoProps.
Produces:
  - assets/blender/steampunk_props.blend
  - assets/models/props/prop_gas_lantern.glb
  - assets/models/props/prop_rusted_gear.glb
  - assets/models/props/prop_steam_valve.glb
  - assets/models/props/prop_crate_stack.glb
  - assets/models/props/prop_moss_bush.glb
  - assets/models/props/prop_pressure_tank.glb
Every hard-surface prop uses multi-layered architecture (Sockel + Hauptkoerper + Zierkranz),
Bevel (2-3 seg) + Weighted Normal, rivet/flange/bracket/scroll arrays, procedural AO+Noise
weathering, and Cycles-baked Albedo + ORM (R=AO, G=Roughness, B=Metallic) + Normal maps.
"""

import math
import os
import random
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bmesh
import bpy
import mathutils
from mathutils import Matrix, Vector

import generate_foliage_textures as foliage_gen
import pbr_bake_lib as lib


PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
PROPS_OUT_DIR = os.path.join(PROJECT_ROOT, "assets", "models", "props")
BAKE_TEX_DIR = os.path.join(SCRIPT_DIR, "baked_props")
BLEND_OUT_PATH = os.path.join(SCRIPT_DIR, "steampunk_props.blend")

# Tweakable quality parameters
BAKE_RESOLUTION = 1024
BAKE_SAMPLES = 16
BUSH_LEAF_CARD_COUNT = 54


def build_shared_procedural_materials() -> dict:
    """Create procedural Steampunk PBR material palette with strong matte-vs-metallic contrasts."""
    return {
        "stone": lib.make_steampunk_procedural_material(
            "Proc_CutStone",
            base_color=(0.30, 0.29, 0.27),
            crevice_color=(0.08, 0.08, 0.07),
            edge_color=(0.46, 0.44, 0.40),
            metallic=0.0,
            roughness_base=0.88,
            roughness_var=0.08,
            noise_scale=18.0,
            bump_strength=0.28,
            ao_distance=0.22,
            patina_color=(0.14, 0.20, 0.11),
            patina_strength=0.22,
        ),
        "iron": lib.make_steampunk_procedural_material(
            "Proc_DarkIron",
            base_color=(0.14, 0.15, 0.17),
            crevice_color=(0.04, 0.04, 0.05),
            edge_color=(0.36, 0.38, 0.41),
            metallic=0.86,
            roughness_base=0.44,
            roughness_var=0.12,
            noise_scale=22.0,
            bump_strength=0.14,
            ao_distance=0.20,
            patina_color=(0.24, 0.11, 0.05),
            patina_strength=0.28,
        ),
        "steel_blue": lib.make_steampunk_procedural_material(
            "Proc_SteelBlue",
            base_color=(0.17, 0.22, 0.26),
            crevice_color=(0.05, 0.07, 0.09),
            edge_color=(0.40, 0.46, 0.50),
            metallic=0.84,
            roughness_base=0.40,
            roughness_var=0.11,
            noise_scale=16.0,
            bump_strength=0.12,
            ao_distance=0.24,
            patina_color=(0.28, 0.14, 0.07),
            patina_strength=0.22,
        ),
        "rusted_iron": lib.make_steampunk_procedural_material(
            "Proc_RustedIron",
            base_color=(0.28, 0.15, 0.09),
            crevice_color=(0.08, 0.04, 0.03),
            edge_color=(0.42, 0.34, 0.26),
            metallic=0.58,
            roughness_base=0.66,
            roughness_var=0.16,
            noise_scale=24.0,
            bump_strength=0.32,
            ao_distance=0.25,
            patina_color=(0.14, 0.21, 0.10),
            patina_strength=0.30,
        ),
        "brass": lib.make_steampunk_procedural_material(
            "Proc_AgedBrass",
            base_color=(0.66, 0.48, 0.19),
            crevice_color=(0.18, 0.12, 0.05),
            edge_color=(0.88, 0.74, 0.38),
            metallic=0.93,
            roughness_base=0.30,
            roughness_var=0.10,
            noise_scale=20.0,
            bump_strength=0.10,
            ao_distance=0.18,
            patina_color=(0.16, 0.34, 0.27),
            patina_strength=0.18,
        ),
        "copper": lib.make_steampunk_procedural_material(
            "Proc_OxidizedCopper",
            base_color=(0.62, 0.30, 0.16),
            crevice_color=(0.16, 0.08, 0.05),
            edge_color=(0.84, 0.50, 0.30),
            metallic=0.90,
            roughness_base=0.34,
            roughness_var=0.11,
            noise_scale=19.0,
            bump_strength=0.12,
            ao_distance=0.20,
            patina_color=(0.16, 0.44, 0.36),
            patina_strength=0.34,
        ),
        "wood": lib.make_steampunk_procedural_material(
            "Proc_CrateWood",
            base_color=(0.36, 0.23, 0.12),
            crevice_color=(0.10, 0.06, 0.03),
            edge_color=(0.48, 0.34, 0.20),
            metallic=0.0,
            roughness_base=0.84,
            roughness_var=0.09,
            noise_scale=14.0,
            bump_strength=0.24,
            ao_distance=0.22,
            wood_stretch=(1.0, 6.0, 1.0),
        ),
        "wood_dark": lib.make_steampunk_procedural_material(
            "Proc_CrateWoodDark",
            base_color=(0.24, 0.15, 0.08),
            crevice_color=(0.07, 0.04, 0.02),
            edge_color=(0.35, 0.23, 0.13),
            metallic=0.0,
            roughness_base=0.86,
            roughness_var=0.08,
            noise_scale=16.0,
            bump_strength=0.26,
            ao_distance=0.20,
            wood_stretch=(6.0, 1.0, 1.0),
        ),
        "earth": lib.make_steampunk_procedural_material(
            "Proc_MossEarth",
            base_color=(0.17, 0.14, 0.09),
            crevice_color=(0.06, 0.05, 0.03),
            metallic=0.0,
            roughness_base=0.93,
            roughness_var=0.05,
            noise_scale=20.0,
            bump_strength=0.36,
            ao_distance=0.24,
            patina_color=(0.14, 0.24, 0.10),
            patina_strength=0.45,
        ),
        "bark": lib.make_steampunk_procedural_material(
            "Proc_RootBark",
            base_color=(0.20, 0.13, 0.08),
            crevice_color=(0.06, 0.04, 0.02),
            metallic=0.0,
            roughness_base=0.90,
            roughness_var=0.07,
            noise_scale=24.0,
            bump_strength=0.34,
            ao_distance=0.18,
            patina_color=(0.14, 0.23, 0.09),
            patina_strength=0.25,
        ),
        "amber_glow": lib.make_steampunk_procedural_material(
            "Proc_AmberGlow",
            base_color=(1.0, 0.78, 0.34),
            crevice_color=(0.82, 0.48, 0.14),
            metallic=0.0,
            roughness_base=0.22,
            roughness_var=0.06,
            noise_scale=14.0,
            bump_strength=0.04,
            emission_color=(1.0, 0.68, 0.22),
            emission_strength=1.0,
        ),
        "gauge_face": lib.make_steampunk_procedural_material(
            "Proc_GaugeFace",
            base_color=(0.82, 0.78, 0.66),
            crevice_color=(0.45, 0.40, 0.32),
            metallic=0.0,
            roughness_base=0.28,
            roughness_var=0.05,
            noise_scale=30.0,
            bump_strength=0.03,
            emission_color=(0.76, 0.72, 0.58),
            emission_strength=0.18,
        ),
    }


def _assign_materials(obj: bpy.types.Object, mats: list):
    obj.data.materials.clear()
    for m in mats:
        obj.data.materials.append(m)


def _add_curved_leaf_card(
    bm: bmesh.types.BMesh,
    uv_layer,
    vcol_layer,
    center: Vector,
    normal_dir: Vector,
    size: float,
    roll: float,
    bend: float,
    tint_rgb,
):
    """Add a 2x2 subdivided gently arched leaf alpha-card oriented along normal_dir with vertex color tint."""
    n = normal_dir.normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.92 else Vector((1, 0, 0))
    right = n.cross(ref).normalized()
    up = right.cross(n).normalized()
    # Apply roll around normal
    cr, sr = math.cos(roll), math.sin(roll)
    r2 = right * cr + up * sr
    u2 = -right * sr + up * cr

    grid = []
    for iy in range(3):
        v = iy / 2.0  # 0..1 bottom to top
        row = []
        for ix in range(3):
            u = ix / 2.0  # 0..1 left to right
            lx = (u - 0.5) * size
            ly = (v - 0.35) * size  # pivot slightly below center so stem anchors inside bush
            # Gentle cup/arch curvature so card never looks like a flat sticker
            lz = -bend * ((u - 0.5) ** 2 + (v - 0.5) ** 2) * size * 1.4
            pos = center + r2 * lx + u2 * ly + n * lz
            row.append((bm.verts.new(pos), (u, v)))
        grid.append(row)

    rgba = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
    for iy in range(2):
        for ix in range(2):
            v00, uv00 = grid[iy][ix]
            v10, uv10 = grid[iy][ix + 1]
            v11, uv11 = grid[iy + 1][ix + 1]
            v01, uv01 = grid[iy + 1][ix]
            f = bm.faces.new((v00, v10, v11, v01))
            f.smooth = True
            for loop, uv in zip(f.loops, (uv00, uv10, uv11, uv01)):
                loop[uv_layer].uv = uv
                loop[vcol_layer] = rgba


# ==============================================================================
# 1. PROP: GAS LANTERN (Multi-layer Victorian Steampunk Streetlamp)
# ==============================================================================

def build_prop_gas_lantern(mats: dict) -> list:
    # Material indices: 0=iron, 1=brass, 2=copper, 3=amber_glow, 4=stone
    mat_list = [mats["iron"], mats["brass"], mats["copper"], mats["amber_glow"], mats["stone"]]

    bm = bmesh.new()
    # 1) Stepped octagonal stone plinth + chamfered iron sockel with bolted lugs
    lib.bm_add_cylinder(bm, 0.135, 0.125, 0.055, segments=8, center=(0, 0, 0.0275), mat_idx=4)
    lib.bm_add_cylinder(bm, 0.118, 0.105, 0.045, segments=8, center=(0, 0, 0.075), mat_idx=0)
    lib.bm_add_rivet_ring(bm, 0.110, 0.098, count=8, rivet_r=0.008, mat_idx=1, hex_bolt=True)

    # 2) Fluted cast-iron base pedestal + turned brass collar moldings
    lib.bm_add_cylinder(bm, 0.095, 0.068, 0.24, segments=8, center=(0, 0, 0.215), mat_idx=0)
    # 8 vertical fluting ribs around pedestal
    for i in range(8):
        ang = (i / 8.0) * math.tau + math.pi / 8.0
        lib.bm_add_box(bm, (0.012, 0.016, 0.21), center=(math.cos(ang) * 0.078, math.sin(ang) * 0.078, 0.215), rot_euler=(0, 0, ang), mat_idx=0)
    lib.bm_add_torus(bm, 0.068, 0.014, major_seg=16, minor_seg=8, center=(0, 0, 0.340), mat_idx=1)
    lib.bm_add_cylinder(bm, 0.072, 0.052, 0.055, segments=12, center=(0, 0, 0.370), mat_idx=0)

    # 3) Main tapered iron lamp post shaft + mid-ring + upper collar
    lib.bm_add_cylinder(bm, 0.044, 0.032, 0.48, segments=12, center=(0, 0, 0.635), mat_idx=0)
    lib.bm_add_torus(bm, 0.042, 0.010, major_seg=16, minor_seg=8, center=(0, 0, 0.56), mat_idx=1)
    lib.bm_add_torus(bm, 0.038, 0.010, major_seg=16, minor_seg=8, center=(0, 0, 0.855), mat_idx=1)

    # 4) Side copper gas feed pipe with flanged joints & miniature brass valve wheel (matches deko-props.png!)
    gas_pipe = [
        (-0.045, 0.0, 0.24),
        (-0.088, 0.0, 0.26),
        (-0.092, 0.0, 0.39),
        (-0.092, 0.0, 0.50),
        (-0.040, 0.0, 0.54),
    ]
    lib.bm_add_swept_pipe(bm, gas_pipe, radius=0.011, segments=10, mat_idx=2, flange_indices=(1, 3), flange_mat_idx=1)
    # Mini valve handwheel on the side gas pipe
    lib.bm_add_cylinder(bm, 0.008, 0.008, 0.028, segments=8, center=(-0.105, 0.0, 0.42), rot_euler=(0, math.pi * 0.5, 0), mat_idx=1)
    lib.bm_add_torus(bm, 0.026, 0.0055, major_seg=14, minor_seg=6, center=(-0.118, 0.0, 0.42), rot_euler=(0, math.pi * 0.5, 0), mat_idx=1)
    for sp in range(4):
        sa = sp * math.pi * 0.5
        lib.bm_add_box(bm, (0.006, 0.048, 0.006), center=(-0.118, 0.0, 0.42), rot_euler=(sa, 0, 0), mat_idx=1)

    # 5) Ornate Victorian crossbar with wrought-iron curved scroll brackets & finials
    lib.bm_add_box(bm, (0.32, 0.024, 0.026), center=(0, 0, 0.855), mat_idx=0)
    for side in (-1.0, 1.0):
        # Crossbar end finials
        lib.bm_add_uv_sphere(bm, 0.018, center=(side * 0.168, 0, 0.855), u_segments=10, v_segments=6, mat_idx=1)
        # Curved wrought-iron S-scroll bracket underneath crossbar
        scroll_pts = [
            (side * 0.036, 0, 0.72),
            (side * 0.068, 0, 0.755),
            (side * 0.088, 0, 0.805),
            (side * 0.125, 0, 0.835),
            (side * 0.145, 0, 0.850),
        ]
        lib.bm_add_swept_pipe(bm, scroll_pts, radius=0.0075, segments=8, mat_idx=0)
        # Small inner curl ring
        lib.bm_add_torus(bm, 0.020, 0.0055, major_seg=12, minor_seg=6, center=(side * 0.072, 0, 0.805), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=0)

    # 6) Hexagonal lantern housing: stepped brass base tray + 6 angled iron mullions + glowing amber core
    lib.bm_add_cylinder(bm, 0.055, 0.095, 0.045, segments=6, center=(0, 0, 0.895), mat_idx=1)
    # Glowing faceted amber glass inner core (slightly recessed inside frame mullions)
    lib.bm_add_cylinder(bm, 0.068, 0.092, 0.175, segments=6, center=(0, 0, 1.005), mat_idx=3)
    # 6 angled corner mullions + top/bottom beveled hexagonal rings
    for i in range(6):
        ang = (i / 6.0) * math.tau
        p0 = Vector((math.cos(ang) * 0.078, math.sin(ang) * 0.078, 0.915))
        p1 = Vector((math.cos(ang) * 0.105, math.sin(ang) * 0.105, 1.095))
        lib.bm_add_swept_pipe(bm, [p0, p1], radius=0.008, segments=6, mat_idx=0)
    lib.bm_add_cylinder(bm, 0.112, 0.116, 0.022, segments=6, center=(0, 0, 1.098), mat_idx=1)
    lib.bm_add_rivet_ring(bm, 0.104, 1.098, count=6, rivet_r=0.007, mat_idx=1)

    # 7) Stepped copper/iron pagoda roof cap + vented chimney + spire finial
    lib.bm_add_cylinder(bm, 0.125, 0.062, 0.075, segments=6, center=(0, 0, 1.145), mat_idx=2)
    lib.bm_add_cylinder(bm, 0.058, 0.042, 0.035, segments=6, center=(0, 0, 1.195), mat_idx=0)
    lib.bm_add_cylinder(bm, 0.048, 0.012, 0.048, segments=6, center=(0, 0, 1.232), mat_idx=1)
    lib.bm_add_uv_sphere(bm, 0.016, center=(0, 0, 1.258), u_segments=10, v_segments=6, mat_idx=1)

    obj = lib.create_mesh_object("Prop_GasLantern", bm)
    _assign_materials(obj, mat_list)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.004, segments=2, angle_limit_deg=35.0)
    return [obj]


# ==============================================================================
# 2. PROP: RUSTED GEAR (Half-buried 16-tooth Steampunk Spur Gear + Moss Mound)
# ==============================================================================

def build_prop_rusted_gear(mats: dict, bush_leaf_mat: bpy.types.Material) -> list:
    # Material indices: 0=rusted_iron, 1=iron, 2=brass, 3=earth, 4=stone
    mat_list = [mats["rusted_iron"], mats["iron"], mats["brass"], mats["earth"], mats["stone"]]

    bm = bmesh.new()
    rng = random.Random(42)

    # 1) Sculpted organic mossy dirt & pebble mound at base (Z = -0.02..0.15)
    mound_verts = lib.bm_add_uv_sphere(bm, 0.34, center=(0.0, 0.0, 0.03), scale_xyz=(1.22, 0.72, 0.34), u_segments=18, v_segments=10, mat_idx=3)
    for v in mound_verts:
        if v.co.z < -0.015:
            v.co.z = -0.015
        else:
            bump = 0.022 * math.sin(v.co.x * 14.0) * math.cos(v.co.y * 12.0)
            v.co.z += bump * max(0.0, v.co.z / 0.12)

    # Scattered beveled pebbles around mound perimeter
    for i in range(9):
        ang = (i / 9.0) * math.tau + rng.uniform(-0.2, 0.2)
        dist = rng.uniform(0.24, 0.39)
        px = math.cos(ang) * dist
        py = math.sin(ang) * dist * 0.62
        pr = rng.uniform(0.026, 0.052)
        lib.bm_add_uv_sphere(bm, pr, center=(px, py, pr * 0.45), scale_xyz=(1.25, 0.9, 0.65), u_segments=8, v_segments=6, mat_idx=4)

    # 2) Massive beveled 16-tooth Steampunk spur gear, tilted slightly and half-buried in mound!
    gear_center = Vector((0.0, 0.0, 0.27))
    gear_rot = mathutils.Euler((math.radians(90.0), math.radians(8.0), math.radians(-10.0)), "XYZ").to_matrix().to_4x4()
    gear_xform = Matrix.Translation(gear_center) @ gear_rot

    outer_r = 0.345
    inner_r = 0.250
    thick = 0.115
    teeth = 16

    # Outer rim ring (extruded annular ring built from 32 quads so bevels catch cleanly)
    ring_segs = teeth * 2
    front_out, front_in, back_out, back_in = [], [], [], []
    for i in range(ring_segs):
        ang = (i / ring_segs) * math.tau
        ca, sa = math.cos(ang), math.sin(ang)
        front_out.append(bm.verts.new(gear_xform @ Vector((ca * outer_r, sa * outer_r, thick * 0.5))))
        front_in.append(bm.verts.new(gear_xform @ Vector((ca * inner_r, sa * inner_r, thick * 0.5))))
        back_out.append(bm.verts.new(gear_xform @ Vector((ca * outer_r, sa * outer_r, -thick * 0.5))))
        back_in.append(bm.verts.new(gear_xform @ Vector((ca * inner_r, sa * inner_r, -thick * 0.5))))

    for i in range(ring_segs):
        i1 = (i + 1) % ring_segs
        for quad in (
            (front_in[i], front_out[i], front_out[i1], front_in[i1]),
            (back_out[i], back_in[i], back_in[i1], back_out[i1]),
            (front_out[i], back_out[i], back_out[i1], front_out[i1]),
            (back_in[i], front_in[i], front_in[i1], back_in[i1]),
        ):
            f = bm.faces.new(quad)
            f.material_index = 0
            f.smooth = True

    # Secondary stepped brass inner flange rings + rivet arrays on both faces
    for side in (-1.0, 1.0):
        z_off = side * (thick * 0.5 + 0.012)
        m_ring = gear_xform @ Matrix.Translation((0, 0, z_off))
        # Build brass collar ring
        bm_tmp = bmesh.new()
        lib.bm_add_torus(bm_tmp, 0.298, 0.015, major_seg=24, minor_seg=8, mat_idx=2)
        for v in bm_tmp.verts:
            v.co = m_ring @ v.co
        # Copy into main bm via transform helper (simpler: place directly using gear_xform)
        bm_tmp.free()

        # Rivet circle along rim face
        for ri in range(16):
            rang = (ri / 16.0) * math.tau
            rp = gear_xform @ Vector((math.cos(rang) * 0.296, math.sin(rang) * 0.296, side * (thick * 0.5 + 0.008)))
            lib.bm_add_uv_sphere(bm, 0.013, center=tuple(rp), u_segments=8, v_segments=5, mat_idx=2)

    # 16 beveled trapezoidal gear teeth radiating from outer_r
    for ti in range(teeth):
        ang = (ti / teeth) * math.tau
        t_mat = gear_xform @ Matrix.Rotation(ang, 4, "Z")
        # Tapered involute tooth block
        tooth_pts = [
            Vector((outer_r - 0.012, -0.044, -thick * 0.48)),
            Vector((outer_r - 0.012,  0.044, -thick * 0.48)),
            Vector((outer_r + 0.068,  0.028, -thick * 0.44)),
            Vector((outer_r + 0.068, -0.028, -thick * 0.44)),
            Vector((outer_r - 0.012, -0.044,  thick * 0.48)),
            Vector((outer_r - 0.012,  0.044,  thick * 0.48)),
            Vector((outer_r + 0.068,  0.028,  thick * 0.44)),
            Vector((outer_r + 0.068, -0.028,  thick * 0.44)),
        ]
        tv = [bm.verts.new(t_mat @ p) for p in tooth_pts]
        t_faces = [
            (0, 1, 2, 3), (7, 6, 5, 4),
            (0, 4, 5, 1), (1, 5, 6, 2),
            (2, 6, 7, 3), (3, 7, 4, 0),
        ]
        for idxs in t_faces:
            f = bm.faces.new([tv[k] for k in idxs])
            f.material_index = 0 if (ti % 3 != 0) else 1
            f.smooth = True

    # 5 heavy tapered spokes + central riveted axle hub
    for si in range(5):
        ang = (si / 5.0) * math.tau + 0.2
        p_mid = gear_xform @ Vector((math.cos(ang) * 0.165, math.sin(ang) * 0.165, 0.0))
        spoke_rot = (gear_xform @ Matrix.Rotation(ang, 4, "Z")).to_euler("XYZ")
        lib.bm_add_box(bm, (0.19, 0.056, thick * 0.68), center=tuple(p_mid), rot_euler=spoke_rot, mat_idx=1)
        # Reinforcing rib along spoke center
        lib.bm_add_box(bm, (0.17, 0.024, thick * 0.88), center=tuple(p_mid), rot_euler=spoke_rot, mat_idx=2)

    # Central hub + axle bore collar + 6 bolts
    hub_euler = gear_xform.to_euler("XYZ")
    lib.bm_add_cylinder(bm, 0.115, 0.115, thick * 1.25, segments=16, center=tuple(gear_center), rot_euler=hub_euler, mat_idx=1)
    lib.bm_add_cylinder(bm, 0.062, 0.062, thick * 1.48, segments=12, center=tuple(gear_center), rot_euler=hub_euler, mat_idx=2)
    for side in (-1.0, 1.0):
        for bi in range(6):
            bang = (bi / 6.0) * math.tau
            bp = gear_xform @ Vector((math.cos(bang) * 0.088, math.sin(bang) * 0.088, side * (thick * 0.65)))
            lib.bm_add_uv_sphere(bm, 0.011, center=tuple(bp), u_segments=6, v_segments=4, mat_idx=2)

    obj_solid = lib.create_mesh_object("Prop_RustedGear", bm)
    _assign_materials(obj_solid, mat_list)
    lib.apply_bevel_and_weighted_normals(obj_solid, bevel_width=0.005, segments=2, angle_limit_deg=34.0)

    # 3) Small organic moss/leaf tufts growing around the base & gear rim!
    bm_fol = bmesh.new()
    uv_l = bm_fol.loops.layers.uv.new("UVMap")
    vc_l = bm_fol.loops.layers.color.new("Col")
    for i in range(14):
        ang = rng.uniform(0, math.tau)
        dist = rng.uniform(0.18, 0.34)
        pos = Vector((math.cos(ang) * dist, math.sin(ang) * dist * 0.58, rng.uniform(0.05, 0.13)))
        ndir = Vector((math.cos(ang) * 0.7, math.sin(ang) * 0.7, 0.65))
        tint = (rng.uniform(0.65, 0.92), rng.uniform(0.76, 1.0), rng.uniform(0.60, 0.82))
        _add_curved_leaf_card(bm_fol, uv_l, vc_l, pos, ndir, rng.uniform(0.15, 0.24), rng.uniform(-0.5, 0.5), 0.25, tint)
    # A couple moss sprigs clinging to the upper gear teeth
    for p in (Vector((-0.26, 0.04, 0.44)), Vector((0.20, -0.05, 0.52))):
        _add_curved_leaf_card(bm_fol, uv_l, vc_l, p, Vector((0, -0.5, 0.85)), 0.17, 0.2, 0.22, (0.72, 0.90, 0.64))

    obj_fol = lib.create_mesh_object("Prop_RustedGear_Moss", bm_fol, material=bush_leaf_mat)
    return [obj_solid, obj_fol]


# ==============================================================================
# 3. PROP: STEAM VALVE (Flanged Pipe Assembly + Brass Handwheel + Pressure Gauge)
# ==============================================================================

def build_prop_steam_valve(mats: dict) -> list:
    # Material indices: 0=iron, 1=brass, 2=copper, 3=gauge_face, 4=steel_blue
    mat_list = [mats["iron"], mats["brass"], mats["copper"], mats["gauge_face"], mats["steel_blue"]]

    bm = bmesh.new()
    # 1) Stepped bolted square cast-iron baseplate (Sockel + bevel flange + 8 corner hex bolts)
    lib.bm_add_box(bm, (0.34, 0.30, 0.042), center=(-0.09, 0.0, 0.021), mat_idx=0)
    lib.bm_add_box(bm, (0.28, 0.24, 0.026), center=(-0.09, 0.0, 0.055), mat_idx=4)
    for sx in (-0.135, 0.135):
        for sy in (-0.115, 0.115):
            lib.bm_add_cylinder(bm, 0.015, 0.014, 0.022, segments=6, center=(-0.09 + sx, sy, 0.050), mat_idx=1)
    # Extra mid-edge rivets on baseplate
    for sx in (-0.135, 0.135):
        lib.bm_add_cylinder(bm, 0.012, 0.011, 0.018, segments=6, center=(-0.09 + sx, 0.0, 0.048), mat_idx=1)

    # 2) Heavy cast-iron main steam pipe rising from baseplate -> 90° bend -> horizontal valve run -> end flange
    main_pipe = [
        (-0.09, 0.0, 0.065),
        (-0.09, 0.0, 0.24),
        (-0.08, 0.0, 0.33),
        (-0.03, 0.0, 0.39),
        (0.06,  0.0, 0.405),
        (0.18,  0.0, 0.405),
        (0.28,  0.0, 0.405),
    ]
    lib.bm_add_swept_pipe(bm, main_pipe, radius=0.058, segments=16, mat_idx=4, flange_indices=(0, 1, 4, 6), flange_mat_idx=1)

    # 3) Heavy central valve bonnet housing + top vertical relief chimney with brass crown cap
    lib.bm_add_cylinder(bm, 0.072, 0.068, 0.145, segments=14, center=(0.09, 0.0, 0.415), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=0)
    lib.bm_add_cylinder(bm, 0.044, 0.036, 0.18, segments=12, center=(0.09, 0.0, 0.56), mat_idx=0)
    lib.bm_add_torus(bm, 0.046, 0.011, major_seg=16, minor_seg=8, center=(0.09, 0.0, 0.53), mat_idx=1)
    lib.bm_add_cylinder(bm, 0.044, 0.028, 0.045, segments=12, center=(0.09, 0.0, 0.67), mat_idx=1)
    lib.bm_add_uv_sphere(bm, 0.024, center=(0.09, 0.0, 0.70), u_segments=10, v_segments=6, mat_idx=1)

    # 4) Front spoked brass handwheel (prominent steampunk silhouette!)
    lib.bm_add_cylinder(bm, 0.020, 0.020, 0.11, segments=10, center=(0.09, -0.10, 0.405), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=1)
    lib.bm_add_torus(bm, 0.092, 0.014, major_seg=22, minor_seg=8, center=(0.09, -0.155, 0.405), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=1)
    for sp in range(5):
        ang = (sp / 5.0) * math.tau
        lib.bm_add_box(bm, (0.014, 0.014, 0.172), center=(0.09, -0.155, 0.405), rot_euler=(0, ang, 0), mat_idx=1)
    lib.bm_add_cylinder(bm, 0.024, 0.020, 0.028, segments=6, center=(0.09, -0.165, 0.405), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=2)

    # 5) Secondary side copper bypass pipe loop with flanged collars
    bypass_pipe = [
        (-0.145, 0.0, 0.16),
        (-0.225, 0.0, 0.16),
        (-0.235, 0.0, 0.34),
        (-0.175, 0.0, 0.38),
        (-0.085, 0.0, 0.38),
    ]
    lib.bm_add_swept_pipe(bm, bypass_pipe, radius=0.018, segments=10, mat_idx=2, flange_indices=(1, 3), flange_mat_idx=1)

    # Lower right copper return pipe with mini valve
    return_pipe = [
        (0.09, 0.0, 0.35),
        (0.09, 0.0, 0.21),
        (0.24, 0.0, 0.21),
        (0.26, 0.0, 0.25),
    ]
    lib.bm_add_swept_pipe(bm, return_pipe, radius=0.018, segments=10, mat_idx=2, flange_indices=(1, 3), flange_mat_idx=1)

    # 6) Brass dial pressure gauge mounted on angled stem above pipe elbow
    lib.bm_add_cylinder(bm, 0.012, 0.012, 0.08, segments=8, center=(-0.05, -0.02, 0.47), rot_euler=(0.18, -0.25, 0), mat_idx=1)
    # Gauge brass bezel + white dial face + needle
    lib.bm_add_cylinder(bm, 0.056, 0.056, 0.032, segments=18, center=(-0.068, -0.032, 0.535), rot_euler=(math.pi * 0.46, 0, -0.22), mat_idx=1)
    lib.bm_add_cylinder(bm, 0.044, 0.044, 0.036, segments=18, center=(-0.068, -0.034, 0.535), rot_euler=(math.pi * 0.46, 0, -0.22), mat_idx=3)
    lib.bm_add_box(bm, (0.006, 0.008, 0.034), center=(-0.062, -0.054, 0.542), rot_euler=(0, 0.55, 0), mat_idx=0)

    obj = lib.create_mesh_object("Prop_SteamValve", bm)
    _assign_materials(obj, mat_list)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.004, segments=2, angle_limit_deg=34.0)
    return [obj]


# ==============================================================================
# 4. PROP: CRATE STACK (3 Framed Plank Crates + Diagonal Braces + Riveted Iron Brackets)
# ==============================================================================

def _add_steampunk_crate(bm: bmesh.types.BMesh, size: float, center, rot_z: float, m_wood=0, m_dark=1, m_iron=2, m_brass=3):
    """Build a multi-layered crate: recessed plank core + mitered frame rails + diagonal brace + 8 riveted L-brackets."""
    xf = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, "Z")
    half = size * 0.5
    recess = size * 0.88
    rail = size * 0.115
    rail_d = size * 0.065

    def add_local_box(sz, loc, rot=(0, 0, 0), midx=m_wood):
        m = xf @ Matrix.Translation(loc) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*sz, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        verts = set(ret["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = midx
                f.smooth = True

    # Core box (slightly recessed so perimeter frames & planks pop with real 3D relief!)
    add_local_box((recess, recess, recess), (0, 0, 0), midx=m_dark)

    # Individual recessed horizontal planks on all 4 vertical sides + top
    plank_n = 4
    plank_h = (recess - 0.015) / plank_n
    for face_rot_z in (0.0, math.pi * 0.5, math.pi, -math.pi * 0.5):
        rm = Matrix.Rotation(face_rot_z, 4, "Z")
        for pi in range(plank_n):
            pz = -recess * 0.5 + (pi + 0.5) * plank_h
            p_loc = rm @ Vector((0, -recess * 0.5 - 0.005, pz))
            add_local_box((recess * 0.96, 0.014, plank_h * 0.86), tuple(p_loc), (0, 0, face_rot_z), midx=m_wood if pi % 2 == 0 else m_dark)

        # Diagonal cross-brace slat across each face!
        diag_loc = rm @ Vector((0, -half + rail_d * 0.45, 0))
        add_local_box((size * 0.92, rail_d * 0.72, rail * 0.72), tuple(diag_loc), (0, math.radians(45.0), face_rot_z), midx=m_wood)

    # Top lid planks
    for pi in range(plank_n):
        py = -recess * 0.5 + (pi + 0.5) * plank_h
        add_local_box((recess * 0.96, plank_h * 0.86, 0.014), (0, py, recess * 0.5 + 0.005), midx=m_wood if pi % 2 == 0 else m_dark)

    # 12 outer perimeter frame beams along every edge of the crate
    edge_off = half - rail * 0.5
    for sy in (-edge_off, edge_off):
        for sz in (-edge_off, edge_off):
            add_local_box((size, rail, rail), (0, sy, sz), midx=m_wood)
    for sx in (-edge_off, edge_off):
        for sz in (-edge_off, edge_off):
            add_local_box((rail, size - rail * 1.4, rail), (sx, 0, sz), midx=m_wood)
    for sx in (-edge_off, edge_off):
        for sy in (-edge_off, edge_off):
            add_local_box((rail, rail, size - rail * 1.4), (sx, sy, 0), midx=m_wood)

    # 8 riveted cast-iron corner L-brackets + brass corner bolt heads!
    b_len = size * 0.24
    b_t = 0.014
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                cx = sx * (half + 0.004)
                cy = sy * (half + 0.004)
                cz = sz * (half + 0.004)
                # 3 orthogonal bracket straps wrapping the corner
                add_local_box((b_len, rail * 1.06, b_t), (cx - sx * b_len * 0.5, cy - sy * rail * 0.48, cz), midx=m_iron)
                add_local_box((rail * 1.06, b_len, b_t), (cx - sx * rail * 0.48, cy - sy * b_len * 0.5, cz), midx=m_iron)
                add_local_box((b_t, rail * 1.06, b_len), (cx, cy - sy * rail * 0.48, cz - sz * b_len * 0.5), midx=m_iron)
                add_local_box((rail * 1.06, b_t, b_len), (cx - sx * rail * 0.48, cy, cz - sz * b_len * 0.5), midx=m_iron)
                # Brass corner bolt studs
                for bx, by, bz in (
                    (cx, cy - sy * 0.04, cz - sz * 0.04),
                    (cx - sx * 0.04, cy, cz - sz * 0.04),
                    (cx - sx * 0.04, cy - sy * 0.04, cz),
                ):
                    wp = xf @ Vector((bx, by, bz))
                    lib.bm_add_uv_sphere(bm, 0.009, center=tuple(wp), u_segments=6, v_segments=4, mat_idx=m_brass)


def build_prop_crate_stack(mats: dict) -> list:
    # Material indices: 0=wood, 1=wood_dark, 2=iron, 3=brass
    mat_list = [mats["wood"], mats["wood_dark"], mats["iron"], mats["brass"]]

    bm = bmesh.new()
    # 2 bottom crates slightly angled for natural organic placement, 1 top crate stacked stably
    _add_steampunk_crate(bm, 0.35, (-0.19, 0.02, 0.175), math.radians(10.0))
    _add_steampunk_crate(bm, 0.34, (0.19, -0.03, 0.170), math.radians(-14.0))
    _add_steampunk_crate(bm, 0.32, (0.01, 0.01, 0.505), math.radians(6.0))

    obj = lib.create_mesh_object("Prop_CrateStack", bm)
    _assign_materials(obj, mat_list)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.0035, segments=2, angle_limit_deg=34.0)
    return [obj]


# ==============================================================================
# 5. PROP: MOSS BUSH (Organic Roots + Buried Brass Pipe + Layered Alpha-Card Foliage)
# ==============================================================================

def build_prop_moss_bush(mats: dict, bush_leaf_mat: bpy.types.Material) -> list:
    # Solid ground/root/scrap base: 0=earth, 1=bark, 2=copper, 3=brass, 4=stone
    mat_list = [mats["earth"], mats["bark"], mats["copper"], mats["brass"], mats["stone"]]
    rng = random.Random(77)

    bm = bmesh.new()
    # 1) Organic low mossy humus mound (tucked cleanly inside bush foliage skirt)
    mound_verts = lib.bm_add_uv_sphere(bm, 0.23, center=(0, 0, 0.02), scale_xyz=(1.12, 1.00, 0.30), u_segments=14, v_segments=8, mat_idx=0)
    for v in mound_verts:
        if v.co.z < -0.015:
            v.co.z = -0.015
        else:
            v.co.z += 0.02 * math.sin(v.co.x * 16.0 + v.co.y * 12.0) * max(0.0, v.co.z / 0.10)

    # 2) Gnarled woody roots & inner branching twigs (curving out of mound into soil)
    for ri in range(7):
        ang = (ri / 7.0) * math.tau + rng.uniform(-0.25, 0.25)
        ca, sa = math.cos(ang), math.sin(ang)
        root_pts = [
            (ca * 0.05, sa * 0.05, 0.14),
            (ca * 0.16, sa * 0.16, 0.09),
            (ca * 0.27, sa * 0.27, 0.045),
            (ca * 0.37, sa * 0.37, 0.005),
        ]
        lib.bm_add_swept_pipe(bm, root_pts, radius=rng.uniform(0.015, 0.022), segments=7, mat_idx=1)

    # Inner upward woody stems supporting the foliage clusters
    for bi in range(6):
        ang = (bi / 6.0) * math.tau + rng.uniform(-0.3, 0.3)
        ca, sa = math.cos(ang), math.sin(ang)
        stem_pts = [
            (0.0, 0.0, 0.06),
            (ca * 0.09, sa * 0.09, 0.19),
            (ca * 0.19, sa * 0.19, 0.32),
        ]
        lib.bm_add_swept_pipe(bm, stem_pts, radius=0.014, segments=6, mat_idx=1)

    # 3) Half-buried weathered copper/brass pipe scrap peeking out (Steampunk detail from deko-props.png!)
    scrap_pts = [
        (0.06, -0.08, 0.06),
        (0.18, -0.15, 0.095),
        (0.27, -0.20, 0.115),
    ]
    lib.bm_add_swept_pipe(bm, scrap_pts, radius=0.024, segments=10, mat_idx=2, flange_indices=(2,), flange_mat_idx=3)

    # Scattered small mossy stones around bush edge
    for i in range(6):
        ang = (i / 6.0) * math.tau + 0.4
        dist = rng.uniform(0.28, 0.39)
        pr = rng.uniform(0.024, 0.044)
        lib.bm_add_uv_sphere(bm, pr, center=(math.cos(ang) * dist, math.sin(ang) * dist, pr * 0.4), scale_xyz=(1.2, 0.9, 0.65), u_segments=7, v_segments=5, mat_idx=4)

    obj_base = lib.create_mesh_object("Prop_MossBush_Base", bm)
    _assign_materials(obj_base, mat_list)
    lib.apply_bevel_and_weighted_normals(obj_base, bevel_width=0.003, segments=2, angle_limit_deg=38.0)

    # 4) Layered curved Alpha-Card foliage clusters (dark cool core -> warm sunlit outer leaves!)
    bm_fol = bmesh.new()
    uv_l = bm_fol.loops.layers.uv.new("UVMap")
    vc_l = bm_fol.loops.layers.color.new("Col")

    # Inner shadow core cards (darker forest green)
    for i in range(18):
        ang = (i / 18.0) * math.tau + rng.uniform(-0.2, 0.2)
        elev = rng.uniform(0.18, 0.85)
        r = rng.uniform(0.06, 0.18)
        pos = Vector((math.cos(ang) * r, math.sin(ang) * r, 0.12 + elev * 0.22))
        ndir = Vector((math.cos(ang) * 0.75, math.sin(ang) * 0.75, 0.45 + elev * 0.5))
        tint = (rng.uniform(0.42, 0.56), rng.uniform(0.50, 0.64), rng.uniform(0.42, 0.56))
        _add_curved_leaf_card(bm_fol, uv_l, vc_l, pos, ndir, rng.uniform(0.24, 0.34), rng.uniform(-0.8, 0.8), 0.28, tint)

    # Outer sunlit canopy cards (layered outward & upward with organic silhouette)
    outer_n = max(24, BUSH_LEAF_CARD_COUNT - 18)
    for i in range(outer_n):
        # Golden angle distribution for lush non-repeating volume
        phi = i * 2.3999632
        t = (i + 0.5) / outer_n
        z_norm = 1.0 - t * 0.88  # top down to skirt
        ring_r = math.sqrt(max(0.02, 1.0 - z_norm * z_norm))
        rad_xy = (0.14 + 0.25 * ring_r) * rng.uniform(0.86, 1.14)
        pz = 0.06 + z_norm * 0.34 + rng.uniform(-0.03, 0.03)
        px = math.cos(phi) * rad_xy
        py = math.sin(phi) * rad_xy * 0.92
        pos = Vector((px, py, pz))
        ndir = Vector((px, py, max(0.14, z_norm * 0.65))).normalized()
        # Darker cool base, brighter warm golden-green top/outer tips
        warmth = max(0.0, min(1.0, z_norm * 0.8 + 0.2))
        tint = (
            0.55 + 0.46 * warmth + rng.uniform(-0.06, 0.06),
            0.66 + 0.36 * warmth + rng.uniform(-0.06, 0.06),
            0.48 + 0.22 * warmth + rng.uniform(-0.05, 0.05),
        )
        size = rng.uniform(0.22, 0.34) * (0.90 + 0.20 * (1.0 - z_norm))
        _add_curved_leaf_card(bm_fol, uv_l, vc_l, pos, ndir, size, rng.uniform(-0.9, 0.9), 0.26, tint)

    obj_fol = lib.create_mesh_object("Prop_MossBush_Foliage", bm_fol, material=bush_leaf_mat)
    return [obj_base, obj_fol]


# ==============================================================================
# 6. PROP: PRESSURE TANK (Riveted Boiler Drum + 4 Legs + Brass Bands + Copper Manifold)
# ==============================================================================

def build_prop_pressure_tank(mats: dict) -> list:
    # Material indices: 0=steel_blue, 1=iron, 2=brass, 3=copper, 4=gauge_face
    mat_list = [mats["steel_blue"], mats["iron"], mats["brass"], mats["copper"], mats["gauge_face"]]

    bm = bmesh.new()
    tank_r = 0.175

    # 1) 4 Sturdy beveled cast-iron legs with bolted foot pads (grounded at Z = 0.0)
    for i in range(4):
        ang = (i / 4.0) * math.tau + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        # Foot pad
        lib.bm_add_box(bm, (0.072, 0.072, 0.024), center=(ca * 0.165, sa * 0.165, 0.012), rot_euler=(0, 0, ang), mat_idx=1)
        # Foot bolt
        lib.bm_add_cylinder(bm, 0.010, 0.009, 0.016, segments=6, center=(ca * 0.185, sa * 0.185, 0.028), mat_idx=2)
        # Angled leg strut + reinforcing gusset
        lib.bm_add_box(bm, (0.052, 0.044, 0.165), center=(ca * 0.150, sa * 0.150, 0.095), rot_euler=(0, 0, ang), mat_idx=1)

    # 2) Main cylindrical riveted boiler drum + domed top & bottom end-caps
    lib.bm_add_cylinder(bm, tank_r, tank_r, 0.44, segments=22, center=(0, 0, 0.38), mat_idx=0)
    # Domed bottom & top caps
    lib.bm_add_uv_sphere(bm, tank_r * 0.995, center=(0, 0, 0.165), scale_xyz=(1.0, 1.0, 0.42), u_segments=22, v_segments=10, mat_idx=0)
    lib.bm_add_uv_sphere(bm, tank_r * 0.995, center=(0, 0, 0.595), scale_xyz=(1.0, 1.0, 0.52), u_segments=22, v_segments=10, mat_idx=0)

    # 3) Heavy riveted horizontal brass & iron reinforcing strapping bands
    for zb, midx in ((0.18, 2), (0.37, 1), (0.58, 2)):
        lib.bm_add_cylinder(bm, tank_r + 0.011, tank_r + 0.011, 0.036, segments=22, center=(0, 0, zb), mat_idx=midx)
        lib.bm_add_rivet_ring(bm, tank_r + 0.014, zb, count=14, rivet_r=0.0085, axis="RADIAL_Z", mat_idx=2 if midx == 1 else 1)

    # Vertical seam plate + vertical rivet row on front-side
    lib.bm_add_box(bm, (0.032, 0.016, 0.41), center=(0.0, tank_r + 0.004, 0.38), mat_idx=1)
    lib.bm_add_rivet_line(bm, Vector((0, tank_r + 0.012, 0.22)), Vector((0, tank_r + 0.012, 0.54)), count=6, rivet_r=0.0075, mat_idx=2)

    # 4) Front bolted oval inspection hatch (lower front)
    lib.bm_add_cylinder(bm, 0.068, 0.062, 0.028, segments=14, center=(0.02, -tank_r - 0.006, 0.275), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=1)
    lib.bm_add_rivet_ring(bm, 0.050, -tank_r - 0.020, count=8, rivet_r=0.007, axis="Y", center=(0.02, 0, 0.275), mat_idx=2)

    # 5) Brass pressure gauge mounted on front upper drum
    lib.bm_add_cylinder(bm, 0.014, 0.014, 0.036, segments=10, center=(-0.03, -tank_r - 0.014, 0.455), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=2)
    lib.bm_add_cylinder(bm, 0.052, 0.052, 0.028, segments=18, center=(-0.03, -tank_r - 0.036, 0.455), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=2)
    lib.bm_add_cylinder(bm, 0.041, 0.041, 0.032, segments=18, center=(-0.03, -tank_r - 0.037, 0.455), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=4)
    lib.bm_add_box(bm, (0.006, 0.008, 0.032), center=(-0.024, -tank_r - 0.055, 0.462), rot_euler=(0, 0.5, 0), mat_idx=1)

    # 6) Side copper manifold pipe with flanged elbows & miniature brass valve wheel (matches deko-props.png!)
    manifold = [
        (-tank_r + 0.01, -0.02, 0.52),
        (-tank_r - 0.075, -0.02, 0.52),
        (-tank_r - 0.082, -0.02, 0.68),
        (-0.07, -0.02, 0.72),
        (-0.05, -0.02, 0.64),
    ]
    lib.bm_add_swept_pipe(bm, manifold, radius=0.018, segments=10, mat_idx=3, flange_indices=(1, 3), flange_mat_idx=2)
    # Lower side copper pipe into tank bottom
    low_pipe = [
        (-tank_r + 0.01, -0.02, 0.25),
        (-tank_r - 0.068, -0.02, 0.25),
        (-tank_r - 0.068, -0.02, 0.42),
        (-tank_r + 0.01, -0.02, 0.42),
    ]
    lib.bm_add_swept_pipe(bm, low_pipe, radius=0.014, segments=10, mat_idx=3, flange_indices=(1, 2), flange_mat_idx=2)
    # Mini valve wheel on side manifold
    lib.bm_add_torus(bm, 0.034, 0.007, major_seg=14, minor_seg=6, center=(-tank_r - 0.095, -0.02, 0.34), rot_euler=(0, math.pi * 0.5, 0), mat_idx=2)
    for sp in range(4):
        lib.bm_add_box(bm, (0.007, 0.062, 0.007), center=(-tank_r - 0.095, -0.02, 0.34), rot_euler=(sp * math.pi * 0.5, 0, 0), mat_idx=2)

    # 7) Top curved steam exhaust stack + brass relief cap
    exhaust = [
        (0.05, 0.0, 0.66),
        (0.06, 0.0, 0.755),
        (0.115, 0.0, 0.795),
    ]
    lib.bm_add_swept_pipe(bm, exhaust, radius=0.024, segments=12, mat_idx=1, flange_indices=(0, 2), flange_mat_idx=2)

    obj = lib.create_mesh_object("Prop_PressureTank", bm)
    _assign_materials(obj, mat_list)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.0038, segments=2, angle_limit_deg=34.0)
    return [obj]


# ==============================================================================
# MAIN BUILD, BAKE & EXPORT PIPELINE
# ==============================================================================

def main():
    os.makedirs(PROPS_OUT_DIR, exist_ok=True)
    os.makedirs(BAKE_TEX_DIR, exist_ok=True)

    # 1. Ensure procedural foliage alpha-card textures exist
    fol_paths = foliage_gen.generate_all_foliage_textures()

    # 2. Build clean scene + shared procedural materials
    lib.clear_scene()
    mats = build_shared_procedural_materials()
    bush_leaf_mat = lib.make_alpha_card_material(
        "Mat_PropBushFoliage",
        fol_paths["bush_albedo"],
        fol_paths["bush_normal"],
        roughness=0.72,
        use_vertex_color=True,
        alpha_clip=0.42,
    )

    prop_specs = [
        ("prop_gas_lantern", build_prop_gas_lantern(mats), True, -2.85),
        ("prop_rusted_gear", build_prop_rusted_gear(mats, bush_leaf_mat), False, -1.70),
        ("prop_steam_valve", build_prop_steam_valve(mats), True, -0.55),
        ("prop_crate_stack", build_prop_crate_stack(mats), False, 0.60),
        ("prop_moss_bush", build_prop_moss_bush(mats, bush_leaf_mat), False, 1.75),
        ("prop_pressure_tank", build_prop_pressure_tank(mats), True, 2.90),
    ]

    for slug, objs, has_emission, gallery_x in prop_specs:
        # Bake solid hard-surface mesh (always objs[0]) at origin (0, 0, 0)
        solid_obj = objs[0]
        print(f"[Props] Baking PBR maps for {slug} ({len(solid_obj.data.vertices)} verts, {len(solid_obj.data.polygons)} polys)...")
        lib.bake_object_to_pbr_material(
            solid_obj,
            tex_prefix=slug,
            out_dir=BAKE_TEX_DIR,
            resolution=BAKE_RESOLUTION,
            samples=BAKE_SAMPLES,
            bake_emission=has_emission,
            unwrap=True,
            island_margin=0.020,
            ao_bake_distance=0.35,
        )

        # Export all objects belonging to this prop centered at origin -> GLB
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.location = (0.0, 0.0, 0.0)
            o.select_set(True)
        bpy.context.view_layer.objects.active = solid_obj
        glb_path = os.path.join(PROPS_OUT_DIR, f"{slug}.glb")
        lib.export_glb_clean(glb_path, selected_only=True)
        print(f"[Props] Exported {glb_path} ({os.path.getsize(glb_path) // 1024} KB)")

        # Offset nicely in gallery row for the saved .blend showcase
        for o in objs:
            o.location = (gallery_x, 0.0, 0.0)

    # Save reproducible .blend with all packed textures
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT_PATH)
    print(f"[Props] Saved showcase blend: {BLEND_OUT_PATH}")


if __name__ == "__main__":
    main()
