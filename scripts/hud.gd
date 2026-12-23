class_name HUD
extends CanvasLayer

signal next_wave_requested
signal restart_requested
signal tower_selected(tower_data: TowerData)
signal build_confirmed
signal build_cancelled

@export var base_side_margin: int = 20
@export var base_top_margin: int = 14
@export var base_bottom_margin: int = 16

@onready var safe_area_margin: MarginContainer = $Root/SafeAreaMargin
@onready var top_bar: Control = $Root/SafeAreaMargin/LayoutRoot/TopBar
@onready var gold_label: Label = $Root/SafeAreaMargin/LayoutRoot/TopBar/MarginContainer/HBoxContainer/GoldLabel
@onready var base_hp_label: Label = $Root/SafeAreaMargin/LayoutRoot/TopBar/MarginContainer/HBoxContainer/BaseHPLabel
@onready var wave_label: Label = $Root/SafeAreaMargin/LayoutRoot/TopBar/MarginContainer/HBoxContainer/WaveLabel
@onready var next_wave_button: Button = $Root/SafeAreaMargin/LayoutRoot/TopBar/MarginContainer/HBoxContainer/NextWaveButton

@onready var build_bar: Control = $Root/SafeAreaMargin/LayoutRoot/BuildBar
@onready var tower_button: Button = $Root/SafeAreaMargin/LayoutRoot/BuildBar/MarginContainer/HBoxContainer/TowerButton
@onready var confirm_build_button: Button = $Root/SafeAreaMargin/LayoutRoot/BuildBar/MarginContainer/HBoxContainer/ConfirmBuildButton
@onready var cancel_build_button: Button = $Root/SafeAreaMargin/LayoutRoot/BuildBar/MarginContainer/HBoxContainer/CancelBuildButton

@onready var game_over_overlay: Control = $Root/GameOverOverlay
@onready var game_over_summary_label: Label = $Root/GameOverOverlay/CenterContainer/Card/MarginContainer/VBoxContainer/SummaryLabel
@onready var restart_button: Button = $Root/GameOverOverlay/CenterContainer/Card/MarginContainer/VBoxContainer/RestartButton

var _default_tower_data: TowerData = null

func _ready() -> void:
	next_wave_button.pressed.connect(_on_next_wave_button_pressed)
	tower_button.toggled.connect(_on_tower_button_toggled)
	confirm_build_button.pressed.connect(_on_confirm_build_button_pressed)
	cancel_build_button.pressed.connect(_on_cancel_build_button_pressed)
	restart_button.pressed.connect(_on_restart_button_pressed)

	confirm_build_button.visible = false
	cancel_build_button.visible = false
	game_over_overlay.visible = false

	_apply_safe_area_margins()
	if get_viewport() != null:
		get_viewport().size_changed.connect(_apply_safe_area_margins)

func setup_build_bar(tower_data: TowerData) -> void:
	_default_tower_data = tower_data
	if _default_tower_data != null and tower_button != null:
		tower_button.text = "%s (%dG)" % [_default_tower_data.name, _default_tower_data.cost]
	set_selected_tower(null)

func set_selected_tower(selected_data: TowerData) -> void:
	var is_active: bool = selected_data != null and selected_data == _default_tower_data
	if tower_button != null:
		tower_button.set_pressed_no_signal(is_active)
	if cancel_build_button != null:
		cancel_build_button.visible = selected_data != null
	if not is_active and confirm_build_button != null:
		confirm_build_button.visible = false

func update_gold(amount: int) -> void:
	gold_label.text = "Gold: %d" % amount

func update_base_hp(hp: int) -> void:
	base_hp_label.text = "Basis-HP: %d" % hp

func update_wave(wave: int) -> void:
	wave_label.text = "Welle: %d" % wave

func set_next_wave_enabled(enabled: bool) -> void:
	next_wave_button.disabled = not enabled

func set_build_confirm_state(show_confirm: bool, can_confirm: bool) -> void:
	confirm_build_button.visible = show_confirm
	confirm_build_button.disabled = not can_confirm

func show_game_over(reached_wave: int) -> void:
	game_over_summary_label.text = "Erreichte Welle: %d" % reached_wave
	set_selected_tower(null)
	confirm_build_button.visible = false
	cancel_build_button.visible = false
	game_over_overlay.visible = true

func hide_game_over() -> void:
	game_over_overlay.visible = false

func is_point_over_hud(screen_pos: Vector2) -> bool:
	if game_over_overlay != null and game_over_overlay.visible:
		return true
	if top_bar != null and top_bar.get_global_rect().has_point(screen_pos):
		return true
	if build_bar != null and build_bar.visible and build_bar.get_global_rect().has_point(screen_pos):
		return true
	return false

func _apply_safe_area_margins() -> void:
	if safe_area_margin == null:
		return

	var left_margin: int = base_side_margin
	var right_margin: int = base_side_margin
	var top_margin: int = base_top_margin
	var bottom_margin: int = base_bottom_margin

	var window_size: Vector2i = DisplayServer.window_get_size()
	var safe_area: Rect2i = DisplayServer.get_display_safe_area()
	if window_size.x > 0 and window_size.y > 0 and safe_area.size.x > 0 and safe_area.size.y > 0:
		var viewport: Viewport = get_viewport()
		if viewport != null:
			var viewport_size: Vector2 = viewport.get_visible_rect().size
			if viewport_size.x > 0.0 and viewport_size.y > 0.0:
				var scale_x: float = viewport_size.x / float(window_size.x)
				var scale_y: float = viewport_size.y / float(window_size.y)
				var safe_left: int = int(ceilf(float(maxi(0, safe_area.position.x)) * scale_x))
				var safe_top: int = int(ceilf(float(maxi(0, safe_area.position.y)) * scale_y))
				var safe_right: int = int(ceilf(float(maxi(0, window_size.x - safe_area.end.x)) * scale_x))
				var safe_bottom: int = int(ceilf(float(maxi(0, window_size.y - safe_area.end.y)) * scale_y))
				left_margin = maxi(left_margin, safe_left)
				top_margin = maxi(top_margin, safe_top)
				right_margin = maxi(right_margin, safe_right)
				bottom_margin = maxi(bottom_margin, safe_bottom)

	safe_area_margin.add_theme_constant_override("margin_left", left_margin)
	safe_area_margin.add_theme_constant_override("margin_top", top_margin)
	safe_area_margin.add_theme_constant_override("margin_right", right_margin)
	safe_area_margin.add_theme_constant_override("margin_bottom", bottom_margin)

func _on_next_wave_button_pressed() -> void:
	next_wave_requested.emit()

func _on_tower_button_toggled(toggled_on: bool) -> void:
	if toggled_on and _default_tower_data != null:
		cancel_build_button.visible = true
		tower_selected.emit(_default_tower_data)
	else:
		cancel_build_button.visible = false
		confirm_build_button.visible = false
		build_cancelled.emit()

func _on_confirm_build_button_pressed() -> void:
	build_confirmed.emit()

func _on_cancel_build_button_pressed() -> void:
	set_selected_tower(null)
	build_cancelled.emit()

func _on_restart_button_pressed() -> void:
	restart_requested.emit()
