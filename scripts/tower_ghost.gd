class_name TowerGhost
extends Node2D

const TESLA_BASE_PATH: String = "res://assets/sprites/tower_tesla_base.png"
const TESLA_HEAD_PATH: String = "res://assets/sprites/tower_tesla_head_8dir_sheet.png"

@export var valid_fill_color: Color = Color(0.2, 0.9, 0.35, 0.16)
@export var valid_outline_color: Color = Color(0.25, 0.95, 0.4, 0.75)
@export var valid_sprite_modulate: Color = Color(0.65, 1.0, 0.72, 0.65)

@export var invalid_fill_color: Color = Color(0.95, 0.22, 0.2, 0.18)
@export var invalid_outline_color: Color = Color(1.0, 0.3, 0.25, 0.8)
@export var invalid_sprite_modulate: Color = Color(1.0, 0.42, 0.38, 0.65)

@export var preview_head_frame: int = 4 # Standardblickwinkel: unten/S (Frame 4)

var range_px: float = 240.0
var is_valid_placement: bool = false

var base_sprite: Sprite2D = null
var head_sprite: Sprite2D = null

func _ready() -> void:
	z_index = 20
	visible = false
	_setup_preview_sprites()

func _setup_preview_sprites() -> void:
	if base_sprite == null:
		base_sprite = Sprite2D.new()
		base_sprite.name = "BaseSprite"
		base_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		base_sprite.scale = Vector2(0.052, 0.052)
		base_sprite.offset = Vector2(0.0, -756.0)
		add_child(base_sprite)

	if head_sprite == null:
		head_sprite = Sprite2D.new()
		head_sprite.name = "HeadSprite"
		head_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		head_sprite.position = Vector2(0.0, -42.0)
		head_sprite.scale = Vector2(0.125, 0.125)
		head_sprite.offset = Vector2(0.0, -283.0)
		head_sprite.hframes = 8
		head_sprite.vframes = 1
		head_sprite.frame = clampi(preview_head_frame, 0, 7)
		add_child(head_sprite)

	if base_sprite.texture == null:
		if ResourceLoader.exists(TESLA_BASE_PATH):
			base_sprite.texture = load(TESLA_BASE_PATH) as Texture2D
		else:
			base_sprite.texture = PixelPlaceholders.get_tower_base_texture()

	if head_sprite.texture == null:
		if ResourceLoader.exists(TESLA_HEAD_PATH):
			head_sprite.texture = load(TESLA_HEAD_PATH) as Texture2D
		else:
			head_sprite.texture = PixelPlaceholders.get_tower_turret_texture()
			head_sprite.hframes = 1
			head_sprite.frame = 0

	_apply_sprite_tint()

func configure_preview_visuals(base_tex: Texture2D, head_tex: Texture2D, head_frame: int = 4) -> void:
	preview_head_frame = clampi(head_frame, 0, 7)
	if not is_node_ready():
		return
	if base_sprite != null and base_tex != null:
		base_sprite.texture = base_tex
	if head_sprite != null and head_tex != null:
		head_sprite.texture = head_tex
		head_sprite.hframes = 8
		head_sprite.vframes = 1
		head_sprite.frame = preview_head_frame
	_apply_sprite_tint()

func update_preview(world_pos: Vector2, new_range_px: float, valid: bool) -> void:
	var snapped_pos: Vector2 = world_pos.round()
	var needs_redraw: bool = (
		not visible
		or not is_equal_approx(range_px, new_range_px)
		or is_valid_placement != valid
	)
	global_position = snapped_pos
	range_px = maxf(0.0, new_range_px)
	is_valid_placement = valid
	visible = true
	_apply_sprite_tint()
	if needs_redraw:
		queue_redraw()

func hide_preview() -> void:
	if visible:
		visible = false

func _apply_sprite_tint() -> void:
	var tint: Color = valid_sprite_modulate if is_valid_placement else invalid_sprite_modulate
	if base_sprite != null:
		base_sprite.modulate = tint
	if head_sprite != null:
		head_sprite.modulate = tint

func _draw() -> void:
	var fill_color: Color = valid_fill_color if is_valid_placement else invalid_fill_color
	var outline_color: Color = valid_outline_color if is_valid_placement else invalid_outline_color

	if range_px > 0.0:
		draw_circle(Vector2.ZERO, range_px, fill_color)
		draw_arc(Vector2.ZERO, range_px, 0.0, TAU, 64, outline_color, 2.5, false)
