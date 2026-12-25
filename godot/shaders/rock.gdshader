// Rock blocks of the mine slice, one instance per 0.5 m cell (and, with body = 1, the rock under it).
// INSTANCE_CUSTOM: r = grade / grade_max. The rock's look comes from rock_surface.gdshaderinc.
// Grade stays hidden except on the "true veins" layer and as glints of ore mineral on walls the swarm
// has exposed (what the robots' face XRF sees).
shader_type spatial;
render_mode cull_back;

uniform float show_grade : hint_range(0.0, 1.0) = 0.0;   // "true veins" layer: ore glows
uniform float xray : hint_range(0.0, 1.0) = 0.0;          // barren rock sinks so the vein stands up
uniform float body = 0.0;                                 // 1 = the plain rock body under the slice
// map layers: what the swarm believes (R = mean grade / grade_max, G = uncertainty / std_max)
uniform sampler2D belief_tex : filter_linear;
uniform float belief_amt : hint_range(0.0, 1.0) = 0.0;
uniform float fog_amt : hint_range(0.0, 1.0) = 0.0;
uniform vec2 map_size = vec2(30.0, 20.0);   // metres

#include "res://shaders/mine_common.gdshaderinc"
#include "res://shaders/rock_surface.gdshaderinc"

varying float v_grade;
varying vec3 v_wpos;
varying float v_edge;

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
	vec3 wp0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 torn = outer_break(wp0, map_size);
	v_edge = 0.0;
	if (body > 0.5) {
		v_grade = 0.0;
		VERTEX += torn;
	} else {
		v_grade = INSTANCE_CUSTOM.r * grade_max;
		// walls facing a drift: rounded corners, broken back into the rock (shared with the backfill).
		// Every displacement is a function of world position, so faces that neighbouring blocks share stay together.
		float edge;
		vec2 xz = rock_wall(wp0, edge);
		VERTEX.xz += xz - wp0.xz;
		// the cut-away top: broken rock standing in uneven blocks, with a crumbled lip along drift edges
		float ty = smoothstep(block_h * 0.5 - 0.1, block_h * 0.5, VERTEX.y);
		float lip = edge * (0.025 + 0.06 * vnoise(wp0 * 7.0 + 1.0)) + edge * edge * 0.02;
		VERTEX.y += (top_relief(wp0) - lip) * ty;
		VERTEX.xz += (vec2(vnoise(wp0 * 8.0 + 3.0), vnoise(wp0 * 8.0 + 13.0)) - 0.5) * 0.1 * ty * (1.0 - edge);
		VERTEX += torn;
		float sink = xray * (1.0 - step(cutoff, v_grade)) * ty;
		VERTEX.y = mix(VERTEX.y, -block_h * 0.5 + 0.03, sink);
		v_edge = edge * ty;
	}
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 wp = v_wpos;
	// geometric (faceted) normal, in view space and in world space
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n_geo = normalize(cross(dpdy, dpdx));
	vec3 n_w = normalize((INV_VIEW_MATRIX * vec4(n_geo, 0.0)).xyz);
	float wall = 1.0 - smoothstep(0.45, 0.7, abs(n_w.y));
	float top = 1.0 - wall;
	Rock rk = rock_at(wp, wall, length(fwidth(wp)));
	vec3 col = rk.col;
	col *= 1.0 - 0.22 * v_edge * top;       // drift edges read as a slight shadow line on the top
	col *= mix(1.0, 0.3, body * smoothstep(-0.3, -3.2, wp.y));   // the rock body fades into the dark

	// "true veins" layer: grade is hidden from the robots, so it only shows here
	float is_ore = step(cutoff, v_grade);
	float g = smoothstep(cutoff, 1.2, v_grade);
	col = mix(col, mix(vec3(0.55, 0.36, 0.06), vec3(0.95, 0.70, 0.22), g) * (0.8 + 0.3 * rk.mott), is_ore * show_grade * 0.85);
	col *= mix(1.0, 0.55, show_grade * (1.0 - is_ore));
	// swarm belief painted on the slab top; uncertainty as a pale fog over everything
	vec4 bm = texture(belief_tex, clamp(wp.xz / map_size, vec2(0.001), vec2(0.999)));
	float slice = 1.0 - body;
	float bx = clamp((bm.r * grade_max - 0.1) / 1.1, 0.0, 1.0);   // believed grade, 0.1-1.2 % (prior 0.15 % stays dark)
	vec3 bcol = ore_ramp(bx) * (0.85 + 0.25 * rk.mott);
	col = mix(col, bcol, belief_amt * slice * mix(0.65, 1.0, top));
	float doubt = smoothstep(0.15, 0.85, bm.g) * slice;
	col = mix(col, vec3(0.36, 0.44, 0.56), fog_amt * doubt * 0.45);

	vec3 r1 = cross(dpdy, n_geo);
	vec3 r2 = cross(n_geo, dpdx);
	float det = dot(dpdx, r1);
	vec3 grad = sign(det) * (dFdx(rk.hgt) * r1 + dFdy(rk.hgt) * r2);
	NORMAL = normalize(normalize(abs(det) * n_geo - grad) + (VIEW_MATRIX * vec4(rk.tilt, 0.0)).xyz);
	ALBEDO = pow(col, vec3(2.2));   // the palette is sRGB; the renderer works in linear light
	ROUGHNESS = mix(mix(0.95, 0.42, rk.wet), 0.3, rk.glint);
	METALLIC = rk.glint * 0.35;
	SPECULAR = 0.35 + 0.3 * rk.glint;
	EMISSION = vec3(1.0, 0.55, 0.08) * is_ore * (0.25 + 1.6 * g * g) * show_grade
		+ pow(bcol, vec3(2.2)) * belief_amt * slice * smoothstep(0.35, 0.8, bx) * 1.2
		+ vec3(0.06, 0.08, 0.12) * fog_amt * doubt
		+ vec3(0.5, 0.26, 0.06) * rk.glint * 0.1;
}
