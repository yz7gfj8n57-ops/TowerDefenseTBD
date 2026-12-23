class_name Tower25D
extends Node3D

const DEFAULT_PROJECTILE_SCENE: PackedScene = preload("res://scenes/projectile_25d.tscn")
const SPRITE_SHADER: Shader = preload("res://shaders/sprite_25d.gdshader")
const TESLA_BASE_TEX: Texture2D = preload("res://assets/sprites/tower_tesla_base.png")
const TESLA_HEAD_TEX: Texture2D = preload("res://assets/sprites/tower_tesla_head_8dir_sheet.png")
const TESLA_ARCS_TEX: Texture2D = preload("res://assets/sprites/tower_tesla_arcs_sheet.png")

static var _base_shader_mat: ShaderMaterial = null
static var _head_shader_mat: ShaderMaterial = null
static var _arcs_mat: StandardMaterial3D = null

@export var tower_data: TowerData
@export var projectile_scene: PackedScene = DEFAULT_PROJECTILE_SCENE
@export var turn_speed: float = 10.0
@export var idle_aim_angle: float = PI * 0.5 # Standardblickwinkel: S (Frame 4)
@export var arcs_idle_fps: float = 10.0
@export var arcs_attack_fps: float = 18.0
@export var attack_flash_duration: float = 0.20
@export var light_idle_energy: float = 0.75
@export var light_attack_energy: float = 3.20
@export var light_flash_duration: float = 0.16

@onready var visuals: Node3D = $Visuals
@onready var base_sprite: Sprite3D = $Visuals/BaseSprite
@onready var head_sprite: Sprite3D = $Visuals/HeadSprite
@onready var arcs_sprite: Sprite3D = $Visuals/ArcsSprite
@onready var coil_light: OmniLight3D = $Visuals/CoilLight
@onready var muzzle: Marker3D = $Visuals/Muzzle

var _fire_cooldown: float = 0.0
var _current_target: Node3D = null
var _aim_angle: float = PI * 0.5
var _arcs_anim_timer: float = 0.0
var _attack_flash_timer: float = 0.0
var _light_tween: Tween = null
var _recoil_tween: Tween = null
var _contact_shadow: MeshInstance3D = null

static func _get_base_material() -> ShaderMaterial:
	if _base_shader_mat != null:
		return _base_shader_mat
	var mat: ShaderMaterial = ShaderMaterial.new()
	mat.shader = SPRITE_SHADER
	mat.set_shader_parameter("albedo_texture", TESLA_BASE_TEX)
	mat.set_shader_parameter("sheet_frames", Vector2(1.0, 1.0))
	mat.set_shader_parameter("tilt_toward_camera", 0.30)
	mat.set_shader_parameter("alpha_scissor", 0.42)
	mat.set_shader_parameter("z_layer_bias", 0.0)
	mat.set_shader_parameter("outline_width_px", 2.0)
	mat.set_shader_parameter("rim_strength", 0.40)
	mat.set_shader_parameter("rim_color", Color(1.0, 0.88, 0.65, 1.0))
	_base_shader_mat = mat
	return _base_shader_mat

static func _get_head_material() -> ShaderMaterial:
	if _head_shader_mat != null:
		return _head_shader_mat
	var mat: ShaderMaterial = ShaderMaterial.new()
	mat.shader = SPRITE_SHADER
	mat.set_shader_parameter("albedo_texture", TESLA_HEAD_TEX)
	mat.set_shader_parameter("sheet_frames", Vector2(8.0, 1.0))
	mat.set_shader_parameter("tilt_toward_camera", 0.30)
	mat.set_shader_parameter("alpha_scissor", 0.42)
	mat.set_shader_parameter("z_layer_bias", 0.04)
	mat.set_shader_parameter("outline_width_px", 1.8)
	mat.set_shader_parameter("rim_strength", 0.45)
	mat.set_shader_parameter("rim_color", Color(0.70, 0.94, 1.0, 1.0))
	_head_shader_mat = mat
	return _head_shader_mat

static func _get_arcs_material() -> StandardMaterial3D:
	if _arcs_mat != null:
		return _arcs_mat
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	mat.albedo_texture = TESLA_ARCS_TEX
	mat.albedo_color = Color(0.75, 0.96, 1.0, 0.85)
	mat.emission_enabled = true
	mat.emission = Color(0.45, 0.92, 1.0, 1.0)
	mat.emission_energy_multiplier = 2.6
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.render_priority = 2
	_arcs_mat = mat
	return _arcs_mat

func setup(data: TowerData) -> void:
	tower_data = data

func _ready() -> void:
	if tower_data == null:
		tower_data = TowerData.new()
	_aim_angle = idle_aim_angle
	_setup_visuals()
	_update_head_frame()

func _setup_visuals() -> void:
	if _contact_shadow == null:
		_contact_shadow = Fx25D.create_contact_shadow(0.54, 0.42, 0.82)
		add_child(_contact_shadow)

	if base_sprite != null:
		base_sprite.texture = TESLA_BASE_TEX
		base_sprite.pixel_size = 0.00052
		base_sprite.offset = Vector2(0.0, 756.0)
		base_sprite.material_override = _get_base_material()
		base_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON

	if head_sprite != null:
		head_sprite.texture = TESLA_HEAD_TEX
		head_sprite.hframes = 8
		head_sprite.vframes = 1
		head_sprite.pixel_size = 0.00125
		head_sprite.offset = Vector2(0.0, 283.0)
		head_sprite.position = Vector3(0.0, 0.42, 0.0)
		head_sprite.material_override = _get_head_material()
		head_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON

	if arcs_sprite != null:
		arcs_sprite.texture = TESLA_ARCS_TEX
		arcs_sprite.hframes = 4
		arcs_sprite.vframes = 1
		arcs_sprite.pixel_size = 0.00095
		arcs_sprite.position = Vector3(0.0, 0.98, 0.06)
		arcs_sprite.material_override = _get_arcs_material()
		arcs_sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	if coil_light != null:
		coil_light.light_energy = light_idle_energy

func _process(delta: float) -> void:
	if tower_data == null:
		return

	if _fire_cooldown > 0.0:
		_fire_cooldown = maxf(0.0, _fire_cooldown - delta)

	_current_target = _find_target()
	if _current_target != null:
		var delta_xz: Vector2 = Vector2(
			_current_target.global_position.x - global_position.x,
			_current_target.global_position.z - global_position.z
		)
		var desired_angle: float = delta_xz.angle()
		var weight: float = 1.0 - exp(-turn_speed * delta)
		_aim_angle = lerp_angle(_aim_angle, desired_angle, weight)
		_update_head_frame()

		if _fire_cooldown <= 0.0:
			_fire_at(_current_target)
			_fire_cooldown = tower_data.fire_interval
	else:
		_update_head_frame()

	_update_arcs_animation(delta)

func _update_head_frame() -> void:
	if head_sprite == null:
		return
	var total_frames: int = maxi(1, head_sprite.hframes * head_sprite.vframes)
	if total_frames >= 8:
		head_sprite.frame = Tower.angle_to_8dir_frame(_aim_angle)

func _update_arcs_animation(delta: float) -> void:
	if arcs_sprite == null:
		return
	if _attack_flash_timer > 0.0:
		_attack_flash_timer = maxf(0.0, _attack_flash_timer - delta)

	var fps: float = arcs_attack_fps if _attack_flash_timer > 0.0 else arcs_idle_fps
	var total_frames: int = maxi(1, arcs_sprite.hframes * arcs_sprite.vframes)
	if total_frames > 1 and fps > 0.0:
		_arcs_anim_timer += delta * fps
		arcs_sprite.frame = int(floorf(_arcs_anim_timer)) % total_frames

	var pulse: float = 1.25 if _attack_flash_timer > 0.0 else (1.05 if _current_target != null else 0.88)
	arcs_sprite.scale = Vector3.ONE * pulse

func _find_target() -> Node3D:
	var max_range_m: float = BoardProjection.px_to_meters(tower_data.range_px)
	var max_dist_sq: float = max_range_m * max_range_m
	var best_target: Node3D = null
	var best_progress: float = -INF
	var best_dist_sq: float = INF

	for node: Node in get_tree().get_nodes_in_group("enemies"):
		if not (node is Node3D) or not is_instance_valid(node) or node.is_queued_for_deletion():
			continue
		var enemy: Node3D = node as Node3D
		var dx: float = enemy.global_position.x - global_position.x
		var dz: float = enemy.global_position.z - global_position.z
		var dist_sq: float = dx * dx + dz * dz
		if dist_sq > max_dist_sq:
			continue
		if enemy is PathFollow3D:
			var pf: PathFollow3D = enemy as PathFollow3D
			if pf.progress > best_progress:
				best_progress = pf.progress
				best_target = enemy
		elif best_progress == -INF and dist_sq < best_dist_sq:
			best_dist_sq = dist_sq
			best_target = enemy

	return best_target

func _fire_at(target: Node3D) -> void:
	if projectile_scene == null:
		return
	var projectile: Projectile25D = projectile_scene.instantiate() as Projectile25D
	if projectile == null:
		return

	_attack_flash_timer = attack_flash_duration
	_trigger_coil_light_flash()
	_trigger_recoil_juice()

	var spawn_parent: Node = get_parent() if get_parent() != null else get_tree().current_scene
	var muzzle_pos: Vector3 = muzzle.global_position if muzzle != null else (global_position + Vector3(0.0, 1.08, 0.0))
	spawn_parent.add_child(projectile)
	projectile.global_position = muzzle_pos
	projectile.setup(target, tower_data.damage)

	Fx25D.spawn_hit_sparks(spawn_parent, muzzle_pos, true)

	var audio: AudioManager = AudioManager.get_from_tree(get_tree())
	if audio != null:
		audio.play_shoot()

func _trigger_coil_light_flash() -> void:
	if coil_light == null or not is_inside_tree():
		return
	if _light_tween != null and _light_tween.is_valid():
		_light_tween.kill()
	coil_light.light_energy = light_attack_energy
	_light_tween = create_tween()
	_light_tween.tween_property(coil_light, "light_energy", light_idle_energy, light_flash_duration).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)

func _trigger_recoil_juice() -> void:
	if visuals == null or not is_inside_tree():
		return
	if _recoil_tween != null and _recoil_tween.is_valid():
		_recoil_tween.kill()
	visuals.scale = Vector3(1.10, 0.88, 1.10)
	_recoil_tween = create_tween()
	_recoil_tween.tween_property(visuals, "scale", Vector3(0.96, 1.06, 0.96), 0.08).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	_recoil_tween.tween_property(visuals, "scale", Vector3.ONE, 0.12).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
