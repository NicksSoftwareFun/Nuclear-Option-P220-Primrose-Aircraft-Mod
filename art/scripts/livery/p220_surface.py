"""P220 Primrose shared surface maps: normal, metallic/smoothness and AO. Every livery uses these, so the paint finish is
set here and no livery has to be repainted. Matte service finish: panel joints, rivet rows, slight skin waviness, small
differences between panels, light scuffs. Works on the geometry dumped from the game prefab (Unity axes, metres).
Usage: python p220_surface.py <geom.bin> <names.txt> <old skin dir> <out dir>"""
import sys, os, math
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p220_paint import fus_rho, WING, HT, FIN, NOSE_Y
from tex_paint import vnoise
S = 4096
def gutters(cov, n=48):
    """Index of a nearby covered texel for every texel, up to n texels out (covered texels keep their own)."""
    idx = np.where(cov, np.arange(S * S).reshape(S, S), -1)
    for k in range(n):
        for ax, st in ((0, 1), (0, -1), (1, 1), (1, -1)): r = np.roll(idx, st, ax); idx = np.where(idx < 0, r, idx)
    return idx
SMOOTH = 0.43                 # stock aircraft skins sit at 0.35 to 0.51
gb, nt, old, out = sys.argv[1:5]
g = np.fromfile(gb, np.float32).reshape(-1, 25); names = [l.strip() for l in open(nt)]
PID = g[:, 0].astype(int); V = g[:, 1:].reshape(-1, 3, 8)
P3 = V[:, :, [0, 2, 1]].copy(); N3 = V[:, :, [3, 5, 4]].copy(); UV = V[:, :, 6:8]      # to the painter's axes: x, y forward, z up
print('y', P3[..., 1].min(), P3[..., 1].max(), 'nose expected', NOSE_Y)
P3[..., 1] += NOSE_Y - P3[..., 1].max()
e1, e2 = P3[:, 1] - P3[:, 0], P3[:, 2] - P3[:, 0]; d1, d2 = UV[:, 1] - UV[:, 0], UV[:, 2] - UV[:, 0]
det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)
TU = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]; TV = (e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None]
pos = np.zeros((S, S, 3), np.float32); nr = np.zeros((S, S, 3), np.float32); tri = np.full((S, S), -1, np.int32); uvp = UV.astype(np.float64) * S - 0.5
for t in range(len(UV)):
    a, b, c = uvp[t]; x0, y0 = np.maximum(np.floor(uvp[t].min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(uvp[t].max(0)).astype(int), S - 1)
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if x1 < x0 or y1 < y0 or abs(den) < 1e-12: continue
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
    w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den; w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den; w2 = 1 - w0 - w1
    m = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
    if m.any(): W = np.stack([w0[m], w1[m], w2[m]], 1).astype(np.float32); pos[ys[m], xs[m]] = W @ P3[t]; nr[ys[m], xs[m]] = W @ N3[t]; tri[ys[m], xs[m]] = t
cov = tri >= 0; C = np.flatnonzero(cov.ravel()); idx = gutters(cov); far = (idx < 0)[::-1]; idx = np.maximum(idx, 0)
P = pos.reshape(-1, 3)[C]; N = nr.reshape(-1, 3)[C]; T3 = tri.ravel()[C]; pid = PID[T3]
nm = lambda *p: np.array([n.startswith(p) for n in names])[pid]
lu = np.linalg.norm(TU, axis=1); lv = np.linalg.norm(TV, axis=1); TU = (TU / np.maximum(lu, 1e-9)[:, None]).astype(np.float32)[T3]; TV = (TV / np.maximum(lv, 1e-9)[:, None]).astype(np.float32)[T3]
px = np.clip((lu + lv) / 2 / S, 0.002, 0.04)[T3].astype(np.float32); print('texel mm', np.median(px) * 1000, 'coverage', cov.mean())
tail, fin, nac, belly = nm('hstab', 'elev'), nm('vstab', 'rudder', 'fintip'), nm('engine_', 'reverserDoor'), nm('belly')
wing = nm('wing', 'aileron', 'flap', 'slat', 'spoiler')
ext = {}
for k, sel in (('nac', nac), ('belly', belly)): ext[k] = (NOSE_Y - P[sel, 1].max(), NOSE_Y - P[sel, 1].min()); print(k, ext[k])
def line(dist, w): return np.clip(1 - np.abs(dist) / np.maximum(w, 1.3 * px), 0, 1)
def dots(dist, off, along, pitch, r):
    q = (along / pitch - np.round(along / pitch)) * pitch; rr = np.maximum(r, 0.9 * px)
    return np.maximum(*[np.clip(1 - np.hypot(dist - s * off, q) / rr, 0, 1) for s in (-1, 1)]) * (px < 0.016)
def fields(P):
    """Groove depth 0..1, rivet 0..1 and a panel number."""
    dd, x, z = NOSE_Y - P[:, 1], P[:, 0], P[:, 2]; G = np.zeros(len(P), np.float32); R = np.zeros(len(P), np.float32)
    hull = (fus_rho(dd, x, z)[0] < 1.06) & ~(wing | tail | fin | nac | belly); arc = np.arctan2(z, np.abs(x)) * 1.88
    joints = (0.9, 3.2, 9.5, 13.5, 22.0, 30.5, 34.4); frames = [5.92 + 2.24 * k for k in range(1, 14)]
    for j in joints: G = np.maximum(G, hull * line(dd - j, 0.014)); R = np.maximum(R, hull * dots(dd - j, 0.045, arc, 0.08, 0.011))
    for j in frames: G = np.maximum(G, 0.7 * hull * line(dd - j, 0.010)); R = np.maximum(R, 0.7 * hull * dots(dd - j, 0.035, arc, 0.08, 0.010))
    long_ = hull & (dd > 3.4) & (dd < 33)
    for zl in (1.45, -0.95): G = np.maximum(G, 0.75 * long_ * line(z - zl, 0.010)); R = np.maximum(R, 0.7 * long_ * dots(z - zl, 0.035, dd, 0.08, 0.010))
    num = np.searchsorted(np.sort(np.array(joints + tuple(frames))), dd) * 4 + (z > 1.45) + 2 * (z < -0.95)
    for sel, tab, s, ribs in ((wing, WING, np.abs(x), np.arange(2.5, 17, 1.5)), (tail, HT, np.abs(x), np.arange(1.0, 6, 1.2)), (fin, FIN, z, np.arange(2.2, 7.5, 1.2))):
        k = [w[0] for w in tab]; le = np.interp(s, k, [w[1] for w in tab]); c = np.interp(s, k, [w[2] for w in tab]); u = (dd - le) / np.maximum(c, 0.1)
        for us in (0.16, 0.62): G = np.maximum(G, sel * line((u - us) * c, 0.014)); R = np.maximum(R, 0.8 * sel * dots((u - us) * c, 0.04, s, 0.08, 0.010))
        box = sel & (u > 0.16) & (u < 0.62)
        for r in ribs: G = np.maximum(G, 0.7 * box * line(s - r, 0.010)); R = np.maximum(R, 0.7 * box * dots(s - r, 0.035, dd, 0.08, 0.010))
        num = np.where(sel, 500 + np.searchsorted(ribs, s) * 3 + (u > 0.16) + (u > 0.62), num)
    a, b = ext['nac']
    for f in (0.17, 0.46): G = np.maximum(G, nac * line(dd - (a + f * (b - a)), 0.012))
    a, b = ext['belly']; st = np.arange(a + 1.5, b - 0.8, 1.7)
    for j in st: G = np.maximum(G, 0.8 * belly * line(dd - j, 0.012)); R = np.maximum(R, 0.7 * belly * dots(dd - j, 0.04, x, 0.08, 0.010))
    for xl in (0.95,): G = np.maximum(G, 0.8 * belly * line(np.abs(x) - xl, 0.012))
    num = np.where(belly, 900 + np.searchsorted(st, dd) * 2 + (np.abs(x) > 0.95), num)
    return G, R, num
def wave(P): return vnoise(P, 0.55, seed=41, octaves=2)
G, R, num = fields(P); e = (0.5 * px)[:, None]; slope = []
for T in (TU, TV):
    a, b = fields(P + e * T), fields(P - e * T); d = -(a[0] - b[0]) * 0.0055 - (a[1] - b[1]) * 0.0012
    w = 0.04; slope.append(np.clip(d / px, -0.42, 0.42) + (wave(P + w * T) - wave(P - w * T)) / (2 * w) * 0.0035)
n = np.stack([-slope[0], -slope[1], np.ones(len(P), np.float32)], 1); n /= np.linalg.norm(n, axis=1, keepdims=True)
tone = np.random.default_rng(7).random(4096)[(num + 37 * pid + 611 * (P[:, 0] > 0) + 223 * ((N[:, 2] > 0) & (wing | tail))).astype(int) % 4096].astype(np.float32) * 2 - 1
streak = vnoise(P * np.array([1, 0.16, 1], np.float32), 0.22, seed=44, octaves=3)          # light scuffs drawn out along the airflow
sm = SMOOTH + 0.028 * tone + 0.045 * vnoise(P, 1.9, seed=42, octaves=3) + 0.030 * vnoise(P, 0.16, seed=43, octaves=3) - 0.10 * np.clip(streak - 0.28, 0, 1) / 0.4 - 0.13 * G - 0.05 * R
rng = np.random.default_rng(3); os.makedirs(out, exist_ok=True)
full = lambda a: (lambda f: f.reshape((S, S) + a.shape[1:])[::-1])(np.concatenate([a, a[:1]])[inv[idx.ravel()]])
inv = np.full(S * S, 0, np.int64); inv[C] = np.arange(len(C))
q = lambda a: np.clip(np.floor(a * 255 + rng.random(a.shape, np.float32)), 0, 255).astype(np.uint8)   # dithered, so the shallow waves do not band
up = lambda p, mode=Image.NEAREST: np.asarray(Image.open(os.path.join(old, p)).resize((S, S), mode))
om = up('P220_skin_m.png'); metal = om[..., 0] > 20
nn = full(q(n * 0.5 + 0.5)); nn[metal | far] = (128, 128, 255); Image.fromarray(nn).save(out + '/P220_skin_n.png', compress_level=6)
a = full(q(np.clip(sm, 0.15, 0.62))); a[metal] = 150; a[far] = int(SMOOTH * 255); Image.fromarray(np.dstack([om[..., :3], a])).save(out + '/P220_skin_m.png', compress_level=6)
gi = full((G * 255).astype(np.uint8)); gi[far] = 0; gi = np.asarray(Image.fromarray(gi).resize((2048, 2048), Image.BOX)).astype(np.float32) / 255
ao = np.asarray(Image.open(os.path.join(old, 'P220_skin_ao.png')).convert('L')).astype(np.float32); Image.fromarray(np.clip(ao * (1 - 0.40 * np.clip(gi * 1.4, 0, 1)), 0, 255).astype(np.uint8)).save(out + '/P220_skin_ao.png')
print('smooth p5/50/95', np.percentile(a[~metal], [5, 50, 95]), 'std', a[~metal].std(), 'normal std', nn[..., 0].std(), nn[..., 1].std())
