"""Construye el enemigo "conejo asesino" desde cero: malla de papel facetada, textura
procedural (papel arrugado + cara pintada), cuchillo en la mano derecha, esqueleto de 16 huesos y 5 acciones.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_conejo.py -- \
      [--blend art-source/conejo/conejo.blend] [--glb public/models/conejo.glb] [--seed 7]

Convenciones: metros, origen entre los pies (suelo z=0), frente hacia -Y (=> +Z en glTF).
Una malla "conejo" con piel sobre la armadura "conejo_rig"; dos materiales que comparten T_conejo:
M_conejo (papel; también el mango y la guarda negros del cuchillo) y M_cuchillo (hoja metálica).
El cuchillo sale de art-source/cuchillo/build_cuchillo.py (mismo modelo que public/models/cuchillo.glb, aquí a
escala KNIFE_SCALE) y va con peso 1 en forearm.R; sus colores están en un rincón libre del atlas (KNIFE_UV).
Acciones (30 fps, sin root motion): idle, walk, run, stun (cíclicas) y attack (una vez, 0,8 s; golpe en el
fotograma 15). En todas el cuchillo se orienta en el espacio del mundo (aim_knife) y el antebrazo lo sigue.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

sys.dont_write_bytecode = True  # sin __pycache__ junto a build_cuchillo.py
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cuchillo"))
import build_cuchillo as kn  # noqa: E402

FPS = 30
TEX = 1024
PX_PER_M = 300.0

# ---------------------------------------------------------------- proporciones (m)
HEAD_W, HEAD_D, HEAD_B, HEAD_T = 0.54, 0.16, 1.64, 2.17   # cabeza tipo máscara de caja
HEAD_SIDE_Z = HEAD_B + 0.21                                 # donde empieza la punta de escudo
HEAD_BOT_W = 0.15                                           # punta achatada
EAR_W, EAR_D, EAR_X, EAR_B, EAR_T = 0.17, 0.045, 0.18, 2.10, 2.50
NECK = dict(x=(-0.045, 0.045), y=(-0.045, 0.045), z=(1.50, 1.70))
TORSO_Z = (0.94, 1.54)
LEG_X, THIGH_Z, SHIN_Z = 0.105, (0.48, 1.04), (0.0, 0.53)
ARM_X, UPPER_Z, FORE_Z = 0.29, (1.19, 1.53), (0.88, 1.23)

# Atlas UV (u0, v0, u1, v1)
UV_FACE = (0.0, 0.62, 0.5, 1.0)
UV_EAR = (0.5, 0.62, 0.72, 1.0)
UV_PAPER = (0.0, 0.0, 1.0, 0.6)

BONES = {  # nombre: (cabeza, cola, padre)
    "root": ((0, 0, 0), (0, 0, 0.25), None),
    "hips": ((0, 0, 0.98), (0, 0, 1.12), "root"),
    "spine": ((0, 0, 1.12), (0, 0, 1.32), "hips"),
    "chest": ((0, 0, 1.32), (0, 0, 1.52), "spine"),
    "neck": ((0, 0, 1.52), (0, 0, 1.68), "chest"),
    "head": ((0, 0, 1.68), (0, 0, 2.10), "neck"),
    "ear.L": ((EAR_X, 0, 2.12), (EAR_X, 0, 2.50), "head"),
    "ear.R": ((-EAR_X, 0, 2.12), (-EAR_X, 0, 2.50), "head"),
    "upperarm.L": ((ARM_X, 0, 1.51), (ARM_X, 0, 1.21), "chest"),
    "forearm.L": ((ARM_X, 0, 1.21), (ARM_X, 0, 0.89), "upperarm.L"),
    "upperarm.R": ((-ARM_X, 0, 1.51), (-ARM_X, 0, 1.21), "chest"),
    "forearm.R": ((-ARM_X, 0, 1.21), (-ARM_X, 0, 0.89), "upperarm.R"),
    "thigh.L": ((LEG_X, 0, 1.0), (LEG_X, 0, 0.5), "hips"),
    "shin.L": ((LEG_X, 0, 0.5), (LEG_X, 0, 0.03), "thigh.L"),
    "thigh.R": ((-LEG_X, 0, 1.0), (-LEG_X, 0, 0.5), "hips"),
    "shin.R": ((-LEG_X, 0, 0.5), (-LEG_X, 0, 0.03), "thigh.R"),
}
LEG_LEN = 0.5  # cadera->rodilla y rodilla->suelo

# ---------------------------------------------------------------- cuchillo en la mano derecha
KNIFE_SCALE = 1.5                  # el conejo mide 2,5 m: cuchillo a su escala (el suelto es de tamaño real)
KNIFE_PX = (758, 676, 256)          # parche de color del cuchillo en el atlas: x, y (desde abajo), lado
KNIFE_UV = (KNIFE_PX[0] / TEX, KNIFE_PX[1] / TEX, (KNIFE_PX[0] + KNIFE_PX[2]) / TEX,
            (KNIFE_PX[1] + KNIFE_PX[2]) / TEX)
KNIFE_TILT = math.radians(35)       # el cuchillo se separa 35° del eje del antebrazo, hacia dentro
_c, _s = math.cos(KNIFE_TILT), math.sin(KNIFE_TILT)
# En reposo (brazo colgando, antebrazo hacia -Z): eje de la hoja k0, dirección del filo e0 (hacia fuera)
KNIFE_K0 = Vector((_s, 0, -_c))
KNIFE_E0 = Vector((-_c, 0, -_s))
KNIFE_GRIP = Vector((-ARM_X, 0.0, FORE_Z[0] - 0.02))   # centro del mango: en el extremo del antebrazo


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    game = os.path.abspath(os.path.join(here, "..", ".."))
    opt = {"blend": os.path.join(here, "conejo.blend"),
           "glb": os.path.join(game, "public", "models", "conejo.glb"), "seed": "7"}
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
        self.parts = []  # (nombre, bone_fn)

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
        outline = [(-hw, HEAD_T), (hw, HEAD_T), (hw, HEAD_SIDE_Z), (HEAD_BOT_W / 2, HEAD_B),
                   (-HEAD_BOT_W / 2, HEAD_B), (-hw, HEAD_SIDE_Z)]
        front = [self.bm.verts.new((x, -HEAD_D / 2, z)) for x, z in outline]
        back = [self.bm.verts.new((x, HEAD_D / 2, z)) for x, z in outline]
        faces = [self.bm.faces.new(list(reversed(front))), self.bm.faces.new(back)]
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new([front[i], front[j], back[j], back[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        # caras grandes -> abanico + subdivisión: facetas de papel doblado
        poked = bmesh.ops.poke(self.bm, faces=faces[:2])
        faces = set(faces[2:]) | set(poked["faces"])
        verts = {v for f in faces for v in f.verts}
        return self._finish(verts, faces, "head", lambda co: "head", 1, 0.005, 0.01)

    def mesh(self):
        me = bpy.data.meshes.new("conejo")
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        return me


def build_geometry(rng):
    b = Builder(rng)
    b.head()
    for s, nm in ((1, "L"), (-1, "R")):
        b.box(f"ear.{nm}", (s * EAR_X - EAR_W / 2, s * EAR_X + EAR_W / 2), (-EAR_D / 2, EAR_D / 2),
              (EAR_B, EAR_T), f"ear.{nm}", cuts=1, jitter=0.004, normal_jitter=0.006)
    b.box("neck", NECK["x"], NECK["y"], NECK["z"], "neck", cuts=1, jitter=0.004, normal_jitter=0.004)
    b.box("torso", (-0.205, 0.205), (-0.13, 0.13), TORSO_Z,
          lambda co: "hips" if co.z < 1.12 else "spine" if co.z < 1.33 else "chest",
          cuts=2, jitter=0.007, taper=(0.0, 0.12), normal_jitter=0.012)
    for s, nm in ((1, "L"), (-1, "R")):
        ax = s * ARM_X
        b.box(f"upperarm.{nm}", (ax - 0.065, ax + 0.065), (-0.075, 0.075), UPPER_Z, f"upperarm.{nm}",
              cuts=1, jitter=0.006)
        b.box(f"forearm.{nm}", (ax - 0.06, ax + 0.06), (-0.07, 0.07), FORE_Z, f"forearm.{nm}",
              cuts=1, jitter=0.006, taper=(0.0, 0.1))
        lx = s * LEG_X
        b.box(f"thigh.{nm}", (lx - 0.06, lx + 0.06), (-0.065, 0.065), THIGH_Z, f"thigh.{nm}",
              cuts=2, jitter=0.005)
        b.box(f"shin.{nm}", (lx - 0.055, lx + 0.055), (-0.07, 0.06), SHIN_Z, f"shin.{nm}",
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
            ex = EAR_X if pname.endswith("L") else -EAR_X
            for li, c in zip(poly.loop_indices, co):
                uv.data[li].uv = ear_uv(c.x - ex, c.z)
            continue
        ax = max(range(3), key=lambda i: abs(n[i]))
        a, bb = [(1, 2), (0, 2), (0, 1)][ax]
        pa = [c[a] for c in co]
        pb = [c[bb] for c in co]
        w, h = (max(pa) - min(pa)) * s, (max(pb) - min(pb)) * s
        ou = rng.uniform(u0 + 0.01, max(u0 + 0.01, u1 - w - 0.01))
        ov = rng.uniform(v0 + 0.01, max(v0 + 0.01, v1 - h - 0.01))
        # reutiliza la misma posición para las caras de una misma faceta grande no es necesario:
        for li, x, y in zip(poly.loop_indices, pa, pb):
            uv.data[li].uv = (ou + (x - min(pa)) * s, ov + (y - min(pb)) * s)
    return uv


def face_uv(x, z):
    u0, v0, u1, v1 = UV_FACE
    fx = (x + HEAD_W / 2 + 0.02) / (HEAD_W + 0.04)
    fz = (z - HEAD_B + 0.02) / (HEAD_T - HEAD_B + 0.04)
    return (u0 + fx * (u1 - u0), v0 + fz * (v1 - v0))


def ear_uv(x, z):
    u0, v0, u1, v1 = UV_EAR
    fx = (x + EAR_W / 2 + 0.01) / (EAR_W + 0.02)
    fz = (z - EAR_B + 0.01) / (EAR_T - EAR_B + 0.02)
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


def make_texture(seed):
    rng = np.random.default_rng(seed)
    N = TEX
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    # papel: fBm suave + grano
    n = sum(_noise(rng, N, c) * w for c, w in ((4, 0.5), (12, 0.3), (40, 0.15), (128, 0.08)))
    n = (n - n.min()) / (n.max() - n.min())
    base = np.array([0.74, 0.70, 0.62])  # blanco hueso sucio (sRGB)
    lum = 0.80 + 0.28 * n + rng.normal(0, 0.025, (N, N))
    img = base[None, None, :] * lum[..., None]
    # pliegues: líneas finas oscuras con un brillo al lado (papel doblado)
    for _ in range(260):
        x0, y0 = rng.uniform(0, N, 2)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(20, 160)
        x1, y1 = x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln
        lo_x, hi_x = int(max(0, min(x0, x1) - 6)), int(min(N, max(x0, x1) + 6))
        lo_y, hi_y = int(max(0, min(y0, y1) - 6)), int(min(N, max(y0, y1) + 6))
        if hi_x <= lo_x or hi_y <= lo_y:
            continue
        d = _seg_dist(xx[lo_y:hi_y, lo_x:hi_x], yy[lo_y:hi_y, lo_x:hi_x], x0, y0, x1, y1)
        dark = np.exp(-(d / 0.9) ** 2) * rng.uniform(0.12, 0.3)
        lite = np.exp(-((d - 1.8) / 1.2) ** 2) * rng.uniform(0.03, 0.08)
        img[lo_y:hi_y, lo_x:hi_x] *= (1 - dark + lite)[..., None]
    # manchas de suciedad marrón/gris
    stain = np.zeros((N, N), np.float32)
    for _ in range(70):
        cx, cy = rng.uniform(0, N, 2)
        r = rng.uniform(8, 60)
        stain += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * rng.uniform(0.08, 0.3)
    stain *= 0.6 + 0.8 * _noise(rng, N, 30)
    stain = np.clip(stain, 0, 0.6)
    dirt = np.array([0.42, 0.34, 0.24])
    img = img * (1 - stain[..., None] * 0.4) + dirt * stain[..., None] * 0.25

    def region(r):
        u0, v0, u1, v1 = r
        return int(u0 * N), int(v0 * N), int(u1 * N), int(v1 * N)

    ink = np.array([0.04, 0.035, 0.03])

    def paint(mask, color=ink, strength=1.0, sl=None):
        m = np.clip(mask, 0, 1)[..., None] * strength
        img[sl] = img[sl] * (1 - m) + color * m

    wob = _noise(rng, N, 60) - 0.5  # temblor de trazo a mano

    # ---- cara (coordenadas de la cabeza en metros) ----
    x0p, y0p, x1p, y1p = region(UV_FACE)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    hx = fu * (HEAD_W + 0.04) - HEAD_W / 2 - 0.02
    hz = fv * (HEAD_T - HEAD_B + 0.04) + HEAD_B - 0.02
    w = wob[sl] * 0.006
    H = HEAD_T - HEAD_B

    def rect_fill(cx, cz, rw, rh, tilt=0.0):
        lx = hx - cx
        lz = hz - cz - lx * tilt
        return ((np.abs(lx + w) < rw / 2) & (np.abs(lz + w) < rh / 2)).astype(np.float32)

    def stroke(pts, th):
        d = np.full(hx.shape, 9.0, np.float32)
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            d = np.minimum(d, _seg_dist(hx, hz, ax, az, bx, bz))
        return np.clip((th - (d + w * 0.5)) / 0.002 + 0.5, 0, 1)

    # sombra/grime en los bordes de la máscara
    edge = np.minimum.reduce([hx + HEAD_W / 2, HEAD_W / 2 - hx, HEAD_T - hz])
    paint(np.exp(-np.clip(edge, 0, None) / 0.025) * 0.45, color=np.array([0.25, 0.21, 0.16]), sl=sl)
    # contorno a lápiz de la punta de escudo
    hw = HEAD_W / 2
    paint(stroke([(-hw, HEAD_SIDE_Z), (-HEAD_BOT_W / 2, HEAD_B), (HEAD_BOT_W / 2, HEAD_B),
                  (hw, HEAD_SIDE_Z)], 0.004), strength=0.6, sl=sl)
    # ojos: rectángulos horizontales negros
    ez = HEAD_B + 0.62 * H
    for s in (-1, 1):
        paint(rect_fill(s * 0.1, ez, 0.1, 0.05, tilt=-s * 0.04), sl=sl)
        paint(stroke([(s * 0.045, ez + 0.036), (s * 0.155, ez + 0.032)], 0.0025), strength=0.5, sl=sl)
    # boca: rectángulo con zigzag de dientes
    mz, mw, mh = HEAD_B + 0.33 * H, 0.19, 0.075
    l, r_, b_, t_ = -mw / 2, mw / 2, mz - mh / 2, mz + mh / 2
    paint(stroke([(l, b_), (l, t_), (r_, t_), (r_, b_), (l, b_)], 0.0055), sl=sl)
    teeth = 4
    zig = [(l + i * mw / (teeth * 2), t_ if i % 2 == 0 else b_) for i in range(teeth * 2 + 1)]
    paint(stroke(zig, 0.006), sl=sl)
    # triángulos superiores rellenos (dientes negros)
    inside = (hx > l) & (hx < r_) & (hz > b_) & (hz < t_)
    ph = ((hx - l) / (mw / teeth)) % 1.0
    zz = b_ + np.abs(ph - 0.5) * 2 * mh
    paint((inside & (hz > zz + 0.004)).astype(np.float32) * 0.92, sl=sl)
    # ---- orejas: rectángulo interior dibujado ----
    x0p, y0p, x1p, y1p = region(UV_EAR)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    hx = fu * (EAR_W + 0.02) - EAR_W / 2 - 0.01
    hz = fv * (EAR_T - EAR_B + 0.02) + EAR_B - 0.01
    w = wob[sl] * 0.004
    iw, ib, it = 0.045, HEAD_T + 0.0, EAR_T - 0.035
    inner = ((np.abs(hx + w) < iw / 2) & (hz > ib) & (hz < it)).astype(np.float32)
    paint(inner * 0.55, color=np.array([0.12, 0.10, 0.08]), sl=sl)
    paint(stroke([(-iw / 2, ib), (-iw / 2, it), (iw / 2, it), (iw / 2, ib), (-iw / 2, ib)], 0.005), sl=sl)
    edge = np.minimum.reduce([hx + EAR_W / 2, EAR_W / 2 - hx, EAR_T - hz])
    paint(np.exp(-np.clip(edge, 0, None) / 0.012) * 0.4, color=np.array([0.25, 0.21, 0.16]), sl=sl)

    # ---- parche del cuchillo (negro, acero, bisel) en el rincón libre del atlas ----
    x0p, y0p, n = KNIFE_PX
    img[y0p:y0p + n, x0p:x0p + n] = kn.knife_patch(n)

    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((N, N, 1))], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_conejo", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_conejo")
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
    arm = bpy.data.armatures.new("conejo_rig")
    ob = bpy.data.objects.new("conejo_rig", arm)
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
def ease_snap(x, k=0.6):
    """Sinusoide 'de marioneta': llega antes y se queda (más rígida)."""
    return math.copysign(abs(x) ** k, x)


def leg_drop(a, k):
    """Altura del pie respecto a la cadera (2D sagital), a=ángulo del muslo hacia delante, k=rodilla."""
    return LEG_LEN * math.cos(a) + LEG_LEN * math.cos(a - k)


class Poser:
    def __init__(self, rig):
        self.rig = rig
        self.rest = {b.name: b.matrix_local.to_3x3() for b in rig.data.bones}
        self.q = {}
        m = Matrix((KNIFE_E0, KNIFE_K0.cross(KNIFE_E0), KNIFE_K0)).transposed()
        self.knife_rest_inv = m.transposed()  # ortonormal

    def reset(self):
        self.q = {}
        for pb in self.rig.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = Quaternion()
            pb.location = Vector()

    def _set(self, bone, q):
        """q: rotación en ejes del armazón, aplicada en el marco ya posado del padre."""
        self.q[bone] = q
        R = self.rest[bone]
        self.rig.pose.bones[bone].rotation_quaternion = (R.inverted() @ q @ R).to_quaternion()

    def rot(self, bone, x=0.0, y=0.0, z=0.0):
        """Rotación en ejes del armazón (X: + inclina hacia delante (-Y) un hueso que sube;
        Y: alabeo lateral; Z: giro) convertida al espacio local del hueso."""
        self._set(bone, Euler((x, y, z), "XYZ").to_matrix())

    def world(self, bone):
        """Rotación acumulada (desde el reposo) de un hueso en ejes del armazón."""
        chain = []
        b = self.rig.data.bones[bone]
        while b:
            chain.append(b.name)
            b = b.parent
        W = Matrix.Identity(3)
        for name in reversed(chain):
            W = W @ self.q.get(name, Matrix.Identity(3))
        return W

    def aim_knife(self, k, e_hint=(-1.0, 0.0, 0.0)):
        """Gira forearm.R para que la hoja apunte a k (ejes del armazón) con el filo hacia e_hint.
        Llamar al final de la pose (con caderas, columna, pecho y brazo ya puestos)."""
        k = Vector(k).normalized()
        e = Vector(e_hint)
        e = (e - e.dot(k) * k).normalized()
        D = Matrix((e, k.cross(e), k)).transposed() @ self.knife_rest_inv
        self._set("forearm.R", self.world("upperarm.R").transposed() @ D)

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


def knife_dir(pitch, side=0.0):
    """Dirección de la hoja: pitch (grados) 0 = hacia arriba, + hacia delante (-Y), 180 = hacia abajo;
    side (grados) + la abre hacia fuera (-X, lado del brazo derecho)."""
    v = Euler((D(pitch), 0.0, 0.0), "XYZ").to_matrix() @ Vector((0, 0, 1))
    return Euler((0.0, D(-side), 0.0), "XYZ").to_matrix() @ v


def knife_arm(P, ux, uy, pitch, side=0.0, uz=0.0):
    """Brazo derecho con el cuchillo: brazo en ejes del pecho, hoja en ejes del mundo."""
    P.rot("upperarm.R", x=D(ux), y=D(uy), z=D(uz))
    P.aim_knife(knife_dir(pitch, side))


def pose_idle(P, f, n):
    p = f / n
    tau = 2 * math.pi
    P.loc("hips", z=0.006 * math.sin(tau * p * 2))
    P.rot("spine", x=D(2) + D(1.2) * math.sin(tau * p * 2))
    P.rot("chest", x=D(3), y=D(1.5) * math.sin(tau * p))
    # inclinación lenta y ladeada de la cabeza (lo inquietante)
    tilt = math.sin(tau * p)
    P.rot("neck", x=D(6), y=D(5) * tilt)
    P.rot("head", x=D(4) + D(3) * math.sin(tau * p * 2 + 1), y=D(16) * ease_snap(tilt, 0.5),
          z=D(4) * math.sin(tau * p + 0.7))
    # tic de oreja: sacudida rápida (oreja izq.) entre 0.55 y 0.62, y otra mini en la dcha.
    def twitch(t0, t1, amp):
        if t0 <= p <= t1:
            s = (p - t0) / (t1 - t0)
            return amp * math.sin(math.pi * s) * math.cos(3 * math.pi * s)
        return 0.0
    P.rot("ear.L", x=twitch(0.55, 0.63, D(-28)), y=twitch(0.55, 0.63, D(10)))
    P.rot("ear.R", x=twitch(0.20, 0.25, D(12)), y=D(-4) * math.sin(tau * p))
    P.rot("upperarm.L", x=D(2) * math.sin(tau * p + 1), y=D(2))
    P.rot("forearm.L", x=D(-4))
    for nm in ("L", "R"):
        P.rot(f"thigh.{nm}", x=0.0)
        P.rot(f"shin.{nm}", x=0.0)
    # cuchillo en alto, como en la referencia: codo abierto, antebrazo arriba y la hoja vertical
    knife_arm(P, ux=-10 + 1.5 * math.sin(tau * p - 1), uy=30, pitch=6 + 2 * math.sin(tau * p + 1),
              side=1.5 * math.sin(tau * p))


def pose_gait(P, f, n, run):
    p = f / n
    tau = 2 * math.pi
    A = D(38) if run else D(24)        # amplitud del muslo
    K = D(85) if run else D(22)        # flexión de rodilla en el balanceo
    lean = D(18) if run else D(3)
    snap = 0.75 if run else 0.55       # rigidez de marioneta
    drops = []
    for s, nm, ph in ((1, "L", 0.0), (-1, "R", 0.5)):
        q = p + ph
        a = A * ease_snap(math.sin(tau * q), snap)        # + = muslo hacia delante
        swing = math.cos(tau * q)                           # >0: pierna avanzando (en el aire)
        k = K * max(0.0, swing) ** (1.2 if run else 2.0)
        if run:
            k += D(18)  # nunca recta al correr
        P.rot(f"thigh.{nm}", x=-a - (D(10) if run else 0), y=s * D(2))
        P.rot(f"shin.{nm}", x=k)
        drops.append(leg_drop(a + (D(10) if run else 0), k))
        if nm == "L":
            # brazo izquierdo opuesto a las piernas; al correr, agitado y abierto (como antes)
            arm = -a * (1.5 if run else 0.9)
            P.rot("upperarm.L", x=arm - (D(25) if run else 0),
                  y=(D(14) + D(10) * math.sin(tau * q * 2) if run else D(3)))
            P.rot("forearm.L", x=-(D(55) if run else D(6)) + (D(20) * math.sin(tau * q) if run else 0))
    # caderas: el pie más bajo toca el suelo; al correr hay fase aérea
    bounce = max(drops) - 2 * LEG_LEN
    if run:
        bounce += 0.05 * abs(math.sin(tau * p))
    P.loc("hips", z=bounce, x=0.02 * math.sin(tau * p) * (0.5 if run else 1))
    P.rot("hips", y=D(4 if run else 6) * ease_snap(math.sin(tau * p), 0.5), z=D(6) * math.sin(tau * p))
    P.rot("spine", x=lean * 0.5, z=D(-6) * math.sin(tau * p))
    P.rot("chest", x=lean * 0.5 + D(3) * math.sin(tau * p * 2), z=D(-5) * math.sin(tau * p))
    # cabeza: rígida al andar con tirones; bamboleo torpe al correr
    if run:
        P.rot("neck", x=D(-10), y=D(8) * math.sin(tau * p + 1))
        P.rot("head", x=D(-6) + D(8) * math.sin(tau * p * 2 + 0.8), y=D(12) * math.sin(tau * p + 1.6))
        P.rot("ear.L", x=D(14) + D(14) * math.sin(tau * p * 2 + 1.5))
        P.rot("ear.R", x=D(14) + D(14) * math.sin(tau * p * 2 + 2.2))
    else:
        P.rot("neck", x=D(2))
        P.rot("head", x=D(3) * ease_snap(math.sin(tau * p * 2 + 0.6), 0.3),
              y=D(7) * ease_snap(math.sin(tau * p + 0.4), 0.4))
        P.rot("ear.L", x=D(5) * math.sin(tau * p * 2 + 1.2))
        P.rot("ear.R", x=D(5) * math.sin(tau * p * 2 + 1.7))
    # brazo derecho: no se balancea; cuchillo en alto (al correr, adelantado) con un leve vaivén
    if run:
        knife_arm(P, ux=-48 + 5 * math.sin(tau * p * 2), uy=18, pitch=38 + 7 * math.sin(tau * p * 2 + 0.6),
                  side=-4 + 3 * math.sin(tau * p))
    else:
        knife_arm(P, ux=-14 + 4 * math.sin(tau * p), uy=28, pitch=8 + 5 * math.sin(tau * p + 0.5),
                  side=2 * math.sin(tau * p * 2))


def _keyed(keys, f, eases=None):
    """Interpola diccionarios de valores entre claves (f, dict); eases[i] = curva del tramo i."""
    for i, ((f0, a), (f1, b)) in enumerate(zip(keys[:-1], keys[1:])):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            ease = (eases or {}).get(i, "smooth")
            t = t * t if ease == "in" else t * t * (3 - 2 * t)
            return {k: a[k] + (b[k] - a[k]) * t for k in a}
    return dict(keys[-1][1])


ATTACK_HIT = 15  # fotograma del golpe (0,5 s): el juego da ese tiempo al jugador para reaccionar


def pose_attack(P, f, n):
    # claves: 0 como idle, 9 carga (cuchillo atrás sobre la cabeza), 15 GOLPE (hoja en su punto más bajo y
    # adelantado), 18 sostiene (ya sube un poco), 24 recupera. ru*/pt = brazo derecho y hoja.
    keys = [
        (0, dict(sp=0, ch=0, nk=0, hd=0, ua=0, fa=-4, hz=0, hy=0, th=0, sh=0, ear=0, rux=-10, ruy=30, pt=6)),
        (9, dict(sp=-10, ch=-12, nk=-6, hd=-14, ua=-150, fa=-25, hz=-0.03, hy=0.04, th=-8, sh=12, ear=-20,
                 rux=-165, ruy=12, pt=-55)),
        (ATTACK_HIT, dict(sp=20, ch=22, nk=8, hd=-14, ua=-105, fa=-8, hz=-0.10, hy=-0.16, th=-30, sh=40, ear=25,
                          rux=-84, ruy=6, pt=118)),
        (18, dict(sp=13, ch=14, nk=6, hd=-12, ua=-98, fa=-6, hz=-0.08, hy=-0.04, th=-24, sh=34, ear=18,
                  rux=-66, ruy=12, pt=96)),
        (24, dict(sp=0, ch=0, nk=0, hd=0, ua=0, fa=-4, hz=0, hy=0, th=0, sh=0, ear=0, rux=-10, ruy=30, pt=6)),
    ]
    v = _keyed(keys, f, eases={1: "in"})  # la puñalada acelera hasta el golpe
    P.loc("hips", z=v["hz"], y=v["hy"])   # se abalanza un poco (vuelve al sitio al final)
    P.rot("spine", x=D(v["sp"]))
    P.rot("chest", x=D(v["ch"]))
    P.rot("neck", x=D(v["nk"]))
    P.rot("head", x=D(v["hd"]), y=D(12) * (v["sp"] / 16))
    P.rot("upperarm.L", x=D(v["ua"]), y=D(abs(v["ua"]) * 0.12))
    P.rot("forearm.L", x=D(v["fa"]))
    for nm in ("L", "R"):
        P.rot(f"ear.{nm}", x=D(v["ear"]))
    # zancada: pierna izq. adelante, dcha. atrás
    P.rot("thigh.L", x=D(v["th"]))
    P.rot("shin.L", x=D(v["sh"]))
    P.rot("thigh.R", x=D(-v["th"] * 0.6))
    P.rot("shin.R", x=D(v["sh"] * 0.4))
    knife_arm(P, ux=v["rux"], uy=v["ruy"], pitch=v["pt"])


def pose_stun(P, f, n):
    """Herido en el suelo: de rodillas sentado sobre los talones, encogido hacia delante, cabeza gacha,
    temblor leve; el cuchillo sigue en la mano, caído con la punta hacia el suelo."""
    p = f / n
    tau = 2 * math.pi
    breath = math.sin(tau * p)                     # respiración entrecortada (1 ciclo)
    shiver = math.sin(tau * p * 9) * 0.6 + math.sin(tau * p * 13 + 1.3) * 0.4   # temblor (frecuencias enteras)
    P.loc("hips", z=0.165 - BONES["hips"][0][2] + 0.008 * breath, y=0.12)
    hip = 5.0
    P.rot("hips", x=D(hip))
    for s, nm in ((1, "L"), (-1, "R")):
        P.rot(f"thigh.{nm}", x=D(-80 - hip), y=D(-s * 5))    # muslos casi horizontales hacia delante
        P.rot(f"shin.{nm}", x=D(170))                        # espinillas plegadas hacia atrás, en el suelo
    P.rot("spine", x=D(STUN_SPINE + 2 * breath), y=D(-6) + D(0.6) * shiver)
    P.rot("chest", x=D(STUN_CHEST + 3 * breath), y=D(-4), z=D(6))
    # cabeza caída hacia delante y ladeada (se le ve la cara desde la cámara del juego)
    P.rot("neck", x=D(STUN_NECK), y=D(-10) + D(1.0) * shiver)
    P.rot("head", x=D(STUN_HEAD + 1.5 * math.sin(tau * p + 0.8)), y=D(-STUN_HEAD_SIDE) + D(1.5) * shiver,
          z=D(-8))
    # orejas flojas, caídas a los lados
    P.rot("ear.L", x=D(12 + 3 * breath), y=D(-78 + 2 * breath))
    P.rot("ear.R", x=D(8 + 3 * breath), y=D(66 - 2 * breath))
    lean = hip + STUN_SPINE + STUN_CHEST           # inclinación del pecho respecto al mundo
    # brazo izquierdo flojo, la mano apoyada delante de la rodilla
    P.rot("upperarm.L", x=D(-lean - 18 + 2 * breath), y=D(-6))
    P.rot("forearm.L", x=D(-38) + D(1.2) * shiver)
    # brazo derecho caído; el cuchillo cuelga de la mano con la punta hacia el suelo
    knife_arm(P, ux=-lean - STUN_RARM + 1.5 * breath, uy=12, pitch=STUN_KNIFE + 1.2 * shiver, side=-10)


STUN_SPINE, STUN_CHEST, STUN_NECK, STUN_HEAD, STUN_HEAD_SIDE = 14, 17, 6, 15, 18
STUN_RARM, STUN_KNIFE = 30, 116


def build_actions(rig):
    P = Poser(rig)
    rig.animation_data_create()
    clips = [("idle", 90, lambda f, n: pose_idle(P, f, n)),
             ("walk", 30, lambda f, n: pose_gait(P, f, n, run=False)),   # zancada 0,7 m -> 1,4 m/s
             ("run", 16, lambda f, n: pose_gait(P, f, n, run=True)),     # ciclo 2,67 m en 0,53 s -> 5 m/s
             ("attack", 24, lambda f, n: pose_attack(P, f, n)),          # 0,8 s, golpe en el 15
             ("stun", 60, lambda f, n: pose_stun(P, f, n))]              # 2 s, cíclica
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
        st = tr.strips.new(act.name, 0, act)
        tr.mute = True
    rig.animation_data.action = acts[0]
    P.reset()
    return acts


def iter_fcurves(act):
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield from cb.fcurves


# ================================================================ cuchillo
def attach_knife(ob, mat, im):
    """Une el cuchillo (build_cuchillo.py, escala KNIFE_SCALE) a la malla del conejo, empuñado en el extremo
    del antebrazo derecho en reposo, con peso 1 en forearm.R. Mango y guarda usan M_conejo (negro del atlas);
    la hoja, M_cuchillo (metálica, misma imagen)."""
    kme = kn.make_knife_mesh("cuchillo_conejo", KNIFE_SCALE, KNIFE_UV)
    m = Matrix((KNIFE_E0, KNIFE_K0.cross(KNIFE_E0), KNIFE_K0)).transposed().to_4x4()
    m.translation = KNIFE_GRIP
    kme.transform(m)
    kme.materials.append(mat)
    kme.materials.append(kn.blade_material(im))
    kob = bpy.data.objects.new("cuchillo_conejo", kme)
    bpy.context.scene.collection.objects.link(kob)
    vg = kob.vertex_groups.new(name="forearm.R")
    vg.add(list(range(len(kme.vertices))), 1.0, "REPLACE")
    with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob, kob],
                                   selected_editable_objects=[ob, kob]):
        bpy.ops.object.join()
    return ob


# ================================================================ main
def main():
    opt = args()
    seed = int(opt["seed"])
    rng = random.Random(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0  # sin .blend1
    sc = bpy.context.scene
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", 1.0
    sc.render.fps = FPS

    b = build_geometry(rng)
    me = b.mesh()
    b.bm.free()
    assign_uvs(b, me, rng)
    me.attributes.remove(me.attributes["part"])
    ob = bpy.data.objects.new("conejo", me)
    sc.collection.objects.link(ob)
    for g in BONES:
        ob.vertex_groups.new(name=g)
    im = make_texture(seed)
    mat = make_material(im)
    me.materials.append(mat)
    attach_knife(ob, mat, im)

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
                            materials=[m.name for m in me.materials],
                            actions=[(a.name, a.frame_range[:]) for a in acts],
                            dims=tuple(round(d, 3) for d in ob.dimensions), blend=opt["blend"]))


if __name__ == "__main__":
    main()
