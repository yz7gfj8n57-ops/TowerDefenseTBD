class_name Tower
extends Node2D

const DEFAULT_PROJECTILE_SCENE: PackedScene = preload("res://scenes/projectile.tscn")

@export var tower_data: TowerData
@export var projectile_scene: PackedScene = DEFAULT_PROJECTILE_SCENE
@export var turn_speed: float = 10.0
@export var idle_aim_angle: float = PI * 0.5 # Standardblickwinkel: unten/S (Frame 4)
@export var arcs_idle_fps: float = 10.0
@export var arcs_attack_fps: float = 16.0
@export var arcs_idle_modulate: Color = Color(0.8, 0.95, 1.0, 0.65)
@export var arcs_attack_modulate: Color = Color(1.25, 1.45, 1.6, 1.0)
@export var attack_flash_duration: float = 0.2
@export var light_idle_energy: float = 0.25
@export var light_attack_energy: float = 1.05
@export var light_flash_duration: float = 0.15

@onready var shadow_sprite: Sprite2D = get_node_or_null("Visuals/ShadowRoot/ShadowSprite") as Sprite2D
@onready var shadow_head_sprite: Sprite2D = get_node_or_null("Visuals/ShadowRoot/ShadowHeadSprite") as Sprite2D
@onready var base_sprite: Sprite2D = get_node_or_null("Visuals/BaseSprite") as Sprite2D
@onready var head_sprite: Sprite2D = get_node_or_null("Visuals/HeadSprite") as Sprite2D
@onready var arcs_sprite: Sprite2D = get_node_or_null("Visuals/ArcsSprite") as Sprite2D
@onready var coil_light: PointLight2D = get_node_or_null("Visuals/CoilLight") as PointLight2D
@onready var muzzle: Marker2D = get_node_or_null("Visuals/Muzzle") as Marker2D
@onready var range_area: Area2D = $RangeArea
@onready var range_shape: CollisionShape2D = $RangeArea/RangeShape

var _fire_cooldown: float = 0.0
var _current_target: Node2D = null
var _aim_angle: float = PI * 0.5
var _arcs_anim_timer: float = 0.0
var _attack_flash_timer: float = 0.0
var _light_tween: Tween = null

static func angle_to_8dir_frame(angle_rad: float) -> int:
	# 0 = oben/N (-PI/2), 1 = NO, 2 = rechts/O (0), 3 = SO,
	# 4 = unten/S (+PI/2), 5 = SW, 6 = links/W (PI), 7 = NW
	var shifted: float = fposmod(angle_rad + PI * 0.5, TAU)
	return int(floorf((shifted + PI / 8.0) / (PI * 0.25))) % 8

func setup(data: TowerData) -> void:
	tower_data = data
	if is_node_ready():
		_apply_tower_data()

func _ready() -> void:
	if tower_data == null:
		tower_data = TowerData.new()
	_aim_angle = idle_aim_angle
	_setup_visual_placeholders()
	_apply_tower_data()
	_update_head_frame()

func _setup_visual_placeholders() -> void:
	if base_sprite != null and base_sprite.texture == null:
		base_sprite.texture = PixelPlaceholders.get_tower_base_texture()
	if shadow_sprite != null and shadow_sprite.texture == null and base_sprite != null:
		shadow_sprite.texture = base_sprite.texture
	if head_sprite != null and head_sprite.texture == null:
		head_sprite.texture = PixelPlaceholders.get_tower_turret_texture()
	if shadow_head_sprite != null and shadow_head_sprite.texture == null and head_sprite != null:
		shadow_head_sprite.texture = head_sprite.texture
	if arcs_sprite != null:
		arcs_sprite.modulate = arcs_idle_modulate
	if coil_light != null:
		coil_light.energy = light_idle_energy

func _apply_tower_data() -> void:
	if tower_data == null or range_shape == null:
		return
	var circle: CircleShape2D = range_shape.shape as CircleShape2D
	if circle == null:
		circle = CircleShape2D.new()
	else:
		circle = circle.duplicate() as CircleShape2D
	circle.radius = tower_data.range_px
	range_shape.shape = circle

func _process(delta: float) -> void:
	if tower_data == null:
		return

	if _fire_cooldown > 0.0:
		_fire_cooldown = maxf(0.0, _fire_cooldown - delta)

	_current_target = _find_target()
	if _current_target != null:
		var desired_angle: float = (_current_target.global_position - global_position).angle()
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
		var dir_frame: int = angle_to_8dir_frame(_aim_angle)
		head_sprite.frame = dir_frame
		if shadow_head_sprite != null and shadow_head_sprite.hframes * shadow_head_sprite.vframes >= 8:
			shadow_head_sprite.frame = dir_frame

func _update_arcs_animation(delta: float) -> void:
	if arcs_sprite == null:
		return

	if _attack_flash_timer > 0.0:
		_attack_flash_timer = maxf(0.0, _attack_flash_timer - delta)

	var is_attacking: bool = _attack_flash_timer > 0.0 or _current_target != null
	var fps: float = arcs_attack_fps if _attack_flash_timer > 0.0 else arcs_idle_fps
	var total_frames: int = maxi(1, arcs_sprite.hframes * arcs_sprite.vframes)
	if total_frames > 1 and fps > 0.0:
		_arcs_anim_timer += delta * fps
		arcs_sprite.frame = int(floorf(_arcs_anim_timer)) % total_frames

	if _attack_flash_timer > 0.0:
		arcs_sprite.modulate = arcs_attack_modulate
	elif is_attacking:
		arcs_sprite.modulate = arcs_idle_modulate.lerp(arcs_attack_modulate, 0.35)
	else:
		arcs_sprite.modulate = arcs_idle_modulate

func _find_target() -> Node2D:
	var candidates: Array[Node2D] = _get_enemies_in_range_area()
	if candidates.is_empty():
		candidates = _get_enemies_by_distance()

	var best_target: Node2D = null
	var best_progress: float = -INF
	var best_dist_sq: float = INF

	for enemy: Node2D in candidates:
		if not is_instance_valid(enemy) or enemy.is_queued_for_deletion():
			continue
		if enemy is PathFollow2D:
			var path_enemy: PathFollow2D = enemy as PathFollow2D
			if path_enemy.progress > best_progress:
				best_progress = path_enemy.progress
				best_target = enemy
		elif best_progress == -INF:
			var dist_sq: float = global_position.distance_squared_to(enemy.global_position)
			if dist_sq < best_dist_sq:
				best_dist_sq = dist_sq
				best_target = enemy

	return best_target

func _get_enemies_in_range_area() -> Array[Node2D]:
	var result: Array[Node2D] = []
	if range_area == null:
		return result

	for area: Area2D in range_area.get_overlapping_areas():
		var enemy: Node2D = _extract_enemy_node(area)
		if enemy != null and not result.has(enemy):
			result.append(enemy)

	for body: Node2D in range_area.get_overlapping_bodies():
		var enemy: Node2D = _extract_enemy_node(body)
		if enemy != null and not result.has(enemy):
			result.append(enemy)

	return result

func _extract_enemy_node(node: Node) -> Node2D:
	if node == null:
		return null
	if node.is_in_group("enemies") and node is Node2D:
		return node as Node2D
	var parent_node: Node = node.get_parent()
	if parent_node != null and parent_node.is_in_group("enemies") and parent_node is Node2D:
		return parent_node as Node2D
	return null

func _get_enemies_by_distance() -> Array[Node2D]:
	var result: Array[Node2D] = []
	var max_dist_sq: float = tower_data.range_px * tower_data.range_px
	for node: Node in get_tree().get_nodes_in_group("enemies"):
		if node is Node2D and is_instance_valid(node) and not node.is_queued_for_deletion():
			var enemy: Node2D = node as Node2D
			if global_position.distance_squared_to(enemy.global_position) <= max_dist_sq:
				result.append(enemy)
	return result

func _fire_at(target: Node2D) -> void:
	if projectile_scene == null:
		return
	var projectile: Projectile = projectile_scene.instantiate() as Projectile
	if projectile == null:
		return

	_attack_flash_timer = attack_flash_duration
	_trigger_coil_light_flash()

	var parent_node: Node = get_parent() if get_parent() != null else get_tree().current_scene
	parent_node.add_child(projectile)
	projectile.global_position = muzzle.global_position if muzzle != null else global_position
	projectile.setup(target, tower_data.damage)

	var audio: AudioManager = AudioManager.get_from_tree(get_tree())
	if audio != null:
		audio.play_shoot()

func _trigger_coil_light_flash() -> void:
	if coil_light == null or not is_inside_tree():
		return
	if _light_tween != null and _light_tween.is_valid():
		_light_tween.kill()
	coil_light.energy = light_attack_energy
	_light_tween = create_tween()
	_light_tween.tween_property(coil_light, "energy", light_idle_energy, light_flash_duration).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
