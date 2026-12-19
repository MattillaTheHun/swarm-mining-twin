// Rock blocks of the mine slice, one instance per 0.5 m cell.
// INSTANCE_CUSTOM: r = grade / grade_max, g = rock strength / 250 MPa, b = leachability, a = random.
// Every colour means something: strength sets the rock's colour, grade its amber tint and glow.
shader_type spatial;
render_mode cull_back;

uniform float show_grade : hint_range(0.0, 1.0) = 0.0;   // "true veins" layer: ore glows
uniform float xray : hint_range(0.0, 1.0) = 0.0;          // barren rock sinks so the vein stands up
uniform float grade_max = 3.0;
uniform float cutoff = 0.3;
uniform float block_h = 0.85;
uniform float use_tex = 0.0;
uniform float tex_scale = 0.7;
uniform sampler2D rock_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D rock_normal : hint_normal, filter_linear_mipmap, repeat_enable;
// map layers: what the swarm believes (R = mean grade / grade_max, G = uncertainty / std_max)
uniform sampler2D belief_tex : filter_nearest;
uniform float belief_amt : hint_range(0.0, 1.0) = 0.0;
uniform float fog_amt : hint_range(0.0, 1.0) = 0.0;
uniform vec2 map_size = vec2(30.0, 20.0);   // metres

varying float v_grade;
varying float v_ucs;
varying float v_rand;
varying vec3 v_wpos;
varying vec3 v_wnorm;
varying float v_top;

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

vec3 triplanar(sampler2D tex, vec3 p, vec3 n) {
	vec3 bl = pow(abs(n), vec3(4.0));
	bl /= dot(bl, vec3(1.0));
	return texture(tex, p.zy * tex_scale).rgb * bl.x + texture(tex, p.xz * tex_scale).rgb * bl.y
		+ texture(tex, p.xy * tex_scale).rgb * bl.z;
}

vec3 ore_ramp(float x) {
	// same ramp as the 2D GIF: rock -> dark amber -> amber -> safety yellow -> pale gold
	vec3 c0 = vec3(0.13, 0.15, 0.19);
	vec3 c1 = vec3(0.353, 0.239, 0.039);
	vec3 c2 = vec3(0.788, 0.522, 0.0);
	vec3 c3 = vec3(0.98, 0.698, 0.098);
	vec3 c4 = vec3(1.0, 0.914, 0.69);
	x = clamp(x, 0.0, 1.0) * 4.0;
	if (x < 1.0) return mix(c0, c1, x);
	if (x < 2.0) return mix(c1, c2, x - 1.0);
	if (x < 3.0) return mix(c2, c3, x - 2.0);
	return mix(c3, c4, x - 3.0);
}

void vertex() {
	v_grade = INSTANCE_CUSTOM.r * grade_max;
	v_ucs = INSTANCE_CUSTOM.g * 250.0;
	v_rand = INSTANCE_CUSTOM.a;
	float is_ore = step(cutoff, v_grade);
	float sink = xray * (1.0 - is_ore);
	if (VERTEX.y > 0.0) {
		// small height jitter so the slab top isn't a perfect plane
		VERTEX.y += (v_rand - 0.5) * 0.06;
		VERTEX.y = mix(VERTEX.y, -block_h * 0.5 + 0.03, sink);
	}
	v_top = step(0.5, NORMAL.y);
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	// rough, faceted rock: offset every vertex by a smooth noise of its WORLD position, so the
	// corners that neighbouring blocks share move together and the walls stay watertight
	vec3 off = vec3(vnoise(wp * 3.1) - 0.5, vnoise(wp * 2.3 + 11.0) - 0.5, vnoise(wp * 3.7 + 23.0) - 0.5);
	float floor_lock = smoothstep(0.0, 0.25, wp.y);   // walls stay on the drift floor
	VERTEX.xz += off.xz * 0.16 * floor_lock;
	VERTEX.y += off.y * 0.10 * floor_lock;
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 margin = vec3(0.35, 0.32, 0.28);   // weak altered vein margin: crumbly, browner (amber is kept for ore)
	vec3 vein = vec3(0.29, 0.27, 0.24);     // jointed vein rock
	vec3 host = vec3(0.21, 0.23, 0.26);     // massive host granite: blue-grey
	vec3 hard = vec3(0.10, 0.105, 0.12);    // too strong to cut
	vec3 base = mix(margin, vein, smoothstep(35.0, 100.0, v_ucs));
	base = mix(base, host, smoothstep(100.0, 165.0, v_ucs));
	base = mix(base, hard, smoothstep(190.0, 215.0, v_ucs));
	vec3 detail = vec3(0.5);
	if (use_tex > 0.5) {
		detail = triplanar(rock_albedo, v_wpos, v_wnorm);
	}
	vec3 col = base * (0.45 + 1.1 * detail) * (0.92 + 0.16 * v_rand);
	col *= mix(1.0, 1.12, v_top);   // tops catch a little more light
	// grade is hidden from the robots, so it only shows on the "true veins" layer
	float is_ore = step(cutoff, v_grade);
	float g = smoothstep(cutoff, 1.2, v_grade);
	col = mix(col, mix(vec3(0.55, 0.36, 0.06), vec3(0.95, 0.70, 0.22), g), is_ore * show_grade * 0.85);
	col *= mix(1.0, 0.6, show_grade * (1.0 - is_ore));
	// swarm belief painted on the slab top; uncertainty as a pale fog over everything
	vec2 muv = clamp(v_wpos.xz / map_size, vec2(0.001), vec2(0.999));
	vec4 bm = texture(belief_tex, muv);
	float bx = clamp((bm.r * grade_max - 0.1) / 1.1, 0.0, 1.0);   // believed grade, 0.1-1.2 % (prior 0.15 % stays dark)
	vec3 bcol = ore_ramp(bx);
	col = mix(col, bcol, belief_amt * mix(0.7, 1.0, v_top));
	float doubt = smoothstep(0.15, 0.85, bm.g);
	col = mix(col, vec3(0.36, 0.44, 0.56), fog_amt * doubt * 0.45);
	NORMAL = normalize(cross(dFdy(VERTEX), dFdx(VERTEX)));   // flat facets (low-poly rock)
	ALBEDO = pow(col, vec3(2.2));   // the palette above is sRGB; the renderer works in linear light
	ROUGHNESS = 0.88;
	METALLIC = 0.0;
	EMISSION = vec3(1.0, 0.55, 0.08) * is_ore * (0.25 + 1.6 * g * g) * show_grade
		+ pow(bcol, vec3(2.2)) * belief_amt * smoothstep(0.35, 0.8, bx) * 1.2
		+ vec3(0.06, 0.08, 0.12) * fog_amt * doubt;
}
