shader_type spatial;
render_mode depth_draw_opaque, cull_back, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D roughness_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D playfield_ao_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_disable;

uniform float tile_scale : hint_range(0.1, 2.0) = 0.48;
uniform float secondary_scale : hint_range(0.1, 2.0) = 0.31;
uniform float normal_strength : hint_range(0.0, 2.0) = 0.92;
uniform float ao_strength : hint_range(0.0, 1.0) = 0.54;
uniform vec3 grass_tint : source_color = vec3(1.06, 1.16, 0.92);
uniform vec3 patch_tint : source_color = vec3(0.84, 0.96, 0.72);
uniform vec3 soil_color : source_color = vec3(0.22, 0.18, 0.12);
uniform vec3 gravel_shoulder_color : source_color = vec3(0.36, 0.34, 0.30);
uniform vec3 hillside_rock_color : source_color = vec3(0.24, 0.26, 0.21);
uniform float soil_edge_blend : hint_range(0.0, 1.0) = 0.28;
uniform float shoulder_blend_strength : hint_range(0.0, 1.0) = 0.36;
uniform float hillside_rock_strength : hint_range(0.0, 1.0) = 0.34;
uniform vec2 playfield_half_extents = vec2(6.70, 3.90);
uniform float mip_bias : hint_range(-1.5, 0.5) = -0.35;

varying vec3 v_world_pos;
varying vec4 v_blend;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_blend = COLOR;
}

void fragment() {
	// Dual rotated multi-scale sampling completely eliminates checkerboard / tiling repetition
	vec2 uv1 = v_world_pos.xz * tile_scale;
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 uv2 = (rot * v_world_pos.xz) * secondary_scale + vec2(0.37, 0.61);

	float n_blend = value_noise(v_world_pos.xz * 0.24) * 0.65 + value_noise(v_world_pos.xz * 0.62) * 0.35;
	float detail_mix = smoothstep(0.28, 0.72, n_blend);

	vec3 col1 = texture(albedo_tex, uv1, mip_bias).rgb;
	vec3 col2 = texture(albedo_tex, uv2, mip_bias).rgb;
	vec3 base_col = mix(col1, col2, detail_mix * 0.48);

	// Organic meadow variation: warm sunlit olive patches + subtle earthy soil flecks
	float macro_var = value_noise(v_world_pos.xz * 0.17 + vec2(4.2, -1.7));
	float micro_earth = value_noise(v_world_pos.xz * 0.78 + vec2(-2.9, 5.4));
	float fine_pebble = value_noise(v_world_pos.xz * 2.40 + vec2(1.1, 3.3));
	base_col *= mix(patch_tint, grass_tint, smoothstep(0.20, 0.80, macro_var));

	// Subtle scattered soil patches across the meadow so green never feels flat
	float meadow_soil_mask = smoothstep(0.70, 0.90, micro_earth * 0.7 + (1.0 - macro_var) * 0.3) * 0.24;
	base_col = mix(base_col, soil_color * (0.85 + col1.g * 0.55), meadow_soil_mask);

	// Vertex-Color Driven Blending (baked on unified TurfDeck mesh):
	// R = warm stony gravel shoulder along the cobblestone road (prevents hard grass-to-stone seam)
	float road_shoulder = clamp(v_blend.r, 0.0, 1.0) * shoulder_blend_strength * (0.68 + 0.32 * fine_pebble);
	base_col = mix(base_col, gravel_shoulder_color * (0.86 + 0.28 * fine_pebble), road_shoulder);

	// G = rich mossy humus dirt around terraces, perimeter walls & embankments
	float humus_mask = clamp(v_blend.g, 0.0, 1.0) * soil_edge_blend * (0.65 + 0.35 * micro_earth);
	base_col = mix(base_col, soil_color * (0.88 + 0.24 * micro_earth), humus_mask);

	// B = outer valley hillside rock/loam exposure on steeper embankments & hills
	float hill_rock = smoothstep(0.28, 0.85, clamp(v_blend.b, 0.0, 1.0) * (0.75 + 0.45 * macro_var)) * hillside_rock_strength;
	base_col = mix(base_col, hillside_rock_color * (0.84 + 0.32 * fine_pebble), hill_rock);

	// Cycles-baked Playfield Contact AO + organic earth overhang near kerbs, walls & stone pads
	vec2 pf_uv = vec2(
		(v_world_pos.x + playfield_half_extents.x) / (2.0 * playfield_half_extents.x),
		(-v_world_pos.z + playfield_half_extents.y) / (2.0 * playfield_half_extents.y)
	);
	float inside_x = step(0.002, pf_uv.x) * step(pf_uv.x, 0.998);
	float inside_y = step(0.002, pf_uv.y) * step(pf_uv.y, 0.998);
	float ao_val = mix(1.0, clamp(v_blend.a, 0.55, 1.0), 0.75);
	if (inside_x * inside_y > 0.5) {
		float sampled_ao = texture(playfield_ao_tex, vec2(pf_uv.x, 1.0 - pf_uv.y)).r;
		ao_val *= mix(1.0, clamp(sampled_ao, 0.24, 1.0), ao_strength);
		float edge_dirt = smoothstep(0.86, 0.40, sampled_ao) * soil_edge_blend * (0.65 + 0.35 * micro_earth);
		base_col = mix(base_col, soil_color, edge_dirt * 0.65);
	}

	vec3 n1 = texture(normal_tex, uv1, mip_bias).rgb;
	vec3 n2 = texture(normal_tex, uv2, mip_bias).rgb;
	vec3 blended_n = normalize(mix(n1, n2, detail_mix * 0.40));

	float r1 = texture(roughness_tex, uv1, mip_bias).r;
	float r2 = texture(roughness_tex, uv2, mip_bias).r;
	float rough = mix(r1, r2, detail_mix * 0.40) + (meadow_soil_mask + road_shoulder + hill_rock) * 0.08;

	ALBEDO = base_col * ao_val;
	NORMAL_MAP = blended_n;
	NORMAL_MAP_DEPTH = normal_strength;
	ROUGHNESS = clamp(rough, 0.82, 0.96);
	METALLIC = 0.0;
	SPECULAR = 0.12;
}
