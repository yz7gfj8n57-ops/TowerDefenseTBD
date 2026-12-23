class_name PixelPlaceholders
extends RefCounted

const ENEMY_SPRITE_PATH: String = "res://assets/sprites/enemy.png"
const TOWER_BASE_SPRITE_PATH: String = "res://assets/sprites/tower_base.png"
const TOWER_TURRET_SPRITE_PATH: String = "res://assets/sprites/tower_turret.png"
const PROJECTILE_SPRITE_PATH: String = "res://assets/sprites/projectile.png"
const GRASS_TILE_PATH: String = "res://assets/tiles/grass_tile.png"

static var _cache: Dictionary = {}

static func get_enemy_texture() -> Texture2D:
	return _load_or_build(ENEMY_SPRITE_PATH, "enemy", _build_enemy_image)

static func get_tower_base_texture() -> Texture2D:
	return _load_or_build(TOWER_BASE_SPRITE_PATH, "tower_base", _build_tower_base_image)

static func get_tower_turret_texture() -> Texture2D:
	return _load_or_build(TOWER_TURRET_SPRITE_PATH, "tower_turret", _build_tower_turret_image)

static func get_projectile_texture() -> Texture2D:
	return _load_or_build(PROJECTILE_SPRITE_PATH, "projectile", _build_projectile_image)

static func get_grass_tile_texture() -> Texture2D:
	return _load_or_build(GRASS_TILE_PATH, "grass_tile", _build_grass_tile_image)

static func _load_or_build(asset_path: String, cache_key: String, builder: Callable) -> Texture2D:
	if _cache.has(cache_key):
		return _cache[cache_key] as Texture2D

	if ResourceLoader.exists(asset_path):
		var loaded: Texture2D = load(asset_path) as Texture2D
		if loaded != null:
			_cache[cache_key] = loaded
			return loaded

	var img: Image = builder.call() as Image
	var tex: ImageTexture = ImageTexture.create_from_image(img)
	_cache[cache_key] = tex
	return tex

static func _build_enemy_image() -> Image:
	var img: Image = Image.create(20, 20, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.0, 0.0, 0.0, 0.0))

	var outline: Color = Color(0.26, 0.08, 0.08, 1.0)
	var body: Color = Color(0.88, 0.18, 0.16, 1.0)
	var highlight: Color = Color(1.0, 0.48, 0.42, 1.0)
	var eye: Color = Color(1.0, 0.96, 0.85, 1.0)
	var pupil: Color = Color(0.18, 0.06, 0.08, 1.0)

	# Rounded slime/raider silhouette with foot at bottom (y = 19)
	for y: int in range(3, 20):
		for x: int in range(2, 18):
			var dx: float = (float(x) - 9.5) / 7.5
			var dy: float = (float(y) - 12.5) / 8.5
			var dist: float = dx * dx + dy * dy
			if y >= 18 and (x < 4 or x > 15):
				continue
			if dist <= 1.0:
				if dist > 0.72 or y == 19:
					img.set_pixel(x, y, outline)
				elif y < 8 and x < 11:
					img.set_pixel(x, y, highlight)
				else:
					img.set_pixel(x, y, body)

	# Crisp pixel eyes
	for ey: int in range(10, 13):
		img.set_pixel(6, ey, eye)
		img.set_pixel(7, ey, eye)
		img.set_pixel(12, ey, eye)
		img.set_pixel(13, ey, eye)
	img.set_pixel(7, 11, pupil)
	img.set_pixel(13, 11, pupil)

	return img

static func _build_tower_base_image() -> Image:
	var img: Image = Image.create(16, 16, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.0, 0.0, 0.0, 0.0))

	var outline: Color = Color(0.14, 0.18, 0.24, 1.0)
	var stone_dark: Color = Color(0.28, 0.34, 0.43, 1.0)
	var stone_mid: Color = Color(0.4, 0.47, 0.57, 1.0)
	var stone_light: Color = Color(0.56, 0.64, 0.74, 1.0)
	var socket: Color = Color(0.2, 0.25, 0.32, 1.0)

	for y: int in range(1, 16):
		for x: int in range(1, 15):
			var is_corner: bool = (x == 1 or x == 14) and (y == 1 or y == 15)
			if is_corner:
				continue
			if x == 1 or x == 14 or y == 1 or y == 15:
				img.set_pixel(x, y, outline)
			elif y <= 3 or x == 2:
				img.set_pixel(x, y, stone_light)
			elif y >= 13 or x == 13:
				img.set_pixel(x, y, stone_dark)
			else:
				img.set_pixel(x, y, stone_mid)

	# Center turret mount ring
	for y: int in range(6, 11):
		for x: int in range(5, 11):
			img.set_pixel(x, y, socket)

	return img

static func _build_tower_turret_image() -> Image:
	var img: Image = Image.create(18, 12, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.0, 0.0, 0.0, 0.0))

	var outline: Color = Color(0.15, 0.19, 0.25, 1.0)
	var metal_dark: Color = Color(0.52, 0.59, 0.68, 1.0)
	var metal_light: Color = Color(0.8, 0.86, 0.93, 1.0)
	var accent: Color = Color(0.95, 0.72, 0.26, 1.0)

	# Turret housing (x: 1..9, y: 2..9)
	for y: int in range(2, 10):
		for x: int in range(1, 10):
			if x == 1 or x == 9 or y == 2 or y == 9:
				img.set_pixel(x, y, outline)
			elif y <= 4:
				img.set_pixel(x, y, metal_light)
			else:
				img.set_pixel(x, y, metal_dark)

	# Small gold cap rivet
	img.set_pixel(5, 5, accent)
	img.set_pixel(5, 6, accent)

	# Barrel pointing right (+X: x 9..17, y 4..7)
	for y: int in range(4, 8):
		for x: int in range(9, 18):
			if y == 4 or y == 7 or x == 17:
				img.set_pixel(x, y, outline)
			elif y == 5:
				img.set_pixel(x, y, metal_light)
			else:
				img.set_pixel(x, y, metal_dark)

	return img

static func _build_projectile_image() -> Image:
	var img: Image = Image.create(8, 6, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.0, 0.0, 0.0, 0.0))

	var outer: Color = Color(0.92, 0.45, 0.1, 1.0)
	var core: Color = Color(1.0, 0.92, 0.35, 1.0)
	var tip: Color = Color(1.0, 1.0, 0.85, 1.0)

	for x: int in range(1, 7):
		img.set_pixel(x, 1, outer)
		img.set_pixel(x, 4, outer)
	for x: int in range(0, 8):
		img.set_pixel(x, 2, core)
		img.set_pixel(x, 3, core)
	img.set_pixel(6, 2, tip)
	img.set_pixel(6, 3, tip)
	img.set_pixel(7, 2, outer)
	img.set_pixel(7, 3, outer)

	return img

static func _build_grass_tile_image() -> Image:
	var img: Image = Image.create(16, 16, false, Image.FORMAT_RGBA8)
	var grass_base: Color = Color(0.28, 0.48, 0.25, 1.0)
	var grass_light: Color = Color(0.34, 0.55, 0.29, 1.0)
	var grass_dark: Color = Color(0.23, 0.41, 0.21, 1.0)

	img.fill(grass_base)

	var light_pixels: Array[Vector2i] = [
		Vector2i(2, 3), Vector2i(3, 2), Vector2i(10, 5),
		Vector2i(11, 4), Vector2i(6, 11), Vector2i(13, 13),
	]
	var dark_pixels: Array[Vector2i] = [
		Vector2i(2, 4), Vector2i(9, 6), Vector2i(5, 12),
		Vector2i(14, 14), Vector2i(1, 9), Vector2i(12, 1),
	]

	for p: Vector2i in light_pixels:
		img.set_pixel(p.x, p.y, grass_light)
	for p: Vector2i in dark_pixels:
		img.set_pixel(p.x, p.y, grass_dark)

	return img
