// A piece broken off the face. It is coloured by where it sat in the rock, not where it is now, so it
// matches the wall exactly while the slab is still standing and keeps that face as it tumbles.
shader_type spatial;

#include "res://shaders/mine_common.gdshaderinc"
#include "res://shaders/rock_surface.gdshaderinc"

instance uniform vec4 rest = vec4(0.0);     // where the piece's centre was, and the slab's heading
varying vec3 v_rest;

void vertex() {
	float c = cos(rest.w);
	float s = sin(rest.w);
	mat3 turn = mat3(vec3(c, 0.0, -s), vec3(0.0, 1.0, 0.0), vec3(s, 0.0, c));
	vec3 r = turn * VERTEX + rest.xyz;
	// rough up the cut planes; keyed on the resting place, so neighbouring pieces still fit together
	vec3 rough = vec3(vnoise(r * 13.0), vnoise(r * 13.0 + 21.0), vnoise(r * 13.0 + 43.0)) - 0.5;
	VERTEX += transpose(turn) * rough * 0.05;
	v_rest = turn * VERTEX + rest.xyz;
}

void fragment() {
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	vec3 n_geo = normalize(cross(dpdy, dpdx));
	vec3 n_r = normalize(cross(dFdy(v_rest), dFdx(v_rest)));
	float wall = 1.0 - smoothstep(0.45, 0.7, abs(n_r.y));
	Rock rk = rock_at(v_rest, wall, length(fwidth(v_rest)));
	vec3 r1 = cross(dpdy, n_geo);
	vec3 r2 = cross(n_geo, dpdx);
	float det = dot(dpdx, r1);
	NORMAL = normalize(abs(det) * n_geo - sign(det) * (dFdx(rk.hgt) * r1 + dFdy(rk.hgt) * r2));
	ALBEDO = pow(rk.col, vec3(2.2));
	ROUGHNESS = mix(0.95, 0.3, rk.glint);
	METALLIC = rk.glint * 0.35;
	SPECULAR = 0.35;
}
