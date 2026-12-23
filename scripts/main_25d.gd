extends Node3D

signal gold_changed(new_gold: int)
signal base_hp_changed(new_hp: int)
signal wave_changed(new_wave: int)
signal game_over_triggered(reached_wave: int)

const ENEMY_25D_SCENE: PackedScene = preload("res://scenes/enemy_25d.tscn")
const SPRINTER_25D_SCENE: PackedScene = preload("res://scenes/enemy_sprinter_25d.tscn")
const TOWER_25D_SCENE: PackedScene = preload("res://scenes/tower_25d.tscn")
const DECO_PROP_3D_SCENE: PackedScene = preload("res://scenes/deco_prop_3d.tscn")
const HUD_SCENE: PackedScene = preload("res://scenes/hud.tscn")
const TERRAIN_SHADER: Shader = preload("res://shaders/terrain_ground.gdshader")
const ROAD_STONE_SHADER: Shader = preload("res://shaders/road_stone.gdshader")
const GROUND_ALBEDO_PATH: String = "res://assets/textures_3d/ground_seamless_albedo.png"
const GROUND_NORMAL_PATH: String = "res://assets/textures_3d/ground_seamless_normal.png"
const GROUND_ROUGH_PATH: String = "res://assets/textures_3d/ground_seamless_roughness.png"
const PLAYFIELD_AO_PATH: String = "res://assets/textures_3d/playfield_ao.png"
const ROAD_ALBEDO_PATH: String = "res://assets/textures_3d/road_stone_albedo.png"
const ROAD_NORMAL_PATH: String = "res://assets/textures_3d/road_stone_normal.png"
const ROAD_ROUGH_PATH: String = "res://assets/textures_3d/road_stone_roughness.png"

# Exact 15 DecoProp placements mirrored from scenes/main.tscn
const DECO_LAYOUT: Array[Dictionary] = [
	{"name": "DecoBush_TL", "pos": Vector2(46, 212), "type": DecoProp.PropType.MOSS_BUSH, "scale": 0.92, "yaw": 12.0},
	{"name": "DecoLantern_Entry", "pos": Vector2(204, 146), "type": DecoProp.PropType.GAS_LANTERN, "scale": 1.0, "yaw": 18.0},
	{"name": "DecoBush_TC", "pos": Vector2(468, 152), "type": DecoProp.PropType.MOSS_BUSH, "scale": 0.85, "yaw": -25.0},
	{"name": "DecoValve_TC", "pos": Vector2(540, 148), "type": DecoProp.PropType.STEAM_VALVE, "scale": 0.95, "yaw": 0.0},
	{"name": "DecoTank_TC", "pos": Vector2(610, 152), "type": DecoProp.PropType.PRESSURE_TANK, "scale": 0.95, "yaw": -14.0},
	{"name": "DecoBush_BL", "pos": Vector2(66, 468), "type": DecoProp.PropType.MOSS_BUSH, "scale": 0.90, "yaw": 140.0},
	{"name": "DecoGear_BL", "pos": Vector2(126, 548), "type": DecoProp.PropType.RUSTED_GEAR, "scale": 0.98, "yaw": 16.0},
	{"name": "DecoCrates_BL", "pos": Vector2(216, 586), "type": DecoProp.PropType.CRATE_STACK, "scale": 0.92, "yaw": -10.0},
	{"name": "DecoLantern_Bottom", "pos": Vector2(500, 672), "type": DecoProp.PropType.GAS_LANTERN, "scale": 1.0, "yaw": -8.0},
	{"name": "DecoBush_BC", "pos": Vector2(746, 678), "type": DecoProp.PropType.MOSS_BUSH, "scale": 0.86, "yaw": 165.0},
	{"name": "DecoTank_R", "pos": Vector2(890, 654), "type": DecoProp.PropType.PRESSURE_TANK, "scale": 0.92, "yaw": 20.0},
	{"name": "DecoValve_R", "pos": Vector2(962, 660), "type": DecoProp.PropType.STEAM_VALVE, "scale": 0.90, "yaw": 180.0},
	{"name": "DecoLantern_TR", "pos": Vector2(1078, 134), "type": DecoProp.PropType.GAS_LANTERN, "scale": 1.0, "yaw": -22.0},
	{"name": "DecoGear_TR", "pos": Vector2(1214, 158), "type": DecoProp.PropType.RUSTED_GEAR, "scale": 0.90, "yaw": -145.0},
	{"name": "DecoCrates_TR", "pos": Vector2(1224, 246), "type": DecoProp.PropType.CRATE_STACK, "scale": 0.92, "yaw": 24.0},
]

@export var starting_gold: int = 100
@export var starting_base_hp: int = 100
@export var default_tower_data: TowerData
@export var base_enemies_per_wave: int = 5
@export var enemies_increment_per_wave: int = 2
@export var sprinter_start_wave: int = 2
@export_range(0.0, 1.0, 0.05) var sprinter_spawn_ratio: float = 0.25
@export var spawn_interval: float = 1.5
@export var min_tower_path_distance: float = 48.0
@export var min_tower_spacing: float = 48.0
@export var touch_confirm_radius: float = 48.0
@export var touch_preview_screen_y_offset: float = -48.0
@export var touch_drag_threshold_px: float = 16.0
@export var touch_hold_place_delay: float = 0.25

@onready var camera_3d: Camera3D = $Camera3D
@onready var diorama_board: Node3D = get_node_or_null("DioramaBoard") as Node3D
@onready var enemy_path_3d: Path3D = $EnemyPath3D
@onready var props_root: Node3D = $Props3D
@onready var towers_root: Node3D = $Towers3D
@onready var effects_root: Node3D = $Effects3D

var spawn_timer: float = 0.0
var enemies_to_spawn: int = 0
var active_enemies: int = 0
var current_wave: int = 0
var base_hp: int = 100
var gold: int = 0
var selected_tower_data: TowerData = null

var _hud: HUD = null
var _audio_manager: AudioManager = null
var _tower_ghost: TowerGhost25D = null
var _path_world_points_2d: PackedVector2Array = PackedVector2Array()
var _wave_running: bool = false
var _is_game_over: bool = false
var _wave_spawn_queue: Array[PackedScene] = []

var _mouse_hover_active: bool = false
var _mouse_hover_pos_2d: Vector2 = Vector2.ZERO
var _touch_preview_active: bool = false
var _touch_preview_pos_2d: Vector2 = Vector2.ZERO
var _active_touch_index: int = -1
var _touch_press_screen_pos: Vector2 = Vector2.ZERO
var _touch_is_dragging: bool = false
var _touch_hold_time: float = 0.0

func _ready() -> void:
	gold = starting_gold
	base_hp = starting_base_hp
	selected_tower_data = null
	if default_tower_data == null:
		default_tower_data = TowerData.new()

	_apply_diorama_material_upgrades()
	_setup_path_3d()
	_setup_deco_props_3d()
	_setup_portal_steam()
	_setup_audio_manager()
	_setup_tower_ghost()
	_setup_hud()

	gold_changed.emit(gold)
	base_hp_changed.emit(base_hp)
	wave_changed.emit(current_wave)

func _apply_diorama_material_upgrades() -> void:
	if diorama_board == null:
		return

	var terrain_mat: ShaderMaterial = null
	if ResourceLoader.exists(GROUND_ALBEDO_PATH):
		terrain_mat = ShaderMaterial.new()
		terrain_mat.shader = TERRAIN_SHADER
		terrain_mat.set_shader_parameter("albedo_tex", load(GROUND_ALBEDO_PATH))
		if ResourceLoader.exists(GROUND_NORMAL_PATH):
			terrain_mat.set_shader_parameter("normal_tex", load(GROUND_NORMAL_PATH))
		if ResourceLoader.exists(GROUND_ROUGH_PATH):
			terrain_mat.set_shader_parameter("roughness_tex", load(GROUND_ROUGH_PATH))
		if ResourceLoader.exists(PLAYFIELD_AO_PATH):
			terrain_mat.set_shader_parameter("playfield_ao_tex", load(PLAYFIELD_AO_PATH))

	var road_mat: ShaderMaterial = null
	if ResourceLoader.exists(ROAD_ALBEDO_PATH):
		road_mat = ShaderMaterial.new()
		road_mat.shader = ROAD_STONE_SHADER
		road_mat.set_shader_parameter("albedo_tex", load(ROAD_ALBEDO_PATH))
		if ResourceLoader.exists(ROAD_NORMAL_PATH):
			road_mat.set_shader_parameter("normal_tex", load(ROAD_NORMAL_PATH))
		if ResourceLoader.exists(ROAD_ROUGH_PATH):
			road_mat.set_shader_parameter("roughness_tex", load(ROAD_ROUGH_PATH))

	for mi: MeshInstance3D in _collect_mesh_instances(diorama_board):
		if (mi.name == "TurfDeck" or mi.name == "SurroundingTerrain") and terrain_mat != null:
			mi.material_override = terrain_mat
		elif mi.name == "PathRoad" and road_mat != null:
			mi.material_override = road_mat
		else:
			if mi.name == "MeadowGrassCards":
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_enable_anisotropy_on_mesh(mi)

func _collect_mesh_instances(root_node: Node) -> Array[MeshInstance3D]:
	var out: Array[MeshInstance3D] = []
	for child: Node in root_node.get_children():
		if child is MeshInstance3D:
			out.append(child as MeshInstance3D)
		out.append_array(_collect_mesh_instances(child))
	return out

func _enable_anisotropy_on_mesh(mi: MeshInstance3D) -> void:
	if mi == null or mi.mesh == null:
		return
	var is_foliage_card: bool = mi.name.contains("Foliage") or mi.name.contains("GrassCards") or mi.name.contains("Moss")
	for surf_idx: int in range(mi.mesh.get_surface_count()):
		var mat: Material = mi.get_active_material(surf_idx)
		if mat is StandardMaterial3D:
			var sm: StandardMaterial3D = mat as StandardMaterial3D
			sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			if is_foliage_card:
				sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
				sm.alpha_scissor_threshold = 0.40
				sm.cull_mode = BaseMaterial3D.CULL_DISABLED
				sm.vertex_color_use_as_albedo = true

func _setup_path_3d() -> void:
	_path_world_points_2d = BoardProjection.get_enemy_path_points_2d()
	if enemy_path_3d != null:
		enemy_path_3d.curve = BoardProjection.build_enemy_curve_3d(BoardProjection.ROAD_Y)

func _setup_deco_props_3d() -> void:
	if props_root == null or props_root.get_child_count() > 0:
		return
	for item: Dictionary in DECO_LAYOUT:
		var prop: DecoProp3D = DECO_PROP_3D_SCENE.instantiate() as DecoProp3D
		if prop == null:
			continue
		prop.name = str(item["name"])
		var pos_2d: Vector2 = item["pos"] as Vector2
		var surf_y: float = BoardProjection.get_surface_height_at_2d(pos_2d)
		prop.position = BoardProjection.to_world(pos_2d, surf_y)
		prop.setup(
			int(item["type"]) as DecoProp.PropType,
			float(item["scale"]),
			float(item["yaw"])
		)
		props_root.add_child(prop)

func _setup_portal_steam() -> void:
	if get_node_or_null("EntryPortalSteam") != null:
		return
	var steam: GPUParticles3D = Fx25D.create_steam_vent()
	steam.name = "EntryPortalSteam"
	steam.position = Vector3(-6.48, 0.62, -2.62)
	steam.amount = 14
	add_child(steam)

func _setup_audio_manager() -> void:
	_audio_manager = get_node_or_null("AudioManager") as AudioManager
	if _audio_manager == null:
		_audio_manager = AudioManager.new()
		_audio_manager.name = "AudioManager"
		add_child(_audio_manager)

func _setup_tower_ghost() -> void:
	_tower_ghost = get_node_or_null("TowerGhost25D") as TowerGhost25D
	if _tower_ghost == null:
		_tower_ghost = TowerGhost25D.new()
		_tower_ghost.name = "TowerGhost25D"
		add_child(_tower_ghost)

func _setup_hud() -> void:
	_hud = get_node_or_null("HUD") as HUD
	if _hud == null:
		_hud = HUD_SCENE.instantiate() as HUD
		if _hud != null:
			_hud.name = "HUD"
			add_child(_hud)

	if _hud == null:
		return

	gold_changed.connect(_hud.update_gold)
	base_hp_changed.connect(_hud.update_base_hp)
	wave_changed.connect(_hud.update_wave)
	_hud.next_wave_requested.connect(start_next_wave)
	_hud.restart_requested.connect(reset_game_state)
	_hud.tower_selected.connect(select_tower_for_build)
	_hud.build_confirmed.connect(_on_build_confirmed)
	_hud.build_cancelled.connect(cancel_build_mode)
	_hud.setup_build_bar(default_tower_data)
	_hud.set_next_wave_enabled(true)
	_hud.hide_game_over()

func build_wave_spawn_queue(wave_number: int) -> Array[PackedScene]:
	var total_count: int = maxi(1, base_enemies_per_wave + (wave_number - 1) * enemies_increment_per_wave)
	var queue: Array[PackedScene] = []
	queue.resize(total_count)
	for i: int in range(total_count):
		queue[i] = ENEMY_25D_SCENE

	if wave_number >= sprinter_start_wave and sprinter_spawn_ratio > 0.0 and total_count > 1:
		var sprinter_count: int = clampi(
			int(roundf(float(total_count) * sprinter_spawn_ratio)),
			1,
			total_count - 1
		)
		var stride: float = float(total_count) / float(sprinter_count)
		for s: int in range(sprinter_count):
			var idx: int = clampi(int(floorf((float(s) + 0.5) * stride)), 0, total_count - 1)
			queue[idx] = SPRINTER_25D_SCENE

	return queue

func start_next_wave() -> void:
	if _wave_running or _is_game_over:
		return

	current_wave += 1
	_wave_spawn_queue = build_wave_spawn_queue(current_wave)
	enemies_to_spawn = _wave_spawn_queue.size()
	spawn_timer = spawn_interval
	_wave_running = true
	wave_changed.emit(current_wave)
	if _audio_manager != null:
		_audio_manager.play_wave_start()
	if _hud != null:
		_hud.set_next_wave_enabled(false)

func reset_game_state() -> void:
	_is_game_over = false
	_wave_running = false
	_wave_spawn_queue.clear()
	enemies_to_spawn = 0
	active_enemies = 0
	current_wave = 0
	spawn_timer = 0.0
	gold = starting_gold
	base_hp = starting_base_hp

	cancel_build_mode()

	if enemy_path_3d != null:
		for child: Node in enemy_path_3d.get_children():
			child.set_process(false)
			child.queue_free()

	if towers_root != null:
		for child: Node in towers_root.get_children():
			child.set_process(false)
			child.queue_free()

	if effects_root != null:
		for child: Node in effects_root.get_children():
			child.queue_free()

	if _hud != null:
		_hud.hide_game_over()
		_hud.set_next_wave_enabled(true)

	gold_changed.emit(gold)
	base_hp_changed.emit(base_hp)
	wave_changed.emit(current_wave)

func select_tower_for_build(tower_data: TowerData) -> void:
	if _is_game_over or tower_data == null:
		cancel_build_mode()
		return

	selected_tower_data = tower_data
	_mouse_hover_active = false
	_touch_preview_active = false
	_active_touch_index = -1
	_touch_is_dragging = false
	_touch_hold_time = 0.0
	if _hud != null:
		_hud.set_selected_tower(selected_tower_data)
		_hud.set_build_confirm_state(false, false)
	_refresh_tower_ghost()

func cancel_build_mode() -> void:
	selected_tower_data = null
	_mouse_hover_active = false
	_touch_preview_active = false
	_active_touch_index = -1
	_touch_is_dragging = false
	_touch_hold_time = 0.0
	if _tower_ghost != null:
		_tower_ghost.hide_preview()
	if _hud != null:
		_hud.set_selected_tower(null)
		_hud.set_build_confirm_state(false, false)

func _unhandled_input(event: InputEvent) -> void:
	if _is_game_over:
		return

	if event is InputEventKey:
		var key_event: InputEventKey = event as InputEventKey
		if key_event.pressed and not key_event.echo:
			if key_event.keycode == KEY_ESCAPE and selected_tower_data != null:
				cancel_build_mode()
				get_viewport().set_input_as_handled()
			elif key_event.keycode == KEY_1 and default_tower_data != null:
				if selected_tower_data == null:
					select_tower_for_build(default_tower_data)
				else:
					cancel_build_mode()
				get_viewport().set_input_as_handled()
			elif key_event.keycode == KEY_SPACE:
				start_next_wave()
				get_viewport().set_input_as_handled()
		return

	if selected_tower_data == null:
		return

	if event is InputEventMouseMotion:
		var motion_event: InputEventMouseMotion = event as InputEventMouseMotion
		if motion_event.device == InputEvent.DEVICE_ID_EMULATION:
			return
		if _touch_preview_active:
			return
		if _hud != null and _hud.is_point_over_hud(motion_event.position):
			_mouse_hover_active = false
			if _tower_ghost != null:
				_tower_ghost.hide_preview()
			return
		var pick: Dictionary = BoardProjection.raycast_screen_to_board_2d(camera_3d, motion_event.position, BoardProjection.TURF_Y)
		if not bool(pick["hit"]):
			_mouse_hover_active = false
			if _tower_ghost != null:
				_tower_ghost.hide_preview()
			return
		_mouse_hover_active = true
		_mouse_hover_pos_2d = pick["pos_2d"] as Vector2
		_refresh_tower_ghost()
	elif event is InputEventMouseButton:
		var mouse_event: InputEventMouseButton = event as InputEventMouseButton
		if mouse_event.device == InputEvent.DEVICE_ID_EMULATION:
			return
		if mouse_event.button_index == MOUSE_BUTTON_RIGHT and mouse_event.pressed:
			cancel_build_mode()
			get_viewport().set_input_as_handled()
			return
		if mouse_event.button_index == MOUSE_BUTTON_LEFT and mouse_event.pressed:
			if _hud != null and _hud.is_point_over_hud(mouse_event.position):
				return
			var pick: Dictionary = BoardProjection.raycast_screen_to_board_2d(camera_3d, mouse_event.position, BoardProjection.TURF_Y)
			if not bool(pick["hit"]):
				return
			var pos_2d: Vector2 = pick["pos_2d"] as Vector2
			if _try_place_tower(pos_2d):
				cancel_build_mode()
				get_viewport().set_input_as_handled()
			else:
				_mouse_hover_active = true
				_mouse_hover_pos_2d = pos_2d
				_refresh_tower_ghost()
	elif event is InputEventScreenTouch:
		var touch_event: InputEventScreenTouch = event as InputEventScreenTouch
		if touch_event.device == InputEvent.DEVICE_ID_EMULATION:
			return
		_handle_screen_touch(touch_event)
	elif event is InputEventScreenDrag:
		var drag_event: InputEventScreenDrag = event as InputEventScreenDrag
		if drag_event.device == InputEvent.DEVICE_ID_EMULATION:
			return
		_handle_screen_drag(drag_event)

func _handle_screen_touch(touch_event: InputEventScreenTouch) -> void:
	if touch_event.pressed:
		if _hud != null and _hud.is_point_over_hud(touch_event.position):
			return

		var raw_pick: Dictionary = BoardProjection.raycast_screen_to_board_2d(camera_3d, touch_event.position, BoardProjection.TURF_Y)
		var offset_screen: Vector2 = touch_event.position + Vector2(0.0, touch_preview_screen_y_offset)
		var offset_pick: Dictionary = BoardProjection.raycast_screen_to_board_2d(camera_3d, offset_screen, BoardProjection.TURF_Y)
		if not bool(offset_pick["hit"]):
			return

		var raw_pos: Vector2 = raw_pick["pos_2d"] as Vector2 if bool(raw_pick["hit"]) else Vector2(-9999.0, -9999.0)
		var offset_pos: Vector2 = offset_pick["pos_2d"] as Vector2
		if _touch_preview_active and (
			raw_pos.distance_to(_touch_preview_pos_2d) <= touch_confirm_radius
			or offset_pos.distance_to(_touch_preview_pos_2d) <= touch_confirm_radius
		):
			if _try_place_tower(_touch_preview_pos_2d):
				cancel_build_mode()
				get_viewport().set_input_as_handled()
				return

		_mouse_hover_active = false
		_touch_preview_active = true
		_touch_preview_pos_2d = offset_pos
		_active_touch_index = touch_event.index
		_touch_press_screen_pos = touch_event.position
		_touch_is_dragging = false
		_touch_hold_time = 0.0
		_refresh_tower_ghost()
		get_viewport().set_input_as_handled()
	elif touch_event.index == _active_touch_index:
		var should_place_on_release: bool = _touch_is_dragging or _touch_hold_time >= touch_hold_place_delay
		_active_touch_index = -1
		_touch_is_dragging = false
		_touch_hold_time = 0.0

		if _hud != null and _hud.is_point_over_hud(touch_event.position):
			return

		if should_place_on_release and _touch_preview_active:
			if _try_place_tower(_touch_preview_pos_2d):
				cancel_build_mode()
				get_viewport().set_input_as_handled()
			else:
				_refresh_tower_ghost()

func _handle_screen_drag(drag_event: InputEventScreenDrag) -> void:
	if not _touch_preview_active or drag_event.index != _active_touch_index:
		return
	if _hud != null and _hud.is_point_over_hud(drag_event.position):
		return

	if drag_event.position.distance_to(_touch_press_screen_pos) >= touch_drag_threshold_px:
		_touch_is_dragging = true

	var offset_screen: Vector2 = drag_event.position + Vector2(0.0, touch_preview_screen_y_offset)
	var pick: Dictionary = BoardProjection.raycast_screen_to_board_2d(camera_3d, offset_screen, BoardProjection.TURF_Y)
	if bool(pick["hit"]):
		_touch_preview_pos_2d = pick["pos_2d"] as Vector2
		_refresh_tower_ghost()
	get_viewport().set_input_as_handled()

func _on_build_confirmed() -> void:
	if selected_tower_data == null or not _touch_preview_active or _is_game_over:
		return
	if _try_place_tower(_touch_preview_pos_2d):
		cancel_build_mode()
	else:
		_refresh_tower_ghost()

func _refresh_tower_ghost() -> void:
	if _tower_ghost == null or selected_tower_data == null or _is_game_over:
		if _tower_ghost != null:
			_tower_ghost.hide_preview()
		if _hud != null:
			_hud.set_build_confirm_state(false, false)
		return

	if _touch_preview_active:
		var valid: bool = can_place_tower_at(_touch_preview_pos_2d)
		_tower_ghost.update_preview(_touch_preview_pos_2d, selected_tower_data.range_px, valid)
		if _hud != null:
			_hud.set_build_confirm_state(true, valid)
		return

	if _mouse_hover_active:
		var valid: bool = can_place_tower_at(_mouse_hover_pos_2d)
		_tower_ghost.update_preview(_mouse_hover_pos_2d, selected_tower_data.range_px, valid)
		if _hud != null:
			_hud.set_build_confirm_state(false, false)
		return

	_tower_ghost.hide_preview()
	if _hud != null:
		_hud.set_build_confirm_state(false, false)

func _process(delta: float) -> void:
	if _is_game_over:
		return

	if _active_touch_index != -1 and _touch_preview_active:
		_touch_hold_time += delta

	if enemies_to_spawn <= 0:
		return

	spawn_timer += delta
	if spawn_timer >= spawn_interval:
		spawn_timer = 0.0
		_spawn_enemy()
		enemies_to_spawn -= 1

func _spawn_enemy() -> void:
	var scene_to_spawn: PackedScene = ENEMY_25D_SCENE
	if not _wave_spawn_queue.is_empty():
		var next_scene: PackedScene = _wave_spawn_queue.pop_front() as PackedScene
		if next_scene != null:
			scene_to_spawn = next_scene

	var enemy: Node = scene_to_spawn.instantiate()
	enemy_path_3d.add_child(enemy)
	active_enemies += 1
	if enemy.has_signal("reached_goal"):
		enemy.reached_goal.connect(_on_enemy_reached_goal)
	if enemy.has_signal("died"):
		enemy.died.connect(_on_enemy_died)

func can_place_tower_at(pos_2d: Vector2) -> bool:
	if _is_game_over or selected_tower_data == null:
		return false

	var snapped_pos: Vector2 = pos_2d.round()
	if not BoardProjection.is_inside_playable_board(snapped_pos):
		return false
	if gold < selected_tower_data.cost:
		return false
	if _is_too_close_to_path(snapped_pos):
		return false
	if _is_too_close_to_existing_tower(snapped_pos):
		return false
	return true

func _try_place_tower(pos_2d: Vector2) -> bool:
	var snapped_pos: Vector2 = pos_2d.round()
	if not can_place_tower_at(snapped_pos):
		return false

	var tower: Tower25D = TOWER_25D_SCENE.instantiate() as Tower25D
	if tower == null:
		return false

	gold -= selected_tower_data.cost
	gold_changed.emit(gold)
	var surf_y: float = BoardProjection.get_surface_height_at_2d(snapped_pos)
	towers_root.add_child(tower)
	tower.global_position = BoardProjection.to_world(snapped_pos, surf_y)
	tower.setup(selected_tower_data)
	if _audio_manager != null:
		_audio_manager.play_place_tower()
	return true

func _is_too_close_to_path(pos_2d: Vector2) -> bool:
	if _path_world_points_2d.is_empty():
		return false

	var min_dist_sq: float = min_tower_path_distance * min_tower_path_distance
	if _path_world_points_2d.size() == 1:
		return pos_2d.distance_squared_to(_path_world_points_2d[0]) < min_dist_sq

	for i: int in range(_path_world_points_2d.size() - 1):
		var closest: Vector2 = Geometry2D.get_closest_point_to_segment(
			pos_2d,
			_path_world_points_2d[i],
			_path_world_points_2d[i + 1]
		)
		if pos_2d.distance_squared_to(closest) < min_dist_sq:
			return true

	return false

func _is_too_close_to_existing_tower(pos_2d: Vector2) -> bool:
	if towers_root == null or min_tower_spacing <= 0.0:
		return false

	var min_dist_sq: float = min_tower_spacing * min_tower_spacing
	for child: Node in towers_root.get_children():
		if child is Tower25D and is_instance_valid(child) and not child.is_queued_for_deletion():
			var tower_node: Tower25D = child as Tower25D
			var tower_2d: Vector2 = BoardProjection.to_board_2d(tower_node.global_position)
			if pos_2d.distance_squared_to(tower_2d) < min_dist_sq:
				return true
	return false

func _on_enemy_reached_goal(_enemy: Node) -> void:
	if _is_game_over:
		return

	active_enemies = maxi(0, active_enemies - 1)
	base_hp = maxi(0, base_hp - 10)
	base_hp_changed.emit(base_hp)
	if base_hp <= 0:
		_trigger_game_over()
		return
	_check_wave_complete()

func _on_enemy_died(_enemy: Node, reward: int) -> void:
	if _is_game_over:
		return

	active_enemies = maxi(0, active_enemies - 1)
	gold += reward
	gold_changed.emit(gold)
	_refresh_tower_ghost()
	_check_wave_complete()

func _trigger_game_over() -> void:
	if _is_game_over:
		return

	_is_game_over = true
	_wave_running = false
	enemies_to_spawn = 0
	cancel_build_mode()
	if _hud != null:
		_hud.set_next_wave_enabled(false)
		_hud.show_game_over(current_wave)
	game_over_triggered.emit(current_wave)

func _check_wave_complete() -> void:
	if not _wave_running:
		return
	if enemies_to_spawn <= 0 and active_enemies <= 0:
		_wave_running = false
		if _hud != null:
			_hud.set_next_wave_enabled(true)
