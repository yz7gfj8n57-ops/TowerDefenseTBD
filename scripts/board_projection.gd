class_name BoardProjection
extends RefCounted

const PIXELS_PER_METER: float = 100.0
const BOARD_CENTER_2D: Vector2 = Vector2(640.0, 360.0)
const BOARD_MIN_2D: Vector2 = Vector2(-15.0, -15.0)
const BOARD_MAX_2D: Vector2 = Vector2(1295.0, 735.0)

const ROAD_Y: float = 0.006
const TURF_Y: float = 0.032
const TERRACE_Y: float = 0.098

# Exact 8 EnemyPath points matching scenes/main.tscn
const RAW_PATH_POINTS: Array[Vector2] = [
	Vector2(-60.0, 66.0),
	Vector2(345.39307, 376.8725),
	Vector2(746.5188, 692.9262),
	Vector2(887.33954, 1470.1074),
	Vector2(1471.959, 1454.5638),
	Vector2(1689.5911, 744.7383),
	Vector2(2287.0125, 423.50336),
	Vector2(2875.8992, 1843.1544),
]
const PATH_ORIGIN_2D: Vector2 = Vector2(-33.146217, 42.90015)
const PATH_SCALE_2D: Vector2 = Vector2(0.44756302, 0.3499977)

# Raised scenic stone machinery pads in Godot XZ coordinates (matched to ScenicTerraces in steampunk_board.glb)
# Stored in Godot XZ rectangles: Rect2(min_x, min_z, size_x, size_z)
const TERRACE_RECTS_XZ: Array[Rect2] = [
	Rect2(-1.575, -2.72, 1.85, 1.08),  # Top-center pad (Valve + Tank)
	Rect2(-5.855, 1.355, 2.15, 1.65),  # Bottom-left pad (Gear + Crates)
	Rect2(5.075, -2.48, 1.35, 1.72),   # Top-right pad (Gear + Crates)
]

static func to_world(pos_2d: Vector2, height: float = 0.0) -> Vector3:
	return Vector3(
		(pos_2d.x - BOARD_CENTER_2D.x) / PIXELS_PER_METER,
		height,
		(pos_2d.y - BOARD_CENTER_2D.y) / PIXELS_PER_METER
	)

static func to_board_2d(pos_3d: Vector3) -> Vector2:
	return Vector2(
		pos_3d.x * PIXELS_PER_METER + BOARD_CENTER_2D.x,
		pos_3d.z * PIXELS_PER_METER + BOARD_CENTER_2D.y
	)

static func px_to_meters(px: float) -> float:
	return px / PIXELS_PER_METER

static func meters_to_px(meters: float) -> float:
	return meters * PIXELS_PER_METER

static func get_enemy_path_points_2d() -> PackedVector2Array:
	var pts: PackedVector2Array = PackedVector2Array()
	pts.resize(RAW_PATH_POINTS.size())
	for i: int in range(RAW_PATH_POINTS.size()):
		var raw: Vector2 = RAW_PATH_POINTS[i]
		pts[i] = Vector2(
			raw.x * PATH_SCALE_2D.x + PATH_ORIGIN_2D.x,
			raw.y * PATH_SCALE_2D.y + PATH_ORIGIN_2D.y
		)
	return pts

static func build_enemy_curve_3d(road_y: float = ROAD_Y) -> Curve3D:
	var curve: Curve3D = Curve3D.new()
	var pts_2d: PackedVector2Array = get_enemy_path_points_2d()
	for p: Vector2 in pts_2d:
		curve.add_point(to_world(p, road_y))
	return curve

static func is_inside_playable_board(pos_2d: Vector2) -> bool:
	return (
		pos_2d.x >= BOARD_MIN_2D.x
		and pos_2d.x <= BOARD_MAX_2D.x
		and pos_2d.y >= BOARD_MIN_2D.y
		and pos_2d.y <= BOARD_MAX_2D.y
	)

static func get_surface_height_at_2d(pos_2d: Vector2) -> float:
	var world_p: Vector3 = to_world(pos_2d, 0.0)
	var xz: Vector2 = Vector2(world_p.x, world_p.z)
	for rect: Rect2 in TERRACE_RECTS_XZ:
		if rect.has_point(xz):
			return TERRACE_Y
	return TURF_Y

static func raycast_screen_to_board_2d(
	camera: Camera3D,
	screen_pos: Vector2,
	plane_y: float = TURF_Y
) -> Dictionary:
	if camera == null:
		return {"hit": false, "pos_2d": Vector2.ZERO, "pos_3d": Vector3.ZERO}
	var origin: Vector3 = camera.project_ray_origin(screen_pos)
	var normal: Vector3 = camera.project_ray_normal(screen_pos)
	var ground_plane: Plane = Plane(Vector3.UP, plane_y)
	var hit_variant: Variant = ground_plane.intersects_ray(origin, normal)
	if hit_variant == null:
		return {"hit": false, "pos_2d": Vector2.ZERO, "pos_3d": Vector3.ZERO}
	var hit_pos: Vector3 = hit_variant as Vector3
	var pos_2d: Vector2 = to_board_2d(hit_pos).round()
	return {
		"hit": true,
		"pos_2d": pos_2d,
		"pos_3d": to_world(pos_2d, plane_y),
	}
