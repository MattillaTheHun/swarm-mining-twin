// Rock blocks of the mine slice, one instance per 0.5 m cell.
// INSTANCE_CUSTOM: r = grade / grade_max, g = rock strength / 250 MPa, b = leachability, a = random.
// Rock colour comes from rock strength (a smooth field, rock_tex), with procedural grain, fractures
// (denser in weak rock), cutter grooves and wet patches. Grade stays hidden except on the "true veins"
// layer and as glints of ore mineral on walls the swarm has exposed (what the robots' face XRF sees).
shader_type spatial;
render_mode cull_back;

uniform float show_grade : hint_range(0.0, 1.0) = 0.0;   // "true veins" layer: ore glows
uniform float xray : hint_range(0.0, 1.0) = 0.0;          // barren rock sinks so the vein stands up
uniform float grade_max = 3.0;
uniform float cutoff = 0.3;
uniform float block_h = 0.72;
uniform sampler2D rock_tex : filter_linear;              // r = strength / 250, g = grade / grade_max, b = leach
// map layers: what the swarm believes (R = mean grade / grade_max, G = uncertainty / std_max)
uniform sampler2D belief_tex : filter_linear;
uniform float belief_amt : hint_range(0.0, 1.0) = 0.0;
uniform float fog_amt : hint_range(0.0, 1.0) = 0.0;
uniform vec2 map_size = vec2(30.0, 20.0);   // metres

#include "res://shaders/mine_common.gdshaderinc"

varying float v_grade;
varying vec3 v_wpos;
varying float v_edge;

// distance to the nearest fracture plane of a 3D Voronoi pattern (F2 - F1)
float fracture(vec3 p) {
	vec3 ip = floor(p);
	vec3 fp = fract(p);
	float f1 = 8.0;
	float f2 = 8.0;
	for (int z = -1; z <= 1; z++)
	for (int y = -1; y <= 1; y++)
	for (int x = -1; x <= 1; x++) {
		vec3 g = vec3(float(x), float(y), float(z));
		vec3 r = g + hash33(ip + g) - fp;
		float d = dot(r, r);
		if (d < f1) { f2 = f1; f1 = d; } else if (d < f2) { f2 = d; }
	}
	return sqrt(f2) - sqrt(f1);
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
	vec3 wp0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	// walls facing a drift: rounded corners, broken back into the rock (shared with the backfill).
	// Every displacement is a function of world position, so faces that neighbouring blocks share stay together.
	float edge;
	vec2 xz = rock_wall(wp0, edge);
	VERTEX.xz += xz - wp0.xz;
	// the cut-away top: gently uneven, with a broken, rounded lip along drift edges
	float ty = smoothstep(block_h * 0.5 - 0.1, block_h * 0.5, VERTEX.y);
	float relief = (vnoise(vec3(wp0.x, 0.0, wp0.z) * 1.6) - 0.5) * 0.035 + (vnoise(vec3(wp0.x, 3.0, wp0.z) * 0.6) - 0.5) * 0.04;
	float lip = edge * (0.025 + 0.05 * vnoise(wp0 * 7.0 + 1.0)) + edge * edge * 0.02;
	VERTEX.y += (relief - lip) * ty;
	float sink = xray * (1.0 - step(cutoff, v_grade)) * ty;
	VERTEX.y = mix(VERTEX.y, -block_h * 0.5 + 0.03, sink);
	v_edge = edge * ty;
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

// plan-view fracture network: the borders of a 2D Voronoi pattern are cracks. Each border between two
// blocks is open or closed at random (more open in weak rock), so traces wander, branch and stop
// instead of crossing as a grid. q is the warped plan position (shared by all scales).
// Returns x = distance to an open crack (m), y = that crack's strength, z = a random id for the block.
vec3 crack_net(vec2 q, float size, float seed, float density) {
	vec2 p = q / size;
	vec2 ip = floor(p);
	vec2 fp = fract(p);
	float f1 = 8.0;
	float f2 = 8.0;
	vec2 c1 = vec2(0.0);
	vec2 c2 = vec2(0.0);
	for (int y = -1; y <= 1; y++)
	for (int x = -1; x <= 1; x++) {
		vec2 g = vec2(float(x), float(y));
		vec2 r = g + hash33(vec3(ip + g, seed)).xy * 0.9 + 0.05 - fp;
		float d = dot(r, r);
		if (d < f1) { f2 = f1; c2 = c1; f1 = d; c1 = ip + g; }
		else if (d < f2) { f2 = d; c2 = ip + g; }
	}
	float dist = (sqrt(f2) - sqrt(f1)) * 0.5 * size;
	// the same answer whichever side of the border we are on
	vec3 h = hash33(vec3(c1 + c2 + seed * 3.1, abs(c1.x - c2.x) * 7.0 + abs(c1.y - c2.y) * 13.0 + seed));
	float open = smoothstep(1.0 - density, 1.0 - density + 0.05, h.x);
	return vec3(dist, open * (0.55 + 0.45 * h.y), hash3(vec3(c1, seed + 0.5)));
}

void fragment() {
	vec3 wp = v_wpos;
	// geometric (faceted) normal, in view space and in world space
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n_geo = normalize(cross(dpdy, dpdx));
	vec3 n_w = normalize((INV_VIEW_MATRIX * vec4(n_geo, 0.0)).xyz);
	float wall = 1.0 - smoothstep(0.55, 0.8, abs(n_w.y));
	float top = 1.0 - wall;
	// how big a pixel is here: fine detail fades out at a distance instead of shimmering
	float fw = length(fwidth(wp));
	float fine = 1.0 - smoothstep(0.004, 0.018, fw);
	float mid = 1.0 - smoothstep(0.02, 0.06, fw);

	// rock strength as a smooth field with irregular boundaries
	vec2 warp = vec2(fbm(vec3(wp.xz * 1.2, 0.0)), fbm(vec3(wp.xz * 1.2, 4.7))) - 0.5;
	vec2 uv = (wp.xz / cell + warp * 1.1) / grid;
	vec4 rk = texture(rock_tex, uv);
	float ucs = rk.r * 250.0;
	float grade_s = rk.g * grade_max;
	float weak = 1.0 - smoothstep(40.0, 190.0, ucs);

	vec3 margin = vec3(0.37, 0.325, 0.265);   // weak altered vein margin: clay-rich, browner (amber is kept for ore)
	vec3 vein = vec3(0.30, 0.285, 0.255);     // jointed vein rock
	vec3 host = vec3(0.235, 0.25, 0.275);     // massive host granite: blue-grey
	vec3 hard = vec3(0.155, 0.165, 0.185);    // too strong to cut: darker, bluer granite
	vec3 base = mix(margin, vein, smoothstep(35.0, 100.0, ucs));
	base = mix(base, host, smoothstep(100.0, 165.0, ucs));
	base = mix(base, hard, smoothstep(185.0, 225.0, ucs));
	float hostness = smoothstep(100.0, 165.0, ucs) * (1.0 - smoothstep(195.0, 220.0, ucs));

	// mottling and banding
	float m1 = fbm(wp * vec3(1.6, 2.4, 1.6));
	float m2 = fbm(wp * 6.5 + 3.0);
	vec3 col = base * (0.84 + 0.32 * m1) * (0.9 + 0.2 * m2);
	// mineral grain: light feldspar/quartz and dark mica specks, strongest in the granite
	// grain noise on rotated lattices, so specks don't line up into squares
	mat3 r_a = mat3(vec3(0.788, 0.0, -0.616), vec3(0.18, 0.957, 0.23), vec3(0.589, -0.29, 0.754));
	mat3 r_b = mat3(vec3(0.35, 0.82, -0.45), vec3(-0.92, 0.39, 0.0), vec3(0.18, 0.42, 0.89));
	float g1 = vnoise(r_a * wp * 95.0) * 0.6 + vnoise(r_b * wp * 140.0 + 7.0) * 0.4;
	float g2 = vnoise(r_b * wp * 110.0 + 31.0) * 0.6 + vnoise(r_a * wp * 160.0 + 3.0) * 0.4;
	float sp_light = smoothstep(0.62, 0.8, g1) * fine;
	float sp_dark = smoothstep(0.64, 0.8, g2) * fine;
	col = mix(col, col * 1.3 + vec3(0.025, 0.015, 0.01), sp_light * (0.08 + 0.3 * hostness));
	col = mix(col, col * 0.45, sp_dark * (0.15 + 0.3 * hostness));
	col *= mix(1.0, 0.88 + 0.24 * vnoise(r_a * wp * 30.0), mid);
	// fractures: weak rock is broken into small blocks, strong rock is massive
	float fscale = 6.0;   // constant: a scale that varied with strength drew contour-like rings
	float crack = 0.0;
	if (weak > 0.35 && fw < 0.014) {   // only where it shows: skip the 27-cell search elsewhere
		float fr = fracture(wp * fscale + vec3(0.0, 0.0, 3.3));
		float fwid = 0.018 + fw * fscale * 0.8;
		crack = (1.0 - smoothstep(0.0, fwid, fr)) * smoothstep(0.35, 0.9, weak) * 0.4 * (1.0 - smoothstep(0.004, 0.014, fw));
	}
	col *= 1.0 - 0.6 * crack;
	// plan-view geology, so the slab reads as fractured rock from above too: an irregular crack network at
	// three scales (denser in weak rock), blocks that differ slightly in tone and tilt, thin pale veinlets
	vec2 tr = vec2(0.94, 0.34);                                      // vein trend: blocks are a little elongated along it
	vec2 q = vec2(dot(wp.xz, tr) / 1.45, dot(wp.xz, vec2(-tr.y, tr.x)));
	q += (vec2(vnoise(vec3(q * 0.42, 11.0)) + 0.5 * vnoise(vec3(q * 0.9, 13.0)),
		vnoise(vec3(q * 0.42, 17.3)) + 0.5 * vnoise(vec3(q * 0.9, 19.0))) / 1.5 - 0.5) * 1.5;   // broad bends
	q += (vec2(vnoise(vec3(q * 3.1, 2.0)), vnoise(vec3(q * 3.1, 6.0))) - 0.5) * 0.16;  // wobble
	if (mid > 0.01) {
		q += (vec2(vnoise(vec3(q * 11.0, 4.0)), vnoise(vec3(q * 11.0, 8.0))) - 0.5) * 0.035 * mid;   // jagged edges
	}
	vec3 n1 = crack_net(q, 2.4, 1.0, 0.68);                                         // long master fractures
	vec3 n2 = crack_net(q + 7.3, 0.95, 2.0, mix(0.28, 0.6, weak));                  // main blocks
	vec3 n3 = vec3(9.0, 0.0, 0.0);
	if (weak > 0.3 && mid > 0.01) {
		n3 = crack_net(q + 3.1, 0.38, 3.0, mix(0.0, 0.6, weak * weak) * mid);        // small breaks in weak rock
	}
	float wv = 0.6 + 0.8 * vnoise(vec3(q * 2.3, 9.0));                              // cracks open and pinch along their length
	float jw = (0.004 + fw * 0.6) * wv;
	float joint = max(max((1.0 - smoothstep(0.0, jw * 1.5, n1.x)) * n1.y, (1.0 - smoothstep(0.0, jw, n2.x)) * n2.y * 0.85),
		(1.0 - smoothstep(0.0, jw * 0.8, n3.x)) * n3.y * 0.5);
	vec3 blk = hash33(vec3(n1.z * 17.0, n2.z * 23.0, 5.0));
	col *= mix(1.0, 0.96 + 0.08 * blk.x, top);
	col *= 0.93 + 0.14 * fbm(vec3(wp.xz * 0.33, 8.0));
	joint *= 1.0 - 0.25 * smoothstep(0.008, 0.035, fw);   // far away: thinner, fainter, not inked
	col *= 1.0 - 0.45 * joint;
	vec2 vdir = vec2(0.94, 0.34);
	float vu = dot(wp.xz, vec2(-vdir.y, vdir.x)) + (fbm(vec3(wp.xz * 0.5, 21.0)) - 0.5) * 1.4;
	float vk = floor(vu / 3.2 + 0.5);
	float vd = abs(vu - vk * 3.2);
	float veinlet = (1.0 - smoothstep(0.003, 0.009 + fw * 0.7, vd))
		* smoothstep(0.42, 0.55, vnoise(vec3(vk * 5.1, dot(wp.xz, vdir) * 0.8, 4.0))) * (1.0 - smoothstep(170.0, 215.0, ucs));
	col = mix(col, vec3(0.5, 0.49, 0.46) * (0.9 + 0.2 * m2), veinlet * 0.55);
	// drift edges read as a slight shadow line on the top
	col *= 1.0 - 0.22 * v_edge * top;
	// walls: darker toward the floor (depth), damp near the floor, cutter-drum grooves
	float depth = smoothstep(-0.05, block_h, wp.y);
	col *= mix(1.0, mix(0.42, 1.0, depth), wall);
	float wet = wall * (1.0 - smoothstep(0.0, 0.26, wp.y)) * smoothstep(0.35, 0.65, m1);
	col *= 1.0 - 0.3 * wet;
	float groove = sin(wp.y * 190.0 + vnoise(wp * 3.0) * 5.0) * wall * fine;
	// ore mineral glinting on walls the swarm has exposed (honey-brown monazite-like specks)
	float ore_here = smoothstep(cutoff * 0.85, cutoff * 1.4, grade_s);
	float glint = smoothstep(0.8, 0.9, vnoise(wp * 34.0 + 77.0)) * ore_here * wall * mid;
	col = mix(col, vec3(0.78, 0.48, 0.16), glint * 0.85);

	// "true veins" layer: grade is hidden from the robots, so it only shows here
	float is_ore = step(cutoff, v_grade);
	float g = smoothstep(cutoff, 1.2, v_grade);
	col = mix(col, mix(vec3(0.55, 0.36, 0.06), vec3(0.95, 0.70, 0.22), g) * (0.8 + 0.3 * m1), is_ore * show_grade * 0.85);
	col *= mix(1.0, 0.55, show_grade * (1.0 - is_ore));
	// swarm belief painted on the slab top; uncertainty as a pale fog over everything
	vec2 muv = clamp(wp.xz / map_size, vec2(0.001), vec2(0.999));
	vec4 bm = texture(belief_tex, muv);
	float bx = clamp((bm.r * grade_max - 0.1) / 1.1, 0.0, 1.0);   // believed grade, 0.1-1.2 % (prior 0.15 % stays dark)
	vec3 bcol = ore_ramp(bx) * (0.85 + 0.25 * m1);
	col = mix(col, bcol, belief_amt * mix(0.65, 1.0, top));
	float doubt = smoothstep(0.15, 0.85, bm.g);
	col = mix(col, vec3(0.36, 0.44, 0.56), fog_amt * doubt * 0.45);

	// bump: fractures cut in, grain and grooves roughen the surface
	float hgt = -crack * 0.006 - joint * 0.006 + (vnoise(wp * 23.0) - 0.5) * 0.003 * mid + (g1 - 0.5) * 0.0015 * fine + groove * 0.0012;
	float dhx = dFdx(hgt);
	float dhy = dFdy(hgt);
	vec3 r1 = cross(dpdy, n_geo);
	vec3 r2 = cross(n_geo, dpdx);
	float det = dot(dpdx, r1);
	vec3 grad = sign(det) * (dhx * r1 + dhy * r2);
	NORMAL = normalize(abs(det) * n_geo - grad);
	// each block tilts slightly, so the slab top catches the light block by block
	vec3 tilt = (VIEW_MATRIX * vec4((blk.y - 0.5) * 0.06, 0.0, (blk.z - 0.5) * 0.06, 0.0)).xyz * top;
	NORMAL = normalize(NORMAL + tilt);
	ALBEDO = pow(col, vec3(2.2));   // the palette above is sRGB; the renderer works in linear light
	ROUGHNESS = mix(mix(0.9, 0.42, wet), 0.3, glint);
	METALLIC = glint * 0.35;
	SPECULAR = 0.5 + 0.3 * glint;
	EMISSION = vec3(1.0, 0.55, 0.08) * is_ore * (0.25 + 1.6 * g * g) * show_grade
		+ pow(bcol, vec3(2.2)) * belief_amt * smoothstep(0.35, 0.8, bx) * 1.2
		+ vec3(0.06, 0.08, 0.12) * fog_amt * doubt
		+ vec3(0.5, 0.26, 0.06) * glint * 0.12;
}
