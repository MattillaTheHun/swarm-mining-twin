// What the rock looks like at a point: shared by the rock blocks, the pieces that break off them and
// the rock body under the slice, so a slab keeps exactly the same face when it comes loose.

uniform sampler2D rock_tex : filter_linear;              // r = strength / 250, g = grade / grade_max, b = leach
uniform float grade_max = 3.0;
uniform float cutoff = 0.3;
uniform float block_h = 0.72;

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

// fracture network: the borders of a 2D Voronoi pattern are cracks. Each border between two
// blocks is open or closed at random (more open in weak rock), so traces branch and stop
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

// joints in rock run in near-parallel sets: long ones along the vein trend, shorter ones across it
vec2 joint_space(vec2 xz) {
	vec2 tr = vec2(0.94, 0.34);
	vec2 q = vec2(dot(xz, tr) / 2.1, dot(xz, vec2(-tr.y, tr.x)));
	return q + (vec2(vnoise(vec3(q * 0.5, 11.0)), vnoise(vec3(q * 0.5, 17.3))) - 0.5) * 0.5;
}

// how far the broken top of the slice stands above or below its mean height (metres)
float top_relief(vec3 p) {
	vec2 q = joint_space(p.xz);
	vec2 c = floor(q / 0.42);
	vec2 f = q / 0.42 - c;
	float best = 8.0;
	float hb = 0.0;
	for (int y = -1; y <= 1; y++)
	for (int x = -1; x <= 1; x++) {
		vec2 g = vec2(float(x), float(y));
		vec3 h = hash33(vec3(c + g, 41.0));
		float d = dot(g + h.xy - f, g + h.xy - f);
		if (d < best) { best = d; hb = h.z; }
	}
	return (hb - 0.6) * 0.045 + (vnoise(p * vec3(1.1, 0.0, 1.1)) - 0.5) * 0.07 + (vnoise(p * vec3(9.0, 0.0, 9.0)) - 0.5) * 0.03;
}

// the outside of the slice is torn rock, not a sawn edge: push points on the outer faces in and out
vec3 outer_break(vec3 p, vec2 size) {
	vec3 o = vec3(0.0);
	float a = 0.5 * fbm(p * vec3(0.9, 1.3, 0.9)) + 0.16 * vnoise(p * vec3(3.1, 4.0, 3.1) + 9.0) - 0.12 + 0.14 * max(-p.y, 0.0);
	a = max(a, 0.0);
	if (p.x < 0.001) o.x = -a;
	if (p.x > size.x - 0.001) o.x = a;
	if (p.z < 0.001) o.z = -a;
	if (p.z > size.y - 0.001) o.z = a;
	return o;
}

struct Rock {
	vec3 col;       // sRGB
	float hgt;      // bump height, metres
	float glint;    // ore mineral specks
	float wet;
	vec3 tilt;
	float mott;
};

// p = point in the rock, wall = 1 on a vertical face, fw = size of a pixel there (metres)
Rock rock_at(vec3 p, float wall, float fw) {
	Rock o;
	float top = 1.0 - wall;
	// fine detail fades out at a distance instead of shimmering
	float fine = 1.0 - smoothstep(0.004, 0.018, fw);
	float mid = 1.0 - smoothstep(0.02, 0.06, fw);

	// joints first: rock type changes from block to block along them, not as soft clouds
	vec2 q = joint_space(p.xz);
	q += (vec2(vnoise(vec3(q * 7.0, 4.0)), vnoise(vec3(q * 7.0, 8.0))) - 0.5) * 0.05;
	vec3 n1 = crack_net(q, 1.7, 1.0, 0.8);
	vec3 n2 = crack_net(q + 7.3, 0.55, 2.0, 0.62);
	vec3 blk = hash33(vec3(n1.z * 17.0, n2.z * 23.0, 5.0));

	vec2 warp = vec2(fbm(vec3(p.xz * 1.2, 0.0)), fbm(vec3(p.xz * 1.2, 4.7))) - 0.5;
	vec4 rk = texture(rock_tex, (p.xz / cell + warp * 1.1 + (blk.xy - 0.5) * 1.5) / grid);
	float ucs = rk.r * 250.0;
	float weak = 1.0 - smoothstep(40.0, 190.0, ucs);
	float grade_s = texture(rock_tex, (p.xz / cell + warp * 1.1) / grid).g * grade_max;
	vec3 margin = vec3(0.335, 0.30, 0.255);   // weak altered vein margin: clay-rich, browner (amber is kept for ore)
	vec3 vein = vec3(0.285, 0.272, 0.25);     // jointed vein rock
	vec3 host = vec3(0.225, 0.23, 0.24);      // massive host granite: grey
	vec3 hard = vec3(0.15, 0.155, 0.165);     // too strong to cut: darker granite
	vec3 base = mix(margin, vein, smoothstep(35.0, 100.0, ucs));
	base = mix(base, host, smoothstep(100.0, 165.0, ucs));
	base = mix(base, hard, smoothstep(185.0, 225.0, ucs));
	float hostness = smoothstep(100.0, 165.0, ucs) * (1.0 - smoothstep(195.0, 220.0, ucs));

	float m1 = fbm(p * vec3(1.6, 2.4, 1.6));
	float m2 = fbm(p * 6.5 + 3.0);
	vec3 col = base * (0.88 + 0.24 * m1) * (0.8 + 0.4 * m2);
	// foliation: thin mineral bands along the vein trend, broken from block to block
	float band = vnoise(vec3(q.y * 26.0 + blk.x * 9.0, q.x * 1.3, p.y * 2.0 + blk.y * 7.0));
	col *= 1.0 + (band - 0.5) * 0.24 * (1.0 - 0.75 * smoothstep(0.006, 0.03, fw));
	// mineral grain on rotated lattices, so specks don't line up into squares
	mat3 r_a = mat3(vec3(0.788, 0.0, -0.616), vec3(0.18, 0.957, 0.23), vec3(0.589, -0.29, 0.754));
	mat3 r_b = mat3(vec3(0.35, 0.82, -0.45), vec3(-0.92, 0.39, 0.0), vec3(0.18, 0.42, 0.89));
	float g1 = vnoise(r_a * p * 95.0) * 0.6 + vnoise(r_b * p * 140.0 + 7.0) * 0.4;
	float g2 = vnoise(r_b * p * 110.0 + 31.0) * 0.6 + vnoise(r_a * p * 160.0 + 3.0) * 0.4;
	col = mix(col, col * 1.3 + vec3(0.025, 0.015, 0.01), smoothstep(0.62, 0.8, g1) * fine * (0.08 + 0.3 * hostness));
	col = mix(col, col * 0.45, smoothstep(0.64, 0.8, g2) * fine * (0.15 + 0.3 * hostness));
	col *= mix(1.0, 0.8 + 0.4 * vnoise(r_a * p * 30.0), mid);
	// weak rock is broken into small blocks, strong rock is massive
	float crack = 0.0;
	if (weak > 0.35 && fw < 0.014) {   // only where it shows: skip the 27-cell search elsewhere
		float fr = fracture(p * 6.0 + vec3(0.0, 0.0, 3.3));
		crack = (1.0 - smoothstep(0.0, 0.018 + fw * 4.8, fr)) * smoothstep(0.35, 0.9, weak) * 0.4 * (1.0 - smoothstep(0.004, 0.014, fw));
	}
	col *= 1.0 - 0.6 * crack;
	float jw = 0.005 + fw * 0.45;
	float joint = max((1.0 - smoothstep(0.0, jw * 1.5, n1.x)) * n1.y, (1.0 - smoothstep(0.0, jw, n2.x)) * n2.y * 0.7);
	joint *= 1.0 - 0.55 * smoothstep(0.008, 0.035, fw);
	col *= (0.84 + 0.32 * blk.x) * (1.0 - 0.4 * joint);     // each block has its own tone
	// drill dust and fines lying in the hollows of the top
	float dust = top * smoothstep(0.45, 0.75, fbm(vec3(p.xz * 2.7, 31.0))) * (0.5 + 0.5 * m2);
	col = mix(col, vec3(0.25, 0.238, 0.22) * (0.8 + 0.4 * vnoise(p * 55.0)), dust * 0.4);
	// walls: darker toward the floor (depth), damp near the floor, cutter-drum grooves
	col *= mix(1.0, mix(0.42, 1.0, smoothstep(-0.05, block_h, p.y)), wall * step(-0.02, p.y));
	o.wet = wall * (1.0 - smoothstep(0.0, 0.26, p.y)) * smoothstep(0.35, 0.65, m1) * step(-0.02, p.y);
	col *= 1.0 - 0.3 * o.wet;
	float groove = sin(p.y * 190.0 + vnoise(p * 3.0) * 5.0) * wall * fine * step(0.0, p.y);
	// ore mineral glinting on walls the swarm has exposed (honey-brown monazite-like specks)
	float ore_here = smoothstep(cutoff * 0.85, cutoff * 1.4, grade_s);
	o.glint = smoothstep(0.8, 0.9, vnoise(p * 34.0 + 77.0)) * ore_here * wall * mid * step(0.0, p.y);
	o.col = mix(col, vec3(0.70, 0.45, 0.17), o.glint * 0.75);
	o.hgt = -crack * 0.006 - joint * 0.008 + (vnoise(p * 23.0) - 0.5) * 0.006 * mid + (g1 - 0.5) * 0.002 * fine + groove * 0.0012
		+ (m2 - 0.5) * 0.02 * mid;
	o.tilt = vec3((blk.y - 0.5) * 0.3, 0.0, (blk.z - 0.5) * 0.3) * top;
	o.mott = m1;
	return o;
}
