// Backfill in mined-out drifts. The mesh is the same block as the rock, so the fill can follow the
// broken rock walls exactly (shared rock_wall()); everything above fill_h folds onto its top.
//   Waste rock (most fill): loose, poorly sorted angular rubble, slumping into a rubble face toward
//   open drifts.
//   Cemented paste: flat, poured concrete-like fill, held by a hazard-striped bulkhead toward open drifts.
// The instance colour's red channel says which (> 0.4 = paste).
shader_type spatial;
render_mode cull_back;

uniform float block_h = 0.72;
uniform float fill_h = 0.432;   // top of the fill: a vertex row of the rock blocks, so the seam is exact

#include "res://shaders/mine_common.gdshaderinc"

varying vec3 v_wpos;
varying float v_paste;
varying flat vec2 v_cell;

// gentle hummocks on the waste-rock surface (world.gd places loose stones with the same formula)
float mound(vec2 xz) {
	return 0.016 * sin(xz.x * 5.3 + 1.1) * sin(xz.y * 4.7 + 2.3) + 0.008 * sin(xz.x * 11.0 - xz.y * 9.0 + 0.7);
}

// 3D Voronoi: x = distance to the nearest stone centre, y = distance to the gap, zw = stone id
vec4 stones(vec3 p) {
	vec3 ip = floor(p);
	vec3 fp = fract(p);
	float f1 = 8.0;
	float f2 = 8.0;
	vec3 id = vec3(0.0);
	for (int z = -1; z <= 1; z++)
	for (int y = -1; y <= 1; y++)
	for (int x = -1; x <= 1; x++) {
		vec3 g = vec3(float(x), float(y), float(z));
		vec3 r = g + hash33(ip + g) - fp;
		float d = dot(r, r);
		if (d < f1) { f2 = f1; f1 = d; id = ip + g; } else if (d < f2) { f2 = d; }
	}
	return vec4(sqrt(f1), sqrt(f2) - sqrt(f1), hash3(id + 0.37), hash3(id * 1.7 + 4.1));
}

void vertex() {
	vec3 ctr = MODEL_MATRIX[3].xyz;
	ivec2 cc = ivec2(floor(ctr.xz / cell));
	vec3 wp0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float paste = step(0.4, COLOR.r);
	float waste = 1.0 - paste;
	v_paste = paste;
	v_cell = vec2(cc);
	wp0.y = min(wp0.y, fill_h);
	float hc = cell * 0.5;
	vec2 lp = VERTEX.xz;
	vec2 sg = sign(lp);
	float kx = cell_kind(cc + ivec2(int(sg.x), 0));
	float ky = cell_kind(cc + ivec2(0, int(sg.y)));
	bool on_x = abs(lp.x) > hc - 0.001;
	bool on_y = abs(lp.y) > hc - 0.001;
	vec3 p = wp0;
	if ((on_x && kx < 0.25) || (on_y && ky < 0.25)) {
		float edge;
		p.xz = rock_wall(wp0, edge);   // meet the broken rock wall exactly
	}
	// toward an open drift, waste rock slumps into a rubble face; paste stands vertical
	float ex = kx > 0.75 ? smoothstep(hc - 0.16, hc, abs(lp.x)) : 0.0;
	float ey = ky > 0.75 ? smoothstep(hc - 0.16, hc, abs(lp.y)) : 0.0;
	float e = max(ex, ey);
	float slump = waste * pow(e, 1.5);
	vec2 inward = -vec2(sg.x * ex, sg.y * ey);
	float hf = wp0.y / fill_h;
	p.xz += inward * waste * (0.08 * hf + (vnoise(wp0 * 9.0) - 0.5) * 0.04);
	p.y *= 1.0 - 0.45 * slump;
	if (wp0.y > fill_h - 0.001) {
		p.y += waste * (mound(p.xz) + (vnoise(wp0 * 7.0) - 0.5) * 0.014) * (1.0 - slump * 0.45);
	}
	VERTEX = (inverse(MODEL_MATRIX) * vec4(p, 1.0)).xyz;
	v_wpos = p;
}

void fragment() {
	vec3 wp = v_wpos;
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n_geo = normalize(cross(dpdy, dpdx));
	vec3 n_w = normalize((INV_VIEW_MATRIX * vec4(n_geo, 0.0)).xyz);
	float wall = 1.0 - smoothstep(0.55, 0.8, abs(n_w.y));
	float fw = length(fwidth(wp));
	float fine = 1.0 - smoothstep(0.004, 0.02, fw);
	float mid = 1.0 - smoothstep(0.015, 0.05, fw);
	float paste = v_paste;

	// ---- waste rock: angular broken stones in three sizes, flat facets, thin dark cracks, open pores
	vec4 big = stones(wp * 8.0);
	vec4 med = stones(wp * 17.0 + 3.1);
	vec4 sml = stones(wp * 38.0 + 7.7);
	float is_big = step(0.62, big.z);
	float is_med = (1.0 - is_big) * step(0.3, med.z);
	float is_sml = 1.0 - is_big - is_med;
	float gap = (is_big * (1.0 - smoothstep(0.0, 0.03 + fw * 8.0, big.y))
		+ is_med * (1.0 - smoothstep(0.0, 0.05 + fw * 17.0, med.y))
		+ is_sml * (1.0 - smoothstep(0.0, 0.1 + fw * 38.0, sml.y))) * mid;
	float tone = big.z * is_big + med.z * is_med + sml.z * is_sml;
	float hue = big.w * is_big + med.w * is_med + sml.w * is_sml;
	vec3 wcol = mix(vec3(0.24, 0.25, 0.27), vec3(0.33, 0.305, 0.265), hue) * (0.78 + 0.4 * fract(tone * 7.13));
	wcol = mix(wcol, vec3(0.2, 0.19, 0.18) * (0.8 + 0.4 * sml.w), is_sml * 0.6);   // fines are darker and dustier
	float pore = is_sml * step(sml.z, 0.14) * mid;
	wcol *= (1.0 - 0.55 * gap) * (1.0 - 0.6 * pore);
	wcol *= 0.92 + 0.16 * vnoise(wp * 3.0);

	// ---- cemented paste: smooth grey fill with pores and fine shrinkage cracks
	vec3 pcol = vec3(0.37, 0.368, 0.355) * (0.93 + 0.14 * vnoise(wp * 4.0)) * (0.97 + 0.06 * vnoise(wp * 30.0));
	float ppore = smoothstep(0.84, 0.92, vnoise(wp * 80.0)) * fine;
	vec4 sh = stones(vec3(wp.xz * 5.0, 0.5));
	float scrack = (1.0 - smoothstep(0.0, 0.02 + fw * 5.0, sh.y)) * (1.0 - wall) * fine * step(0.4, vnoise(vec3(wp.xz * 3.0, 2.0)));
	pcol *= (1.0 - 0.4 * ppore) * (1.0 - 0.25 * scrack);
	// a bulkhead (shotcrete wall) holds the paste where it faces an open drift, with a hazard band
	ivec2 cc = ivec2(v_cell);
	vec2 nd = abs(n_w.x) > abs(n_w.z) ? vec2(sign(n_w.x), 0.0) : vec2(0.0, sign(n_w.z));
	float bulk = paste * wall * step(0.75, cell_kind(cc + ivec2(nd)));
	vec3 bcol = vec3(0.31, 0.31, 0.3) * (0.85 + 0.3 * vnoise(wp * 18.0));
	float along = dot(wp.xz, vec2(-nd.y, nd.x));
	float band = smoothstep(fill_h - 0.075, fill_h - 0.07, wp.y) * (1.0 - smoothstep(fill_h - 0.012, fill_h - 0.008, wp.y));
	vec3 hazard = mix(vec3(0.05, 0.05, 0.05), vec3(0.98, 0.70, 0.1), step(0.5, fract((along + wp.y) * 7.0)));
	bcol = mix(bcol, hazard, band);
	pcol = mix(pcol, bcol, bulk);

	vec3 col = mix(wcol, pcol, paste);
	col *= mix(1.0, mix(0.55, 1.0, smoothstep(0.0, fill_h, wp.y)), wall);   // darker low on faces

	float hgt = mix(-gap * 0.006 - pore * 0.01,
		-ppore * 0.002 - scrack * 0.003 + (vnoise(wp * 30.0) - 0.5) * 0.004 * bulk, paste);
	float dhx = dFdx(hgt);
	float dhy = dFdy(hgt);
	vec3 r1 = cross(dpdy, n_geo);
	vec3 r2 = cross(n_geo, dpdx);
	float det = dot(dpdx, r1);
	vec3 grad = sign(det) * (dhx * r1 + dhy * r2);
	vec3 n = normalize(abs(det) * n_geo - grad);
	// each waste stone is a flat facet tilted its own way: angular, not cobbles
	vec3 facet = (hash33(vec3(tone, hue, 1.0) * 91.0) - 0.5) * mix(0.9, 0.4, is_sml) * (1.0 - paste) * mid;
	NORMAL = normalize(n + (VIEW_MATRIX * vec4(facet, 0.0)).xyz);
	ALBEDO = pow(col, vec3(2.2));
	ROUGHNESS = mix(0.92, mix(0.86, 0.6, band * bulk), paste);
}
