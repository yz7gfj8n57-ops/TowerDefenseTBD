class_name TowerGhost25D
extends Node3D

const TESLA_BASE_TEX: Texture2D = preload("res://assets/sprites/tower_tesla_base.png")
const TESLA_HEAD_TEX: Texture2D = preload("res://assets/sprites/tower_tesla_head_8dir_sheet.png")

@export var valid_fill_color: Color = Color(0.22, 0.95, 0.42, 0.18)
@export var valid_ring_color: Color = Color(0.32, 1.0, 0.50, 0.85)
@export var valid_sprite_tint: Color = Color(0.62, 1.0, 0.74, 0.70)

@export var invalid_fill_color: Color = Color(0.95, 0.24, 0.20, 0.20)
@export var invalid_ring_color: Color = Color(1.0, 0.34, 0.28, 0.88)
@export var invalid_sprite_tint: Color = Color(1.0, 0.42, 0.38, 0.70)

@export var preview_head_frame: int = 4

var range_px: float = 240.0
var is_valid_placement: bool = false

var base_sprite: Sprite3D = null
var head_sprite: Sprite3D = null
var _range_disc: MeshInstance3D = null
var _range_ring: MeshInstance3D = null
var _disc_mat: StandardMaterial3D = null
var _ring_mat: StandardMaterial3D = null
var _pulse_time: float = 0.0

func _ready() -> void:
	visible = false
	_setup_visuals()

func _process(delta: float) -> void:
	if not visible:
		return
	_pulse_time += delta * 3.0
	if _range_ring != null:
		var s: float = 1.0 + sin(_pulse_time) * 0.012
		_range_ring.scale = Vector3(s, 1.0, s)

func _setup_visuals() -> void:
	if base_sprite == null:
		base_sprite = Sprite3D.new()
		base_sprite.name = "BaseSprite"
		base_sprite.texture = TESLA_BASE_TEX
		base_sprite.pixel_size = 0.00052
		base_sprite.offset = Vector2(0.0, 756.0)
		base_sprite.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
		base_sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		base_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		base_sprite.render_priority = 4
		add_child(base_sprite)

	if head_sprite == null:
		head_sprite = Sprite3D.new()
		head_sprite.name = "HeadSprite"
		head_sprite.texture = TESLA_HEAD_TEX
		head_sprite.hframes = 8
		head_sprite.vframes = 1
		head_sprite.frame = clampi(preview_head_frame, 0, 7)
		head_sprite.pixel_size = 0.00125
		head_sprite.offset = Vector2(0.0, 283.0)
		head_sprite.position = Vector3(0.0, 0.42, 0.04)
		head_sprite.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
		head_sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		head_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		head_sprite.render_priority = 5
		add_child(head_sprite)

	if _range_disc == null:
		_range_disc = MeshInstance3D.new()
		_range_disc.name = "RangeDisc"
		_range_disc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_range_disc.position = Vector3(0.0, 0.016, 0.0)
		_disc_mat = StandardMaterial3D.new()
		_disc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_disc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_disc_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		_disc_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		_disc_mat.render_priority = 1
		_range_disc.material_override = _disc_mat
		add_child(_range_disc)

	if _range_ring == null:
		_range_ring = MeshInstance3D.new()
		_range_ring.name = "RangeRing"
		_range_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_range_ring.position = Vector3(0.0, 0.020, 0.0)
		_ring_mat = StandardMaterial3D.new()
		_ring_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_ring_mat.emission_enabled = true
		_ring_mat.emission_energy_multiplier = 1.8
		_ring_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		_ring_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		_ring_mat.render_priority = 2
		_range_ring.material_override = _ring_mat
		add_child(_range_ring)

	_rebuild_range_meshes(BoardProjection.px_to_meters(range_px))
	_apply_colors()

func _rebuild_range_meshes(radius_m: float) -> void:
	var r: float = maxf(0.1, radius_m)
	var disc: CylinderMesh = CylinderMesh.new()
	disc.top_radius = r
	disc.bottom_radius = r
	disc.height = 0.004
	disc.radial_segments = 48
	disc.rings = 1
	_range_disc.mesh = disc

	var ring: TorusMesh = TorusMesh.new()
	ring.inner_radius = maxf(0.05, r - 0.032)
	ring.outer_radius = r + 0.032
	ring.rings = 48
	ring.ring_segments = 8
	_range_ring.mesh = ring

func update_preview(pos_2d: Vector2, new_range_px: float, valid: bool) -> void:
	var snapped_2d: Vector2 = pos_2d.round()
	var range_changed: bool = not is_equal_approx(range_px, new_range_px)
	range_px = maxf(0.0, new_range_px)
	is_valid_placement = valid
	var surf_y: float = BoardProjection.get_surface_height_at_2d(snapped_2d)
	global_position = BoardProjection.to_world(snapped_2d, surf_y)
	visible = true

	if range_changed and _range_disc != null:
		_rebuild_range_meshes(BoardProjection.px_to_meters(range_px))
	_apply_colors()

func hide_preview() -> void:
	if visible:
		visible = false

func _apply_colors() -> void:
	var tint: Color = valid_sprite_tint if is_valid_placement else invalid_sprite_tint
	var fill: Color = valid_fill_color if is_valid_placement else invalid_fill_color
	var ring: Color = valid_ring_color if is_valid_placement else invalid_ring_color

	if base_sprite != null:
		base_sprite.modulate = tint
	if head_sprite != null:
		head_sprite.modulate = tint
	if _disc_mat != null:
		_disc_mat.albedo_color = fill
	if _ring_mat != null:
		_ring_mat.albedo_color = ring
		_ring_mat.emission = Color(ring.r, ring.g, ring.b, 1.0)
