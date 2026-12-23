extends PathFollow2D

signal reached_goal(enemy: Node)
signal died(enemy: Node, reward: int)

const DEFAULT_SIDE_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk.png")
const DEFAULT_FRONT_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk_front.png")
const DEFAULT_BACK_TEXTURE: Texture2D = preload("res://assets/sprites/enemy_clockwork_walk_back.png")

@export var enemy_data: EnemyData
@export var speed: float = 140.0 # Pixel pro Sekunde
@export var max_hp: int = 30
@export var hp: int = 30
@export var reward: int = 15
@export var hit_flash_duration: float = 0.09
@export var hit_flash_color: Color = Color(10.0, 10.0, 10.0, 1.0)
@export var walk_fps: float = 8.0
@export var flip_deadzone_px: float = 0.1
@export var vertical_dominance_ratio: float = 1.15
@export var walk_side_texture: Texture2D = DEFAULT_SIDE_TEXTURE
@export var walk_front_texture: Texture2D = DEFAULT_FRONT_TEXTURE
@export var walk_back_texture: Texture2D = DEFAULT_BACK_TEXTURE

@onready var visuals: Node2D = $Visuals
@onready var shadow_sprite: Sprite2D = get_node_or_null("Visuals/ShadowSprite") as Sprite2D
@onready var body_sprite: Sprite2D = get_node_or_null("Visuals/Sprite") as Sprite2D
@onready var body_polygon: Polygon2D = get_node_or_null("Visuals/Polygon2D") as Polygon2D

var _is_dead: bool = false
var _hit_flash_timer: float = 0.0
var _base_sprite_modulate: Color = Color.WHITE
var _base_body_color: Color = Color.WHITE
var _detached_visuals: Node2D = null
var _anim_timer: float = 0.0
var _last_global_position: Vector2 = Vector2.ZERO
var _has_last_position: bool = false

func setup(data: EnemyData) -> void:
	enemy_data = data
	if is_node_ready():
		_apply_enemy_data()

func _ready() -> void:
	add_to_group("enemies")
	if enemy_data != null:
		_apply_enemy_data()
	elif hp <= 0:
		hp = max_hp
	if body_sprite != null:
		if body_sprite.texture == null:
			body_sprite.texture = walk_side_texture if walk_side_texture != null else PixelPlaceholders.get_enemy_texture()
		_base_sprite_modulate = body_sprite.modulate
		_sync_shadow_sprite()
	if body_polygon != null:
		_base_body_color = body_polygon.color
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
	if enemy_data.walk_side_texture != null:
		walk_side_texture = enemy_data.walk_side_texture
	if enemy_data.walk_front_texture != null:
		walk_front_texture = enemy_data.walk_front_texture
	if enemy_data.walk_back_texture != null:
		walk_back_texture = enemy_data.walk_back_texture
	if body_sprite != null:
		body_sprite.scale = enemy_data.sprite_scale
		body_sprite.offset = enemy_data.foot_offset
		if walk_side_texture != null:
			body_sprite.texture = walk_side_texture
	if shadow_sprite != null:
		shadow_sprite.scale = Vector2(enemy_data.sprite_scale.x, enemy_data.sprite_scale.y * 0.35)
		shadow_sprite.offset = enemy_data.foot_offset
	_sync_shadow_sprite()

func attach_visuals_to_ysort(y_sort_root: Node2D) -> void:
	if y_sort_root == null or visuals == null or _detached_visuals != null:
		return
	visuals.reparent(y_sort_root, true)
	visuals.scale = Vector2.ONE
	visuals.global_position = global_position
	_detached_visuals = visuals

func _process(delta: float) -> void:
	if _is_dead:
		return

	var prev_pos: Vector2 = _last_global_position if _has_last_position else global_position

	_update_hit_flash(delta)

	progress += speed * delta
	var move_delta: Vector2 = global_position - prev_pos
	_last_global_position = global_position
	_has_last_position = true

	_update_walk_animation(delta, move_delta)
	_sync_detached_visuals()

	if progress_ratio >= 1.0:
		_is_dead = true
		reached_goal.emit(self)
		_cleanup_detached_visuals()
		queue_free()

func _update_walk_animation(delta: float, move_delta: Vector2) -> void:
	if body_sprite == null or not is_instance_valid(body_sprite):
		return

	_update_facing_from_delta(move_delta)

	var total_frames: int = maxi(1, body_sprite.hframes * body_sprite.vframes)
	if total_frames > 1 and walk_fps > 0.0 and speed > 0.0:
		_anim_timer += delta * walk_fps
		body_sprite.frame = int(floorf(_anim_timer)) % total_frames

	_sync_shadow_sprite()

func _update_facing_from_delta(move_delta: Vector2) -> void:
	if move_delta.length_squared() <= flip_deadzone_px * flip_deadzone_px:
		return

	var abs_x: float = absf(move_delta.x)
	var desired_texture: Texture2D = walk_side_texture
	var desired_flip_h: bool = false

	if move_delta.y > abs_x * vertical_dominance_ratio and walk_front_texture != null:
		desired_texture = walk_front_texture
		desired_flip_h = false
	elif move_delta.y < -abs_x * vertical_dominance_ratio and walk_back_texture != null:
		desired_texture = walk_back_texture
		desired_flip_h = false
	else:
		desired_texture = walk_side_texture if walk_side_texture != null else body_sprite.texture
		if abs_x > flip_deadzone_px:
			desired_flip_h = move_delta.x < 0.0
		else:
			desired_flip_h = body_sprite.flip_h

	if desired_texture != null and body_sprite.texture != desired_texture:
		body_sprite.texture = desired_texture
	body_sprite.flip_h = desired_flip_h

func _sync_shadow_sprite() -> void:
	if shadow_sprite == null or not is_instance_valid(shadow_sprite):
		return
	if body_sprite == null or not is_instance_valid(body_sprite):
		return
	if shadow_sprite.texture != body_sprite.texture:
		shadow_sprite.texture = body_sprite.texture
	shadow_sprite.hframes = body_sprite.hframes
	shadow_sprite.vframes = body_sprite.vframes
	shadow_sprite.flip_h = body_sprite.flip_h
	shadow_sprite.offset = body_sprite.offset
	var shadow_frames: int = maxi(1, shadow_sprite.hframes * shadow_sprite.vframes)
	if shadow_frames > 1:
		shadow_sprite.frame = body_sprite.frame % shadow_frames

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
		died.emit(self, reward)
		_cleanup_detached_visuals()
		queue_free()
		return

	_trigger_hit_flash()

func _trigger_hit_flash() -> void:
	_hit_flash_timer = hit_flash_duration
	if body_sprite != null and is_instance_valid(body_sprite):
		body_sprite.modulate = hit_flash_color
	if body_polygon != null and is_instance_valid(body_polygon):
		body_polygon.color = hit_flash_color

func _update_hit_flash(delta: float) -> void:
	if _hit_flash_timer <= 0.0:
		return
	_hit_flash_timer = maxf(0.0, _hit_flash_timer - delta)
	if _hit_flash_timer <= 0.0:
		if body_sprite != null and is_instance_valid(body_sprite):
			body_sprite.modulate = _base_sprite_modulate
		if body_polygon != null and is_instance_valid(body_polygon):
			body_polygon.color = _base_body_color

func _sync_detached_visuals() -> void:
	if _detached_visuals != null and is_instance_valid(_detached_visuals):
		_detached_visuals.global_position = global_position

func _cleanup_detached_visuals() -> void:
	if _detached_visuals != null and is_instance_valid(_detached_visuals):
		_detached_visuals.queue_free()
	_detached_visuals = null

func _exit_tree() -> void:
	_cleanup_detached_visuals()
