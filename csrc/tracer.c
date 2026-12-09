/*
 * Sprite baker ray tracer.
 *
 * Scene = flat array of Shape structs + flat array of world-space planes,
 * passed in-process from Python through ctypes. No scene files.
 *
 * Shape types: convex solids (intersection of half-spaces: boxes, wedges,
 * extruded profiles, many-sided prisms and cones), capsules, ellipsoids.
 *
 * Per pixel: ss*ss stratified samples, closest hit through a BVH, procedural
 * pattern evaluated at the 3D hit point, per-render weathering, sun with
 * jittered soft shadow rays, cosine ambient occlusion, Blinn specular.
 * Ground plane hits become a transparent shadow (black, alpha = shadow).
 *
 * Outputs: premultiplied linear RGBA, depth, model-space position + part id,
 * model-space normal.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

enum { SH_CONVEX = 0, SH_CAPSULE = 1, SH_ELLIPSOID = 2 };
enum { F_NO_CAMERA = 1, F_NO_SHADOW = 2, F_GROUND_SHADOW_ONLY = 4, F_EMISSIVE = 8 };

typedef struct {
    int32_t type, flags, plane_start, plane_count;
    int32_t pattern, ncolors, part_id, pad;
    float colors[5][3]; /* linear RGB */
    float scale, spec, rough, wear;
    float params[4];
    float a[3], b[3]; /* capsule ends; ellipsoid: a = centre, b = radii */
    float radius;
    float rot[9];        /* ellipsoid: rows = local axes in world */
    float tex_origin[3];
    float tex_axes[9];   /* rows = texture u, v, w axes in world */
    float bmin[3], bmax[3];
} Shape;

typedef struct {
    int32_t width, height, ss, shadow_rays;
    int32_t ao_rays, seed, use_ground, pad;
    float origin[3], fwd[3], right[3], up[3]; /* right/up span the full frame */
    float sun_dir[3], sun_color[3], sky_color[3], bounce_color[3];
    float sun_radius, ao_dist, ground_z, shadow_opacity;
    float dirt, dirt_height, edge_wear, snow;
    float burn, rain, wet, pad2;
    float dirt_color[3], snow_color[3];
} Render;

EXPORT int sb_shape_size(void) { return (int)sizeof(Shape); }
EXPORT int sb_render_size(void) { return (int)sizeof(Render); }

/* ------------------------------------------------------------------ math */
typedef struct { float x, y, z; } V;
static inline V v3(float x, float y, float z) { V r = {x, y, z}; return r; }
static inline V vp(const float *p) { return v3(p[0], p[1], p[2]); }
static inline V add(V a, V b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline V sub(V a, V b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline V mul(V a, float s) { return v3(a.x * s, a.y * s, a.z * s); }
static inline V vmul(V a, V b) { return v3(a.x * b.x, a.y * b.y, a.z * b.z); }
static inline float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V cross(V a, V b) { return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static inline float len(V a) { return sqrtf(dot(a, a)); }
static inline V norm(V a) { float l = len(a); return l > 0 ? mul(a, 1.0f / l) : a; }
static inline V mixv(V a, V b, float t) { return add(mul(a, 1 - t), mul(b, t)); }
static inline float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
static inline float mixf(float a, float b, float t) { return a + (b - a) * t; }
static inline float fractf(float x) { return x - floorf(x); }
static inline float smooth(float e0, float e1, float x) {
    float t = clampf((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
}
static inline float maxf(float a, float b) { return a > b ? a : b; }
static inline float minf(float a, float b) { return a < b ? a : b; }
#define PI 3.14159265f
#define EPS 1e-4f

/* ----------------------------------------------------------------- noise */
static inline uint32_t hu(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
    return x;
}
static inline uint32_t h4u(int x, int y, int z, int k) {
    return hu((uint32_t)x + hu((uint32_t)y + hu((uint32_t)z + hu((uint32_t)k * 0x9E3779B9U))));
}
static inline float h4(int x, int y, int z, int k) { return (h4u(x, y, z, k) & 0xffffff) / 16777215.0f; }

static float vnoise(V p) {
    float fx = floorf(p.x), fy = floorf(p.y), fz = floorf(p.z);
    int ix = (int)fx, iy = (int)fy, iz = (int)fz;
    float ux = p.x - fx, uy = p.y - fy, uz = p.z - fz;
    ux = ux * ux * (3 - 2 * ux); uy = uy * uy * (3 - 2 * uy); uz = uz * uz * (3 - 2 * uz);
    float c000 = h4(ix, iy, iz, 0), c100 = h4(ix + 1, iy, iz, 0);
    float c010 = h4(ix, iy + 1, iz, 0), c110 = h4(ix + 1, iy + 1, iz, 0);
    float c001 = h4(ix, iy, iz + 1, 0), c101 = h4(ix + 1, iy, iz + 1, 0);
    float c011 = h4(ix, iy + 1, iz + 1, 0), c111 = h4(ix + 1, iy + 1, iz + 1, 0);
    float x00 = mixf(c000, c100, ux), x10 = mixf(c010, c110, ux);
    float x01 = mixf(c001, c101, ux), x11 = mixf(c011, c111, ux);
    return mixf(mixf(x00, x10, uy), mixf(x01, x11, uy), uz);
}
static float fbm(V p, int oct) {
    float s = 0, a = 0.5f, n = 0;
    for (int i = 0; i < oct; i++) {
        s += a * vnoise(p); n += a; a *= 0.5f;
        p = add(mul(p, 2.03f), v3(17.1f, 9.3f, 3.7f));
    }
    return s / n;
}
/* domain-warped fbm for organic blotches */
static float wfbm(V p, int oct) {
    V w = v3(fbm(add(p, v3(5.2f, 1.3f, 7.7f)), 3), fbm(add(p, v3(1.7f, 9.2f, 2.1f)), 3), fbm(add(p, v3(8.3f, 2.8f, 4.4f)), 3));
    return fbm(add(p, mul(sub(w, v3(.5f, .5f, .5f)), 1.6f)), oct);
}
/* 3D cellular noise: F1, F2 and the id of the nearest cell */
static void voronoi3(V p, float *f1, float *f2, uint32_t *id) {
    int ix = (int)floorf(p.x), iy = (int)floorf(p.y), iz = (int)floorf(p.z);
    float d1 = 1e9f, d2 = 1e9f; uint32_t best = 0;
    for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        int cx = ix + x, cy = iy + y, cz = iz + z;
        V f = v3(cx + h4(cx, cy, cz, 1), cy + h4(cx, cy, cz, 2), cz + h4(cx, cy, cz, 3));
        float d = len(sub(f, p));
        if (d < d1) { d2 = d1; d1 = d; best = h4u(cx, cy, cz, 4); }
        else if (d < d2) d2 = d;
    }
    *f1 = d1; *f2 = d2; *id = best;
}
static void voronoi2(float u, float v, float *f1, float *f2, uint32_t *id) {
    int iu = (int)floorf(u), iv = (int)floorf(v);
    float d1 = 1e9f, d2 = 1e9f; uint32_t best = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        int cx = iu + x, cy = iv + y;
        float fx = cx + 0.1f + 0.8f * h4(cx, cy, 7, 1), fy = cy + 0.1f + 0.8f * h4(cx, cy, 7, 2);
        float d = sqrtf((fx - u) * (fx - u) + (fy - v) * (fy - v));
        if (d < d1) { d2 = d1; d1 = d; best = h4u(cx, cy, 7, 4); }
        else if (d < d2) d2 = d;
    }
    *f1 = d1; *f2 = d2; *id = best;
}
static inline float idf(uint32_t id, int k) { return (hu(id + (uint32_t)k * 0x632BE5ABU) & 0xffff) / 65535.0f; }

/* ---------------------------------------------------------------- patterns */
static const char *PATTERN_NAMES[] = {
    "solid", "noise", "camo_blotch", "camo_digital", "camo_splinter",
    "camo_tiger", "camo_ambush", "brick", "stone_block", "cobble",
    "roof_tile", "slate", "planks", "wood_grain", "metal_plates",
    "riveted", "tread_plate", "corrugated", "track_links", "road_wheel",
    "tyre", "glass", "concrete", "plaster", "rust",
    "grime", "checker", "stripes", "hazard", "grate",
    "vents", "hex", "bark", "leaves", "thatch",
    "marble", "sandbag", "canvas", "windows", "camo_brush",
    "chipped_paint", "gradient", "dots", "moss_stone", "cracked",
    "netting", "scales", "rubber", "grass", "sand",
    "crate",
};
#define NPATTERNS ((int)(sizeof(PATTERN_NAMES) / sizeof(PATTERN_NAMES[0])))
EXPORT int sb_pattern_count(void) { return NPATTERNS; }
EXPORT const char *sb_pattern_name(int i) { return (i >= 0 && i < NPATTERNS) ? PATTERN_NAMES[i] : ""; }

static inline V colr(const Shape *s, int i) {
    if (i >= s->ncolors) i = s->ncolors - 1;
    if (i < 0) i = 0;
    return vp(s->colors[i]);
}
#define C(i) colr(s, (i))
/* pick one of the colours (or a blend toward the next) from a 0..1 value */
static V pick(const Shape *s, float t) {
    int n = s->ncolors < 1 ? 1 : s->ncolors;
    int i = (int)(clampf(t, 0, 0.9999f) * n);
    return C(i);
}

typedef struct { V q; V ln; float u, v; int face; } TexCtx;

/* Returns linear albedo. *spec is a specular multiplier the pattern may change. */
static V pattern(const Shape *s, V p, V n, float *spec) {
    TexCtx t;
    V o = vp(s->tex_origin);
    V ax = vp(s->tex_axes), ay = vp(s->tex_axes + 3), az = vp(s->tex_axes + 6);
    V d = sub(p, o);
    float sc = s->scale > 1e-6f ? s->scale : 1.0f;
    V raw = v3(dot(d, ax), dot(d, ay), dot(d, az));
    t.q = mul(raw, 1.0f / sc);
    t.ln = v3(dot(n, ax), dot(n, ay), dot(n, az));
    float aX = fabsf(t.ln.x), aY = fabsf(t.ln.y), aZ = fabsf(t.ln.z);
    if (aZ >= aX && aZ >= aY) { t.u = t.q.x; t.v = t.q.y; t.face = 2; }
    else if (aX >= aY) { t.u = t.q.y; t.v = t.q.z; t.face = 0; }
    else { t.u = t.q.x; t.v = t.q.z; t.face = 1; }
    V q = t.q; float u = t.u, v = t.v;
    const float *P = s->params;
    float f1, f2; uint32_t id;

    switch (s->pattern) {
    case 0: return C(0);
    case 1: return mixv(C(0), C(1), smooth(0.25f, 0.75f, fbm(mul(q, 4), 4)));
    case 2: case 3: case 39: { /* camo blotch / digital / brush */
        V qq = q;
        if (s->pattern == 3) { float px = P[0] > 0 ? P[0] : 0.09f; qq = v3(floorf(q.x / px) * px, floorf(q.y / px) * px, floorf(q.z / px) * px); }
        if (s->pattern == 39) qq = vmul(q, v3(0.55f, 1.4f, 1.0f));
        V c = C(0);
        for (int i = 1; i < s->ncolors; i++) {
            float nv = (s->pattern == 3) ? fbm(add(qq, v3(i * 31.7f, i * 7.3f, i * 13.1f)), 3)
                                         : wfbm(add(qq, v3(i * 31.7f, i * 7.3f, i * 13.1f)), 4);
            float th = 0.5f + 0.02f * i;
            if (nv > th) c = C(i);
        }
        return c;
    }
    case 4: { /* splinter: angular cells */
        voronoi3(vmul(q, v3(1.0f, 2.2f, 1.6f)), &f1, &f2, &id);
        return pick(s, idf(id, 1));
    }
    case 5: { /* tiger stripes */
        float w = q.x * 1.0f + 1.2f * fbm(mul(q, 0.8f), 3);
        float st = sinf(w * 2 * PI * 1.3f) + (fbm(mul(q, 3), 3) - 0.5f) * 1.2f;
        V c = C(0);
        if (fbm(add(q, v3(9, 9, 9)), 3) > 0.55f) c = C(2);
        if (st > 0.55f) c = C(1);
        return c;
    }
    case 6: { /* ambush: blotches + dots */
        V c = C(0);
        int nc = s->ncolors;
        for (int i = 1; i < (nc > 1 ? nc - 1 : 1); i++)
            if (wfbm(add(q, v3(i * 31.7f, i * 7.3f, i * 13.1f)), 4) > 0.52f) c = C(i);
        voronoi3(mul(q, 6), &f1, &f2, &id);
        if (f1 < 0.18f && idf(id, 2) > 0.4f) c = C(nc - 1);
        return c;
    }
    case 7: { /* brick: scale = brick length, P0 = height ratio, P1 = mortar */
        float hr = P[0] > 0 ? P[0] : 0.45f, mw = P[1] > 0 ? P[1] : 0.06f;
        float row = floorf(v / hr);
        float uu = u + 0.5f * ((int)row & 1);
        float col = floorf(uu);
        float bx = fractf(uu), by = fractf(v / hr);
        if (bx < mw || by < mw / hr) return mul(C(1), 0.9f + 0.2f * vnoise(mul(q, 30)));
        float j = h4((int)col, (int)row, 3, 9);
        V c = mixv(C(0), C(2), j * j);
        return mul(c, 0.82f + 0.3f * h4((int)col, (int)row, 5, 1) + 0.12f * (fbm(mul(q, 14), 3) - 0.5f));
    }
    case 8: { /* stone blocks with varying rows */
        float row = floorf(v / 0.6f);
        float rh = fractf(v / 0.6f);
        float uu = u * (0.8f + 0.4f * h4((int)row, 1, 1, 3)) + h4((int)row, 2, 2, 2);
        float bx = fractf(uu);
        if (bx < 0.03f || rh < 0.05f) return mul(C(1), 0.95f);
        float j = h4((int)floorf(uu), (int)row, 1, 5);
        V c = mixv(C(0), C(2), j);
        return mul(c, 0.8f + 0.35f * fbm(mul(q, 6), 4));
    }
    case 9: { /* cobble */
        voronoi2(u * 3, v * 3, &f1, &f2, &id);
        if (f2 - f1 < 0.09f) return C(1);
        return mul(mixv(C(0), C(2), idf(id, 1)), 0.75f + 0.4f * (1 - f1));
    }
    case 10: { /* roof tiles with scalloped lower edges and lapped shading */
        float tw = 1.0f, th = P[0] > 0 ? P[0] : 0.7f;
        float row = floorf(v / th);
        float uu = u / tw + 0.5f * ((int)row & 1);
        float lx = fractf(uu) - 0.5f, ly = fractf(v / th);
        float scallop = 0.18f * sqrtf(maxf(0, 0.25f - lx * lx)) * 4;
        V c = mixv(C(0), C(1), h4((int)floorf(uu), (int)row, 2, 7));
        float shade = 0.65f + 0.45f * smooth(0.0f, 0.6f, ly - scallop * 0.3f);
        if (fabsf(lx) > 0.47f) shade *= 0.6f;
        return mul(c, shade);
    }
    case 11: { /* slate */
        float row = floorf(v / 0.35f);
        float uu = u / 0.6f + 0.5f * ((int)row & 1);
        float bx = fractf(uu), by = fractf(v / 0.35f);
        float shade = 0.75f + 0.3f * by;
        if (bx < 0.04f || by < 0.06f) shade *= 0.5f;
        return mul(mixv(C(0), C(1), h4((int)floorf(uu), (int)row, 1, 1)), shade);
    }
    case 12: { /* planks along u; scale = plank width */
        float row = floorf(v);
        float seg = floorf(u / 3.0f + h4((int)row, 0, 0, 3));
        float by = fractf(v);
        float bx = fractf(u / 3.0f + h4((int)row, 0, 0, 3));
        if (by < 0.05f || bx < 0.008f) return mul(C(0), 0.35f);
        float g = fbm(v3(u * 0.6f, v * 12.0f, row * 3.1f), 4);
        V c = mixv(C(0), C(1), smooth(0.35f, 0.7f, g));
        return mul(c, 0.85f + 0.25f * h4((int)row, (int)seg, 4, 4));
    }
    case 13: { /* wood grain rings around the u axis */
        float r = sqrtf(q.y * q.y + q.z * q.z) * 6 + 2 * fbm(mul(q, 1.5f), 3);
        return mixv(C(0), C(1), smooth(0.3f, 0.8f, fractf(r)));
    }
    case 14: case 15: { /* metal plates with panel lines and rivets; P0 = panel size */
        float ps = P[0] > 0 ? P[0] : 1.0f;
        float pu = u / ps, pv = v / ps;
        float fx = fractf(pu), fy = fractf(pv);
        float tone = 0.92f + 0.12f * h4((int)floorf(pu), (int)floorf(pv), t.face, 2);
        V c = mul(C(0), tone);
        float edge = minf(minf(fx, 1 - fx), minf(fy, 1 - fy)) * ps;
        if (s->pattern == 14 && edge < 0.012f) return mul(C(0), 0.45f);
        /* rivets along panel borders */
        float rs = 0.08f;
        if (edge < 0.05f && edge > 0.02f) {
            float along = (minf(fx, 1 - fx) < minf(fy, 1 - fy)) ? v : u;
            float k = fractf(along / rs) - 0.5f;
            if (fabsf(k) < 0.18f) { *spec *= 2.0f; return mul(C(s->ncolors > 1 ? 1 : 0), 1.25f); }
        }
        return mul(c, 0.95f + 0.1f * fbm(mul(q, 20), 2));
    }
    case 16: { /* tread / diamond plate */
        float a = u * 6, b = v * 6;
        float ru = a + b, rv = a - b;
        int alt = ((int)floorf(ru) + (int)floorf(rv)) & 1;
        float lx = fractf(ru) - 0.5f, ly = fractf(rv) - 0.5f;
        float e = alt ? (lx * lx * 8 + ly * ly * 0.6f) : (ly * ly * 8 + lx * lx * 0.6f);
        *spec *= 1.5f;
        return e < 0.25f ? mul(C(0), 1.3f) : C(0);
    }
    case 17: { float c = 0.5f + 0.5f * sinf(u * 2 * PI * 4); return mul(C(0), 0.7f + 0.4f * c); }
    case 18: { /* track links. tex frame: u = along track, v = across, w = up. P = half_len, radius, link_len */
        V lq = raw;
        float hl = P[0], R = P[1] > 0 ? P[1] : 0.3f, ll = P[2] > 0 ? P[2] : 0.16f;
        if (fabsf(t.ln.y) > 0.75f) { /* side faces: plain steel with pin heads */
            float sidx = lq.x;
            float pin = fractf(sidx / ll) - 0.5f;
            float rr = fabsf(lq.z);
            float rim = fabsf(rr - R * 0.85f);
            if (fabsf(lq.x) > hl) rim = fabsf(sqrtf((fabsf(lq.x) - hl) * (fabsf(lq.x) - hl) + lq.z * lq.z) - R * 0.85f);
            if (rim < 0.03f && fabsf(pin) < 0.2f) return mul(C(1), 1.4f);
            return C(1);
        }
        float sx;
        if (fabsf(lq.x) <= hl) sx = (lq.z > 0) ? lq.x : -lq.x;
        else sx = (lq.x > 0 ? 1 : -1) * (hl + atan2f(lq.z, fabsf(lq.x) - hl) * R);
        float f = fractf(sx / ll);
        float across = lq.y / (P[3] > 0 ? P[3] : 0.5f);
        V c = mul(C(0), 0.85f + 0.3f * vnoise(mul(lq, 25)));
        if (f < 0.14f) c = mul(C(0), 0.35f);
        else if (fabsf(across) < 0.09f && f > 0.3f && f < 0.75f) { c = C(2); *spec *= 2; }
        else if (fabsf(fabsf(across) - 0.3f) < 0.03f) c = mul(C(0), 0.6f);
        return c;
    }
    case 19: { /* road wheel: w axis = wheel axle. P0 = radius */
        float R = P[0] > 0 ? P[0] : 0.4f;
        V lq = raw;
        float r = sqrtf(lq.x * lq.x + lq.y * lq.y) / R;
        if (fabsf(t.ln.z) < 0.6f) return mul(C(0), 0.9f + 0.2f * vnoise(mul(lq, 30))); /* tyre face */
        if (r > 0.84f) return C(0);                      /* rubber rim */
        if (r < 0.22f) return mul(C(1), 0.7f);           /* hub cap */
        float ang = atan2f(lq.y, lq.x);
        if (r > 0.27f && r < 0.36f && fabsf(fractf(ang / (2 * PI) * 8) - 0.5f) < 0.18f) { *spec *= 2; return mul(C(1), 1.35f); }
        if (fabsf(r - 0.8f) < 0.03f) return mul(C(1), 0.6f);
        return C(1);
    }
    case 20: { /* tyre with tread blocks around the w axle */
        V lq = raw;
        float ang = atan2f(lq.y, lq.x);
        if (fabsf(t.ln.z) > 0.6f) return mul(C(0), 1.1f);
        float f = fractf(ang / (2 * PI) * 28 + (lq.z > 0 ? 0.5f : 0));
        return f < 0.4f ? mul(C(0), 0.5f) : C(0);
    }
    case 21: { *spec *= 4; float g = smooth(-1, 1, v * 0.8f); return mixv(C(0), C(s->ncolors > 1 ? 1 : 0), g); }
    case 22: { /* concrete: noise, stains, form lines */
        float nz = fbm(mul(q, 3), 5);
        V c = mul(C(0), 0.8f + 0.35f * nz);
        if (fractf(v / 1.2f) < 0.012f) c = mul(c, 0.7f);
        float st = fbm(v3(u * 3, v * 0.4f, 1), 3);
        if (st > 0.6f) c = mixv(c, C(1), (st - 0.6f) * 2);
        return c;
    }
    case 23: { /* plaster with hairline cracks */
        V c = mul(C(0), 0.88f + 0.2f * fbm(mul(q, 5), 4));
        voronoi3(mul(q, 1.3f), &f1, &f2, &id);
        if (f2 - f1 < 0.02f && fbm(mul(q, 2), 2) > 0.55f) c = C(1);
        return c;
    }
    case 24: { /* rust over base */
        float r = wfbm(mul(q, 2), 5);
        V c = C(0);
        if (r > 0.5f) c = mixv(C(1), C(2), smooth(0.5f, 0.75f, fbm(mul(q, 9), 3)));
        else c = mixv(c, C(1), smooth(0.42f, 0.5f, r));
        return c;
    }
    case 25: { float g = fbm(mul(q, 3), 5); return mul(mixv(C(0), C(1), smooth(0.45f, 0.75f, g)), 0.9f + 0.2f * vnoise(mul(q, 40))); }
    case 26: { int k = ((int)floorf(u) + (int)floorf(v)) & 1; return k ? C(1) : C(0); }
    case 27: { float w = P[0] > 0 ? P[0] : 0.5f; return fractf(v) < w ? C(1) : C(0); }
    case 28: { return fractf((u + v) * 0.5f) < 0.5f ? C(0) : C(1); }
    case 29: { /* grate: P0 = bar fraction */
        float b = P[0] > 0 ? P[0] : 0.25f;
        float fx = fractf(u * 8), fy = fractf(v * 8);
        if (fx < b || fy < b) { *spec *= 1.5f; return C(0); }
        return mul(C(s->ncolors > 1 ? 1 : 0), 0.15f);
    }
    case 30: { /* vents / louvres */
        float f = fractf(v * 6);
        float shade = f < 0.25f ? 0.25f : 0.7f + 0.5f * f;
        return mul(C(0), shade);
    }
    case 31: { /* hex grid */
        float hx = u * 3, hy = v * 3 * 1.1547f;
        float row = floorf(hy);
        float cx = hx + 0.5f * ((int)row & 1);
        float lx = fractf(cx) - 0.5f, ly = fractf(hy) - 0.5f;
        float e = maxf(fabsf(lx) * 1.732f + fabsf(ly), fabsf(ly) * 2) ;
        if (e > 0.9f) return C(1);
        return mul(C(0), 0.9f + 0.2f * h4((int)floorf(cx), (int)row, 0, 2));
    }
    case 32: { /* bark: vertical ridges along w */
        float ang = atan2f(raw.y, raw.x);
        float r = fbm(v3(ang * 4, q.z * 1.5f, 0), 4);
        float ridge = fabsf(sinf(ang * 9 + r * 6));
        return mixv(mul(C(0), 0.5f), C(0), smooth(0.2f, 0.8f, ridge)) ;
    }
    case 33: { /* leaves: clustered cells, colour jitter, dark gaps */
        voronoi3(mul(q, 5), &f1, &f2, &id);
        float j = idf(id, 3);
        V c = pick(s, j);
        c = mul(c, 0.7f + 0.5f * (1 - f1) + 0.2f * (fbm(mul(q, 1.5f), 3) - 0.5f));
        if (f2 - f1 < 0.05f) c = mul(c, 0.5f);
        return c;
    }
    case 34: { float st = fbm(v3(u * 30, v * 1.5f, 0), 3); return mixv(C(0), C(1), smooth(0.35f, 0.7f, st)); }
    case 35: { float m = sinf((q.x + q.y * 0.5f) * 3 + 6 * fbm(mul(q, 1.5f), 5)); return mixv(C(0), C(1), smooth(0.6f, 1.0f, fabsf(m))); }
    case 36: { /* sandbags */
        float row = floorf(v / 0.25f);
        float uu = u / 0.6f + 0.5f * ((int)row & 1);
        float lx = fractf(uu) - 0.5f, ly = fractf(v / 0.25f) - 0.5f;
        float b = 1 - (lx * lx * 3 + ly * ly * 3);
        return mul(mixv(C(0), C(1), h4((int)floorf(uu), (int)row, 0, 0)), 0.55f + 0.55f * clampf(b, 0, 1));
    }
    case 37: { /* canvas: fine weave + soft folds */
        float w = 0.92f + 0.08f * ((((int)floorf(u * 60) + (int)floorf(v * 60)) & 1) ? 1.0f : 0.0f);
        float fold = 0.85f + 0.3f * fbm(v3(u * 2, v * 0.7f, 3), 3);
        return mul(C(0), w * fold);
    }
    case 38: { /* windows: P0,P1 = window w/h fraction of cell; colours: wall, frame, glass */
        float ww = P[0] > 0 ? P[0] : 0.45f, wh = P[1] > 0 ? P[1] : 0.55f;
        float fx = fractf(u) - 0.5f, fy = fractf(v) - 0.5f;
        if (fabsf(fx) < ww * 0.5f && fabsf(fy) < wh * 0.5f) {
            if (fabsf(fx) < ww * 0.5f - 0.04f && fabsf(fy) < wh * 0.5f - 0.04f && fabsf(fx) > 0.015f && fabsf(fy) > 0.015f) {
                *spec *= 5;
                return mul(C(2), 0.7f + 0.6f * smooth(-0.3f, 0.3f, fy));
            }
            return C(1);
        }
        return C(0);
    }
    case 40: { /* chipped paint: c0 paint, c1 primer/metal */
        float ch = fbm(mul(q, 7), 5);
        if (ch > 0.64f) { *spec *= 2; return C(1); }
        return C(0);
    }
    case 41: { float g = clampf((raw.z - P[0]) / (P[1] > 0 ? P[1] : 1), 0, 1); return mixv(C(0), C(1), g); }
    case 42: { voronoi2(u * 4, v * 4, &f1, &f2, &id); return f1 < 0.2f ? C(1) : C(0); }
    case 43: { /* stone with moss on upward-facing parts */
        V c = mul(C(0), 0.75f + 0.4f * fbm(mul(q, 4), 4));
        float m = smooth(0.2f, 0.8f, t.ln.z) * smooth(0.45f, 0.6f, fbm(mul(q, 3), 4));
        return mixv(c, C(1), m);
    }
    case 44: { voronoi2(u * 2, v * 2, &f1, &f2, &id); V c = mul(C(0), 0.85f + 0.3f * idf(id, 1)); return f2 - f1 < 0.05f ? C(1) : c; }
    case 45: { /* camo netting: holes and leaf scraps over a base */
        float g = fractf(u * 10) < 0.15f || fractf(v * 10) < 0.15f ? 1.0f : 0.0f;
        voronoi3(mul(q, 9), &f1, &f2, &id);
        if (idf(id, 1) > 0.45f && f1 < 0.35f) return pick(s, idf(id, 2) * 0.999f + 0.0f);
        return g > 0 ? mul(C(0), 0.6f) : mul(C(0), 0.3f);
    }
    case 46: { /* fish-scale shingles (domes, spires) */
        float row = floorf(v / 0.5f);
        float uu = u + 0.5f * ((int)row & 1);
        float lx = fractf(uu) - 0.5f, ly = fractf(v / 0.5f);
        float r = sqrtf(lx * lx + (ly - 1) * (ly - 1) * 0.8f);
        float shade = r > 0.5f ? 0.6f : 0.75f + 0.5f * (1 - r);
        return mul(mixv(C(0), C(1), h4((int)floorf(uu), (int)row, 1, 1)), shade);
    }
    case 47: return mul(C(0), 0.85f + 0.3f * vnoise(mul(q, 50)));
    case 48: { float b = fbm(v3(u * 25, v * 25, q.z * 5), 3); return mixv(C(0), C(1), smooth(0.4f, 0.65f, b)); }
    case 49: { float b = fbm(mul(q, 6), 5); return mul(mixv(C(0), C(1), smooth(0.4f, 0.6f, b)), 0.92f + 0.16f * vnoise(mul(q, 80))); }
    case 50: { /* crate: frame boards around planks */
        float fx = fractf(u), fy = fractf(v);
        float e = minf(minf(fx, 1 - fx), minf(fy, 1 - fy));
        if (e < 0.11f) return mul(C(1), e < 0.012f ? 0.4f : 1.0f);
        float diag = fabsf(fx - fy);
        if (diag < 0.07f) return mul(C(1), 0.95f);
        float pl = fractf(fy * 4);
        return mul(C(0), pl < 0.05f ? 0.5f : 0.9f + 0.2f * fbm(v3(u * 0.5f, v * 20, 0), 3));
    }
    default: return C(0);
    }
}

/* -------------------------------------------------------------------- BVH */
typedef struct { float bmin[3], bmax[3]; int left, right, first, count; } Node;
typedef struct {
    const Shape *sh; const float *pl; int n;
    Node *nodes; int nnodes; int *idx;
} Scene;

static int build(Scene *sc, int first, int count) {
    int ni = sc->nnodes++;
    Node *nd = &sc->nodes[ni];
    for (int k = 0; k < 3; k++) { nd->bmin[k] = 1e30f; nd->bmax[k] = -1e30f; }
    for (int i = first; i < first + count; i++) {
        const Shape *s = &sc->sh[sc->idx[i]];
        for (int k = 0; k < 3; k++) { nd->bmin[k] = minf(nd->bmin[k], s->bmin[k]); nd->bmax[k] = maxf(nd->bmax[k], s->bmax[k]); }
    }
    nd->left = nd->right = -1; nd->first = first; nd->count = count;
    if (count <= 3) return ni;
    int axis = 0; float ext = -1;
    for (int k = 0; k < 3; k++) if (nd->bmax[k] - nd->bmin[k] > ext) { ext = nd->bmax[k] - nd->bmin[k]; axis = k; }
    /* sort indices by centroid along axis (insertion sort is fine at these sizes) */
    for (int i = first + 1; i < first + count; i++) {
        int v = sc->idx[i];
        float cv = sc->sh[v].bmin[axis] + sc->sh[v].bmax[axis];
        int j = i - 1;
        while (j >= first && sc->sh[sc->idx[j]].bmin[axis] + sc->sh[sc->idx[j]].bmax[axis] > cv) { sc->idx[j + 1] = sc->idx[j]; j--; }
        sc->idx[j + 1] = v;
    }
    int half = count / 2;
    int l = build(sc, first, half);
    int r = build(sc, first + half, count - half);
    nd = &sc->nodes[ni];
    nd->left = l; nd->right = r; nd->count = 0;
    return ni;
}

static inline int hit_box(const float *bmin, const float *bmax, V o, V inv, float tmax) {
    float t0 = 0, t1 = tmax;
    float ov[3] = {o.x, o.y, o.z}, iv[3] = {inv.x, inv.y, inv.z};
    for (int k = 0; k < 3; k++) {
        float a = (bmin[k] - ov[k]) * iv[k], b = (bmax[k] - ov[k]) * iv[k];
        if (a > b) { float tt = a; a = b; b = tt; }
        t0 = maxf(t0, a); t1 = minf(t1, b);
        if (t0 > t1) return 0;
    }
    return 1;
}

typedef struct { float t; int shape; int plane; V n; } Hit;

static int intersect_raw(const Scene *sc, int si, V o, V d, float tmax, Hit *h) {
    const Shape *s = &sc->sh[si];
    if (s->type == SH_CONVEX) {
        float tn = -1e30f, tf = 1e30f; int pi = -1;
        const float *pl = sc->pl + 4 * s->plane_start;
        for (int i = 0; i < s->plane_count; i++) {
            V N = vp(pl + 4 * i);
            float den = dot(N, d), dist = pl[4 * i + 3] - dot(N, o);
            if (fabsf(den) < 1e-9f) { if (dist < 0) return 0; continue; }
            float t = dist / den;
            if (den < 0) { if (t > tn) { tn = t; pi = i; } }
            else if (t < tf) tf = t;
            if (tn > tf) return 0;
        }
        if (pi < 0 || tn < EPS || tn >= tmax) return 0;
        h->t = tn; h->shape = si; h->plane = pi; h->n = vp(pl + 4 * pi);
        return 1;
    } else if (s->type == SH_CAPSULE) {
        V A = vp(s->a), B = vp(s->b); float r = s->radius;
        V ba = sub(B, A), oa = sub(o, A);
        float baba = dot(ba, ba), bard = dot(ba, d), baoa = dot(ba, oa), rdoa = dot(d, oa), oaoa = dot(oa, oa);
        float a = baba - bard * bard, b = baba * rdoa - baoa * bard, c = baba * oaoa - baoa * baoa - r * r * baba;
        float hh = b * b - a * c, t = -1;
        if (hh >= 0 && a > 1e-12f) {
            t = (-b - sqrtf(hh)) / a;
            float y = baoa + t * bard;
            if (!(y > 0 && y < baba)) t = -1;
        }
        if (t < 0) { /* caps */
            float best = -1;
            for (int k = 0; k < 2; k++) {
                V oc = sub(o, k ? B : A);
                float bb = dot(d, oc), cc = dot(oc, oc) - r * r, h2 = bb * bb - cc;
                if (h2 > 0) { float tt = -bb - sqrtf(h2); if (tt > EPS && (best < 0 || tt < best)) best = tt; }
            }
            t = best;
        }
        if (t < EPS || t >= tmax) return 0;
        V p = add(o, mul(d, t)), pa = sub(p, A);
        float hcl = clampf(dot(pa, ba) / baba, 0, 1);
        h->t = t; h->shape = si; h->plane = -1; h->n = norm(sub(pa, mul(ba, hcl)));
        return 1;
    } else {
        V c = vp(s->a), R = vp(s->b);
        V a0 = vp(s->rot), a1 = vp(s->rot + 3), a2 = vp(s->rot + 6);
        V oc = sub(o, c);
        V lo = v3(dot(oc, a0) / R.x, dot(oc, a1) / R.y, dot(oc, a2) / R.z);
        V ld = v3(dot(d, a0) / R.x, dot(d, a1) / R.y, dot(d, a2) / R.z);
        float a = dot(ld, ld), b = dot(lo, ld), cc = dot(lo, lo) - 1, hh = b * b - a * cc;
        if (hh < 0) return 0;
        float t = (-b - sqrtf(hh)) / a;
        if (t < EPS || t >= tmax) return 0;
        V lp = add(lo, mul(ld, t));
        V ln = v3(lp.x / R.x, lp.y / R.y, lp.z / R.z);
        h->t = t; h->shape = si; h->plane = -1;
        h->n = norm(add(add(mul(a0, ln.x), mul(a1, ln.y)), mul(a2, ln.z)));
        return 1;
    }
}

/* Quadric shapes lose their thin parts to float cancellation when the ray starts
   far away (camera rays start 60 m out), so start the ray just outside the
   shape's box and add the distance back. */
static int intersect(const Scene *sc, int si, V o, V d, float tmax, Hit *h) {
    const Shape *s = &sc->sh[si];
    if (s->type != SH_CONVEX) {
        V lo = vp(s->bmin), hi = vp(s->bmax);
        V c = mul(add(lo, hi), 0.5f);
        float ext = 0.5f * len(sub(hi, lo)) + 1e-3f;
        float t0 = (dot(sub(c, o), d) - ext) / dot(d, d);
        if (t0 > 0.0f) {
            if (t0 >= tmax) return 0;
            if (!intersect_raw(sc, si, add(o, mul(d, t0)), d, tmax - t0, h)) return 0;
            h->t += t0;
            return 1;
        }
    }
    return intersect_raw(sc, si, o, d, tmax, h);
}

/* mode 0: camera (closest); 1: shadow from model surface (any); 2: shadow from ground (any) */
static int trace(const Scene *sc, V o, V d, float tmax, int mode, Hit *out) {
    if (sc->nnodes == 0) return 0;
    V inv = v3(1.0f / (fabsf(d.x) > 1e-12f ? d.x : 1e-12f), 1.0f / (fabsf(d.y) > 1e-12f ? d.y : 1e-12f), 1.0f / (fabsf(d.z) > 1e-12f ? d.z : 1e-12f));
    int stack[64], sp = 0, found = 0;
    stack[sp++] = 0;
    Hit h;
    while (sp) {
        const Node *nd = &sc->nodes[stack[--sp]];
        if (!hit_box(nd->bmin, nd->bmax, o, inv, tmax)) continue;
        if (nd->count) {
            for (int i = nd->first; i < nd->first + nd->count; i++) {
                int si = sc->idx[i];
                int fl = sc->sh[si].flags;
                if (mode == 0 && (fl & F_NO_CAMERA)) continue;
                if (mode != 0 && (fl & F_NO_SHADOW)) continue;
                if (mode == 1 && (fl & F_GROUND_SHADOW_ONLY)) continue;
                if (intersect(sc, si, o, d, tmax, &h)) {
                    if (mode) return 1;
                    tmax = h.t; *out = h; found = 1;
                }
            }
        } else {
            if (sp < 62) { stack[sp++] = nd->left; stack[sp++] = nd->right; }
        }
    }
    return found;
}

/* ---------------------------------------------------------------- shading */
typedef struct { uint32_t s; } Rng;
static inline float rnd(Rng *r) { r->s = r->s * 747796405u + 2891336453u; uint32_t w = ((r->s >> ((r->s >> 28u) + 4u)) ^ r->s) * 277803737u; w = (w >> 22u) ^ w; return (w & 0xffffff) / 16777216.0f; }

static void onb(V n, V *t, V *b) {
    V a = fabsf(n.x) > 0.9f ? v3(0, 1, 0) : v3(1, 0, 0);
    *t = norm(cross(a, n)); *b = cross(n, *t);
}

static float sun_vis(const Scene *sc, const Render *R, V p, V n, int mode, Rng *rng) {
    V L = norm(vp(R->sun_dir)), t, b;
    onb(L, &t, &b);
    int nr = R->shadow_rays > 0 ? R->shadow_rays : 1;
    float vis = 0;
    V o = add(p, mul(n, 2e-3f));
    for (int i = 0; i < nr; i++) {
        float a = rnd(rng) * 2 * PI, r = sqrtf(rnd(rng)) * R->sun_radius;
        V Lj = norm(add(L, add(mul(t, cosf(a) * r), mul(b, sinf(a) * r))));
        if (dot(Lj, n) <= 0 && mode == 1) continue;
        Hit h;
        if (!trace(sc, o, Lj, 1e4f, mode, &h)) vis += 1;
    }
    return vis / nr;
}

static float ambient_occ(const Scene *sc, const Render *R, V p, V n, int mode, Rng *rng) {
    if (R->ao_rays <= 0) return 1;
    V t, b; onb(n, &t, &b);
    V o = add(p, mul(n, 2e-3f));
    float occ = 0;
    for (int i = 0; i < R->ao_rays; i++) {
        float u1 = rnd(rng), u2 = rnd(rng), r = sqrtf(u1), a = 2 * PI * u2;
        V d = norm(add(add(mul(t, r * cosf(a)), mul(b, r * sinf(a))), mul(n, sqrtf(1 - u1))));
        Hit h;
        float tm = R->ao_dist;
        int hit = trace(sc, o, d, tm, mode, &h);
        if (!hit && R->use_ground && mode == 1 && d.z < 0) {
            float tg = (R->ground_z - o.z) / d.z;
            if (tg > 0 && tg < tm) hit = 1;
        }
        if (hit) occ += 1;
    }
    return 1 - occ / R->ao_rays;
}

/* distance from hit point to the nearest real edge of a convex solid */
static float edge_dist(const Scene *sc, const Hit *h, V p) {
    const Shape *s = &sc->sh[h->shape];
    if (s->type != SH_CONVEX) return 1e9f;
    const float *pl = sc->pl + 4 * s->plane_start;
    V N0 = vp(pl + 4 * h->plane);
    float best = 1e9f;
    for (int j = 0; j < s->plane_count; j++) {
        if (j == h->plane) continue;
        V N = vp(pl + 4 * j);
        if (dot(N, N0) > 0.86f) continue; /* faceted cylinder sides are not edges */
        float e = pl[4 * j + 3] - dot(N, p);
        if (e < best) best = e;
    }
    return best;
}

static V shade(const Scene *sc, const Render *R, const Hit *h, V p, V d, Rng *rng) {
    const Shape *s = &sc->sh[h->shape];
    V n = h->n;
    float spec = s->spec;
    V alb = pattern(s, p, n, &spec);
    /* emissive (fire, lamps, muzzle flashes): unlit, unweathered, brightness = 1 + spec * 4 */
    if (s->flags & F_EMISSIVE) return mul(alb, 1.0f + 4.0f * s->spec);

    /* ---- per-render weathering ---- */
    float hz = p.z - R->ground_z;
    if (R->dirt > 0) {
        float m = smooth(R->dirt_height, 0.0f, hz) * (0.55f + 0.6f * fbm(mul(p, 3.1f), 4));
        m = clampf(m * R->dirt, 0, 1);
        /* horizontal surfaces also collect dust */
        m = maxf(m, R->dirt * 0.35f * smooth(0.6f, 1.0f, n.z) * smooth(0.45f, 0.7f, fbm(mul(p, 2.3f), 3)));
        alb = mixv(alb, vp(R->dirt_color), m);
        spec *= 1 - m;
    }
    if (R->rain > 0 && fabsf(n.z) < 0.6f) {
        float st = fbm(v3(p.x * 11 + p.y * 11, p.y * 3, p.z * 0.9f), 4);
        float m = R->rain * smooth(0.5f, 0.72f, st);
        alb = mul(alb, 1 - 0.45f * m);
    }
    if (R->edge_wear > 0 && s->wear > 0) {
        float e = edge_dist(sc, h, p);
        float w = smooth(0.045f, 0.0f, e) * smooth(0.35f, 0.65f, fbm(mul(p, 18), 3) + 0.15f);
        w = clampf(w * R->edge_wear * s->wear, 0, 1);
        alb = mixv(alb, mixv(mul(alb, 1.5f), v3(0.18f, 0.17f, 0.16f), 0.5f), w);
        spec = mixf(spec, 0.9f, w);
    }
    if (R->burn > 0) {
        float m = smooth(0.35f, 0.6f, fbm(mul(p, 1.7f), 4) + R->burn * 0.6f - 0.3f) * R->burn;
        alb = mixv(alb, v3(0.012f, 0.011f, 0.010f), clampf(m, 0, 1));
        alb = mixv(alb, v3(0.09f, 0.035f, 0.015f), clampf(m * smooth(0.62f, 0.8f, fbm(mul(p, 6), 3)) * 0.5f, 0, 1));
        spec *= 1 - m;
    }
    if (R->snow > 0) {
        float m = smooth(0.25f, 0.75f, n.z) * smooth(0.3f, 0.55f, fbm(mul(p, 4), 4) * 0.6f + R->snow * 0.5f);
        m = clampf(m * minf(1, R->snow * 1.5f), 0, 1);
        alb = mixv(alb, vp(R->snow_color), m);
        spec = mixf(spec, 0.15f, m);
    }
    if (R->wet > 0) { alb = mul(alb, 1 - 0.35f * R->wet); spec += R->wet * 0.8f; }

    /* ---- lighting ---- */
    V L = norm(vp(R->sun_dir));
    float ndl = maxf(0, dot(n, L));
    float vis = ndl > 0 ? sun_vis(sc, R, p, n, 1, rng) : 0;
    float ao = ambient_occ(sc, R, p, n, 1, rng);
    V amb = add(mul(vp(R->sky_color), 0.6f + 0.4f * n.z), mul(vp(R->bounce_color), 0.4f - 0.4f * n.z));
    V col = vmul(alb, add(mul(vp(R->sun_color), ndl * vis), mul(amb, ao)));
    if (spec > 0 && ndl > 0) {
        V H = norm(sub(L, d));
        float shin = mixf(120.0f, 8.0f, clampf(s->rough, 0, 1));
        float sp = spec * powf(maxf(0, dot(n, H)), shin) * (shin + 8) / (8 * PI) * 0.25f;
        col = add(col, mul(vp(R->sun_color), sp * vis));
    }
    return col;
}

/* ------------------------------------------------------------------ entry */
EXPORT int sb_render(const Shape *shapes, int nshapes, const float *planes, int nplanes,
                     const Render *R, float *rgba, float *depth, float *pos, float *nrm) {
    (void)nplanes;
    Scene sc;
    sc.sh = shapes; sc.pl = planes; sc.n = nshapes; sc.nnodes = 0;
    sc.nodes = (Node *)malloc(sizeof(Node) * (2 * nshapes + 1));
    sc.idx = (int *)malloc(sizeof(int) * (nshapes + 1));
    if (!sc.nodes || !sc.idx) return -1;
    for (int i = 0; i < nshapes; i++) sc.idx[i] = i;
    if (nshapes > 0) build(&sc, 0, nshapes);

    int W = R->width, Hh = R->height, ss = R->ss > 0 ? R->ss : 1, ns = ss * ss;
    V O = vp(R->origin), F = norm(vp(R->fwd)), RT = vp(R->right), UP = vp(R->up);
    V L = norm(vp(R->sun_dir));

    for (int py = 0; py < Hh; py++) for (int px = 0; px < W; px++) {
        Rng rng = { hu((uint32_t)(px * 1973 + py * 9277 + R->seed * 26699) | 1u) };
        float acc[4] = {0, 0, 0, 0};
        float best_t = 1e30f; V best_p = v3(0, 0, 0), best_n = v3(0, 0, 0); int best_part = -1;
        for (int sy = 0; sy < ss; sy++) for (int sx = 0; sx < ss; sx++) {
            float jx = (sx + rnd(&rng)) / ss, jy = (sy + rnd(&rng)) / ss;
            float fx = (px + jx) / W - 0.5f, fy = 0.5f - (py + jy) / Hh;
            V o = add(O, add(mul(RT, fx), mul(UP, fy)));
            Hit h;
            float tg = 1e30f;
            if (R->use_ground && F.z < 0) tg = (R->ground_z - o.z) / F.z;
            if (trace(&sc, o, F, tg, 0, &h)) {
                V p = add(o, mul(F, h.t));
                if (dot(h.n, F) > 0) h.n = mul(h.n, -1);
                V c = shade(&sc, R, &h, p, F, &rng);
                acc[0] += c.x; acc[1] += c.y; acc[2] += c.z; acc[3] += 1;
                if (h.t < best_t) { best_t = h.t; best_p = p; best_n = h.n; best_part = sc.sh[h.shape].part_id; }
            } else if (tg < 1e29f && tg > 0) {
                V p = add(o, mul(F, tg));
                V up = v3(0, 0, 1);
                float vis = (L.z > 0) ? sun_vis(&sc, R, p, up, 2, &rng) : 1;
                float ao = 1;
                if (R->ao_rays > 0) {
                    /* contact shadow: AO against the model only */
                    V t, b; onb(up, &t, &b); float occ = 0;
                    for (int i = 0; i < R->ao_rays; i++) {
                        float u1 = rnd(&rng), u2 = rnd(&rng), r = sqrtf(u1), a = 2 * PI * u2;
                        V dd = norm(add(add(mul(t, r * cosf(a)), mul(b, r * sinf(a))), mul(up, sqrtf(1 - u1))));
                        Hit hh;
                        if (trace(&sc, add(p, v3(0, 0, 2e-3f)), dd, R->ao_dist, 2, &hh)) occ += 1;
                    }
                    ao = 1 - occ / R->ao_rays;
                }
                float dark = 1 - vis * (0.35f + 0.65f * ao);
                if (vis < 1) dark = maxf(dark, 1 - vis);
                acc[3] += clampf(dark, 0, 1) * R->shadow_opacity;
            }
        }
        int k = py * W + px;
        for (int c = 0; c < 4; c++) rgba[4 * k + c] = acc[c] / ns;
        if (depth) depth[k] = best_part >= 0 ? best_t : -1;
        if (pos) { pos[4 * k] = best_p.x; pos[4 * k + 1] = best_p.y; pos[4 * k + 2] = best_p.z; pos[4 * k + 3] = (float)best_part; }
        if (nrm) { nrm[3 * k] = best_n.x; nrm[3 * k + 1] = best_n.y; nrm[3 * k + 2] = best_n.z; }
    }
    free(sc.nodes); free(sc.idx);
    return 0;
}
