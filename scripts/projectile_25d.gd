class_name Projectile25D
extends Node3D

const ORB_TEX: Texture2D = preload("res://assets/sprites/projectile_tesla_orb_sheet.png")

static var _orb_mat: StandardMaterial3D = null

@export var speed_px: float = 540.0
@export var hit_distance_m: float = 0.18
@export var anim_fps: float = 18.0

@onready var sprite: Sprite3D = $Sprite3D
@onready var orb_light: OmniLight3D = get_node_or_null("OrbLight") as OmniLight3D

var target: Node3D = null
var damage: int = 10

var _anim_timer: float = 0.0
var _has_target_assigned: bool = false

static func _get_orb_material() -> StandardMaterial3D:
	if _orb_mat != null:
		return _orb_mat
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	mat.albedo_texture = ORB_TEX
	mat.albedo_color = Color(0.85, 0.98, 1.0, 1.0)
	mat.emission_enabled = true
	mat.emission = Color(0.45, 0.94, 1.0, 1.0)
	mat.emission_energy_multiplier = 3.2
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.render_priority = 3
	_orb_mat = mat
	return _orb_mat

func _ready() -> void:
	if sprite != null:
		sprite.texture = ORB_TEX
		sprite.hframes = 4
		sprite.vframes = 1
		sprite.pixel_size = 0.00052
		sprite.material_override = _get_orb_material()
		sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func setup(new_target: Node3D, new_damage: int) -> void:
	target = new_target
	damage = new_damage
	_has_target_assigned = true

func _process(delta: float) -> void:
	_update_animation(delta)

	if not _has_target_assigned:
		return

	if not is_instance_valid(target) or target.is_queued_for_deletion():
		queue_free()
		return

	var aim_point: Vector3 = target.get_hit_target_position() if target.has_method("get_hit_target_position") else (target.global_position + Vector3(0.0, 0.38, 0.0))
	var to_target: Vector3 = aim_point - global_position
	var distance: float = to_target.length()
	var step: float = BoardProjection.px_to_meters(speed_px) * delta

	if distance <= hit_distance_m or distance <= step:
		var audio: AudioManager = AudioManager.get_from_tree(get_tree())
		if audio != null:
			audio.play_hit()
		var fx_parent: Node = get_parent() if get_parent() != null else get_tree().current_scene
		if fx_parent != null:
			Fx25D.spawn_hit_sparks(fx_parent, aim_point, true)
			Fx25D.spawn_hit_sparks(fx_parent, aim_point, false)
		if target.has_method("take_damage"):
			target.take_damage(damage)
		queue_free()
		return

	global_position += to_target.normalized() * step

func _update_animation(delta: float) -> void:
	if sprite == null:
		return
	var total_frames: int = maxi(1, sprite.hframes * sprite.vframes)
	if total_frames > 1 and anim_fps > 0.0:
		_anim_timer += delta * anim_fps
		sprite.frame = int(floorf(_anim_timer)) % total_frames
