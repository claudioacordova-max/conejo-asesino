"""Construye el enemigo "gato" desde cero: malla de papel/cartón facetada, textura
procedural (papel arrugado + cara pintada a mano), esqueleto de 18 huesos y 5 acciones.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_gato.py -- \
      [--blend art-source/gato/gato.blend] [--glb public/models/gato.glb] [--seed 13]

Convenciones: metros, origen entre los pies (suelo z=0), frente hacia -Y (=> +Z en glTF).
Una malla "gato" con piel sobre la armadura "gato_rig"; un material M_gato con T_gato.
Acciones (30 fps, sin root motion): idle, walk, run, stun (cíclicas), attack (una vez, 0,8 s).
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

FPS = 30
TEX = 1024
PX_PER_M = 300.0

# ---------------------------------------------------------------- proporciones (m)
# Cabeza de caja grande, casi cuadrada y plana, con esquinas inferiores en chaflán
HEAD_W, HEAD_D, HEAD_B, HEAD_T = 0.60, 0.16, 1.63, 2.10
HEAD_SIDE_Z = HEAD_B + 0.125       # inicio del chaflán (~45°)
HEAD_BOT_W = 0.34                  # base inferior ancha y plana

# Orejas triangulares en punta (alto total ~2,32 m hasta la punta)
EAR_X_IN, EAR_X_OUT, EAR_X_TIP = 0.085, 0.296, 0.248
EAR_B, EAR_T, EAR_D = 2.06, 2.33, 0.048
EAR_CX = (EAR_X_IN + EAR_X_OUT) / 2.0

# Bigotes: 3 varillas finas por lado saliendo de los costados de la cabeza
WHISKER_BASE_X = 0.275
WHISKER_LEN = 0.178
WHISKER_Z = 1.815
WHISKER_Y = -0.042
WHISKER_SPEC = [  # (dz_base, angulo_deg)
    (0.038, 13.0),
    (0.000, 1.0),
    (-0.038, -12.0),
]

NECK = dict(x=(-0.068, 0.068), y=(-0.060, 0.060), z=(1.50, 1.67))
TORSO_Z = (0.94, 1.54)
LEG_X, THIGH_Z, SHIN_Z = 0.105, (0.48, 1.04), (0.0, 0.53)
ARM_X, UPPER_Z, FORE_Z = 0.29, (1.19, 1.53), (0.87, 1.23)

# Atlas UV (u0, v0, u1, v1)
UV_FACE = (0.0, 0.60, 0.54, 1.0)
UV_EAR = (0.56, 0.62, 0.84, 1.0)
UV_PAPER = (0.0, 0.0, 1.0, 0.58)

BONES = {  # nombre: (cabeza, cola, padre) — mismos 16 huesos que el conejo + 2 bigotes
    "root": ((0, 0, 0), (0, 0, 0.25), None),
    "hips": ((0, 0, 0.98), (0, 0, 1.12), "root"),
    "spine": ((0, 0, 1.12), (0, 0, 1.32), "hips"),
    "chest": ((0, 0, 1.32), (0, 0, 1.52), "spine"),
    "neck": ((0, 0, 1.52), (0, 0, 1.67), "chest"),
    "head": ((0, 0, 1.67), (0, 0, 2.08), "neck"),
    "ear.L": ((EAR_CX, 0, 2.09), (EAR_X_TIP, 0, EAR_T), "head"),
    "ear.R": ((-EAR_CX, 0, 2.09), (-EAR_X_TIP, 0, EAR_T), "head"),
    "whisker.L": ((0.295, WHISKER_Y, WHISKER_Z), (0.47, WHISKER_Y, WHISKER_Z), "head"),
    "whisker.R": ((-0.295, WHISKER_Y, WHISKER_Z), (-0.47, WHISKER_Y, WHISKER_Z), "head"),
    "upperarm.L": ((ARM_X, 0, 1.51), (ARM_X, 0, 1.21), "chest"),
    "forearm.L": ((ARM_X, 0, 1.21), (ARM_X, 0, 0.88), "upperarm.L"),
    "upperarm.R": ((-ARM_X, 0, 1.51), (-ARM_X, 0, 1.21), "chest"),
    "forearm.R": ((-ARM_X, 0, 1.21), (-ARM_X, 0, 0.88), "upperarm.R"),
    "thigh.L": ((LEG_X, 0, 1.0), (LEG_X, 0, 0.5), "hips"),
    "shin.L": ((LEG_X, 0, 0.5), (LEG_X, 0, 0.03), "thigh.L"),
    "thigh.R": ((-LEG_X, 0, 1.0), (-LEG_X, 0, 0.5), "hips"),
    "shin.R": ((-LEG_X, 0, 0.5), (-LEG_X, 0, 0.03), "thigh.R"),
}
LEG_LEN = 0.5  # cadera->rodilla y rodilla->suelo


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    game = os.path.abspath(os.path.join(here, "..", ".."))
    opt = {"blend": os.path.join(here, "gato.blend"),
           "glb": os.path.join(game, "public", "models", "gato.glb"), "seed": "13"}
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


# ================================================================ geometría
class Builder:
    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.dl = self.bm.verts.layers.deform.verify()
        self.part = self.bm.faces.layers.int.new("part")
        self.groups = list(BONES)
        self.parts = []

    def _finish(self, verts, faces, name, bone_fn, cuts, jitter, normal_jitter=0.0):
        pid = len(self.parts)
        self.parts.append(name)
        edges = list({e for f in faces for e in f.edges})
        if cuts:
            res = bmesh.ops.subdivide_edges(self.bm, edges=edges, cuts=cuts, use_grid_fill=True)
            verts = {v for v in verts if v.is_valid} | {
                v for v in res["geom"] if isinstance(v, bmesh.types.BMVert) and v.is_valid}
            faces = {f for v in verts for f in v.link_faces}
            verts = {v for f in faces for v in f.verts}
        for f in faces:
            f[self.part] = pid
            f.smooth = False
        for v in verts:
            j = Vector([self.rng.gauss(0, jitter) for _ in range(3)])
            v.co += j
            if normal_jitter:
                v.co += v.normal * self.rng.uniform(-normal_jitter, normal_jitter)
            v[self.dl][self.groups.index(bone_fn(v.co))] = 1.0
        return pid

    def box(self, name, x, y, z, bone, cuts=1, jitter=0.006, taper=None, normal_jitter=0.008):
        """Caja de papel. taper=(dx_top, dx_bot): ensancha arriba/abajo en X."""
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        for v in verts:
            sx, sy, sz = (v.co.x + 0.5), (v.co.y + 0.5), (v.co.z + 0.5)
            px = x[0] + sx * (x[1] - x[0])
            if taper:
                cx = (x[0] + x[1]) / 2
                grow = taper[0] * sz + taper[1] * (1 - sz)
                px = cx + (px - cx) * (1 + grow)
            v.co = Vector((px, y[0] + sy * (y[1] - y[0]), z[0] + sz * (z[1] - z[0])))
        faces = {f for v in verts for f in v.link_faces}
        bone_fn = bone if callable(bone) else (lambda co, b=bone: b)
        return self._finish(verts, faces, name, bone_fn, cuts, jitter, normal_jitter)

    def head(self):
        hw = HEAD_W / 2
        outline = [
            (-hw, HEAD_T), (hw, HEAD_T), (hw, HEAD_SIDE_Z),
            (HEAD_BOT_W / 2, HEAD_B), (-HEAD_BOT_W / 2, HEAD_B), (-hw, HEAD_SIDE_Z),
        ]
        front = [self.bm.verts.new((x, -HEAD_D / 2, z)) for x, z in outline]
        back = [self.bm.verts.new((x, HEAD_D / 2, z)) for x, z in outline]
        faces = [self.bm.faces.new(list(reversed(front))), self.bm.faces.new(back)]
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new([front[i], front[j], back[j], back[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        poked = bmesh.ops.poke(self.bm, faces=faces[:2])
        faces = set(faces[2:]) | set(poked["faces"])
        verts = {v for f in faces for v in f.verts}
        return self._finish(verts, faces, "head", lambda co: "head", 1, 0.005, 0.009)

    def ear_tri(self, s, nm):
        """Oreja triangular de cartón plano con punta afilada arriba."""
        pts = [(s * EAR_X_IN, EAR_B), (s * EAR_X_OUT, EAR_B), (s * EAR_X_TIP, EAR_T)]
        if s < 0:
            pts = [pts[1], pts[0], pts[2]]
        front = [self.bm.verts.new((x, -EAR_D / 2, z)) for x, z in pts]
        back = [self.bm.verts.new((x, EAR_D / 2, z)) for x, z in pts]
        faces = [self.bm.faces.new(list(reversed(front))), self.bm.faces.new(back)]
        for i in range(3):
            j = (i + 1) % 3
            faces.append(self.bm.faces.new([front[i], front[j], back[j], back[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        verts = {v for f in faces for v in f.verts}
        return self._finish(verts, faces, f"ear.{nm}", lambda co, b=f"ear.{nm}": b, 1, 0.003, 0.004)

    def whisker(self, s, nm, dz, deg, idx):
        """Varilla fina de cartón (12 triángulos) que sale del costado de la cabeza."""
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        base = Vector((s * WHISKER_BASE_X, WHISKER_Y, WHISKER_Z + dz))
        for v in verts:
            t = v.co.x + 0.5  # 0 en la base -> 1 en la punta
            thick_z = 0.0155 * (1.0 - 0.28 * t)
            thick_y = 0.0125 * (1.0 - 0.25 * t)
            lx = t * WHISKER_LEN
            lz = v.co.z * thick_z
            ly = v.co.y * thick_y
            # rotar en el plano X-Z hacia afuera
            wx = base.x + s * (lx * ca - lz * sa)
            wz = base.z + (lx * sa + lz * ca)
            wy = base.y + ly
            v.co = Vector((wx, wy, wz))
        faces = {f for v in verts for f in v.link_faces}
        bone = f"whisker.{nm}"
        return self._finish(verts, faces, f"whisker.{nm}.{idx}", lambda co, b=bone: b,
                            cuts=0, jitter=0.001, normal_jitter=0.0)

    def mesh(self):
        me = bpy.data.meshes.new("gato")
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        return me


def build_geometry(rng):
    b = Builder(rng)
    b.head()
    for s, nm in ((1, "L"), (-1, "R")):
        b.ear_tri(s, nm)
        for idx, (dz, deg) in enumerate(WHISKER_SPEC):
            b.whisker(s, nm, dz, deg, idx)
    b.box("neck", NECK["x"], NECK["y"], NECK["z"], "neck", cuts=1, jitter=0.004, normal_jitter=0.004)
    b.box("torso", (-0.205, 0.205), (-0.125, 0.125), TORSO_Z,
          lambda co: "hips" if co.z < 1.12 else "spine" if co.z < 1.33 else "chest",
          cuts=2, jitter=0.007, taper=(0.0, 0.06), normal_jitter=0.011)
    for s, nm in ((1, "L"), (-1, "R")):
        ax = s * ARM_X
        b.box(f"upperarm.{nm}", (ax - 0.065, ax + 0.065), (-0.072, 0.072), UPPER_Z, f"upperarm.{nm}",
              cuts=1, jitter=0.006)
        b.box(f"forearm.{nm}", (ax - 0.062, ax + 0.062), (-0.068, 0.068), FORE_Z, f"forearm.{nm}",
              cuts=1, jitter=0.006, taper=(0.0, 0.06))
        lx = s * LEG_X
        b.box(f"thigh.{nm}", (lx - 0.06, lx + 0.06), (-0.065, 0.065), THIGH_Z, f"thigh.{nm}",
              cuts=2, jitter=0.005)
        b.box(f"shin.{nm}", (lx - 0.056, lx + 0.056), (-0.07, 0.06), SHIN_Z, f"shin.{nm}",
              cuts=2, jitter=0.005)
    # pies en el suelo, sin hundirse
    for v in b.bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    return b


# ================================================================ UVs
def assign_uvs(b, me, rng):
    uv = me.uv_layers.new(name="UVMap")
    part_attr = me.attributes["part"].data
    names = b.parts
    s = PX_PER_M / TEX
    u0, v0, u1, v1 = UV_PAPER
    for poly in me.polygons:
        pname = names[part_attr[poly.index].value]
        n = poly.normal
        co = [me.vertices[me.loops[li].vertex_index].co for li in poly.loop_indices]
        if pname == "head" and n.y < -0.6:
            for li, c in zip(poly.loop_indices, co):
                uv.data[li].uv = face_uv(c.x, c.z)
            continue
        if pname.startswith("ear") and n.y < -0.6:
            sgn = 1.0 if pname.endswith("L") else -1.0
            for li, c in zip(poly.loop_indices, co):
                uv.data[li].uv = ear_uv(c.x * sgn, c.z)
            continue
        ax = max(range(3), key=lambda i: abs(n[i]))
        a, bb = [(1, 2), (0, 2), (0, 1)][ax]
        pa = [c[a] for c in co]
        pb = [c[bb] for c in co]
        w, h = (max(pa) - min(pa)) * s, (max(pb) - min(pb)) * s
        ou = rng.uniform(u0 + 0.01, max(u0 + 0.01, u1 - w - 0.01))
        ov = rng.uniform(v0 + 0.01, max(v0 + 0.01, v1 - h - 0.01))
        for li, x, y in zip(poly.loop_indices, pa, pb):
            uv.data[li].uv = (ou + (x - min(pa)) * s, ov + (y - min(pb)) * s)
    return uv


def face_uv(x, z):
    u0, v0, u1, v1 = UV_FACE
    fx = (x + HEAD_W / 2 + 0.02) / (HEAD_W + 0.04)
    fz = (z - HEAD_B + 0.02) / (HEAD_T - HEAD_B + 0.04)
    return (u0 + fx * (u1 - u0), v0 + fz * (v1 - v0))


def ear_uv(x_mirr, z):
    u0, v0, u1, v1 = UV_EAR
    pad = 0.015
    w = (EAR_X_OUT - EAR_X_IN) + 2 * pad
    h = (EAR_T - EAR_B) + 2 * pad
    fx = (x_mirr - (EAR_X_IN - pad)) / w
    fz = (z - (EAR_B - pad)) / h
    return (u0 + fx * (u1 - u0), v0 + fz * (v1 - v0))


# ================================================================ textura
def _noise(rng, size, cells):
    g = rng.random((cells + 1, cells + 1))
    idx = np.linspace(0, cells, size)
    i0 = np.floor(idx).astype(int).clip(0, cells - 1)
    t = idx - i0
    t = t * t * (3 - 2 * t)
    a = g[i0][:, i0] * (1 - t)[None, :] + g[i0][:, i0 + 1] * t[None, :]
    c = g[i0 + 1][:, i0] * (1 - t)[None, :] + g[i0 + 1][:, i0 + 1] * t[None, :]
    return a * (1 - t)[:, None] + c * t[:, None]


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_in_tri(px, py, a, b, c):
    def sign(p1x, p1y, p2, p3):
        return (p1x - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1y - p3[1])
    d1 = sign(px, py, a, b)
    d2 = sign(px, py, b, c)
    d3 = sign(px, py, c, a)
    has_neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
    has_pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
    return ~(has_neg & has_pos)


def make_texture(seed):
    rng = np.random.default_rng(seed)
    N = TEX
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)

    # papel/cartón arrugado: fBm suave + grano (misma paleta que el conejo)
    n = sum(_noise(rng, N, c) * w for c, w in ((4, 0.5), (12, 0.3), (40, 0.15), (128, 0.08)))
    n = (n - n.min()) / (n.max() - n.min())
    base = np.array([0.74, 0.70, 0.62])
    lum = 0.80 + 0.28 * n + rng.normal(0, 0.025, (N, N))
    img = base[None, None, :] * lum[..., None]

    # pliegues de papel doblado
    for _ in range(280):
        x0, y0 = rng.uniform(0, N, 2)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(20, 165)
        x1, y1 = x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln
        lo_x, hi_x = int(max(0, min(x0, x1) - 6)), int(min(N, max(x0, x1) + 6))
        lo_y, hi_y = int(max(0, min(y0, y1) - 6)), int(min(N, max(y0, y1) + 6))
        if hi_x <= lo_x or hi_y <= lo_y:
            continue
        d = _seg_dist(xx[lo_y:hi_y, lo_x:hi_x], yy[lo_y:hi_y, lo_x:hi_x], x0, y0, x1, y1)
        dark = np.exp(-(d / 0.9) ** 2) * rng.uniform(0.12, 0.30)
        lite = np.exp(-((d - 1.8) / 1.2) ** 2) * rng.uniform(0.03, 0.08)
        img[lo_y:hi_y, lo_x:hi_x] *= (1 - dark + lite)[..., None]

    # manchas de suciedad marrón/gris
    stain = np.zeros((N, N), np.float32)
    for _ in range(85):
        cx, cy = rng.uniform(0, N, 2)
        r = rng.uniform(8, 65)
        stain += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * rng.uniform(0.10, 0.34)
    stain *= 0.6 + 0.8 * _noise(rng, N, 30)
    stain = np.clip(stain, 0, 0.70)
    dirt = np.array([0.38, 0.30, 0.20])
    img = img * (1 - stain[..., None] * 0.46) + dirt * stain[..., None] * 0.26

    def region(r):
        u0, v0, u1, v1 = r
        return int(u0 * N), int(v0 * N), int(u1 * N), int(v1 * N)

    ink = np.array([0.030, 0.026, 0.022])
    tooth_white = np.array([0.92, 0.89, 0.82])
    sclera_white = np.array([0.85, 0.82, 0.75])
    grime = np.array([0.22, 0.17, 0.12])

    def paint(mask, color=ink, strength=1.0, sl=None):
        m = np.clip(mask, 0, 1)[..., None] * strength
        img[sl] = img[sl] * (1 - m) + color * m

    wob = _noise(rng, N, 64) - 0.5  # temblor de trazo a mano

    # ---- cara del gato (coordenadas de la cabeza en metros) ----
    x0p, y0p, x1p, y1p = region(UV_FACE)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    hx = fu * (HEAD_W + 0.04) - HEAD_W / 2 - 0.02
    hz = fv * (HEAD_T - HEAD_B + 0.04) + HEAD_B - 0.02
    w = wob[sl] * 0.006
    H = HEAD_T - HEAD_B
    hw = HEAD_W / 2

    def stroke(pts, th):
        d = np.full(hx.shape, 9.0, np.float32)
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            d = np.minimum(d, _seg_dist(hx, hz, ax, az, bx, bz))
        return np.clip((th - (d + w * 0.55)) / 0.002 + 0.5, 0, 1)

    # sombra/suciedad en los bordes de la caja de la cabeza (incluyendo chaflanes)
    # distancia aproximada al borde exterior
    chamf_l = ((hx + hw) * 0.707 + (hz - HEAD_SIDE_Z) * 0.707) + 0.09
    chamf_r = ((hw - hx) * 0.707 + (hz - HEAD_SIDE_Z) * 0.707) + 0.09
    edge = np.minimum.reduce([hx + hw, hw - hx, HEAD_T - hz, hz - HEAD_B, chamf_l, chamf_r])
    paint(np.exp(-np.clip(edge, 0, None) / 0.028) * 0.48, color=grime, sl=sl)

    # contorno suave a lápiz en el chaflán inferior
    paint(stroke([(-hw, HEAD_SIDE_Z), (-HEAD_BOT_W / 2, HEAD_B),
                  (HEAD_BOT_W / 2, HEAD_B), (hw, HEAD_SIDE_Z)], 0.004), strength=0.55, sl=sl)

    # ojos redondos y saltones, ligeramente asimétricos, mirada desquiciada
    ez = HEAD_B + 0.61 * H
    eyes = [
        # (cx, cz, rx, ry, tilt, pupil_dx, pupil_dz, pupil_r)
        # -X = lado izquierdo del espectador (derecho del gato), ligeramente más grande y alto
        (-0.106, ez + 0.013, 0.068, 0.065, 0.08, -0.015, 0.007, 0.017),
        # +X = lado derecho del espectador (izquierdo del gato), algo más pequeño/desplazado
        (0.110, ez - 0.008, 0.060, 0.055, -0.14, 0.017, -0.013, 0.015),
    ]
    for cx, cz, rx, ry, tilt, pdx, pdz, pr in eyes:
        ct, st = math.cos(tilt), math.sin(tilt)
        dx, dz = hx - cx, hz - cz
        ex = dx * ct + dz * st
        ez_ = -dx * st + dz * ct
        r_norm = np.hypot(ex / rx, ez_ / ry) + w * 2.2
        # interior más claro (esclerótica de papel)
        inside_eye = np.clip((1.0 - r_norm) / 0.04 + 0.5, 0, 1)
        paint(inside_eye, color=sclera_white, strength=0.78, sl=sl)
        # contorno negro grueso hecho a mano
        ring = np.clip((0.14 - np.abs(r_norm - 1.0)) / 0.04 + 0.5, 0, 1)
        paint(ring, color=ink, strength=0.98, sl=sl)
        # pupila negra desplazada (desquiciada)
        pd = np.hypot(hx - (cx + pdx), hz - (cz + pdz)) + w * 0.45
        pupil = np.clip((pr - pd) / 0.002 + 0.5, 0, 1)
        paint(pupil, color=ink, strength=0.99, sl=sl)
        # pequeño punto excéntrico secundario muy sutil (trazo nervioso / botón)
        pd2 = np.hypot(hx - (cx + pdx - 0.010 * math.copysign(1, cx)), hz - (cz + pdz - 0.015)) + w * 0.4
        dot2 = np.clip((0.007 - pd2) / 0.0018 + 0.5, 0, 1)
        paint(dot2, color=ink, strength=0.75, sl=sl)

    # nariz pequeña centrada debajo de los ojos
    nz = HEAD_B + 0.44 * H
    nose_tri = _point_in_tri(hx + w * 0.35, hz + w * 0.35,
                             (-0.022, nz + 0.012), (0.022, nz + 0.012), (0.0, nz - 0.015))
    paint(nose_tri.astype(np.float32), color=ink, strength=0.82, sl=sl)
    paint(stroke([(-0.022, nz + 0.012), (0.022, nz + 0.012), (0.0, nz - 0.015), (-0.022, nz + 0.012)],
                 0.004), strength=0.90, sl=sl)

    # boca recta oscura con dos colmillos blancos colgando
    mz = HEAD_B + 0.25 * H
    mw, mh = 0.245, 0.068
    ml, mr, mb, mt = -mw / 2, mw / 2, mz - mh / 2, mz + mh / 2
    mouth_in = ((hx + w * 0.45 > ml) & (hx + w * 0.45 < mr) &
                (hz + w * 0.45 > mb) & (hz + w * 0.45 < mt)).astype(np.float32)
    paint(mouth_in, color=ink, strength=0.96, sl=sl)
    paint(stroke([(ml, mt), (mr, mt), (mr, mb), (ml, mb), (ml, mt)], 0.006), strength=0.98, sl=sl)

    # dos colmillos blancos colgando desde el labio superior (más gruesos y legibles como en referencia)
    fangs = [
        (-0.066, mt - 0.002, 0.048, 0.098, -0.004),  # colmillo izq. espectador (algo más largo)
        (0.068, mt - 0.002, 0.046, 0.090, 0.003),    # colmillo dcho. espectador
    ]
    for fx_, ftop, fw, fh, skew in fangs:
        p0 = (fx_ - fw / 2, ftop)
        p1 = (fx_ + fw / 2, ftop)
        p2 = (fx_ + fw * 0.34 + skew, ftop - fh * 0.74)
        p3 = (fx_ + skew, ftop - fh)
        p4 = (fx_ - fw * 0.34 + skew, ftop - fh * 0.74)
        fmask = (
            _point_in_tri(hx + w * 0.35, hz + w * 0.35, p0, p1, p2) |
            _point_in_tri(hx + w * 0.35, hz + w * 0.35, p0, p2, p3) |
            _point_in_tri(hx + w * 0.35, hz + w * 0.35, p0, p3, p4)
        ).astype(np.float32)
        paint(fmask, color=tooth_white, strength=0.98, sl=sl)
        paint(stroke([p0, p4, p3, p2, p1], 0.006), color=ink, strength=0.99, sl=sl)

    # línea superior de la boca reafirmada sobre la base de los colmillos
    paint(stroke([(ml - 0.006, mt), (mr + 0.006, mt)], 0.0065), color=ink, strength=0.99, sl=sl)

    # ---- orejas triangulares: triángulo interior oscuro dibujado ----
    x0p, y0p, x1p, y1p = region(UV_EAR)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    pad = 0.015
    hx = fu * ((EAR_X_OUT - EAR_X_IN) + 2 * pad) + (EAR_X_IN - pad)
    hz = fv * ((EAR_T - EAR_B) + 2 * pad) + (EAR_B - pad)
    w = wob[sl] * 0.004

    # triángulo exterior de la oreja y triángulo interior oscuro
    ea = (EAR_X_IN, HEAD_T - 0.005)
    eb = (EAR_X_OUT, HEAD_T - 0.005)
    ec = (EAR_X_TIP, EAR_T)
    ctr = ((ea[0] + eb[0] + ec[0]) / 3.0, (ea[1] + eb[1] + ec[1]) / 3.0 - 0.012)
    shrink = 0.62
    ia = (ctr[0] + (ea[0] - ctr[0]) * shrink, ctr[1] + (ea[1] - ctr[1]) * shrink)
    ib = (ctr[0] + (eb[0] - ctr[0]) * shrink, ctr[1] + (eb[1] - ctr[1]) * shrink)
    ic = (ctr[0] + (ec[0] - ctr[0]) * shrink, ctr[1] + (ec[1] - ctr[1]) * shrink)

    inner_ear = _point_in_tri(hx + w, hz + w, ia, ib, ic).astype(np.float32)
    paint(inner_ear, color=np.array([0.09, 0.07, 0.055]), strength=0.88, sl=sl)
    paint(stroke([ia, ib, ic, ia], 0.006), color=ink, strength=0.96, sl=sl)
    # suciedad suave en los bordes de la oreja
    d_ear = np.minimum.reduce([
        _seg_dist(hx, hz, ea[0], ea[1], ec[0], ec[1]),
        _seg_dist(hx, hz, eb[0], eb[1], ec[0], ec[1]),
    ])
    paint(np.exp(-d_ear / 0.014) * 0.42, color=grime, sl=sl)

    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((N, N, 1))], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_gato", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_gato")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


# ================================================================ esqueleto
def build_rig():
    arm = bpy.data.armatures.new("gato_rig")
    ob = bpy.data.objects.new("gato_rig", arm)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (h, t, parent) in BONES.items():
        eb = arm.edit_bones.new(name)
        eb.head, eb.tail, eb.roll = Vector(h), Vector(t), 0.0
        if parent:
            eb.parent = arm.edit_bones[parent]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.show_in_front = True
    return ob


# ================================================================ animación
def leg_drop(a, k):
    """Altura del pie respecto a la cadera (2D sagital), a=muslo hacia delante, k=rodilla."""
    return LEG_LEN * math.cos(a) + LEG_LEN * math.cos(a - k)


class Poser:
    def __init__(self, rig):
        self.rig = rig
        self.rest = {b.name: b.matrix_local.to_3x3() for b in rig.data.bones}

    def reset(self):
        for pb in self.rig.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = Quaternion()
            pb.location = Vector()

    def rot(self, bone, x=0.0, y=0.0, z=0.0):
        """Rotación en ejes del armazón convertida al espacio local del hueso."""
        R = self.rest[bone]
        q = Euler((x, y, z), "XYZ").to_matrix()
        self.rig.pose.bones[bone].rotation_quaternion = (R.inverted() @ q @ R).to_quaternion()

    def loc(self, bone, x=0.0, y=0.0, z=0.0):
        R = self.rest[bone]
        self.rig.pose.bones[bone].location = R.inverted() @ Vector((x, y, z))

    def key(self, f):
        for pb in self.rig.pose.bones:
            if pb.name == "root":
                continue
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if pb.name == "hips":
                pb.keyframe_insert("location", frame=f)


D = math.radians


def _twitch(p, t0, t1, amp, cycles=3.0):
    """Temblor suave con envolvente sin^2 para evitar saltos en los extremos."""
    if t0 < p < t1:
        s = (p - t0) / (t1 - t0)
        return amp * (math.sin(math.pi * s) ** 2) * math.sin(2 * math.pi * cycles * s)
    return 0.0


def pose_idle(P, f, n):
    """Felino inquietante: ligeramente alerta, cabeza ladeada, temblor de bigotes y orejas."""
    p = f / n
    tau = 2 * math.pi
    # ligera postura alerta (inclinación suave desde hips para no pellizcar el torso de cartón)
    h_lean = D(3.5)
    k0 = D(8)
    a0 = D(4)
    base_z = leg_drop(a0, k0) - 2 * LEG_LEN
    breath = math.sin(tau * p * 2)
    P.loc("hips", z=base_z + 0.008 * breath, x=0.008 * math.sin(tau * p))
    P.rot("hips", x=h_lean, y=D(2.0) * math.sin(tau * p))
    P.rot("spine", x=D(1.5) + D(0.8) * breath)
    P.rot("chest", x=D(1.5) + D(0.8) * breath, y=D(-2.0) * math.sin(tau * p))

    # cabeza ladeada de forma felina y curiosa (oscilación suave sin golpes)
    tilt = math.sin(tau * p) + 0.22 * math.sin(tau * p * 3)
    P.rot("neck", x=D(-3), y=D(5) * math.sin(tau * p))
    P.rot("head",
          x=D(-3) + D(2.5) * math.sin(tau * p * 2 + 0.8),
          y=D(15) * tilt + D(4),
          z=D(5) * math.sin(tau * p + 0.5))

    # temblor nervioso de orejas y bigotes (fuera de la costura 0/1)
    P.rot("ear.L",
          x=_twitch(p, 0.56, 0.68, D(-22), 2.5) + D(-2) * breath,
          y=_twitch(p, 0.56, 0.68, D(10), 2.5))
    P.rot("ear.R",
          x=_twitch(p, 0.22, 0.32, D(-18), 2.0) + D(-2) * breath,
          y=D(-3) * math.sin(tau * p))
    P.rot("whisker.L",
          y=_twitch(p, 0.16, 0.30, D(14), 4.0) + _twitch(p, 0.62, 0.78, D(16), 4.5),
          z=_twitch(p, 0.16, 0.30, D(10), 4.0) + _twitch(p, 0.62, 0.78, D(-12), 4.5))
    P.rot("whisker.R",
          y=_twitch(p, 0.18, 0.32, D(-14), 4.0) + _twitch(p, 0.64, 0.80, D(-16), 4.5),
          z=_twitch(p, 0.18, 0.32, D(-10), 4.0) + _twitch(p, 0.64, 0.80, D(12), 4.5))

    for s, nm in ((1, "L"), (-1, "R")):
        P.rot(f"upperarm.{nm}", x=D(-6) + D(2.5) * math.sin(tau * p + s), y=s * D(3.5))
        P.rot(f"forearm.{nm}", x=D(-12) + D(2.0) * breath)
        P.rot(f"thigh.{nm}", x=-(a0 + h_lean))
        P.rot(f"shin.{nm}", x=k0)


def pose_walk(P, f, n):
    """Acecho felino agachado: sigiloso, torso inclinado en bloque, cabeza clavada en la presa."""
    p = f / n
    tau = 2 * math.pi
    h_lean = D(16)  # inclinación desde hips para mantener la caja del torso sin pliegues negros
    A = D(22)
    K_base = D(24)  # siempre agachado
    K_lift = D(26)
    drops = []
    for s, nm, ph in ((1, "L", 0.0), (-1, "R", 0.5)):
        q = p + ph
        a = A * math.sin(tau * q) + D(10)  # ángulo real del muslo en mundo
        swing = 0.5 * (1.0 + math.cos(tau * q))
        k = K_base + K_lift * (swing ** 2)
        P.rot(f"thigh.{nm}", x=-(a + h_lean), y=s * D(2.5))
        P.rot(f"shin.{nm}", x=k)
        drops.append(leg_drop(a, k))
        # brazos flexionados como zarpas sigilosas en contrabalanceo suave
        arm = -D(24) - D(14) * math.sin(tau * q)
        P.rot(f"upperarm.{nm}", x=arm, y=s * D(5))
        P.rot(f"forearm.{nm}", x=D(-28) + D(8) * math.cos(tau * q))

    bounce = max(drops) - 2 * LEG_LEN
    P.loc("hips", z=bounce, x=0.025 * math.sin(tau * p))
    P.rot("hips", x=h_lean, y=D(5) * math.sin(tau * p), z=D(6) * math.sin(tau * p))
    P.rot("spine", x=D(3.5) + D(1.0) * math.sin(tau * p * 2), z=D(-5) * math.sin(tau * p))
    P.rot("chest", x=D(3.5) + D(1.0) * math.sin(tau * p * 2), z=D(-5) * math.sin(tau * p))
    # cabeza compensa el agachado para mirar fijo hacia delante
    P.rot("neck", x=D(-12), y=D(-3) * math.sin(tau * p))
    P.rot("head",
          x=D(-10) + D(2.0) * math.sin(tau * p * 2 + 0.4),
          y=D(5) * math.sin(tau * p + 0.5),
          z=D(3) * math.sin(tau * p))
    # orejas alerta ligeramente inclinadas atrás/atentas, bigotes tensos
    P.rot("ear.L", x=D(-6) + D(3) * math.sin(tau * p * 2))
    P.rot("ear.R", x=D(-6) + D(3) * math.sin(tau * p * 2))
    P.rot("whisker.L", z=D(-8) + D(5) * math.sin(tau * p * 2))
    P.rot("whisker.R", z=D(8) - D(5) * math.sin(tau * p * 2))


def pose_run(P, f, n):
    """Carrera a saltos rápidos felinos: zancada explosiva con fase aérea marcada y orejas atrás."""
    p = f / n
    tau = 2 * math.pi
    air = 0.5 * (1.0 - math.cos(tau * p * 2))  # suave C-infinito en costura (0 en apoyo, 1 en vuelo)
    h_lean = D(22) + D(4) * (air - 0.5)
    A = D(44)
    K_base = D(22)
    K_lift = D(72)
    drops = []
    for s, nm, ph in ((1, "L", 0.0), (-1, "R", 0.5)):
        q = p + ph
        a = A * math.sin(tau * q) + D(14)
        swing = 0.5 * (1.0 + math.cos(tau * q))
        k = K_base + K_lift * (swing ** 1.6)
        P.rot(f"thigh.{nm}", x=-(a + h_lean), y=s * D(3))
        P.rot(f"shin.{nm}", x=k)
        drops.append(leg_drop(a, k))
        # brazos lanzados hacia adelante como garras al saltar
        arm = -D(46) - D(44) * math.sin(tau * q)
        P.rot(f"upperarm.{nm}", x=arm, y=s * (D(10) + D(6) * math.cos(tau * q)))
        P.rot(f"forearm.{nm}", x=D(-50) + D(22) * math.sin(tau * q))

    bounce = (max(drops) - 2 * LEG_LEN) + 0.095 * air
    P.loc("hips", z=bounce, x=0.015 * math.sin(tau * p))
    P.rot("hips", x=h_lean, y=D(4) * math.sin(tau * p), z=D(7) * math.sin(tau * p))
    P.rot("spine", x=D(4.5) + D(2.0) * math.cos(tau * p * 2), z=D(-6) * math.sin(tau * p))
    P.rot("chest", x=D(4.5) + D(2.0) * math.cos(tau * p * 2), z=D(-6) * math.sin(tau * p))
    # cabeza fija hacia adelante, orejas plegadas HACIA ATRÁS (-X) por la velocidad
    P.rot("neck", x=D(-16), y=D(4) * math.sin(tau * p))
    P.rot("head",
          x=D(-12) + D(4) * math.sin(tau * p * 2),
          y=D(6) * math.sin(tau * p + 1.0))
    P.rot("ear.L", x=D(-22) + D(6) * math.cos(tau * p * 2))
    P.rot("ear.R", x=D(-22) + D(6) * math.cos(tau * p * 2))
    P.rot("whisker.L", z=D(18) + D(5) * math.cos(tau * p * 2))
    P.rot("whisker.R", z=D(-18) - D(5) * math.cos(tau * p * 2))


def pose_attack(P, f, n):
    """Zarpazo felino con un brazo (izquierdo): carga en torsión, latigazo amplio y recuperación."""
    # Claves en 24 fotogramas (0,8 s a 30 fps); torsión repartida desde hips para no retorcer la caja
    keys = [
        (0, dict(hl=4, hz_r=0, spx=2, spz=0, chx=2, chz=0, nkx=-4, hdx=-4, hdy=4, hdz=0,
                 ual_x=-6, ual_y=4, ual_z=0, fal_x=-12,
                 uar_x=-6, uar_y=-4, far_x=-12,
                 al=4, shl=8, ar=4, shr=8, ear=0, wh=0)),
        # 6: carga agachada, torsión a la izquierda, brazo izquierdo armado atrás y alto
        (6, dict(hl=12, hz_r=12, spx=3, spz=10, chx=3, chz=12, nkx=-8, hdx=-6, hdy=10, hdz=-26,
                 ual_x=-128, ual_y=48, ual_z=15, fal_x=-55,
                 uar_x=28, uar_y=-14, far_x=-38,
                 al=12, shl=28, ar=20, shr=36, ear=-26, wh=18)),
        # 11: zarpazo violento hacia delante-diagonal con brazo izquierdo extendido en silueta clara
        (11, dict(hl=22, hz_r=-12, spx=4, spz=-10, chx=4, chz=-12, nkx=-14, hdx=-12, hdy=-10, hdz=28,
                  ual_x=-108, ual_y=-14, ual_z=-16, fal_x=-8,
                  uar_x=52, uar_y=-24, far_x=-42,
                  al=-14, shl=22, ar=36, shr=48, ear=-32, wh=24)),
        # 15: sostén / inercia del zarpazo para lectura clara en juego
        (15, dict(hl=20, hz_r=-10, spx=4, spz=-8, chx=4, chz=-10, nkx=-12, hdx=-10, hdy=-8, hdz=22,
                  ual_x=-94, ual_y=-18, ual_z=-12, fal_x=-12,
                  uar_x=44, uar_y=-20, far_x=-36,
                  al=-12, shl=18, ar=32, shr=44, ear=-24, wh=16)),
        # 24: vuelta al reposo
        (24, dict(hl=4, hz_r=0, spx=2, spz=0, chx=2, chz=0, nkx=-4, hdx=-4, hdy=4, hdz=0,
                  ual_x=-6, ual_y=4, ual_z=0, fal_x=-12,
                  uar_x=-6, uar_y=-4, far_x=-12,
                  al=4, shl=8, ar=4, shr=8, ear=0, wh=0)),
    ]
    for (f0, a), (f1, b) in zip(keys[:-1], keys[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            t = t * t * (3 - 2 * t)
            v = {k: a[k] + (b[k] - a[k]) * t for k in a}
            break
    hl = D(v["hl"])
    al, shl = D(v["al"]), D(v["shl"])
    ar, shr = D(v["ar"]), D(v["shr"])
    hz = max(leg_drop(al, shl), leg_drop(ar, shr)) - 2 * LEG_LEN
    P.loc("hips", z=hz)
    P.rot("hips", x=hl, z=D(v["hz_r"]))
    P.rot("spine", x=D(v["spx"]), z=D(v["spz"]))
    P.rot("chest", x=D(v["chx"]), z=D(v["chz"]))
    P.rot("neck", x=D(v["nkx"]))
    P.rot("head", x=D(v["hdx"]), y=D(v["hdy"]), z=D(v["hdz"]))
    P.rot("upperarm.L", x=D(v["ual_x"]), y=D(v["ual_y"]), z=D(v["ual_z"]))
    P.rot("forearm.L", x=D(v["fal_x"]))
    P.rot("upperarm.R", x=D(v["uar_x"]), y=D(v["uar_y"]))
    P.rot("forearm.R", x=D(v["far_x"]))
    P.rot("thigh.L", x=-(al + hl), z=D(-v["hz_r"]))
    P.rot("shin.L", x=shl)
    P.rot("thigh.R", x=-(ar + hl), z=D(-v["hz_r"]))
    P.rot("shin.R", x=shr)
    P.rot("ear.L", x=D(v["ear"]))
    P.rot("ear.R", x=D(v["ear"]))
    P.rot("whisker.L", z=D(v["wh"]))
    P.rot("whisker.R", z=D(-v["wh"]))


def pose_stun(P, f, n):
    """Aturdido y herido en el suelo (2 s, cíclica): de rodillas encogido sobre los talones,
    cabeza gacha (cara aún legible), brazos abrazando el cuerpo, temblor leve y bigotes caídos.
    Punto más alto < 1,2 m, sin hundirse en el suelo y mezcla limpia desde run."""
    p = f / n
    tau = 2 * math.pi

    # respiración agitada (2 ciclos en 2 s), vaivén lento de agotamiento (1 ciclo) y temblor leve
    breath = math.sin(tau * p * 2)
    sway = math.sin(tau * p)
    shiver = math.sin(tau * p * 6)
    shudder = _twitch(p, 0.16, 0.42, 1.0, 2.5) + _twitch(p, 0.58, 0.84, 0.85, 2.5)

    # de rodillas desplomado hacia los talones: muslo inclinado hacia delante, espinilla plana en el suelo
    # inclinación ~66° total en cabeza: punto más alto < 1,15 m y cara aún legible desde frente y cámara del juego
    h_lean = D(35.0) + D(1.6) * breath + D(0.8) * sway
    a_l = D(70.0) - D(0.8) * breath
    k_l = D(158.0) - D(0.8) * breath
    a_r = D(66.0) - D(0.8) * breath
    k_r = D(154.0) - D(0.8) * breath

    # altura de hips: rodillas y espinillas apoyadas sobre z = 0 (sin hundirse ni flotar)
    hips_dz = -0.695 - 0.008 * breath + 0.003 * sway
    hips_dx = 0.012 * sway + 0.002 * shiver
    P.loc("hips", x=hips_dx, y=0.06, z=hips_dz)
    P.rot("hips",
          x=h_lean,
          y=D(-4.0) + D(1.8) * sway + D(0.4) * shudder,
          z=D(6.0) + D(2.2) * sway)

    # piernas de rodillas ligeramente abiertas y asimétricas para lectura clara de "caído"
    P.rot("thigh.L", x=-(a_l + h_lean), y=D(9.0), z=D(-8.0))
    P.rot("shin.L", x=k_l, y=D(-4.0))
    P.rot("thigh.R", x=-(a_r + h_lean), y=D(-11.0), z=D(8.0))
    P.rot("shin.R", x=k_r, y=D(4.0))

    # torso encogido hacia delante sin pellizcar la caja de cartón
    P.rot("spine",
          x=D(7.5) + D(0.9) * breath + D(0.3) * shudder,
          y=D(-1.5) + D(0.8) * sway,
          z=D(-2.0))
    P.rot("chest",
          x=D(7.5) + D(1.0) * breath + D(0.4) * shudder,
          y=D(-1.5) + D(1.0) * sway + D(0.4) * shiver,
          z=D(-2.5))

    # cabeza gacha (~65° total) y ladeada de dolor con temblor leve
    P.rot("neck",
          x=D(6.5) + D(1.0) * breath + D(0.5) * shudder,
          y=D(-3.5) + D(1.5) * sway)
    P.rot("head",
          x=D(8.5) + D(1.6) * breath + D(0.9) * shudder + D(0.8) * shiver,
          y=D(-11.0) + D(3.8) * sway + D(1.2) * shudder + D(0.9) * shiver,
          z=D(5.0) + D(2.2) * sway + D(0.8) * shiver)

    # orejas abatidas/caídas hacia los lados y ligeramente hacia delante (bajan altura y refuerzan derrota)
    ear_vib = D(2.5) * shudder + D(1.3) * shiver
    P.rot("ear.L", x=D(20.0) + D(2.0) * breath + ear_vib, y=D(48.0) + D(2.5) * breath)
    P.rot("ear.R", x=D(18.0) + D(2.0) * breath - ear_vib, y=D(-50.0) - D(2.5) * breath)

    # bigotes claramente caídos hacia abajo en mundo (Y hacia -Z local + Z hacia -Y facial) con temblor leve
    wh_vib = D(3.2) * shudder + D(1.6) * shiver
    P.rot("whisker.L", y=D(32.0) + D(2.2) * breath + wh_vib, z=D(-20.0) + D(1.6) * shiver)
    P.rot("whisker.R", y=D(-32.0) - D(2.2) * breath - wh_vib, z=D(20.0) - D(1.6) * shiver)

    # brazos sobre el cuerpo (sujetándose el abdomen/pecho herido con silueta limpia)
    # codos ligeramente abiertos para separarse del torso y antebrazos cruzados al frente
    arm_vib = D(1.5) * shudder + D(0.8) * shiver
    P.rot("upperarm.L",
          x=D(-34.0) - D(2.5) * breath + arm_vib,
          y=D(-10.0) - D(1.2) * breath,
          z=D(-10.0))
    P.rot("forearm.L",
          x=D(-66.0) - D(3.0) * breath + arm_vib,
          y=D(52.0) + D(2.0) * breath,
          z=D(-22.0))

    P.rot("upperarm.R",
          x=D(-26.0) - D(2.2) * breath - arm_vib,
          y=D(10.0) + D(1.2) * breath,
          z=D(10.0))
    P.rot("forearm.R",
          x=D(-56.0) - D(2.8) * breath - arm_vib,
          y=D(-54.0) - D(2.0) * breath,
          z=D(22.0))


def iter_fcurves(act):
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield from cb.fcurves


def build_actions(rig):
    P = Poser(rig)
    rig.animation_data_create()
    clips = [
        ("idle", 90, lambda f, n: pose_idle(P, f, n)),
        ("walk", 30, lambda f, n: pose_walk(P, f, n)),    # zancada ~1,4 m en 1,0 s -> 1,4 m/s
        ("run", 16, lambda f, n: pose_run(P, f, n)),      # ciclo ~2,67 m en 0,53 s -> 5 m/s
        ("attack", 24, lambda f, n: pose_attack(P, f, n)),  # 0,8 s
        ("stun", 60, lambda f, n: pose_stun(P, f, n)),    # 2,0 s (cíclica, aturdido en el suelo)
    ]
    acts = []
    for name, n, fn in clips:
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        rig.animation_data.action = act
        for f in range(n + 1):
            P.reset()
            fn(f, n)
            P.key(f)
        for fc in iter_fcurves(act):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        act.use_frame_range = True
        act.frame_start, act.frame_end = 0, n
        act.use_cyclic = name != "attack"
        acts.append(act)
    # cada clip en su pista NLA silenciada para que glTF (modo ACTIONS) exporte todos
    for act in acts:
        tr = rig.animation_data.nla_tracks.new()
        tr.name = act.name
        tr.strips.new(act.name, 0, act)
        tr.mute = True
    rig.animation_data.action = acts[0]
    P.reset()
    return acts


# ================================================================ main
def main():
    opt = args()
    seed = int(opt["seed"])
    rng = random.Random(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", 1.0
    sc.render.fps = FPS

    b = build_geometry(rng)
    me = b.mesh()
    b.bm.free()
    assign_uvs(b, me, rng)
    me.attributes.remove(me.attributes["part"])
    ob = bpy.data.objects.new("gato", me)
    sc.collection.objects.link(ob)
    for g in BONES:
        ob.vertex_groups.new(name=g)
    me.materials.append(make_material(make_texture(seed)))

    rig = build_rig()
    ob.parent = rig
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    acts = build_actions(rig)
    sc.frame_start, sc.frame_end = 0, 90

    os.makedirs(os.path.dirname(opt["blend"]), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print("@@BUILD@@", dict(tris=tris, verts=len(me.vertices), bones=len(rig.data.bones),
                            actions=[(a.name, a.frame_range[:]) for a in acts],
                            dims=tuple(round(d, 3) for d in ob.dimensions), blend=opt["blend"]))


if __name__ == "__main__":
    main()
