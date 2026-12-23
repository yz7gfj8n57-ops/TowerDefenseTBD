class_name Fx25D
extends RefCounted

static var _contact_shadow_tex: GradientTexture2D = null
static var _spark_quad_mesh: QuadMesh = null
static var _steam_quad_mesh: QuadMesh = null
static var _spark_material_gold: StandardMaterial3D = null
static var _spark_material_cyan: StandardMaterial3D = null
static var _steam_material: StandardMaterial3D = null

static func get_contact_shadow_texture() -> GradientTexture2D:
	if _contact_shadow_tex != null:
		return _contact_shadow_tex
	var grad: Gradient = Gradient.new()
	grad.offsets = PackedFloat32Array([0.0, 0.55, 1.0])
	grad.colors = PackedColorArray([
		Color(0.03, 0.04, 0.06, 0.72),
		Color(0.03, 0.04, 0.06, 0.34),
		Color(0.03, 0.04, 0.06, 0.0),
	])
	var tex: GradientTexture2D = GradientTexture2D.new()
	tex.gradient = grad
	tex.width = 64
	tex.height = 64
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(0.5, 0.0)
	_contact_shadow_tex = tex
	return _contact_shadow_tex

static func create_contact_shadow(radius_x: float = 0.36, radius_z: float = 0.28, opacity: float = 0.75) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	mi.name = "ContactShadow"
	var quad: QuadMesh = QuadMesh.new()
	quad.size = Vector2(radius_x * 2.0, radius_z * 2.0)
	quad.orientation = PlaneMesh.FACE_Y
	mi.mesh = quad

	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_texture = get_contact_shadow_texture()
	mat.albedo_color = Color(1.0, 1.0, 1.0, clampf(opacity, 0.0, 1.0))
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.render_priority = -1
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.position = Vector3(0.0, 0.008, 0.0)
	return mi

static func _get_spark_mesh(is_cyan: bool) -> QuadMesh:
	if _spark_quad_mesh == null:
		_spark_quad_mesh = QuadMesh.new()
		_spark_quad_mesh.size = Vector2(0.075, 0.075)
	if is_cyan:
		if _spark_material_cyan == null:
			_spark_material_cyan = _make_particle_mat(Color(0.45, 0.94, 1.0, 1.0), 3.4, true)
		var mesh_c: QuadMesh = _spark_quad_mesh.duplicate() as QuadMesh
		mesh_c.material = _spark_material_cyan
		return mesh_c
	if _spark_material_gold == null:
		_spark_material_gold = _make_particle_mat(Color(1.0, 0.78, 0.32, 1.0), 3.2, true)
	var mesh_g: QuadMesh = _spark_quad_mesh.duplicate() as QuadMesh
	mesh_g.material = _spark_material_gold
	return mesh_g

static func _get_steam_mesh() -> QuadMesh:
	if _steam_quad_mesh == null:
		_steam_quad_mesh = QuadMesh.new()
		_steam_quad_mesh.size = Vector2(0.28, 0.28)
		_steam_material = _make_steam_mat()
		_steam_quad_mesh.material = _steam_material
	return _steam_quad_mesh

static func _make_particle_mat(color: Color, emission_energy: float, additive: bool) -> StandardMaterial3D:
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD if additive else BaseMaterial3D.BLEND_MODE_MIX
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	mat.vertex_color_use_as_albedo = true
	mat.albedo_color = color
	mat.emission_enabled = true
	mat.emission = color
	mat.emission_energy_multiplier = emission_energy
	mat.albedo_texture = _make_soft_dot_texture()
	return mat

static func _make_steam_mat() -> StandardMaterial3D:
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	mat.vertex_color_use_as_albedo = true
	mat.albedo_color = Color(0.84, 0.86, 0.88, 0.34)
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.albedo_texture = _make_soft_dot_texture()
	return mat

static func _make_soft_dot_texture() -> GradientTexture2D:
	var grad: Gradient = Gradient.new()
	grad.offsets = PackedFloat32Array([0.0, 0.45, 1.0])
	grad.colors = PackedColorArray([
		Color(1.0, 1.0, 1.0, 1.0),
		Color(1.0, 1.0, 1.0, 0.55),
		Color(1.0, 1.0, 1.0, 0.0),
	])
	var tex: GradientTexture2D = GradientTexture2D.new()
	tex.gradient = grad
	tex.width = 32
	tex.height = 32
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(0.5, 0.0)
	return tex

static func spawn_hit_sparks(parent: Node, world_pos: Vector3, is_cyan: bool = false) -> void:
	if parent == null or not parent.is_inside_tree():
		return
	var p: GPUParticles3D = GPUParticles3D.new()
	p.one_shot = true
	p.explosiveness = 0.92
	p.amount = 10
	p.lifetime = 0.32
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var pm: ParticleProcessMaterial = ParticleProcessMaterial.new()
	pm.direction = Vector3(0.0, 1.0, 0.0)
	pm.spread = 85.0
	pm.initial_velocity_min = 1.4
	pm.initial_velocity_max = 3.2
	pm.gravity = Vector3(0.0, -7.5, 0.0)
	pm.scale_min = 0.65
	pm.scale_max = 1.25
	p.process_material = pm
	p.draw_pass_1 = _get_spark_mesh(is_cyan)

	parent.add_child(p)
	p.global_position = world_pos
	p.emitting = true
	p.finished.connect(p.queue_free)

static func spawn_death_burst(parent: Node, world_pos: Vector3) -> void:
	if parent == null or not parent.is_inside_tree():
		return
	spawn_hit_sparks(parent, world_pos + Vector3(0.0, 0.35, 0.0), false)

	var steam: GPUParticles3D = GPUParticles3D.new()
	steam.one_shot = true
	steam.explosiveness = 0.85
	steam.amount = 10
	steam.lifetime = 0.72
	steam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var pm: ParticleProcessMaterial = ParticleProcessMaterial.new()
	pm.direction = Vector3(0.0, 1.0, 0.0)
	pm.spread = 55.0
	pm.initial_velocity_min = 0.55
	pm.initial_velocity_max = 1.25
	pm.gravity = Vector3(0.0, 0.45, 0.0)
	pm.damping_min = 0.9
	pm.damping_max = 1.5
	pm.scale_min = 0.8
	pm.scale_max = 1.8
	steam.process_material = pm
	steam.draw_pass_1 = _get_steam_mesh()

	parent.add_child(steam)
	steam.global_position = world_pos + Vector3(0.0, 0.25, 0.0)
	steam.emitting = true
	steam.finished.connect(steam.queue_free)

static func create_steam_vent() -> GPUParticles3D:
	var steam: GPUParticles3D = GPUParticles3D.new()
	steam.name = "SteamVentParticles"
	steam.amount = 10
	steam.lifetime = 1.85
	steam.preprocess = 1.0
	steam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var pm: ParticleProcessMaterial = ParticleProcessMaterial.new()
	pm.direction = Vector3(0.12, 1.0, -0.05)
	pm.spread = 16.0
	pm.initial_velocity_min = 0.45
	pm.initial_velocity_max = 0.75
	pm.gravity = Vector3(0.12, 0.22, 0.0)
	pm.scale_min = 0.45
	pm.scale_max = 1.35
	pm.color = Color(0.86, 0.88, 0.90, 0.42)
	steam.process_material = pm
	steam.draw_pass_1 = _get_steam_mesh()
	return steam
