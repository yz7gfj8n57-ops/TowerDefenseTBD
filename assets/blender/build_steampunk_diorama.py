"""Reproducible Blender 5.3 Generator & Cycles PBR Baker for the Steampunk 2.5D Diorama Board.
Produces:
  - assets/blender/steampunk_diorama.blend
  - assets/models/steampunk_board.glb
  - assets/textures_3d/playfield_ao.png  (fresh Cycles-baked AO matching new architecture & props)

Key design features:
  1. Single continuous welded terrain mesh (`TurfDeck`) flowing seamlessly from the playable
     arena into stepped embankments and rolling valley hills (ZERO floating board, ZERO cracks).
  2. Vertex colors on `TurfDeck` encode road-shoulder gravel (R), wall/terrace humus earth (G),
     hillside rock-slope blend (B), and macro AO (A) for `shaders/terrain_ground.gdshader`.
  3. Exact alignment with `BoardProjection` (`EnemyPath` 8 control points, `ROAD_Y=0.008`,
     `TURF_Y=0.032`, `TERRACE_Y=0.098`, `TERRACE_RECTS_XZ`).
  4. Multi-layered beveled Steampunk architecture (Sockel + Hauptkoerper + Zierkranz, rivets,
     pipe flanges, brackets, grates, gatehouses, distant boilerhouses) baked with Cycles PBR
     (Albedo + ORM [R=AO, G=Roughness, B=Metallic] + Normal + Emission).
  5. Organic branched trees (Skin + Subsurf + flared roots) & bushes with curved Alpha-Card
     leaf clusters (dark interior -> sunlit warm exterior vertex colors), plus snapped meadow
     grass tufts, mossy pebbles, and flat flagstones.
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
import tree_generator as treegen


PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
MODELS_OUT_DIR = os.path.join(PROJECT_ROOT, "assets", "models")
TEX3D_OUT_DIR = os.path.join(PROJECT_ROOT, "assets", "textures_3d")
BAKE_TEX_DIR = os.path.join(SCRIPT_DIR, "baked_diorama")
BLEND_OUT_PATH = os.path.join(SCRIPT_DIR, "steampunk_diorama.blend")
GLB_OUT_PATH = os.path.join(MODELS_OUT_DIR, "steampunk_board.glb")

# ==============================================================================
# TWEAKABLE PARAMETERS (documented for quick artist iteration)
# ==============================================================================
BAKE_RES_ARCH = 1024       # Architecture PBR map resolution (1024 or 2048)
BAKE_SAMPLES = 16          # Cycles bake samples
PLAYFIELD_AO_RES = 1024    # Playfield contact AO map resolution
TREE_CARD_DENSITY = 1.05   # Leaf-card density multiplier for trees (0.7 .. 1.5)
GRASS_TUFT_COUNT = 175     # Meadow micro grass tuft clusters
PEBBLE_COUNT = 72          # Snapped mossy pebbles & flat flagstones (clustered near walls/terraces/hills)

# Exact BoardProjection constants (Blender XY = Godot (X, -Z), Blender Z = Godot Y)
PIXELS_PER_METER = 100.0
BOARD_CENTER_2D = (640.0, 360.0)
ROAD_Z = 0.008
TURF_Z = 0.032
TERRACE_Z = 0.098
PLAY_HALF_X = 6.70
PLAY_HALF_Y = 3.90

RAW_PATH_POINTS = [
    (-60.0, 66.0),
    (345.39307, 376.8725),
    (746.5188, 692.9262),
    (887.33954, 1470.1074),
    (1471.959, 1454.5638),
    (1689.5911, 744.7383),
    (2287.0125, 423.50336),
    (2875.8992, 1843.1544),
]
PATH_ORIGIN_2D = (-33.146217, 42.90015)
PATH_SCALE_2D = (0.44756302, 0.3499977)

# Raised scenic stone pads in Blender XY: (min_x, max_x, min_y, max_y)
# Exact mirror of BoardProjection.TERRACE_RECTS_XZ (where Blender Y = -Godot Z)
TERRACE_RECTS_BL = [
    (-1.575,  0.275,  1.640,  2.720),   # Top-center pad (Valve + Tank)
    (-5.855, -3.705, -3.005, -1.355),   # Bottom-left pad (Gear + Crates)
    ( 5.075,  6.425,  0.760,  2.480),   # Top-right pad (Gear + Crates)
]


# ==============================================================================
# EXACT ENEMY PATH CURVE & DISTANCE HELPERS
# ==============================================================================

def _to_blender_xy(pos_2d) -> Vector:
    return Vector((
        (pos_2d[0] - BOARD_CENTER_2D[0]) / PIXELS_PER_METER,
        -(pos_2d[1] - BOARD_CENTER_2D[1]) / PIXELS_PER_METER,
    ))


def get_enemy_path_control_xy() -> list:
    pts = []
    for rx, ry in RAW_PATH_POINTS:
        p2 = (rx * PATH_SCALE_2D[0] + PATH_ORIGIN_2D[0], ry * PATH_SCALE_2D[1] + PATH_ORIGIN_2D[1])
        pts.append(_to_blender_xy(p2))
    return pts


def build_smooth_road_polyline(lead_in: float = 4.2, lead_out: float = 4.2) -> list:
    """Build densely sampled smooth road centerline matching EnemyPath with gentle corner rounding."""
    ctrl = get_enemy_path_control_xy()
    # Extend start & end cleanly beyond the gates
    d_start = (ctrl[0] - ctrl[1]).normalized()
    d_end = (ctrl[-1] - ctrl[-2]).normalized()
    ext = [ctrl[0] + d_start * lead_in] + ctrl + [ctrl[-1] + d_end * lead_out]

    # Round sharp polyline corners with short quadratic fillet arcs (radius ~0.26m so it matches EnemyPath tightly!)
    dense = []
    fillet_r = 0.28
    for i in range(len(ext)):
        if i == 0 or i == len(ext) - 1:
            dense.append(ext[i])
            continue
        p_prev, p_cur, p_next = ext[i - 1], ext[i], ext[i + 1]
        v1 = p_prev - p_cur
        v2 = p_next - p_cur
        l1, l2 = v1.length, v2.length
        r = min(fillet_r, l1 * 0.35, l2 * 0.35)
        a = p_cur + v1.normalized() * r
        b = p_cur + v2.normalized() * r
        # Quadratic Bezier fillet from a -> p_cur -> b
        steps = 6
        for s in range(steps + 1):
            t = s / steps
            q = (1 - t) ** 2 * a + 2 * (1 - t) * t * p_cur + t ** 2 * b
            dense.append(q)

    # Resample at uniform ~0.16m spacing for crisp road & kerb geometry
    resampled = [dense[0]]
    accum = 0.0
    step = 0.16
    for i in range(len(dense) - 1):
        seg = dense[i + 1] - dense[i]
        seg_len = seg.length
        if seg_len < 1e-5:
            continue
        d = seg / seg_len
        pos = dense[i]
        rem = seg_len
        while accum + rem >= step:
            need = step - accum
            pos = pos + d * need
            resampled.append(pos.copy())
            rem -= need
            accum = 0.0
        accum += rem
    if (resampled[-1] - dense[-1]).length > 0.02:
        resampled.append(dense[-1])
    return resampled


def dist_point_to_polyline(p: Vector, poly: list) -> float:
    best_sq = 1e12
    for i in range(len(poly) - 1):
        a = poly[i]
        b = poly[i + 1]
        ab = b - a
        ab_sq = ab.length_squared
        if ab_sq < 1e-8:
            d_sq = (p - a).length_squared
        else:
            t = max(0.0, min(1.0, (p - a).dot(ab) / ab_sq))
            proj = a + ab * t
            d_sq = (p - proj).length_squared
        if d_sq < best_sq:
            best_sq = d_sq
    return math.sqrt(best_sq)


def dist_to_rect(x: float, y: float, rect) -> float:
    x0, x1, y0, y1 = rect
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return math.hypot(dx, dy)


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


# ==============================================================================
# CONTINUOUS UNIFIED TERRAIN HEIGHTFIELD (ZERO FLOATING BOARD!)
# ==============================================================================

ROAD_POLY = build_smooth_road_polyline()


def _fbm_2d(x: float, y: float) -> float:
    """Deterministic multi-octave trig height noise for smooth organic valley hills."""
    v = 0.0
    v += 0.55 * math.sin(x * 0.16 + 0.7) * math.cos(y * 0.14 - 0.5)
    v += 0.28 * math.sin((x * 0.27 - y * 0.21) + 1.9)
    v += 0.17 * math.cos((x * 0.45 + y * 0.39) - 0.8)
    return v


def terrain_height(x: float, y: float, include_road_trough: bool = True) -> float:
    """Continuous heightfield seamlessly uniting the flat playable arena with surrounding Steampunk valley hills."""
    # Distance outside the playable rectangle [-6.70..6.70] x [-3.90..3.90]
    dx = max(abs(x) - PLAY_HALF_X, 0.0)
    dy = max(abs(y) - PLAY_HALF_Y, 0.0)
    out_d = math.hypot(dx, dy)

    # Inside playfield: crisp flat TURF_Z with gentle trough right under cobblestone road
    h = TURF_Z
    if out_d > 0.0:
        # Smooth embankment transition right outside the retaining wall footprint
        embank = smoothstep(0.05, 0.95, out_d)
        # Southern foreground (y < -PLAY_HALF_Y): drops gently below camera line of sight (-0.30 .. -1.65)
        south_w = smoothstep(-PLAY_HALF_Y - 0.1, -PLAY_HALF_Y - 3.5, y)
        # Northern scenic hills (y > PLAY_HALF_Y): rise into rolling Steampunk valley ridges (+0.5 .. +5.4)
        north_d = max(0.0, y - (PLAY_HALF_Y + 0.45))
        north_hill = smoothstep(0.0, 14.0, north_d) * (3.6 + 1.8 * smoothstep(8.0, 26.0, north_d))
        # Western & Eastern framing slopes
        side_d = max(0.0, abs(x) - (PLAY_HALF_X + 0.55))
        side_hill = smoothstep(0.0, 12.0, side_d) * (2.2 + 1.3 * smoothstep(6.0, 22.0, side_d))
        # Suppress side hills slightly in southern foreground so camera view stays wide open
        side_hill *= (1.0 - 0.72 * south_w)

        # Gentle embankment dip right outside wall base so wall plinth reads firmly grounded
        moat_dip = -0.34 * smoothstep(0.05, 0.65, out_d) * (1.0 - smoothstep(1.2, 3.8, out_d))
        south_drop = -1.25 * smoothstep(0.0, 10.0, max(0.0, -PLAY_HALF_Y - y))

        undulation = _fbm_2d(x, y) * (0.45 + 1.15 * smoothstep(2.0, 16.0, out_d)) * embank
        h = TURF_Z + moat_dip + north_hill + side_hill + south_drop + undulation

        # Keep road exit/entry corridors outside gates smoothly graded near ROAD_Z
        rd = dist_point_to_polyline(Vector((x, y)), ROAD_POLY)
        corridor_flat = 1.0 - smoothstep(0.42, 1.85, rd)
        if corridor_flat > 0.001 and out_d < 4.5:
            fade_end = 1.0 - smoothstep(2.5, 4.5, out_d)
            h = h * (1.0 - corridor_flat * fade_end) + (ROAD_Z - 0.015) * (corridor_flat * fade_end)

    if include_road_trough:
        rd = dist_point_to_polyline(Vector((x, y)), ROAD_POLY)
        if rd < 0.34 and out_d < 3.6:
            trough = 1.0 - smoothstep(0.24, 0.34, rd)
            h = h * (1.0 - trough) + (ROAD_Z - 0.038) * trough

    return h


def build_unified_terrain(mat_turf: bpy.types.Material, col) -> bpy.types.Object:
    """Build ONE single welded continuous terrain mesh (`TurfDeck`) with Vertex Colors for smooth material blending."""
    def make_axis(inner_half, outer_neg, outer_pos, inner_step=0.22):
        # Dense grid across playable arena + immediate wall/embankment zone, smoothly coarsening outward
        vals = []
        # Negative outer zone
        cur = outer_neg
        neg_inner = -(inner_half + 1.8)
        while cur < neg_inner - 0.05:
            vals.append(cur)
            dist = abs(cur) - inner_half
            cur += max(inner_step * 1.4, min(2.2, 0.32 + dist * 0.14))
        # Dense playable + wall skirt zone
        n_inner = int(round((2.0 * (inner_half + 1.8)) / inner_step))
        for i in range(n_inner + 1):
            vals.append(neg_inner + (2.0 * (inner_half + 1.8)) * (i / n_inner))
        # Positive outer zone
        cur = inner_half + 1.8
        while cur < outer_pos - 0.05:
            dist = abs(cur) - inner_half
            cur += max(inner_step * 1.4, min(2.2, 0.32 + dist * 0.14))
            vals.append(min(cur, outer_pos))
        return vals

    xs = make_axis(PLAY_HALF_X, -36.0, 36.0, inner_step=0.24)
    ys = make_axis(PLAY_HALF_Y, -20.0, 36.0, inner_step=0.24)

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    vc_l = bm.loops.layers.color.new("Col")

    nx, ny = len(xs), len(ys)
    vgrid = [[None] * nx for _ in range(ny)]
    vdata = [[None] * nx for _ in range(ny)]

    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            z = terrain_height(x, y, include_road_trough=True)
            vgrid[iy][ix] = bm.verts.new((x, y, z))

            # Compute rich vertex-color blend weights:
            # R: road-shoulder gravel/stone-edge earth transition
            rd = dist_point_to_polyline(Vector((x, y)), ROAD_POLY)
            r_road = 1.0 - smoothstep(0.28, 0.82, rd)

            # G: terrace & perimeter wall humus/moss-earth transition
            td = min(dist_to_rect(x, y, rect) for rect in TERRACE_RECTS_BL)
            wall_d = abs(max(abs(x) - (PLAY_HALF_X + 0.18), abs(y) - (PLAY_HALF_Y + 0.16)))
            g_humus = max(1.0 - smoothstep(0.05, 0.62, td), 1.0 - smoothstep(0.05, 0.72, wall_d))

            # B: outer valley hillside rock/slope exposure
            dx_o = max(abs(x) - PLAY_HALF_X, 0.0)
            dy_o = max(abs(y) - PLAY_HALF_Y, 0.0)
            out_d = math.hypot(dx_o, dy_o)
            # Estimate local slope via finite difference
            hx = terrain_height(x + 0.35, y, False) - terrain_height(x - 0.35, y, False)
            hy = terrain_height(x, y + 0.35, False) - terrain_height(x, y - 0.35, False)
            slope = min(1.0, math.hypot(hx, hy) / 0.42)
            b_hill = smoothstep(0.4, 2.8, out_d) * (0.28 + 0.72 * slope)

            # A: macro ambient occlusion (subtle darkening in embankment dip & road edge)
            a_ao = 1.0 - 0.22 * g_humus - 0.14 * r_road

            vdata[iy][ix] = (
                max(0.0, min(1.0, r_road)),
                max(0.0, min(1.0, g_humus)),
                max(0.0, min(1.0, b_hill)),
                max(0.55, min(1.0, a_ao)),
            )

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            v00 = vgrid[iy][ix]
            v10 = vgrid[iy][ix + 1]
            v11 = vgrid[iy + 1][ix + 1]
            v01 = vgrid[iy + 1][ix]
            f = bm.faces.new((v00, v10, v11, v01))
            f.smooth = True
            coords = ((ix, iy), (ix + 1, iy), (ix + 1, iy + 1), (ix, iy + 1))
            for loop, (cx, cy) in zip(f.loops, coords):
                vx, vy = xs[cx], ys[cy]
                loop[uv_l].uv = (vx * 0.45, vy * 0.45)
                loop[vc_l] = vdata[cy][cx]

    # Add solid earth skirt walls dropping down to Z=-3.5 around outer boundary so there's never any underside gap
    skirt_z = -3.8
    border_loops = [
        [vgrid[0][ix] for ix in range(nx)],
        [vgrid[iy][nx - 1] for iy in range(ny)],
        [vgrid[ny - 1][ix] for ix in range(nx - 1, -1, -1)],
        [vgrid[iy][0] for iy in range(ny - 1, -1, -1)],
    ]
    for edge_vs in border_loops:
        bot_vs = [bm.verts.new((v.co.x, v.co.y, skirt_z)) for v in edge_vs]
        for i in range(len(edge_vs) - 1):
            f = bm.faces.new((edge_vs[i], bot_vs[i], bot_vs[i + 1], edge_vs[i + 1]))
            f.smooth = False
            for loop in f.loops:
                loop[uv_l].uv = (0.0, 0.0)
                loop[vc_l] = (0.0, 0.8, 0.9, 0.6)

    obj = lib.create_mesh_object("TurfDeck", bm, material=mat_turf, collection=col)
    return obj


# ==============================================================================
# STONE COBBLESTONE ROAD (`PathRoad`) & BEVELED KERBS (`PathKerbs`)
# ==============================================================================

def build_road_and_kerbs(mat_road: bpy.types.Material, arch_mats: dict, col):
    """Build cambered cobblestone road ribbon & beveled stone kerbs with brass grates/clamps."""
    poly = ROAD_POLY
    n = len(poly)
    road_half_w = 0.285  # 57 px total stone ribbon width

    # Compute smooth tangents & left normals
    lefts = []
    dists = [0.0]
    for i in range(n):
        if i == 0:
            t = (poly[1] - poly[0]).normalized()
        elif i == n - 1:
            t = (poly[-1] - poly[-2]).normalized()
        else:
            t = (poly[i + 1] - poly[i - 1]).normalized()
        lefts.append(Vector((-t.y, t.x)))
        if i > 0:
            dists.append(dists[-1] + (poly[i] - poly[i - 1]).length)

    # 1) PathRoad ribbon with 5-point cross-section (buried outer lip -> flat stone -> subtle 4mm camber)
    bm_road = bmesh.new()
    uv_r = bm_road.loops.layers.uv.new("UVMap")
    # Profile across width: (frac_half_w, z_offset, v_coord)
    profile = [
        (-1.08, -0.045, 0.0),
        (-1.00,  0.000, 0.04),
        ( 0.00,  0.005, 0.50),
        ( 1.00,  0.000, 0.96),
        ( 1.08, -0.045, 1.0),
    ]
    rows = []
    for i in range(n):
        p = poly[i]
        ln = lefts[i]
        row = []
        for frac, dz, _ in profile:
            xy = p + ln * (frac * road_half_w)
            row.append(bm_road.verts.new((xy.x, xy.y, ROAD_Z + dz)))
        rows.append(row)

    uv_u_scale = 0.44  # Clean cobblestone scale along road length
    for i in range(n - 1):
        u0 = dists[i] * uv_u_scale
        u1 = dists[i + 1] * uv_u_scale
        for j in range(len(profile) - 1):
            f = bm_road.faces.new((rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]))
            f.smooth = True
            v0, v1 = profile[j][2], profile[j + 1][2]
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_r].uv = uv

    obj_road = lib.create_mesh_object("PathRoad", bm_road, material=mat_road, collection=col)

    # 2) PathKerbs: continuous beveled stone curbing + discrete curb joint blocks + iron clamps + brass studs!
    # Material indices: 0=coping_stone, 1=iron, 2=brass
    bm_k = bmesh.new()
    kerb_inner = road_half_w - 0.015
    kerb_outer = road_half_w + 0.088
    kerb_top = TURF_Z + 0.028
    kerb_bot = ROAD_Z - 0.045

    # Only build kerbs inside & slightly outside the estate gates
    valid_indices = [i for i in range(n) if abs(poly[i].x) <= PLAY_HALF_X + 0.45 and abs(poly[i].y) <= PLAY_HALF_Y + 0.45]
    if valid_indices:
        i_start, i_end = valid_indices[0], valid_indices[-1]
        for side in (-1.0, 1.0):
            # Continuous chamfered curb stone profile along road curve
            k_prof = [
                (kerb_inner, kerb_bot),
                (kerb_inner, kerb_top - 0.014),
                (kerb_inner + 0.016, kerb_top),
                (kerb_outer - 0.016, kerb_top),
                (kerb_outer, kerb_top - 0.014),
                (kerb_outer, kerb_bot),
            ]
            k_rows = []
            for i in range(i_start, i_end + 1):
                p = poly[i]
                ln = lefts[i] * side
                # Slight organic height cadence per curb block
                block_var = 0.003 * math.sin(dists[i] * 9.0)
                k_rows.append([
                    bm_k.verts.new((p.x + ln.x * off, p.y + ln.y * off, z + block_var))
                    for off, z in k_prof
                ])
            for r_idx in range(len(k_rows) - 1):
                r0, r1 = k_rows[r_idx], k_rows[r_idx + 1]
                for j in range(len(k_prof) - 1):
                    quad = (r0[j], r1[j], r1[j + 1], r0[j + 1]) if side > 0 else (r0[j + 1], r1[j + 1], r1[j], r0[j])
                    f = bm_k.faces.new(quad)
                    f.material_index = 0
                    f.smooth = True

            # Regular iron kerb clamp straps & brass anchor rivets every ~0.80m
            next_clamp = dists[i_start] + 0.35
            for i in range(i_start + 1, i_end):
                if dists[i] >= next_clamp:
                    next_clamp = dists[i] + 0.82
                    p = poly[i]
                    ln = lefts[i] * side
                    tang = Vector((lefts[i].y, -lefts[i].x))
                    yaw = math.atan2(tang.y, tang.x)
                    mid_xy = p + ln * ((kerb_inner + kerb_outer) * 0.5)
                    lib.bm_add_box(bm_k, (0.042, 0.112, 0.014), center=(mid_xy.x, mid_xy.y, kerb_top + 0.004), rot_euler=(0, 0, yaw), mat_idx=1)
                    lib.bm_add_uv_sphere(bm_k, 0.012, center=(mid_xy.x, mid_xy.y, kerb_top + 0.014), scale_xyz=(1, 1, 0.65), u_segments=8, v_segments=5, mat_idx=2)

    obj_kerbs = lib.create_mesh_object("PathKerbs", bm_k, collection=col)
    for _m in (arch_mats["coping"], arch_mats["iron"], arch_mats["brass"]):
        obj_kerbs.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj_kerbs, bevel_width=0.004, segments=2, angle_limit_deg=38.0)
    return obj_road, obj_kerbs


# ==============================================================================
# 3 RAISED SCENIC MACHINERY TERRACES (`ScenicTerraces`)
# ==============================================================================

def build_scenic_terraces(arch_mats: dict, col) -> bpy.types.Object:
    """Build 3 multi-layered Steampunk stone machinery pads at exact TERRACE_RECTS_BL (top Z = TERRACE_Z = 0.098)."""
    # Mat indices: 0=masonry, 1=coping, 2=iron, 3=brass, 4=copper
    bm = bmesh.new()

    for idx, (x0, x1, y0, y1) in enumerate(TERRACE_RECTS_BL):
        cx = (x0 + x1) * 0.5
        cy = (y0 + y1) * 0.5
        w = x1 - x0
        d = y1 - y0

        # Layer 1: Wide stepped stone foundation plinth embedded deeply into turf
        lib.bm_add_box(bm, (w + 0.16, d + 0.16, 0.12), center=(cx, cy, TERRACE_Z - 0.105), mat_idx=0)
        # Layer 2: Main cut-stone terrace deck with exact top surface at TERRACE_Z = 0.098
        lib.bm_add_box(bm, (w, d, 0.070), center=(cx, cy, TERRACE_Z - 0.035), mat_idx=1)

        # Layer 3: Mitered cast-iron edge framing rails along all 4 sides + rivet arrays!
        rail_h = 0.022
        rail_t = 0.034
        z_rail = TERRACE_Z - rail_h * 0.45
        lib.bm_add_box(bm, (w + 0.02, rail_t, rail_h), center=(cx, y0 + rail_t * 0.4, z_rail), mat_idx=2)
        lib.bm_add_box(bm, (w + 0.02, rail_t, rail_h), center=(cx, y1 - rail_t * 0.4, z_rail), mat_idx=2)
        lib.bm_add_box(bm, (rail_t, d + 0.02, rail_h), center=(x0 + rail_t * 0.4, cy, z_rail), mat_idx=2)
        lib.bm_add_box(bm, (rail_t, d + 0.02, rail_h), center=(x1 - rail_t * 0.4, cy, z_rail), mat_idx=2)

        # Brass corner gusset plates + hex anchor bolts at all 4 corners
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                px = cx + sx * (w * 0.5 - 0.06)
                py = cy + sy * (d * 0.5 - 0.06)
                lib.bm_add_box(bm, (0.14, 0.14, 0.018), center=(px, py, TERRACE_Z - 0.005), mat_idx=3)
                lib.bm_add_cylinder(bm, 0.015, 0.014, 0.018, segments=6, center=(px + sx * 0.03, py + sy * 0.03, TERRACE_Z + 0.008), mat_idx=2)

        # Rivet arrays along front & back iron rails
        riv_n = max(4, int(round(w * 4.0)))
        lib.bm_add_rivet_line(bm, Vector((x0 + 0.18, y0 + 0.016, TERRACE_Z + 0.006)), Vector((x1 - 0.18, y0 + 0.016, TERRACE_Z + 0.006)), count=riv_n, rivet_r=0.009, mat_idx=3)
        lib.bm_add_rivet_line(bm, Vector((x0 + 0.18, y1 - 0.016, TERRACE_Z + 0.006)), Vector((x1 - 0.18, y1 - 0.016, TERRACE_Z + 0.006)), count=riv_n, rivet_r=0.009, mat_idx=3)

        # Recessed decorative iron drainage grate flush in one corner of each pad
        gx = x0 + 0.28 if idx != 2 else x1 - 0.28
        gy = y0 + 0.24
        lib.bm_add_box(bm, (0.24, 0.20, 0.012), center=(gx, gy, TERRACE_Z - 0.003), mat_idx=2)
        for gi in range(5):
            bx = gx - 0.08 + gi * 0.04
            lib.bm_add_box(bm, (0.012, 0.16, 0.010), center=(bx, gy, TERRACE_Z + 0.001), mat_idx=3)

        # Copper steam conduit pipe hugging the front/side step of each terrace with flanged brackets!
        if idx == 0:
            pipe_pts = [(x0 + 0.12, y0 - 0.06, TERRACE_Z - 0.04), (x1 - 0.12, y0 - 0.06, TERRACE_Z - 0.04)]
            lib.bm_add_swept_pipe(bm, pipe_pts, radius=0.022, segments=10, mat_idx=4, flange_indices=(0, 1), flange_mat_idx=3)
            # Mid flanged joints
            for t in (0.33, 0.67):
                mx = x0 + 0.12 + (w - 0.24) * t
                lib.bm_add_cylinder(bm, 0.036, 0.036, 0.024, segments=10, center=(mx, y0 - 0.06, TERRACE_Z - 0.04), rot_euler=(0, math.pi * 0.5, 0), mat_idx=3)
        elif idx == 1:
            pipe_pts = [(x0 + 0.16, y1 + 0.06, TERRACE_Z - 0.04), (x1 - 0.16, y1 + 0.06, TERRACE_Z - 0.04)]
            lib.bm_add_swept_pipe(bm, pipe_pts, radius=0.022, segments=10, mat_idx=4, flange_indices=(0, 1), flange_mat_idx=3)
        else:
            pipe_pts = [(x0 - 0.06, y0 + 0.16, TERRACE_Z - 0.04), (x0 - 0.06, y1 - 0.16, TERRACE_Z - 0.04)]
            lib.bm_add_swept_pipe(bm, pipe_pts, radius=0.022, segments=10, mat_idx=4, flange_indices=(0, 1), flange_mat_idx=3)

    obj = lib.create_mesh_object("ScenicTerraces", bm, collection=col)
    for _m in (arch_mats["masonry"], arch_mats["coping"], arch_mats["iron"], arch_mats["brass"], arch_mats["copper"]):
        obj.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.005, segments=2, angle_limit_deg=34.0)
    return obj


# ==============================================================================
# PERIMETER ESTATE WALL (`EstateWall`) & GATEHOUSES (`DioramaGates`)
# ==============================================================================

def _add_wall_pier(bm, x, y, z_bot, z_top, size=0.34, mat_masonry=0, mat_coping=1, mat_iron=2, mat_brass=3, add_finial=True):
    """3-layer Steampunk stone pier: stepped plinth + ashlar shaft + beveled cornice + riveted iron band + finial."""
    h = z_top - z_bot
    # Plinth
    lib.bm_add_box(bm, (size * 1.24, size * 1.24, min(0.28, h * 0.35)), center=(x, y, z_bot + min(0.14, h * 0.175)), mat_idx=mat_masonry)
    # Main shaft
    lib.bm_add_box(bm, (size, size, h), center=(x, y, z_bot + h * 0.5), mat_idx=mat_masonry)
    # Riveted cast-iron reinforcing collar band near upper shaft
    lib.bm_add_box(bm, (size * 1.08, size * 1.08, 0.045), center=(x, y, z_top - 0.10), mat_idx=mat_iron)
    for sx in (-1, 1):
        for sy in (-1, 1):
            lib.bm_add_uv_sphere(bm, 0.011, center=(x + sx * size * 0.54, y + sy * size * 0.54, z_top - 0.10), u_segments=6, v_segments=4, mat_idx=mat_brass)
    # Overhanging chamfered stone cap + stepped pyramidal crown
    lib.bm_add_box(bm, (size * 1.22, size * 1.22, 0.065), center=(x, y, z_top + 0.03), mat_idx=mat_coping)
    lib.bm_add_box(bm, (size * 0.90, size * 0.90, 0.045), center=(x, y, z_top + 0.082), mat_idx=mat_coping)
    if add_finial:
        lib.bm_add_cylinder(bm, 0.055, 0.032, 0.055, segments=8, center=(x, y, z_top + 0.128), mat_idx=mat_iron)
        lib.bm_add_uv_sphere(bm, 0.046, center=(x, y, z_top + 0.185), u_segments=10, v_segments=6, mat_idx=mat_brass)


def _add_wall_segment(bm, p0: Vector, p1: Vector, z_bot: float, z_wall_top: float, add_railing: bool = True, add_pipe: bool = False):
    """Add a multi-layered stone retaining wall + coping + wrought-iron railing between p0 and p1."""
    vec = p1 - p0
    length = vec.length
    if length < 0.25:
        return
    mid = (p0 + p1) * 0.5
    yaw = math.atan2(vec.y, vec.x)
    h = z_wall_top - z_bot

    # Stepped lower retaining plinth
    lib.bm_add_box(bm, (length, 0.34, h * 0.52), center=(mid.x, mid.y, z_bot + h * 0.26), rot_euler=(0, 0, yaw), mat_idx=0)
    # Main masonry wall body
    lib.bm_add_box(bm, (length, 0.24, h), center=(mid.x, mid.y, z_bot + h * 0.5), rot_euler=(0, 0, yaw), mat_idx=0)
    # Overhanging beveled stone coping course
    lib.bm_add_box(bm, (length + 0.02, 0.31, 0.058), center=(mid.x, mid.y, z_wall_top + 0.026), rot_euler=(0, 0, yaw), mat_idx=1)

    # Ornate wrought-iron railing atop wall (upper rail + lower rail + pickets + decorative rings)
    if add_railing:
        r_bot = z_wall_top + 0.085
        r_top = z_wall_top + 0.255
        lib.bm_add_box(bm, (length - 0.10, 0.026, 0.022), center=(mid.x, mid.y, r_bot), rot_euler=(0, 0, yaw), mat_idx=2)
        lib.bm_add_box(bm, (length - 0.10, 0.030, 0.026), center=(mid.x, mid.y, r_top), rot_euler=(0, 0, yaw), mat_idx=2)
        picket_n = max(2, int(round(length / 0.22)))
        for i in range(1, picket_n):
            t = i / picket_n
            pp = p0.lerp(p1, t)
            lib.bm_add_box(bm, (0.018, 0.018, r_top - r_bot + 0.04), center=(pp.x, pp.y, (r_bot + r_top) * 0.5), rot_euler=(0, 0, yaw), mat_idx=2)
            # Decorative brass spear tip on every second picket
            if i % 2 == 0:
                lib.bm_add_uv_sphere(bm, 0.016, center=(pp.x, pp.y, r_top + 0.024), u_segments=6, v_segments=4, mat_idx=3)

    # Riveted copper steam pipeline running along the outer embankment face!
    if add_pipe:
        d_n = Vector((vec.y, -vec.x)).normalized()  # outward normal
        p_a = Vector((p0.x, p0.y, z_wall_top - 0.14)) + Vector((d_n.x, d_n.y, 0.0)) * 0.20
        p_b = Vector((p1.x, p1.y, z_wall_top - 0.14)) + Vector((d_n.x, d_n.y, 0.0)) * 0.20
        n_seg = max(2, int(round(length / 1.4)))
        pts = [p_a.lerp(p_b, i / n_seg) for i in range(n_seg + 1)]
        fl_idxs = tuple(range(1, n_seg))
        lib.bm_add_swept_pipe(bm, pts, radius=0.036, segments=10, mat_idx=4, flange_indices=fl_idxs, flange_mat_idx=3)


def build_estate_wall(arch_mats: dict, col) -> bpy.types.Object:
    """Build stepped Steampunk stone retaining wall framing the playable terrace (deeply grounded, zero floating!)."""
    # Mat indices: 0=masonry, 1=coping, 2=iron, 3=brass, 4=copper
    bm = bmesh.new()
    wx = PLAY_HALF_X + 0.18   # 6.88
    wy = PLAY_HALF_Y + 0.18   # 4.08
    z_bot = -0.70

    # North wall (continuous scenic backdrop with taller wall + railing + buttress piers)
    north_xs = [-wx, -4.4, -2.0, 0.4, 2.8, 5.0, wx]
    for i in range(len(north_xs) - 1):
        _add_wall_segment(bm, Vector((north_xs[i], wy)), Vector((north_xs[i + 1], wy)), z_bot, 0.26, add_railing=True, add_pipe=False)
    for x in north_xs:
        _add_wall_pier(bm, x, wy, z_bot, 0.42, size=0.34, add_finial=True)

    # South wall (lower decorative retaining border so camera view stays 100% unobstructed, gapped at exit gate X~[5.65..6.88])
    south_xs = [-wx, -4.4, -1.8, 0.8, 3.3, 5.45]
    for i in range(len(south_xs) - 1):
        _add_wall_segment(bm, Vector((south_xs[i], -wy)), Vector((south_xs[i + 1], -wy)), z_bot, 0.12, add_railing=False, add_pipe=True)
    for x in south_xs:
        _add_wall_pier(bm, x, -wy, z_bot, 0.22, size=0.30, add_finial=(x == -wx))

    # West wall (gapped at Entry Gate Y~[1.85..3.45])
    west_ys_low = [-wy, -1.6, 0.4, 1.85]
    for i in range(len(west_ys_low) - 1):
        _add_wall_segment(bm, Vector((-wx, west_ys_low[i])), Vector((-wx, west_ys_low[i + 1])), z_bot, 0.20, add_railing=True, add_pipe=False)
    for y in west_ys_low[1:]:
        _add_wall_pier(bm, -wx, y, z_bot, 0.34, size=0.32, add_finial=True)
    _add_wall_segment(bm, Vector((-wx, 3.45)), Vector((-wx, wy)), z_bot, 0.24, add_railing=True)

    # East wall (gapped near Exit Gate bottom corner Y~[-wy..-2.85])
    east_ys = [-2.80, -0.6, 1.7, wy]
    for i in range(len(east_ys) - 1):
        _add_wall_segment(bm, Vector((wx, east_ys[i])), Vector((wx, east_ys[i + 1])), z_bot, 0.22, add_railing=True, add_pipe=False)
    for y in east_ys[:-1]:
        _add_wall_pier(bm, wx, y, z_bot, 0.34, size=0.32, add_finial=True)

    obj = lib.create_mesh_object("EstateWall", bm, collection=col)
    for _m in (arch_mats["masonry"], arch_mats["coping"], arch_mats["iron"], arch_mats["brass"], arch_mats["copper"]):
        obj.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.006, segments=2, angle_limit_deg=35.0)
    return obj


def _add_steampunk_gatehouse(bm, center_xy: Vector, yaw: float, is_entry: bool = True):
    """Build a grand multi-layered Steampunk arch gatehouse flanking the road."""
    # Mat indices: 0=masonry, 1=coping, 2=iron, 3=brass, 4=copper, 5=amber_glow, 6=portal_dark
    xf = Matrix.Translation((center_xy.x, center_xy.y, 0.0)) @ Matrix.Rotation(yaw, 4, "Z")

    def lbox(sz, loc, rot=(0, 0, 0), midx=0):
        m = xf @ Matrix.Translation(loc) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*sz, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        verts = set(ret["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = midx
                f.smooth = True

    def lcyl(r1, r2, depth, segs, loc, rot=(0, 0, 0), midx=0):
        m = xf @ Matrix.Translation(loc) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4()
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=m)
        verts = set(ret["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = midx
                f.smooth = True

    span = 0.56  # half-distance between gate towers (clear opening ~0.78m for road!)
    tower_h = 1.06 if is_entry else 1.02

    # Twin 3-layer masonry gatehouse towers
    for side in (-1.0, 1.0):
        ly = side * span
        # Deep plinth
        lbox((0.68, 0.50, 0.34), (0, ly, 0.02), midx=0)
        # Main stone bastion tower
        lbox((0.58, 0.42, tower_h), (0, ly, tower_h * 0.5 - 0.04), midx=0)
        # Corner iron angle straps + brass rivets
        for sx in (-0.28, 0.28):
            lbox((0.04, 0.45, 0.055), (sx, ly, 0.46), midx=2)
            lbox((0.04, 0.45, 0.055), (sx, ly, 0.86), midx=2)
        # Beveled cornice + stepped turret cap
        lbox((0.68, 0.50, 0.085), (0, ly, tower_h - 0.01), midx=1)
        lbox((0.46, 0.34, 0.095), (0, ly, tower_h + 0.075), midx=0)
        # Warm glowing gatehouse lantern atop each tower
        lcyl(0.085, 0.095, 0.13, 6, (0, ly, tower_h + 0.18), midx=5)
        lcyl(0.115, 0.030, 0.095, 6, (0, ly, tower_h + 0.29), midx=4)
        lcyl(0.024, 0.008, 0.06, 6, (0, ly, tower_h + 0.36), midx=3)

    # Overhead riveted cast-iron lintel & arched bridge beam spanning both towers
    lbox((0.48, span * 2.0 + 0.20, 0.16), (0, 0, tower_h - 0.10), midx=2)
    lbox((0.54, span * 2.0 + 0.24, 0.06), (0, 0, tower_h + 0.01), midx=1)
    # Brass central keystone emblem + gear medallion on the lintel front
    lbox((0.12, 0.22, 0.22), (0.24, 0, tower_h - 0.09), midx=1)
    lcyl(0.095, 0.095, 0.05, 12, (0.28, 0, tower_h - 0.09), rot=(0, math.pi * 0.5, 0), midx=3)
    # Row of brass rivets across iron lintel beam
    for ri in range(7):
        ry = -0.36 + ri * 0.12
        wp = xf @ Vector((0.25, ry, tower_h - 0.15))
        lib.bm_add_uv_sphere(bm, 0.014, center=tuple(wp), u_segments=6, v_segments=4, mat_idx=3)

    # Recessed shadowed tunnel box behind the gate (on outer side so enemies emerge from darkness)
    out_x = -0.68 if is_entry else 0.68
    lbox((0.88, span * 2.1, tower_h - 0.12), (out_x, 0, (tower_h - 0.12) * 0.5), midx=0)
    lbox((0.94, span * 2.18, 0.08), (out_x, 0, tower_h - 0.08), midx=1)
    # Dark portal interior backdrop
    lbox((0.08, span * 1.45, tower_h - 0.22), (out_x * 0.65, 0, (tower_h - 0.22) * 0.5), midx=6)

    # Steampunk copper steam exhaust chimney on the north tower of the entry gate (aligns with EntryPortalSteam!)
    if is_entry:
        lcyl(0.068, 0.058, 0.52, 12, (0.04, span + 0.06, tower_h + 0.22), midx=4)
        lcyl(0.088, 0.088, 0.04, 12, (0.04, span + 0.06, tower_h + 0.48), midx=3)


def build_diorama_gates(arch_mats: dict, col) -> bpy.types.Object:
    """Build the Steampunk Entry & Exit Gatehouses cleanly aligned to the EnemyPath crossings."""
    bm = bmesh.new()
    ctrl = get_enemy_path_control_xy()
    # Entry gate along segment 0->1 near x = -6.58
    d_in = (ctrl[1] - ctrl[0]).normalized()
    t_in = (-6.58 - ctrl[0].x) / max(1e-4, d_in.x)
    entry_xy = ctrl[0] + d_in * t_in
    entry_yaw = math.atan2(d_in.y, d_in.x)
    _add_steampunk_gatehouse(bm, entry_xy, entry_yaw, is_entry=True)

    # Exit gate along segment 6->7 near y = -3.72
    d_out = (ctrl[-1] - ctrl[-2]).normalized()
    t_out = (-3.72 - ctrl[-2].y) / min(-1e-4, d_out.y)
    exit_xy = ctrl[-2] + d_out * t_out
    exit_yaw = math.atan2(d_out.y, d_out.x)
    _add_steampunk_gatehouse(bm, exit_xy, exit_yaw, is_entry=False)

    obj = lib.create_mesh_object("DioramaGates", bm, collection=col)
    for _m in (
        arch_mats["masonry"],
        arch_mats["coping"],
        arch_mats["iron"],
        arch_mats["brass"],
        arch_mats["copper"],
        arch_mats["amber_glow"],
        arch_mats["portal_dark"],
    ):
        obj.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.006, segments=2, angle_limit_deg=35.0)
    return obj


# ==============================================================================
# DISTANT VICTORIAN STEAMPUNK BOILERHOUSES (`ValleyFactories`)
# ==============================================================================

def build_valley_factories(arch_mats: dict, col) -> bpy.types.Object:
    """Build 2 atmospheric Victorian Steampunk brick/stone boilerhouses & riveted smokestacks on the northern hills."""
    # Mat indices: 0=masonry, 1=coping, 2=iron, 3=brass, 4=copper, 5=amber_glow
    bm = bmesh.new()

    specs = [
        (-9.4, 11.4, math.radians(-14.0), 1.05),
        ( 8.6, 12.2, math.radians(18.0),  1.12),
    ]
    for fx, fy, yaw, sc in specs:
        gz = terrain_height(fx, fy, False) - 0.18
        xf = Matrix.Translation((fx, fy, gz)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Diagonal((sc, sc, sc, 1.0))

        def fbox(sz, loc, rot=(0, 0, 0), midx=0):
            m = xf @ Matrix.Translation(loc) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*sz, 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            verts = set(ret["verts"])
            for f in bm.faces:
                if all(v in verts for v in f.verts):
                    f.material_index = midx
                    f.smooth = True

        def fcyl(r1, r2, depth, segs, loc, midx=0):
            m = xf @ Matrix.Translation(loc)
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=m)
            verts = set(ret["verts"])
            for f in bm.faces:
                if all(v in verts for v in f.verts):
                    f.material_index = midx
                    f.smooth = True

        # Deep retaining stone plinth seated firmly into hillside slope
        fbox((2.5, 1.9, 1.3), (0, 0, -0.15), midx=0)
        # Main Victorian brick/masonry boilerhall
        fbox((2.2, 1.6, 1.55), (0, 0, 1.10), midx=0)
        # Corner stone pilasters + horizontal cornice band
        for sx in (-1.08, 1.08):
            for sy in (-0.78, 0.78):
                fbox((0.22, 0.22, 1.62), (sx, sy, 1.12), midx=1)
        fbox((2.38, 1.76, 0.14), (0, 0, 1.90), midx=1)

        # Pitched corrugated iron gable roof + copper ridge vent
        fbox((2.46, 1.12, 0.14), (0, -0.45, 2.25), rot=(math.radians(26.0), 0, 0), midx=2)
        fbox((2.46, 1.12, 0.14), (0,  0.45, 2.25), rot=(math.radians(-26.0), 0, 0), midx=2)
        fbox((1.65, 0.42, 0.34), (0, 0, 2.58), midx=4)

        # 3 Warm glowing arched furnace windows on camera-facing south facade
        for wx in (-0.64, 0.0, 0.64):
            fbox((0.32, 0.08, 0.56), (wx, -0.80, 1.15), midx=5)
            fbox((0.40, 0.12, 0.08), (wx, -0.82, 0.84), midx=1)
            fbox((0.40, 0.12, 0.08), (wx, -0.82, 1.46), midx=2)

        # Tall tapered riveted Steampunk smokestack on side plinth
        fbox((0.88, 0.88, 1.4), (1.35, 0.35, 0.45), midx=0)
        fcyl(0.32, 0.22, 3.6, 14, (1.35, 0.35, 2.85), midx=2)
        for rz in (1.6, 2.5, 3.4, 4.3):
            fcyl(0.31 - (rz - 1.6) * 0.025, 0.31 - (rz - 1.6) * 0.025, 0.08, 14, (1.35, 0.35, rz), midx=3)
        fcyl(0.30, 0.26, 0.18, 14, (1.35, 0.35, 4.65), midx=4)

        # Side cylindrical copper steam storage drum
        m_tank = xf @ Matrix.Translation((-1.32, -0.20, 0.92)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.38, radius2=0.38, depth=1.15, matrix=m_tank)
        for f in bm.faces:
            if all(v in set(ret["verts"]) for v in f.verts):
                f.material_index = 4
                f.smooth = True

    obj = lib.create_mesh_object("ValleyFactories", bm, collection=col)
    for _m in (
        arch_mats["masonry"], arch_mats["coping"], arch_mats["iron"],
        arch_mats["brass"], arch_mats["copper"], arch_mats["amber_glow"],
    ):
        obj.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj, bevel_width=0.008, segments=2, angle_limit_deg=36.0)
    return obj


# ==============================================================================
# ORGANIC TREES, BUSHES & MICRO GROUND DETAILS (SNAPPED TO TERRAIN!)
# ==============================================================================

def build_organic_valley_vegetation(bark_mat, tree_leaf_mat, bush_leaf_mat, col):
    """Populate surrounding valley hills & embankments with branched Skin+Subsurf trees & Alpha-Card bushes."""
    # Carefully curated scenic tree positions (framing North, West, East hills — zero playfield blocking!)
    tree_specs = [
        # Northern scenic ridge (foreground row: compact lush crowns visible cleanly below HUD bar!)
        (-10.6,  6.0, 2.5, 11),
        (-7.7,   5.8, 2.4, 12),
        (-5.1,   5.5, 2.2, 13),
        (-2.5,   6.0, 2.3, 14),
        ( 0.5,   6.2, 2.5, 15),
        ( 3.2,   5.6, 2.2, 16),
        ( 5.8,   5.9, 2.4, 17),
        ( 8.6,   5.7, 2.5, 18),
        ( 11.2,  6.4, 2.8, 19),
        # Upper northern hillside deeper layer (taller silhouette backdrop)
        (-6.4,   9.6, 3.6, 21),
        (-1.2,  10.4, 3.8, 22),
        ( 4.4,   9.8, 3.6, 23),
        (10.8,  10.8, 3.8, 24),
        # Western framing embankment
        (-8.5,   2.2, 2.7, 31),
        (-9.6,  -0.6, 2.9, 32),
        (-8.4,  -2.9, 2.4, 33),
        # Eastern framing embankment
        ( 8.4,   2.6, 2.7, 41),
        ( 9.4,  -0.4, 2.9, 42),
        ( 8.5,  -3.2, 2.4, 43),
    ]

    trunk_objs = []
    fol_objs = []
    for idx, (tx, ty, th, seed) in enumerate(tree_specs):
        tz = terrain_height(tx, ty, False)
        t_obj, f_obj = treegen.create_organic_tree(
            f"Tree_{idx:02d}",
            location=Vector((tx, ty, tz)),
            height=th,
            seed=seed,
            bark_mat=bark_mat,
            leaf_mat=tree_leaf_mat,
            card_density=TREE_CARD_DENSITY,
            collection=col,
        )
        trunk_objs.append(t_obj)
        fol_objs.append(f_obj)

    merged_trunks = lib.join_objects(trunk_objs, "ValleyTrees_Trunks", collection=col)
    merged_foliage = lib.join_objects(fol_objs, "ValleyTrees_Foliage", collection=col)

    # Organic valley shrubs nestled around perimeter wall, gates & hills (zero solid balls!)
    bush_specs = [
        (-7.7,  4.8, 0.72, 51), (-4.0,  4.9, 0.62, 52), (-0.8,  4.8, 0.68, 53),
        ( 2.2,  4.9, 0.64, 54), ( 4.6,  4.8, 0.70, 55), ( 7.6,  4.7, 0.74, 56),
        (-7.9,  0.9, 0.65, 57), (-7.8, -1.8, 0.68, 58), (-7.6, -4.4, 0.66, 59),
        ( 7.8,  1.2, 0.66, 60), ( 7.9, -1.6, 0.70, 61), ( 8.4, -4.4, 0.62, 62),
        (-5.2, -4.9, 0.56, 63), (-1.4, -4.8, 0.52, 64), ( 2.6, -4.9, 0.58, 65),
        (-9.4,  4.2, 0.82, 66), ( 9.6,  4.4, 0.80, 67), (-3.4,  8.0, 0.88, 68),
        ( 1.8,  8.4, 0.90, 69), ( 6.8,  8.2, 0.86, 70),
    ]
    bm_bw = bmesh.new()
    bm_bf = bmesh.new()
    uv_bf = bm_bf.loops.layers.uv.new("UVMap")
    vc_bf = bm_bf.loops.layers.color.new("Col")
    for bx, by, br, seed in bush_specs:
        bz = terrain_height(bx, by, False)
        treegen.append_valley_bush_to_bmeshes(bm_bw, bm_bf, uv_bf, vc_bf, Vector((bx, by, bz)), radius=br, seed=seed, card_count=26)

    obj_bw = lib.create_mesh_object("ValleyBushes_Wood", bm_bw, material=bark_mat, collection=col)
    obj_bf = lib.create_mesh_object("ValleyBushes_Foliage", bm_bf, material=bush_leaf_mat, collection=col)
    return merged_trunks, merged_foliage, obj_bw, obj_bf


def build_meadow_micro_details(grass_mat, arch_mats: dict, col):
    """Snap micro-ground details cleanly onto exact terrain height:
      - Crossed curved Alpha-Card grass tufts along road shoulders, wall skirts & meadow margins
      - Beveled mossy pebbles, hillside rocks & recessed flat flagstones
    """
    rng = random.Random(2026)

    # 1) Snapped Alpha-Card Grass Tufts (`MeadowGrassCards`)
    bm_g = bmesh.new()
    uv_g = bm_g.loops.layers.uv.new("UVMap")
    vc_g = bm_g.loops.layers.color.new("Col")

    placed = 0
    attempts = 0
    while placed < GRASS_TUFT_COUNT and attempts < GRASS_TUFT_COUNT * 12:
        attempts += 1
        # Bias 65% inside playfield edges/road-shoulders, 35% on outer embankment/hills
        if rng.random() < 0.65:
            x = rng.uniform(-PLAY_HALF_X + 0.15, PLAY_HALF_X - 0.15)
            y = rng.uniform(-PLAY_HALF_Y + 0.15, PLAY_HALF_Y - 0.15)
        else:
            x = rng.uniform(-11.5, 11.5)
            y = rng.uniform(-5.6, 8.8)

        rd = dist_point_to_polyline(Vector((x, y)), ROAD_POLY)
        if rd < 0.44:
            continue
        td = min(dist_to_rect(x, y, rect) for rect in TERRACE_RECTS_BL)
        if td < 0.14:
            continue
        # Avoid direct overlap with perimeter wall footprint
        if abs(abs(x) - (PLAY_HALF_X + 0.18)) < 0.22 and abs(y) < PLAY_HALF_Y + 0.35:
            continue
        if abs(abs(y) - (PLAY_HALF_Y + 0.18)) < 0.22 and abs(x) < PLAY_HALF_X + 0.35:
            continue

        z = terrain_height(x, y, False) - 0.008  # embedded 8mm so zero floating!
        scale = rng.uniform(0.15, 0.26)
        base_yaw = rng.uniform(0.0, math.tau)
        tint = (
            rng.uniform(0.76, 1.06),
            rng.uniform(0.84, 1.08),
            rng.uniform(0.68, 0.90),
            1.0,
        )
        # 2 crossed gently tilted grass cards per tuft for rich 3D readability from isometric camera
        for k in range(2):
            ang = base_yaw + k * (math.pi * 0.5) + rng.uniform(-0.25, 0.25)
            ca, sa = math.cos(ang), math.sin(ang)
            hw = scale * 0.55
            h = scale * rng.uniform(0.72, 1.05)
            lean = rng.uniform(-0.03, 0.03)
            v0 = bm_g.verts.new((x - ca * hw, y - sa * hw, z))
            v1 = bm_g.verts.new((x + ca * hw, y + sa * hw, z))
            v2 = bm_g.verts.new((x + ca * hw * 1.15 - sa * lean, y + sa * hw * 1.15 + ca * lean, z + h))
            v3 = bm_g.verts.new((x - ca * hw * 1.15 - sa * lean, y - sa * hw * 1.15 + ca * lean, z + h))
            f = bm_g.faces.new((v0, v1, v2, v3))
            f.smooth = True
            for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                loop[uv_g].uv = uv
                loop[vc_g] = tint
        placed += 1

    obj_grass = lib.create_mesh_object("MeadowGrassCards", bm_g, material=grass_mat, collection=col)

    # 2) Snapped Mossy Pebbles, Hillside Rocks & Flat Stepping Flagstones (`MeadowStones`)
    # Exclude all 15 DecoProp3D footprints so no rock ever clips into a prop!
    deco_pts_bl = [
        _to_blender_xy(p2) for p2 in (
            (46, 212), (204, 146), (468, 152), (540, 148), (610, 152),
            (66, 468), (126, 548), (216, 586), (500, 672), (746, 678),
            (890, 654), (962, 660), (1078, 134), (1214, 158), (1224, 246),
        )
    ]
    # Mat indices: 0=coping (weathered dark slate), 1=masonry (mossy dark stone)
    bm_s = bmesh.new()
    s_placed = 0
    s_attempts = 0
    while s_placed < PEBBLE_COUNT and s_attempts < PEBBLE_COUNT * 16:
        s_attempts += 1
        in_play = rng.random() < 0.55
        if in_play:
            x = rng.uniform(-PLAY_HALF_X + 0.25, PLAY_HALF_X - 0.25)
            y = rng.uniform(-PLAY_HALF_Y + 0.25, PLAY_HALF_Y - 0.25)
        else:
            x = rng.uniform(-11.0, 11.0)
            y = rng.uniform(-5.4, 8.2)

        rd = dist_point_to_polyline(Vector((x, y)), ROAD_POLY)
        if rd < 0.48:
            continue
        td = min(dist_to_rect(x, y, rect) for rect in TERRACE_RECTS_BL)
        if td < 0.22:
            continue
        if any(math.hypot(x - dp.x, y - dp.y) < 0.52 for dp in deco_pts_bl):
            continue
        wall_d = min(abs(abs(x) - (PLAY_HALF_X + 0.18)), abs(abs(y) - (PLAY_HALF_Y + 0.18)))
        if wall_d < 0.28:
            continue
        # Inside playfield: hug walls, terrace skirts & road curves so central tower meadow stays super clean!
        if in_play and rd > 1.25 and td > 1.05 and wall_d > 1.10:
            continue

        z = terrain_height(x, y, False)
        if in_play and (rd < 0.95 or td < 0.75) and rng.random() < 0.45:
            # Flat weathered stepping flagstone recessed cleanly into meadow!
            fw = rng.uniform(0.15, 0.24)
            fd = rng.uniform(0.12, 0.20)
            lib.bm_add_box(bm_s, (fw, fd, 0.032), center=(x, y, z - 0.008), rot_euler=(0, 0, rng.uniform(0, math.tau)), mat_idx=0)
        else:
            # Organic mossy pebble or outer hillside boulder seated firmly into soil
            r = rng.uniform(0.040, 0.078) if in_play else rng.uniform(0.10, 0.24)
            lib.bm_add_uv_sphere(
                bm_s, r,
                center=(x, y, z + r * 0.18),
                scale_xyz=(rng.uniform(0.95, 1.35), rng.uniform(0.85, 1.22), rng.uniform(0.42, 0.65)),
                u_segments=8, v_segments=6,
                mat_idx=1 if rng.random() < 0.65 else 0,
            )
        s_placed += 1

    obj_stones = lib.create_mesh_object("MeadowStones", bm_s, collection=col)
    for _m in (arch_mats["coping"], arch_mats["masonry"]):
        obj_stones.data.materials.append(_m)
    lib.apply_bevel_and_weighted_normals(obj_stones, bevel_width=0.004, segments=2, angle_limit_deg=38.0)
    return obj_grass, obj_stones


# ==============================================================================
# PLAYFIELD CONTACT AO BAKER -> assets/textures_3d/playfield_ao.png
# ==============================================================================

def bake_playfield_contact_ao(occluders: list, out_path: str, res: int = PLAYFIELD_AO_RES):
    """Bake crisp Cycles ambient occlusion onto the playfield plane [-6.70..6.70] x [-3.90..3.90]
    so `shaders/terrain_ground.gdshader` darkens contact areas around walls, terraces, kerbs, gates & rocks!
    """
    import numpy as np

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    v0 = bm.verts.new((-PLAY_HALF_X, -PLAY_HALF_Y, TURF_Z + 0.003))
    v1 = bm.verts.new(( PLAY_HALF_X, -PLAY_HALF_Y, TURF_Z + 0.003))
    v2 = bm.verts.new(( PLAY_HALF_X,  PLAY_HALF_Y, TURF_Z + 0.003))
    v3 = bm.verts.new((-PLAY_HALF_X,  PLAY_HALF_Y, TURF_Z + 0.003))
    f = bm.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uv_l].uv = uv
    ao_plane = lib.create_mesh_object("__BakePlayfieldAOPlane", bm)

    mat = bpy.data.materials.new("__MatPlayfieldAO")
    mat.use_nodes = True
    nt = mat.node_tree
    img = bpy.data.images.new("__ImgPlayfieldAO", width=res, height=res, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = img
    nt.nodes.active = tex_node
    tex_node.select = True
    ao_plane.data.materials.append(mat)

    # Hide everything except ao_plane and the chosen occluders
    occluder_set = set(occluders) | {ao_plane}
    hidden = []
    for o in bpy.data.objects:
        if o not in occluder_set and not o.hide_render:
            o.hide_render = True
            hidden.append(o)

    try:
        lib._setup_cycles_bake(samples=24, margin=4)
        bpy.ops.object.select_all(action="DESELECT")
        ao_plane.select_set(True)
        bpy.context.view_layer.objects.active = ao_plane
        bpy.ops.object.bake(type="AO", save_mode="INTERNAL")

        px = np.empty(res * res * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape((res, res, 4))
        # Blender img.pixels is bottom-to-top and PNG save flips Y -> matches terrain_ground.gdshader's (1.0 - pf_uv.y)
        lib._save_baked_png(out_path, arr, is_srgb=False)
        print(f"[Diorama] Baked fresh Playfield AO -> {out_path}")
    finally:
        for o in hidden:
            o.hide_render = False
        bpy.data.objects.remove(ao_plane, do_unlink=True)
        bpy.data.materials.remove(mat, do_unlink=True)
        bpy.data.images.remove(img)


# ==============================================================================
# PROCEDURAL ARCHITECTURE MATERIAL PALETTE
# ==============================================================================

def build_diorama_materials(fol_paths: dict) -> dict:
    arch = {
        "masonry": lib.make_steampunk_procedural_material(
            "Arch_WallMasonry",
            base_color=(0.30, 0.28, 0.25),
            crevice_color=(0.08, 0.08, 0.07),
            edge_color=(0.45, 0.43, 0.39),
            metallic=0.0,
            roughness_base=0.90,
            roughness_var=0.07,
            noise_scale=9.5,
            bump_strength=0.34,
            ao_distance=0.45,
            patina_color=(0.14, 0.22, 0.10),
            patina_strength=0.32,
        ),
        "coping": lib.make_steampunk_procedural_material(
            "Arch_WallCoping",
            base_color=(0.44, 0.41, 0.36),
            crevice_color=(0.14, 0.13, 0.11),
            edge_color=(0.58, 0.55, 0.48),
            metallic=0.0,
            roughness_base=0.84,
            roughness_var=0.08,
            noise_scale=12.0,
            bump_strength=0.24,
            ao_distance=0.35,
            patina_color=(0.17, 0.24, 0.12),
            patina_strength=0.22,
        ),
        "iron": lib.make_steampunk_procedural_material(
            "Arch_DarkIron",
            base_color=(0.14, 0.15, 0.17),
            crevice_color=(0.04, 0.04, 0.05),
            edge_color=(0.36, 0.38, 0.42),
            metallic=0.86,
            roughness_base=0.44,
            roughness_var=0.12,
            noise_scale=16.0,
            bump_strength=0.15,
            ao_distance=0.32,
            patina_color=(0.24, 0.12, 0.06),
            patina_strength=0.28,
        ),
        "brass": lib.make_steampunk_procedural_material(
            "Arch_AgedBrass",
            base_color=(0.66, 0.48, 0.19),
            crevice_color=(0.18, 0.12, 0.05),
            edge_color=(0.88, 0.74, 0.38),
            metallic=0.93,
            roughness_base=0.30,
            roughness_var=0.10,
            noise_scale=16.0,
            bump_strength=0.10,
            ao_distance=0.24,
            patina_color=(0.16, 0.36, 0.28),
            patina_strength=0.20,
        ),
        "copper": lib.make_steampunk_procedural_material(
            "Arch_OxidizedCopper",
            base_color=(0.60, 0.29, 0.15),
            crevice_color=(0.16, 0.08, 0.04),
            edge_color=(0.84, 0.48, 0.28),
            metallic=0.90,
            roughness_base=0.34,
            roughness_var=0.11,
            noise_scale=15.0,
            bump_strength=0.12,
            ao_distance=0.28,
            patina_color=(0.16, 0.44, 0.35),
            patina_strength=0.36,
        ),
        "amber_glow": lib.make_steampunk_procedural_material(
            "Arch_AmberGlow",
            base_color=(1.0, 0.76, 0.32),
            crevice_color=(0.80, 0.45, 0.12),
            metallic=0.0,
            roughness_base=0.24,
            roughness_var=0.05,
            noise_scale=12.0,
            bump_strength=0.04,
            emission_color=(1.0, 0.66, 0.20),
            emission_strength=1.0,
        ),
        "portal_dark": lib.make_steampunk_procedural_material(
            "Arch_PortalShadow",
            base_color=(0.02, 0.02, 0.03),
            crevice_color=(0.01, 0.01, 0.01),
            metallic=0.0,
            roughness_base=0.98,
            roughness_var=0.01,
            noise_scale=8.0,
            bump_strength=0.0,
        ),
        "bark": lib.make_steampunk_procedural_material(
            "Arch_TreeBark",
            base_color=(0.22, 0.15, 0.09),
            crevice_color=(0.06, 0.04, 0.02),
            edge_color=(0.30, 0.22, 0.14),
            metallic=0.0,
            roughness_base=0.92,
            roughness_var=0.06,
            noise_scale=12.0,
            bump_strength=0.38,
            ao_distance=0.45,
            patina_color=(0.14, 0.24, 0.10),
            patina_strength=0.32,
            wood_stretch=(3.5, 3.5, 0.7),
        ),
    }

    # Placeholder materials for TurfDeck & PathRoad (overridden by custom Godot shaders in main_25d.gd,
    # while still looking clean if inspected inside Blender!)
    mat_turf = bpy.data.materials.new("Mat_Turf")
    mat_turf.use_nodes = True
    bsdf_t = mat_turf.node_tree.nodes.get("Principled BSDF")
    ground_alb = os.path.join(TEX3D_OUT_DIR, "ground_seamless_albedo.png")
    if os.path.exists(ground_alb) and bsdf_t:
        tex_t = mat_turf.node_tree.nodes.new("ShaderNodeTexImage")
        img_t = bpy.data.images.load(ground_alb, check_existing=True)
        img_t.colorspace_settings.name = "sRGB"
        img_t.pack()
        tex_t.image = img_t
        mat_turf.node_tree.links.new(tex_t.outputs["Color"], bsdf_t.inputs["Base Color"])
        bsdf_t.inputs["Roughness"].default_value = 0.90

    mat_road = bpy.data.materials.new("Mat_RoadCobble")
    mat_road.use_nodes = True
    bsdf_r = mat_road.node_tree.nodes.get("Principled BSDF")
    road_alb = os.path.join(TEX3D_OUT_DIR, "road_stone_albedo.png")
    if os.path.exists(road_alb) and bsdf_r:
        tex_r = mat_road.node_tree.nodes.new("ShaderNodeTexImage")
        img_r = bpy.data.images.load(road_alb, check_existing=True)
        img_r.colorspace_settings.name = "sRGB"
        img_r.pack()
        tex_r.image = img_r
        mat_road.node_tree.links.new(tex_r.outputs["Color"], bsdf_r.inputs["Base Color"])
        bsdf_r.inputs["Roughness"].default_value = 0.80

    # Alpha-Card foliage materials (packed textures, vertex colors, double-sided ALPHA_CLIP)
    mat_tree_leaf = lib.make_alpha_card_material(
        "Mat_TreeFoliage", fol_paths["broadleaf_albedo"], fol_paths["broadleaf_normal"],
        roughness=0.72, use_vertex_color=True, alpha_clip=0.42
    )
    mat_bush_leaf = lib.make_alpha_card_material(
        "Mat_BushFoliage", fol_paths["bush_albedo"], fol_paths["bush_normal"],
        roughness=0.74, use_vertex_color=True, alpha_clip=0.42
    )
    mat_grass_card = lib.make_alpha_card_material(
        "Mat_GrassTuftCard", fol_paths["grass_albedo"], None,
        roughness=0.82, use_vertex_color=True, alpha_clip=0.40
    )

    return {
        "arch": arch,
        "turf": mat_turf,
        "road": mat_road,
        "tree_leaf": mat_tree_leaf,
        "bush_leaf": mat_bush_leaf,
        "grass_card": mat_grass_card,
    }


# ==============================================================================
# MAIN BUILD, BAKE & EXPORT PIPELINE
# ==============================================================================

def main():
    os.makedirs(MODELS_OUT_DIR, exist_ok=True)
    os.makedirs(TEX3D_OUT_DIR, exist_ok=True)
    os.makedirs(BAKE_TEX_DIR, exist_ok=True)

    fol_paths = foliage_gen.generate_all_foliage_textures()

    lib.clear_scene()
    col = bpy.data.collections.new("SteampunkValley")
    bpy.context.scene.collection.children.link(col)

    mats = build_diorama_materials(fol_paths)
    arch_mats = mats["arch"]

    print("[Diorama] Building unified seamless terrain...")
    obj_turf = build_unified_terrain(mats["turf"], col)

    print("[Diorama] Building stone cobblestone road & beveled kerbs...")
    obj_road, obj_kerbs = build_road_and_kerbs(mats["road"], arch_mats, col)

    print("[Diorama] Building 3 Steampunk machinery terraces...")
    obj_terraces = build_scenic_terraces(arch_mats, col)

    print("[Diorama] Building perimeter estate wall & gatehouses...")
    obj_wall = build_estate_wall(arch_mats, col)
    obj_gates = build_diorama_gates(arch_mats, col)

    print("[Diorama] Building distant Victorian Steampunk boilerhouses...")
    obj_factories = build_valley_factories(arch_mats, col)

    print("[Diorama] Generating organic branched trees & valley bushes...")
    obj_trunks, obj_tree_fol, obj_bush_wood, obj_bush_fol = build_organic_valley_vegetation(
        arch_mats["bark"], mats["tree_leaf"], mats["bush_leaf"], col
    )

    print("[Diorama] Snapping meadow grass tufts, pebbles & flagstones...")
    obj_grass, obj_stones = build_meadow_micro_details(mats["grass_card"], arch_mats, col)

    # Bake fresh Cycles Playfield Contact AO (used by terrain_ground.gdshader!)
    bake_playfield_contact_ao(
        [obj_road, obj_kerbs, obj_terraces, obj_wall, obj_gates, obj_stones],
        out_path=os.path.join(TEX3D_OUT_DIR, "playfield_ao.png"),
        res=PLAYFIELD_AO_RES,
    )

    # Cycles PBR bake for all procedural architecture & bark meshes (Albedo + ORM + Normal + Emission)
    bake_targets = [
        (obj_terraces,  "diorama_terraces",  BAKE_RES_ARCH, False, 0.35),
        (obj_kerbs,     "diorama_kerbs",     BAKE_RES_ARCH, False, 0.30),
        (obj_wall,      "diorama_wall",      BAKE_RES_ARCH, False, 0.50),
        (obj_gates,     "diorama_gates",     BAKE_RES_ARCH, True,  0.55),
        (obj_factories, "diorama_factories", BAKE_RES_ARCH, True,  0.75),
        (obj_stones,    "diorama_stones",    512,           False, 0.25),
        (obj_trunks,    "diorama_bark",      1024,          False, 0.55),
        (obj_bush_wood, "diorama_bush_wood", 512,           False, 0.30),
    ]
    for obj, prefix, res, has_em, ao_dist in bake_targets:
        print(f"[Diorama] Baking PBR ({res}px) for {obj.name} ({len(obj.data.vertices)} verts, {len(obj.data.polygons)} polys)...")
        lib.bake_object_to_pbr_material(
            obj,
            tex_prefix=prefix,
            out_dir=BAKE_TEX_DIR,
            resolution=res,
            samples=BAKE_SAMPLES,
            bake_emission=has_em,
            unwrap=True,
            island_margin=0.014,
            ao_bake_distance=ao_dist,
        )

    # Export clean unified GLB (+Y up, applied transforms, packed PBR textures, vertex colors)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in col.objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj_turf
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    lib.export_glb_clean(GLB_OUT_PATH, selected_only=True)
    print(f"[Diorama] Exported {GLB_OUT_PATH} ({os.path.getsize(GLB_OUT_PATH) // 1024} KB)")

    # Save reproducible .blend with all packed textures
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT_PATH)
    print(f"[Diorama] Saved blend: {BLEND_OUT_PATH}")


if __name__ == "__main__":
    main()
