// Shared by rock.gdshader and fill.gdshader: noise, and where a point on a drift wall ends up.
// Both shaders run the same function on the same world positions, so backfill meets the broken rock
// walls exactly.

uniform vec2 grid = vec2(60.0, 40.0);   // cells
uniform float cell = 0.5;               // metres
uniform float wall_amp = 0.065;          // how far walls break back into the rock (never into the drift)
uniform sampler2D open_tex : filter_nearest;   // 0 = rock (up to 0.24 = partly cut), 0.5 = backfilled drift, 1 = open drift

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

vec3 hash33(vec3 p) {
	p = vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)));
	return fract(sin(p) * 43758.5453123);
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

float fbm(vec3 p) {
	float a = 0.5;
	float s = 0.0;
	for (int k = 0; k < 4; k++) {
		s += a * vnoise(p);
		p = p * 2.03 + vec3(1.7, 9.2, 3.1);
		a *= 0.5;
	}
	return s / 0.9375;
}

// what a cell is right now: 0..0.24 rock, 0.5 backfilled, 1 open
float cell_kind(ivec2 c) {
	if (c.x < 0 || c.y < 0 || c.x >= int(grid.x) || c.y >= int(grid.y)) return 0.0;
	return texelFetch(open_tex, c, 0).r;
}

// 1 where a drift was ever dug (open or backfilled): the rock walls stay broken back either way.
// A cell being cut goes from 0 to 0.48, which moves its wall from the cell's edge to its middle.
float cell_dug(ivec2 c) {
	float k = cell_kind(c);
	return k < 0.25 ? k * 2.0 : 1.0;
}

// "openness" blended smoothly between cell centres, with its gradient (per metre).
// The rock surface is where this crosses 0.5: straight along a wall, rounded at corners.
vec3 open_field(vec2 xz) {
	vec2 p = xz / cell - 0.5;
	vec2 i = floor(p);
	vec2 f = p - i;
	ivec2 c = ivec2(i);
	float a = cell_dug(c);
	float b = cell_dug(c + ivec2(1, 0));
	float d = cell_dug(c + ivec2(0, 1));
	float e = cell_dug(c + ivec2(1, 1));
	float o = mix(mix(a, b, f.x), mix(d, e, f.x), f.y);
	float gx = mix(b - a, e - d, f.y) / cell;
	float gy = mix(d - a, e - b, f.x) / cell;
	return vec3(o, gx, gy);
}

// Where a point of a drift wall ends up. Points that stick out past the rounded contour are pulled
// back onto it (no square corners), then every wall point breaks back into the rock by a noisy amount
// and slides along the wall a little, so the facets slant like broken rock. edge = 1 on the wall,
// fading to 0 about 15 cm into the rock.
vec2 rock_wall(vec3 wp0, out float edge) {
	vec2 xz = wp0.xz;
	float o0 = open_field(xz).x;
	for (int k = 0; k < 2; k++) {
		vec3 q = open_field(xz);
		if (q.x <= 0.5) break;
		vec2 g = q.yz;
		vec2 st = (q.x - 0.5) * g / max(dot(g, g), 1.0);
		float len = length(st);
		xz -= st * min(1.0, 0.2 / max(len, 1e-5));
	}
	vec2 g = open_field(xz).yz;
	vec2 into = -g / max(length(g), 1e-4);
	edge = smoothstep(0.2, 0.5, o0);
	float amt = wall_amp * (0.15 + 0.85 * vnoise(wp0 * vec3(6.0, 5.0, 6.0))) + wall_amp * 0.7 * vnoise(wp0 * 14.0 + 5.0);
	float slide = (vnoise(wp0 * 9.0 + 2.0) - 0.5) * 0.07;
	return xz + (into * amt + vec2(-into.y, into.x) * slide) * edge;
}
