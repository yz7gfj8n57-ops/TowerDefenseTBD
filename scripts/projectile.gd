class_name Projectile
extends Area2D

@export var speed: float = 520.0
@export var hit_distance: float = 16.0
@export var anim_fps: float = 16.0

@onready var sprite: Sprite2D = get_node_or_null("Visuals/Sprite") as Sprite2D

var target: Node2D = null
var damage: int = 10

var _anim_timer: float = 0.0
var _has_target_assigned: bool = false

func _ready() -> void:
	if sprite != null and sprite.texture == null:
		sprite.texture = PixelPlaceholders.get_projectile_texture()

func setup(new_target: Node2D, new_damage: int) -> void:
	target = new_target
	damage = new_damage
	_has_target_assigned = true
	if is_instance_valid(target):
		rotation = (target.global_position - global_position).angle()

func _process(delta: float) -> void:
	_update_animation(delta)

	if not _has_target_assigned:
		return

	if not is_instance_valid(target) or target.is_queued_for_deletion():
		queue_free()
		return

	var to_target: Vector2 = target.global_position - global_position
	var distance: float = to_target.length()
	var step: float = speed * delta

	if distance <= hit_distance or distance <= step:
		var audio: AudioManager = AudioManager.get_from_tree(get_tree())
		if audio != null:
			audio.play_hit()
		if target.has_method("take_damage"):
			target.take_damage(damage)
		queue_free()
		return

	var move_vec: Vector2 = to_target.normalized() * step
	global_position += move_vec
	rotation = move_vec.angle()

func _update_animation(delta: float) -> void:
	if sprite == null:
		return
	var total_frames: int = maxi(1, sprite.hframes * sprite.vframes)
	if total_frames > 1 and anim_fps > 0.0:
		_anim_timer += delta * anim_fps
		sprite.frame = int(floorf(_anim_timer)) % total_frames
