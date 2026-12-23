extends Node2D

signal gold_changed(new_gold: int)
signal base_hp_changed(new_hp: int)
signal wave_changed(new_wave: int)
signal game_over_triggered(reached_wave: int)

const ENEMY_SCENE: PackedScene = preload("res://scenes/enemy.tscn")
const SPRINTER_SCENE: PackedScene = preload("res://scenes/enemy_sprinter.tscn")
const TOWER_SCENE: PackedScene = preload("res://scenes/tower.tscn")
const HUD_SCENE: PackedScene = preload("res://scenes/hud.tscn")
const GROUND_TILESET_PATH: String = "res://assets/tiles/ground_tileset_2x2.jpeg"
const PATH_TILESET_PATH: String = "res://assets/tiles/path_tileset_2x2.jpeg"

@export var starting_gold: int = 100
@export var starting_base_hp: int = 100
@export var default_tower_data: TowerData
@export var base_enemies_per_wave: int = 5
@export var enemies_increment_per_wave: int = 2
@export var sprinter_start_wave: int = 2
@export_range(0.0, 1.0, 0.05) var sprinter_spawn_ratio: float = 0.25
@export var spawn_interval: float = 1.5
@export var ground_random_seed: int = 4207
@export var path_line_width: float = 52.0
@export var path_border_extra_width: float = 12.0
@export var path_border_color: Color = Color(0.11, 0.13, 0.16, 1.0)
@export var path_line_color: Color = Color(0.92, 0.94, 0.98, 1.0)
@export var min_tower_path_distance: float = 48.0
@export var min_tower_spacing: float = 48.0
@export var touch_confirm_radius: float = 48.0
@export var touch_preview_y_offset: float = -48.0
@export var touch_drag_threshold_px: float = 16.0
@export var touch_hold_place_delay: float = 0.25

@onready var ground_layer: TileMapLayer = get_node_or_null("GroundLayer") as TileMapLayer
@onready var enemy_path: Path2D = $EnemyPath
@onready var world_y_sort: Node2D = $WorldYSort

var spawn_timer: float = 0.0
var enemies_to_spawn: int = 0
var active_enemies: int = 0
var current_wave: int = 0
var base_hp: int = 100
var gold: int = 0
var selected_tower_data: TowerData = null

var _hud: HUD = null
var _audio_manager: AudioManager = null
var _path_border_line: Line2D = null
var _path_line: Line2D = null
var _path_cobble_texture: Texture2D = null
var _tower_ghost: TowerGhost = null
var _path_world_points: PackedVector2Array = PackedVector2Array()
var _wave_running: bool = false
var _is_game_over: bool = false
var _wave_spawn_queue: Array[PackedScene] = []

var _mouse_hover_active: bool = false
var _mouse_hover_pos: Vector2 = Vector2.ZERO
var _touch_preview_active: bool = false
var _touch_preview_pos: Vector2 = Vector2.ZERO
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

	_setup_ground_layer()
	_setup_audio_manager()
	_setup_path_line()
	_setup_tower_ghost()
	_setup_hud()

	gold_changed.emit(gold)
	base_hp_changed.emit(base_hp)
	wave_changed.emit(current_wave)

func _setup_ground_layer() -> void:
	if ground_layer == null:
		ground_layer = TileMapLayer.new()
		ground_layer.name = "GroundLayer"
		ground_layer.z_index = -30
		ground_layer.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		ground_layer.scale = Vector2(0.125, 0.125)
		add_child(ground_layer)
		move_child(ground_layer, 0)

	var ground_tex: Texture2D = null
	if ResourceLoader.exists(GROUND_TILESET_PATH):
		ground_tex = load(GROUND_TILESET_PATH) as Texture2D
	if ground_tex == null:
		ground_tex = PixelPlaceholders.get_grass_tile_texture()

	var tex_size: Vector2i = Vector2i(ground_tex.get_size())
	var cols: int = 2 if tex_size.x >= 256 else 1
	var rows: int = 2 if tex_size.y >= 256 else 1
	var tile_px: Vector2i = Vector2i(
		maxi(1, floori(float(tex_size.x) / float(cols))),
		maxi(1, floori(float(tex_size.y) / float(rows)))
	)

	var tile_set: TileSet = TileSet.new()
	tile_set.tile_size = tile_px

	var atlas: TileSetAtlasSource = TileSetAtlasSource.new()
	atlas.texture = ground_tex
	atlas.texture_region_size = tile_px
	for y: int in range(rows):
		for x: int in range(cols):
			atlas.create_tile(Vector2i(x, y))

	var source_id: int = tile_set.add_source(atlas)
	ground_layer.tile_set = tile_set
	ground_layer.z_index = -30
	ground_layer.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS

	# Target 128x128 screen pixels per tile at 1280x720
	var display_tile_size: float = 128.0
	ground_layer.scale = Vector2(display_tile_size / float(tile_px.x), display_tile_size / float(tile_px.y))
	ground_layer.clear()

	# Cover 1280x720 plus generous margin (-512..+1920 x -384..+1280) for wide/tall expand ratios
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = ground_random_seed
	for cell_y: int in range(-3, 10):
		for cell_x: int in range(-4, 15):
			var atlas_coords: Vector2i = Vector2i.ZERO
			if cols == 2 and rows == 2:
				var roll: float = rng.randf()
				if roll < 0.62:
					atlas_coords = Vector2i(0, 0) # ruhige Basis-Graskachel
				elif roll < 0.76:
					atlas_coords = Vector2i(1, 0) # Kiesel & Klee
				elif roll < 0.89:
					atlas_coords = Vector2i(0, 1) # Erde & Moos
				else:
					atlas_coords = Vector2i(1, 1) # Blätter & feuchte Erde
			ground_layer.set_cell(Vector2i(cell_x, cell_y), source_id, atlas_coords)

func _setup_audio_manager() -> void:
	_audio_manager = get_node_or_null("AudioManager") as AudioManager
	if _audio_manager == null:
		_audio_manager = AudioManager.new()
		_audio_manager.name = "AudioManager"
		add_child(_audio_manager)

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

func _setup_path_line() -> void:
	if enemy_path == null or enemy_path.curve == null:
		return

	var baked_points: PackedVector2Array = enemy_path.curve.get_baked_points()
	_path_world_points = PackedVector2Array()
	_path_world_points.resize(baked_points.size())
	for i: int in range(baked_points.size()):
		_path_world_points[i] = enemy_path.to_global(baked_points[i])

	_path_border_line = _ensure_path_line(
		"PathBorderLine",
		path_line_width + path_border_extra_width,
		path_border_color,
		-11
	)
	_path_line = _ensure_path_line(
		"PathLine",
		path_line_width,
		path_line_color,
		-10
	)
	_apply_cobblestone_texture(_path_line)

func _apply_cobblestone_texture(line: Line2D) -> void:
	if line == null:
		return
	if _path_cobble_texture == null:
		_path_cobble_texture = _build_cobblestone_strip_texture()
	if _path_cobble_texture == null:
		return
	line.texture = _path_cobble_texture
	line.texture_mode = Line2D.LINE_TEXTURE_TILE
	line.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	line.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	line.default_color = path_line_color

func _build_cobblestone_strip_texture() -> Texture2D:
	if not ResourceLoader.exists(PATH_TILESET_PATH):
		return null
	var atlas_tex: Texture2D = load(PATH_TILESET_PATH) as Texture2D
	if atlas_tex == null:
		return null
	var src_img: Image = atlas_tex.get_image()
	if src_img == null:
		return null
	if src_img.is_compressed():
		src_img.decompress()
	if src_img.get_format() != Image.FORMAT_RGBA8:
		src_img.convert(Image.FORMAT_RGBA8)

	var tile_w: int = floori(float(src_img.get_width()) / 2.0)
	var tile_h: int = floori(float(src_img.get_height()) / 2.0)
	if tile_w <= 0 or tile_h <= 0:
		return null

	# 4-tile seamless horizontal strip stitched from the 2x2 slate cobblestone atlas:
	# [0,0] slate -> [1,0] cool slate -> [0,0] slate -> [0,1] slate with steampunk grate
	var sequence: Array[Vector2i] = [
		Vector2i(0, 0),
		Vector2i(1, 0),
		Vector2i(0, 0),
		Vector2i(0, 1),
	]
	var out_tile: int = 128
	var strip: Image = Image.create(out_tile * sequence.size(), out_tile, true, Image.FORMAT_RGBA8)
	for i: int in range(sequence.size()):
		var coord: Vector2i = sequence[i]
		var region: Image = src_img.get_region(Rect2i(coord.x * tile_w, coord.y * tile_h, tile_w, tile_h))
		region.resize(out_tile, out_tile, Image.INTERPOLATE_LANCZOS)
		strip.blit_rect(region, Rect2i(0, 0, out_tile, out_tile), Vector2i(i * out_tile, 0))

	strip.generate_mipmaps()
	return ImageTexture.create_from_image(strip)

func _ensure_path_line(node_name: String, line_width: float, line_color: Color, layer_z: int) -> Line2D:
	var line: Line2D = get_node_or_null(node_name) as Line2D
	if line == null:
		line = Line2D.new()
		line.name = node_name
		add_child(line)
	line.points = _path_world_points
	line.width = line_width
	line.default_color = line_color
	line.joint_mode = Line2D.LINE_JOINT_ROUND
	line.begin_cap_mode = Line2D.LINE_CAP_ROUND
	line.end_cap_mode = Line2D.LINE_CAP_ROUND
	line.z_index = layer_z
	return line

func _setup_tower_ghost() -> void:
	_tower_ghost = get_node_or_null("TowerGhost") as TowerGhost
	if _tower_ghost == null:
		_tower_ghost = TowerGhost.new()
		_tower_ghost.name = "TowerGhost"
		add_child(_tower_ghost)
	var base_tex: Texture2D = load(TowerGhost.TESLA_BASE_PATH) as Texture2D if ResourceLoader.exists(TowerGhost.TESLA_BASE_PATH) else null
	var head_tex: Texture2D = load(TowerGhost.TESLA_HEAD_PATH) as Texture2D if ResourceLoader.exists(TowerGhost.TESLA_HEAD_PATH) else null
	_tower_ghost.configure_preview_visuals(base_tex, head_tex, 4)

func build_wave_spawn_queue(wave_number: int) -> Array[PackedScene]:
	var total_count: int = maxi(1, base_enemies_per_wave + (wave_number - 1) * enemies_increment_per_wave)
	var queue: Array[PackedScene] = []
	queue.resize(total_count)
	for i: int in range(total_count):
		queue[i] = ENEMY_SCENE

	if wave_number >= sprinter_start_wave and sprinter_spawn_ratio > 0.0 and total_count > 1:
		var sprinter_count: int = clampi(
			int(roundf(float(total_count) * sprinter_spawn_ratio)),
			1,
			total_count - 1
		)
		var stride: float = float(total_count) / float(sprinter_count)
		for s: int in range(sprinter_count):
			var idx: int = clampi(int(floorf((float(s) + 0.5) * stride)), 0, total_count - 1)
			queue[idx] = SPRINTER_SCENE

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

	if enemy_path != null:
		for child: Node in enemy_path.get_children():
			child.set_process(false)
			child.queue_free()

	if world_y_sort != null:
		for child: Node in world_y_sort.get_children():
			if child is DecoProp:
				continue
			child.set_process(false)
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
		if key_event.keycode == KEY_ESCAPE and key_event.pressed and not key_event.echo and selected_tower_data != null:
			cancel_build_mode()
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
		_mouse_hover_active = true
		_mouse_hover_pos = get_global_mouse_position().round()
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
			var world_pos: Vector2 = get_global_mouse_position().round()
			if _try_place_tower(world_pos):
				cancel_build_mode()
				get_viewport().set_input_as_handled()
			else:
				_mouse_hover_active = true
				_mouse_hover_pos = world_pos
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

func _screen_to_touch_world_pos(screen_pos: Vector2) -> Vector2:
	var raw_world: Vector2 = get_canvas_transform().affine_inverse() * screen_pos
	return (raw_world + Vector2(0.0, touch_preview_y_offset)).round()

func _handle_screen_touch(touch_event: InputEventScreenTouch) -> void:
	if touch_event.pressed:
		if _hud != null and _hud.is_point_over_hud(touch_event.position):
			return

		var raw_world_pos: Vector2 = (get_canvas_transform().affine_inverse() * touch_event.position).round()
		var offset_world_pos: Vector2 = _screen_to_touch_world_pos(touch_event.position)
		if _touch_preview_active and (
			raw_world_pos.distance_to(_touch_preview_pos) <= touch_confirm_radius
			or offset_world_pos.distance_to(_touch_preview_pos) <= touch_confirm_radius
		):
			if _try_place_tower(_touch_preview_pos):
				cancel_build_mode()
				get_viewport().set_input_as_handled()
				return

		_mouse_hover_active = false
		_touch_preview_active = true
		_touch_preview_pos = offset_world_pos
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
			if _try_place_tower(_touch_preview_pos):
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

	_touch_preview_pos = _screen_to_touch_world_pos(drag_event.position)
	_refresh_tower_ghost()
	get_viewport().set_input_as_handled()

func _on_build_confirmed() -> void:
	if selected_tower_data == null or not _touch_preview_active or _is_game_over:
		return
	if _try_place_tower(_touch_preview_pos):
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
		var valid: bool = can_place_tower_at(_touch_preview_pos)
		_tower_ghost.update_preview(_touch_preview_pos, selected_tower_data.range_px, valid)
		if _hud != null:
			_hud.set_build_confirm_state(true, valid)
		return

	if _mouse_hover_active:
		var valid: bool = can_place_tower_at(_mouse_hover_pos)
		_tower_ghost.update_preview(_mouse_hover_pos, selected_tower_data.range_px, valid)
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
	var scene_to_spawn: PackedScene = ENEMY_SCENE
	if not _wave_spawn_queue.is_empty():
		var next_scene: PackedScene = _wave_spawn_queue.pop_front() as PackedScene
		if next_scene != null:
			scene_to_spawn = next_scene

	var enemy: Node = scene_to_spawn.instantiate()
	enemy_path.add_child(enemy)
	if enemy.has_method("attach_visuals_to_ysort"):
		enemy.attach_visuals_to_ysort(world_y_sort)
	active_enemies += 1
	if enemy.has_signal("reached_goal"):
		enemy.reached_goal.connect(_on_enemy_reached_goal)
	if enemy.has_signal("died"):
		enemy.died.connect(_on_enemy_died)

func can_place_tower_at(world_pos: Vector2) -> bool:
	if _is_game_over or selected_tower_data == null:
		return false

	var snapped_pos: Vector2 = world_pos.round()
	if gold < selected_tower_data.cost:
		return false
	if _is_too_close_to_path(snapped_pos):
		return false
	if _is_too_close_to_existing_tower(snapped_pos):
		return false
	return true

func _try_place_tower(world_pos: Vector2) -> bool:
	var snapped_pos: Vector2 = world_pos.round()
	if not can_place_tower_at(snapped_pos):
		return false

	var tower: Tower = TOWER_SCENE.instantiate() as Tower
	if tower == null:
		return false

	gold -= selected_tower_data.cost
	gold_changed.emit(gold)
	world_y_sort.add_child(tower)
	tower.global_position = snapped_pos
	tower.setup(selected_tower_data)
	if _audio_manager != null:
		_audio_manager.play_place_tower()
	return true

func _is_too_close_to_path(world_pos: Vector2) -> bool:
	if _path_world_points.is_empty():
		return false

	var min_dist_sq: float = min_tower_path_distance * min_tower_path_distance
	if _path_world_points.size() == 1:
		return world_pos.distance_squared_to(_path_world_points[0]) < min_dist_sq

	for i: int in range(_path_world_points.size() - 1):
		var closest: Vector2 = Geometry2D.get_closest_point_to_segment(
			world_pos,
			_path_world_points[i],
			_path_world_points[i + 1]
		)
		if world_pos.distance_squared_to(closest) < min_dist_sq:
			return true

	return false

func _is_too_close_to_existing_tower(world_pos: Vector2) -> bool:
	if world_y_sort == null or min_tower_spacing <= 0.0:
		return false

	var min_dist_sq: float = min_tower_spacing * min_tower_spacing
	for child: Node in world_y_sort.get_children():
		if child is Tower and is_instance_valid(child) and not child.is_queued_for_deletion():
			var tower_node: Tower = child as Tower
			if world_pos.distance_squared_to(tower_node.global_position) < min_dist_sq:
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
