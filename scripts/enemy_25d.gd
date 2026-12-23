class_name Enemy25D
extends PathFollow3D

signal reached_goal(enemy: Node)
signal died(enemy: Node, reward: int)

const SPRITE_SHADER: Shader = preload("res://shaders/sprite_25d.gdshader")
const DEFAULT_SIDE_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk.png")
const DEFAULT_FRONT_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk_front.png")
const DEFAULT_BACK_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk_back.png")

static var _shared_materials: Dictionary = {}

@export var enemy_data: EnemyData
@export var speed: float = 140.0 # Pixel pro Sekunde (wird über BoardProjection in m/s umgerechnet)
@export var max_hp: int = 30
@export var hp: int = 30
@export var reward: int = 15
@export var hit_flash_duration: float = 0.11
@export var walk_fps: float = 8.0
@export var flip_deadzone_m: float = 0.002
@export var vertical_dominance_ratio: float = 1.15
@export var sprite_pixel_size: float = 0.0009
@export var sprite_foot_offset_px: Vector2 = Vector2(0.0, 408.0)
@export var shadow_radius_x: float = 0.34
@export var shadow_radius_z: float = 0.25
@export var walk_side_texture: Texture2D = DEFAULT_SIDE_TEXTURE
@export var walk_front_texture: Texture2D = DEFAULT_FRONT_TEXTURE
@export var walk_back_texture: Texture2D = DEFAULT_BACK_TEXTURE

@onready var body_sprite: Sprite3D = $Sprite3D

var _is_dead: bool = false
var _hit_flash_timer: float = 0.0
var _anim_timer: float = 0.0
var _last_global_position: Vector3 = Vector3.ZERO
var _has_last_position: bool = false
var _contact_shadow: MeshInstance3D = null
var _mat_side: ShaderMaterial = null
var _mat_front: ShaderMaterial = null
var _mat_back: ShaderMaterial = null
var _current_flash_value: float = 0.0

static func _get_or_create_material(tex: Texture2D, hframes: int, vframes: int) -> ShaderMaterial:
	var key: String = "%s_%d_%d" % [tex.resource_path if tex != null else "null", hframes, vframes]
	if _shared_materials.has(key):
		return _shared_materials[key] as ShaderMaterial
	var mat: ShaderMaterial = ShaderMaterial.new()
	mat.shader = SPRITE_SHADER
	mat.set_shader_parameter("albedo_texture", tex)
	mat.set_shader_parameter("sheet_frames", Vector2(float(hframes), float(vframes)))
	mat.set_shader_parameter("tilt_toward_camera", 0.30)
	mat.set_shader_parameter("alpha_scissor", 0.42)
	mat.set_shader_parameter("outline_width_px", 2.0)
	mat.set_shader_parameter("outline_color", Color(0.07, 0.05, 0.05, 1.0))
	mat.set_shader_parameter("rim_strength", 0.46)
	mat.set_shader_parameter("rim_color", Color(1.0, 0.86, 0.58, 1.0))
	mat.set_shader_parameter("rim_offset_px", 3.5)
	mat.set_shader_parameter("hit_flash_color", Color(1.0, 0.96, 0.86, 1.0))
	mat.set_shader_parameter("hit_flash_emission", 2.6)
	_shared_materials[key] = mat
	return mat

func setup(data: EnemyData) -> void:
	enemy_data = data
	if is_node_ready():
		_apply_enemy_data()

func _ready() -> void:
	rotation_mode = PathFollow3D.ROTATION_NONE
	loop = false
	add_to_group("enemies")
	if enemy_data != null:
		_apply_enemy_data()
	elif hp <= 0:
		hp = max_hp

	_setup_visuals()
	_last_global_position = global_position
	_has_last_position = true

func _apply_enemy_data() -> void:
	if enemy_data == null:
		return
	speed = enemy_data.speed
	max_hp = enemy_data.max_hp
	hp = enemy_data.max_hp
	reward = enemy_data.reward
	walk_fps = enemy_data.walk_fps
	sprite_pixel_size = enemy_data.sprite_scale.x / BoardProjection.PIXELS_PER_METER
	sprite_foot_offset_px = Vector2(enemy_data.foot_offset.x, -enemy_data.foot_offset.y)
	if enemy_data.walk_side_texture != null:
		walk_side_texture = enemy_data.walk_side_texture
	if enemy_data.walk_front_texture != null:
		walk_front_texture = enemy_data.walk_front_texture
	if enemy_data.walk_back_texture != null:
		walk_back_texture = enemy_data.walk_back_texture
	if is_node_ready():
		_setup_visuals()

func _setup_visuals() -> void:
	if _contact_shadow == null:
		_contact_shadow = Fx25D.create_contact_shadow(shadow_radius_x, shadow_radius_z, 0.78)
		add_child(_contact_shadow)

	if body_sprite == null:
		return

	var side_tex: Texture2D = walk_side_texture if walk_side_texture != null else DEFAULT_SIDE_TEXTURE
	var front_tex: Texture2D = walk_front_texture if walk_front_texture != null else side_tex
	var back_tex: Texture2D = walk_back_texture if walk_back_texture != null else side_tex

	body_sprite.centered = true
	body_sprite.hframes = 4
	body_sprite.vframes = 1
	body_sprite.pixel_size = sprite_pixel_size
	body_sprite.offset = sprite_foot_offset_px
	body_sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	body_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	body_sprite.texture = side_tex

	_mat_side = _get_or_create_material(side_tex, body_sprite.hframes, body_sprite.vframes)
	_mat_front = _get_or_create_material(front_tex, body_sprite.hframes, body_sprite.vframes)
	_mat_back = _get_or_create_material(back_tex, body_sprite.hframes, body_sprite.vframes)
	body_sprite.material_override = _mat_side
	_set_hit_flash(0.0)

func get_hit_flash_value() -> float:
	return _current_flash_value

func get_hit_target_position() -> Vector3:
	return global_position + Vector3(0.0, 0.38, 0.0)

func _process(delta: float) -> void:
	if _is_dead:
		return

	var prev_pos: Vector3 = _last_global_position if _has_last_position else global_position

	_update_hit_flash(delta)

	progress += BoardProjection.px_to_meters(speed) * delta
	var move_delta: Vector3 = global_position - prev_pos
	_last_global_position = global_position
	_has_last_position = true

	_update_walk_animation(delta, move_delta)

	if progress_ratio >= 1.0:
		_is_dead = true
		reached_goal.emit(self)
		queue_free()

func _update_walk_animation(delta: float, move_delta: Vector3) -> void:
	if body_sprite == null or not is_instance_valid(body_sprite):
		return

	_update_facing_from_delta(move_delta)

	var total_frames: int = maxi(1, body_sprite.hframes * body_sprite.vframes)
	if total_frames > 1 and walk_fps > 0.0 and speed > 0.0:
		_anim_timer += delta * walk_fps
		body_sprite.frame = int(floorf(_anim_timer)) % total_frames

func _update_facing_from_delta(move_delta: Vector3) -> void:
	var delta_xz: Vector2 = Vector2(move_delta.x, move_delta.z)
	if delta_xz.length_squared() <= flip_deadzone_m * flip_deadzone_m:
		return

	var abs_x: float = absf(delta_xz.x)
	var desired_tex: Texture2D = walk_side_texture
	var desired_mat: ShaderMaterial = _mat_side
	var desired_flip_h: bool = false

	if delta_xz.y > abs_x * vertical_dominance_ratio and walk_front_texture != null:
		desired_tex = walk_front_texture
		desired_mat = _mat_front
		desired_flip_h = false
	elif delta_xz.y < -abs_x * vertical_dominance_ratio and walk_back_texture != null:
		desired_tex = walk_back_texture
		desired_mat = _mat_back
		desired_flip_h = false
	else:
		desired_tex = walk_side_texture if walk_side_texture != null else body_sprite.texture
		desired_mat = _mat_side
		if abs_x > flip_deadzone_m:
			desired_flip_h = delta_xz.x < 0.0
		else:
			desired_flip_h = body_sprite.flip_h

	if desired_tex != null and body_sprite.texture != desired_tex:
		body_sprite.texture = desired_tex
	if desired_mat != null and body_sprite.material_override != desired_mat:
		body_sprite.material_override = desired_mat
	body_sprite.flip_h = desired_flip_h

func take_damage(amount: int) -> void:
	if _is_dead or amount <= 0:
		return

	hp -= amount
	if hp <= 0:
		_is_dead = true
		hp = 0
		var audio: AudioManager = AudioManager.get_from_tree(get_tree())
		if audio != null:
			audio.play_enemy_die()
		var fx_parent: Node = get_tree().current_scene if get_tree() != null else get_parent()
		if fx_parent != null:
			Fx25D.spawn_death_burst(fx_parent, global_position)
		died.emit(self, reward)
		queue_free()
		return

	_trigger_hit_flash()

func _trigger_hit_flash() -> void:
	_hit_flash_timer = hit_flash_duration
	_set_hit_flash(1.0)

func _update_hit_flash(delta: float) -> void:
	if _hit_flash_timer <= 0.0:
		return
	_hit_flash_timer = maxf(0.0, _hit_flash_timer - delta)
	var ratio: float = _hit_flash_timer / maxf(0.001, hit_flash_duration)
	_set_hit_flash(ratio)

func _set_hit_flash(value: float) -> void:
	_current_flash_value = clampf(value, 0.0, 1.0)
	if body_sprite != null and is_instance_valid(body_sprite):
		body_sprite.set_instance_shader_parameter("hit_flash", _current_flash_value)
