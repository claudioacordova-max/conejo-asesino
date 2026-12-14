"""Construye el enemigo "oso" desde cero: malla de cartón/papel facetada con parches
despegados en el torso, textura procedural (papel muy manchado y arrugado + cara pintada),
esqueleto de 16 huesos (misma familia que el conejo) y 5 acciones con personalidad pesada.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_oso.py -- \
      [--blend art-source/oso/oso.blend] [--glb public/models/oso.glb] [--seed 19]

Convenciones: metros, origen entre los pies (suelo z=0), frente hacia -Y (=> +Z en glTF).
Una malla "oso" con piel sobre la armadura "oso_rig"; un material M_oso con T_oso.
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
PX_PER_M = 280.0

# ---------------------------------------------------------------- proporciones (m)
# Alto total: 2,40 m hasta la punta de las orejas redondas (más corpulento que el conejo).
HEAD_W, HEAD_D, HEAD_B, HEAD_T = 0.78, 0.28, 1.60, 2.21   # cabeza ancha de caja
HEAD_SIDE_Z = HEAD_B + 0.15                                # inicio del chaflán 45° inferior
HEAD_BOT_W = 0.46                                          # base ancha achatada
EAR_R, EAR_D, EAR_X, EAR_B, EAR_C = 0.125, 0.055, 0.265, 2.16, 2.275  # tope en 2,40 m
EAR_T = EAR_C + EAR_R
NECK = dict(x=(-0.11, 0.11), y=(-0.095, 0.095), z=(1.44, 1.65))
TORSO_W, TORSO_D = 0.52, 0.29
TORSO_Z = (0.85, 1.48)
LEG_X, THIGH_Z, SHIN_Z = 0.130, (0.43, 0.90), (0.0, 0.46)
ARM_X, UPPER_Z, FORE_Z = 0.355, (1.13, 1.48), (0.83, 1.15)

# Atlas UV (u0, v0, u1, v1)
UV_FACE = (0.00, 0.58, 0.52, 1.00)
UV_EAR = (0.53, 0.73, 0.76, 1.00)
UV_TORSO_FRONT = (0.77, 0.58, 1.00, 1.00)
UV_PAPER = (0.00, 0.00, 1.00, 0.56)

BONES = {  # nombre: (cabeza, cola, padre) - mismos 16 huesos que el conejo
    "root": ((0, 0, 0), (0, 0, 0.25), None),
    "hips": ((0, 0, 0.88), (0, 0, 1.05), "root"),
    "spine": ((0, 0, 1.05), (0, 0, 1.28), "hips"),
    "chest": ((0, 0, 1.28), (0, 0, 1.48), "spine"),
    "neck": ((0, 0, 1.48), (0, 0, 1.65), "chest"),
    "head": ((0, 0, 1.65), (0, 0, 2.15), "neck"),
    "ear.L": ((EAR_X, 0, 2.20), (EAR_X, 0, EAR_T), "head"),
    "ear.R": ((-EAR_X, 0, 2.20), (-EAR_X, 0, EAR_T), "head"),
    "upperarm.L": ((ARM_X, 0, 1.46), (ARM_X, 0, 1.14), "chest"),
    "forearm.L": ((ARM_X, 0, 1.14), (ARM_X, 0, 0.84), "upperarm.L"),
    "upperarm.R": ((-ARM_X, 0, 1.46), (-ARM_X, 0, 1.14), "chest"),
    "forearm.R": ((-ARM_X, 0, 1.14), (-ARM_X, 0, 0.84), "upperarm.R"),
    "thigh.L": ((LEG_X, 0, 0.88), (LEG_X, 0, 0.44), "hips"),
    "shin.L": ((LEG_X, 0, 0.44), (LEG_X, 0, 0.02), "thigh.L"),
    "thigh.R": ((-LEG_X, 0, 0.88), (-LEG_X, 0, 0.44), "hips"),
    "shin.R": ((-LEG_X, 0, 0.44), (-LEG_X, 0, 0.02), "thigh.R"),
}
LEG_LEN = 0.44  # cadera->rodilla y rodilla->suelo


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    game = os.path.abspath(os.path.join(here, "..", ".."))
    opt = {"blend": os.path.join(here, "oso.blend"),
           "glb": os.path.join(game, "public", "models", "oso.glb"), "seed": "19"}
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
        """Caja de cartón arrugado. taper=(dx_top, dx_bot): ensancha arriba/abajo en X."""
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
            (-hw, HEAD_T),
            (hw, HEAD_T),
            (hw, HEAD_SIDE_Z),
            (HEAD_BOT_W / 2, HEAD_B),
            (-HEAD_BOT_W / 2, HEAD_B),
            (-hw, HEAD_SIDE_Z),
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
        return self._finish(verts, faces, "head", lambda co: "head", 1, 0.004, 0.0055)

    def ear(self, side, nm):
        """Disco redondo plano facetado (oreja de oso), ligeramente inclinado hacia afuera."""
        cx = side * EAR_X
        tilt = side * math.radians(-5.0)  # ligero abanico hacia afuera
        ct, st = math.cos(tilt), math.sin(tilt)

        def rot_pt(lx, lz):
            rx = lx * ct - (lz - EAR_C) * st
            rz = lx * st + (lz - EAR_C) * ct + EAR_C
            return cx + rx, rz

        segs = 10
        outline = [rot_pt(-EAR_R, EAR_B), rot_pt(EAR_R, EAR_B)]
        for i in range(segs + 1):
            ang = math.pi * i / segs  # 0 (dcha) -> pi (izq) por arriba
            lx = EAR_R * math.cos(ang)
            lz = EAR_C + EAR_R * math.sin(ang)
            outline.append(rot_pt(lx, lz))

        front = [self.bm.verts.new((x, -EAR_D / 2, z)) for x, z in outline]
        back = [self.bm.verts.new((x, EAR_D / 2, z)) for x, z in outline]
        faces = [self.bm.faces.new(list(reversed(front))), self.bm.faces.new(back)]
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new([front[i], front[j], back[j], back[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        poked = bmesh.ops.poke(self.bm, faces=faces[:2])
        faces = set(faces[2:]) | set(poked["faces"])
        verts = {v for f in faces for v in f.verts}
        return self._finish(verts, faces, f"ear.{nm}", lambda co, b=f"ear.{nm}": b, 0, 0.003, 0.004)

    def patch(self, name, poly_xz, y_base, peel_fn, thickness, bone, jitter=0.003):
        """Parche fino de papel despegado (con grosor real para verse por ambos lados)."""
        front = []
        back = []
        for x, z in poly_xz:
            dy = peel_fn(x, z)  # desplazamiento hacia adelante (-Y) donde se despega
            front.append(self.bm.verts.new((x, y_base - dy - thickness, z)))
            back.append(self.bm.verts.new((x, y_base - dy, z)))
        faces = [self.bm.faces.new(list(reversed(front))), self.bm.faces.new(back)]
        n = len(poly_xz)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new([front[i], front[j], back[j], back[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        poked = bmesh.ops.poke(self.bm, faces=faces[:2])
        faces = set(faces[2:]) | set(poked["faces"])
        verts = {v for f in faces for v in f.verts}
        return self._finish(verts, faces, name, lambda co, b=bone: b, 0, jitter, 0.002)

    def mesh(self):
        me = bpy.data.meshes.new("oso")
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        return me


def build_geometry(rng):
    b = Builder(rng)
    b.head()
    for s, nm in ((1, "L"), (-1, "R")):
        b.ear(s, nm)
    b.box("neck", NECK["x"], NECK["y"], NECK["z"], "neck", cuts=1, jitter=0.005, normal_jitter=0.005)
    b.box("torso", (-TORSO_W / 2, TORSO_W / 2), (-TORSO_D / 2, TORSO_D / 2), TORSO_Z,
          lambda co: "hips" if co.z < 1.04 else "spine" if co.z < 1.28 else "chest",
          cuts=2, jitter=0.008, taper=(0.0, 0.03), normal_jitter=0.013)

    # Parches de papel despegados en el frente del torso (cada uno rígido a su hueso)
    fy = -TORSO_D / 2 - 0.002
    # 1) Gran parche rasgado central/inferior (spine), esquina inferior izq. levantada como en la referencia
    b.patch(
        "patch_belly",
        [(-0.18, 1.27), (0.06, 1.26), (0.19, 1.21), (0.16, 1.07),
         (0.03, 1.03), (-0.10, 1.04), (-0.21, 1.13)],
        fy,
        lambda x, z: 0.002 + 0.022 * max(0.0, (1.17 - z) / 0.14) * max(0.0, (0.08 - x) / 0.28),
        thickness=0.0028,
        bone="spine",
        jitter=0.002,
    )
    # 2) Parche superior rasgado en el pecho derecho (chest), esquina inferior exterior levantada
    b.patch(
        "patch_chest",
        [(-0.23, 1.45), (-0.06, 1.46), (-0.03, 1.33), (-0.16, 1.29), (-0.24, 1.35)],
        fy,
        lambda x, z: 0.002 + 0.016 * max(0.0, (1.39 - z) / 0.10) * max(0.0, (-x - 0.06) / 0.18),
        thickness=0.0028,
        bone="chest",
        jitter=0.002,
    )
    # 3) Parche inferior en el borde de la cadera (hips), esquina doblada hacia fuera
    b.patch(
        "patch_hip",
        [(0.02, 1.02), (0.20, 1.01), (0.23, 0.90), (0.12, 0.87), (-0.02, 0.91)],
        fy,
        lambda x, z: 0.002 + 0.018 * max(0.0, (0.97 - z) / 0.10) * max(0.0, (x - 0.03) / 0.20),
        thickness=0.0028,
        bone="hips",
        jitter=0.002,
    )

    for s, nm in ((1, "L"), (-1, "R")):
        ax = s * ARM_X
        b.box(f"upperarm.{nm}", (ax - 0.088, ax + 0.088), (-0.095, 0.095), UPPER_Z, f"upperarm.{nm}",
              cuts=1, jitter=0.006, normal_jitter=0.008)
        b.box(f"forearm.{nm}", (ax - 0.084, ax + 0.084), (-0.090, 0.090), FORE_Z, f"forearm.{nm}",
              cuts=1, jitter=0.006, taper=(0.0, 0.04), normal_jitter=0.008)
        lx = s * LEG_X
        b.box(f"thigh.{nm}", (lx - 0.082, lx + 0.082), (-0.090, 0.090), THIGH_Z, f"thigh.{nm}",
              cuts=2, jitter=0.006, normal_jitter=0.008)
        b.box(f"shin.{nm}", (lx - 0.078, lx + 0.078), (-0.092, 0.086), SHIN_Z, f"shin.{nm}",
              cuts=2, jitter=0.006, normal_jitter=0.008)

    # pies planos en el suelo, sin hundirse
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
            side = 1 if pname.endswith("L") else -1
            ex = side * EAR_X
            tilt = side * math.radians(5.0)  # desrotar al plano de la oreja
            ct, st = math.cos(tilt), math.sin(tilt)
            for li, c in zip(poly.loop_indices, co):
                dx, dz = c.x - ex, c.z - EAR_C
                lx = dx * ct - dz * st
                lz = dx * st + dz * ct + EAR_C
                uv.data[li].uv = ear_uv(lx, lz)
            continue
        if pname == "torso" and n.y < -0.6:
            for li, c in zip(poly.loop_indices, co):
                uv.data[li].uv = torso_uv(c.x, c.z)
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
    fx = (x + HEAD_W / 2 + 0.025) / (HEAD_W + 0.05)
    fz = (z - HEAD_B + 0.025) / (HEAD_T - HEAD_B + 0.05)
    return (u0 + fx * (u1 - u0), v0 + fz * (v1 - v0))


def ear_uv(lx, lz):
    u0, v0, u1, v1 = UV_EAR
    fx = (lx + EAR_R + 0.015) / (2 * EAR_R + 0.03)
    fz = (lz - EAR_B + 0.015) / (EAR_T - EAR_B + 0.03)
    return (u0 + fx * (u1 - u0), v0 + fz * (v1 - v0))


def torso_uv(x, z):
    u0, v0, u1, v1 = UV_TORSO_FRONT
    fx = (x + TORSO_W / 2 + 0.02) / (TORSO_W + 0.04)
    fz = (z - TORSO_Z[0] + 0.02) / (TORSO_Z[1] - TORSO_Z[0] + 0.04)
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

    # Papel/cartón base: misma familia que el conejo, algo más beige sucio y manchado
    n = sum(_noise(rng, N, c) * w for c, w in ((4, 0.48), (12, 0.30), (40, 0.16), (128, 0.10)))
    n = (n - n.min()) / (n.max() - n.min())
    base = np.array([0.71, 0.66, 0.56])  # blanco hueso / beige sucio más envejecido
    lum = 0.74 + 0.32 * n + rng.normal(0, 0.028, (N, N))
    img = base[None, None, :] * lum[..., None]

    # Pliegues y dobleces densos de cartón arrugado
    for _ in range(340):
        x0, y0 = rng.uniform(0, N, 2)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(22, 180)
        x1, y1 = x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln
        lo_x, hi_x = int(max(0, min(x0, x1) - 6)), int(min(N, max(x0, x1) + 6))
        lo_y, hi_y = int(max(0, min(y0, y1) - 6)), int(min(N, max(y0, y1) + 6))
        if hi_x <= lo_x or hi_y <= lo_y:
            continue
        d = _seg_dist(xx[lo_y:hi_y, lo_x:hi_x], yy[lo_y:hi_y, lo_x:hi_x], x0, y0, x1, y1)
        dark = np.exp(-(d / 1.0) ** 2) * rng.uniform(0.14, 0.34)
        lite = np.exp(-((d - 1.9) / 1.2) ** 2) * rng.uniform(0.03, 0.09)
        img[lo_y:hi_y, lo_x:hi_x] *= (1 - dark + lite)[..., None]

    # Manchas de humedad/suciedad marrón y gris (más intensas que en el conejo)
    stain = np.zeros((N, N), np.float32)
    for _ in range(115):
        cx, cy = rng.uniform(0, N, 2)
        r = rng.uniform(10, 72)
        stain += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * rng.uniform(0.10, 0.36)
    stain *= 0.55 + 0.9 * _noise(rng, N, 28)
    stain = np.clip(stain, 0, 0.78)
    dirt = np.array([0.34, 0.25, 0.16])
    img = img * (1 - stain[..., None] * 0.52) + dirt * stain[..., None] * 0.30

    # Salpicaduras pequeñas oscuras (deterioro)
    speck = np.clip((_noise(rng, N, 96) - 0.72) * 3.5, 0, 1) * 0.32
    img *= (1 - speck[..., None])

    def region(r):
        u0, v0, u1, v1 = r
        return int(u0 * N), int(v0 * N), int(u1 * N), int(v1 * N)

    ink = np.array([0.035, 0.03, 0.025])
    grime = np.array([0.20, 0.15, 0.10])

    def paint(mask, color=ink, strength=1.0, sl=None):
        m = np.clip(mask, 0, 1)[..., None] * strength
        img[sl] = img[sl] * (1 - m) + color * m

    wob = _noise(rng, N, 64) - 0.5  # temblor de trazo a mano

    # ---- CARA (coordenadas de la cabeza en metros) ----
    x0p, y0p, x1p, y1p = region(UV_FACE)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    hx = fu * (HEAD_W + 0.05) - HEAD_W / 2 - 0.025
    hz = fv * (HEAD_T - HEAD_B + 0.05) + HEAD_B - 0.025
    w = wob[sl] * 0.007
    H = HEAD_T - HEAD_B
    hw = HEAD_W / 2

    def stroke(pts, th, gx=None, gz=None, gw=None):
        px = hx if gx is None else gx
        pz = hz if gz is None else gz
        pw = w if gw is None else gw
        d = np.full(px.shape, 9.0, np.float32)
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            d = np.minimum(d, _seg_dist(px, pz, ax, az, bx, bz))
        return np.clip((th - (d + pw * 0.5)) / 0.0025 + 0.5, 0, 1)

    # Sombra/mugre en bordes y chaflanes de la cabeza + manchas de humedad en mejillas
    chamf_l = (hx + hw + (hz - HEAD_SIDE_Z)) / math.sqrt(2)
    chamf_r = (hw - hx + (hz - HEAD_SIDE_Z)) / math.sqrt(2)
    edge = np.minimum.reduce([hx + hw, hw - hx, HEAD_T - hz, hz - HEAD_B, chamf_l, chamf_r])
    paint(np.exp(-np.clip(edge, 0, None) / 0.038) * 0.58, color=grime, sl=sl)
    # Manchas oscuras en las mejillas/lados como en la referencia
    for cx, cz, rx, rz, st in [(-0.30, 1.90, 0.08, 0.12, 0.42), (0.31, 1.92, 0.08, 0.11, 0.45),
                               (0.0, 2.13, 0.16, 0.05, 0.25)]:
        blob = np.exp(-(((hx - cx) / rx) ** 2 + ((hz - cz) / rz) ** 2))
        paint(blob * (0.6 + 0.8 * _noise(rng, y1p - y0p, 16)[:, :x1p - x0p]) if False else blob,
              color=np.array([0.24, 0.17, 0.11]), strength=st, sl=sl)

    # Contorno a lápiz/carbón del perímetro de la caja (chaflanes incluidos)
    paint(stroke([(-hw, HEAD_T), (-hw, HEAD_SIDE_Z), (-HEAD_BOT_W / 2, HEAD_B),
                  (HEAD_BOT_W / 2, HEAD_B), (hw, HEAD_SIDE_Z), (hw, HEAD_T)], 0.0055),
          strength=0.55, sl=sl)

    # OJOS: dos círculos grandes somnolientos, medio cerrados con párpado caído
    ez = HEAD_B + 0.57 * H
    er = 0.094
    for s in (-1, 1):
        ecx = s * 0.158
        dx = hx - ecx
        dz = hz - ez
        r = np.hypot(dx, dz) + w * 0.8
        # Halo de sombra alrededor del ojo para sensación de profundidad/volumen
        halo = np.exp(-((np.clip(r - er, 0, None)) / 0.022) ** 2) * (r >= er - 0.005)
        paint(halo * 0.45, color=grime, sl=sl)
        # Curva del párpado caído (pesado, algo más cerrado, cae ligeramente hacia el exterior)
        lid_z = ez - 0.003 - 0.07 * (dx * s) - 0.008 * np.cos((dx / er) * (math.pi * 0.5))
        in_circle = r < er
        below_lid = hz < lid_z
        # Párpado superior: tono cartón ligeramente sombreado
        upper_lid = (in_circle & (~below_lid)).astype(np.float32)
        paint(upper_lid * 0.25, color=np.array([0.46, 0.40, 0.32]), sl=sl)
        # Mitad inferior del ojo: sombreada y somnolienta, más oscura justo bajo el párpado
        lower_eye = (in_circle & below_lid).astype(np.float32)
        under_lid_shadow = np.exp(-np.clip(lid_z - hz, 0, None) / 0.030)
        paint(lower_eye * (0.55 + 0.40 * under_lid_shadow), color=np.array([0.09, 0.08, 0.07]), sl=sl)
        # Pupila/iris somnoliento semi-oculto bajo el párpado
        pr = np.hypot(dx * 0.9, (hz - (ez - 0.025)) * 1.15) + w * 0.4
        pupil = (in_circle & below_lid & (pr < 0.050)).astype(np.float32)
        paint(pupil * 0.94, color=ink, sl=sl)
        # Línea gruesa del párpado caído
        lid_d = np.abs(hz - lid_z + w * 0.4)
        lid_line = (in_circle & (lid_d < 0.012)).astype(np.float32)
        paint(lid_line * 0.97, color=ink, sl=sl)
        # Contorno circular a mano del ojo
        ring = np.clip((0.009 - np.abs(r - er)) / 0.0025 + 0.5, 0, 1)
        paint(ring * 0.96, color=ink, sl=sl)

    # BOCA: rectángulo ancho oscuro con fila de dientes puntiagudos en zigzag
    mz, mw, mh = HEAD_B + 0.215 * H, 0.34, 0.118
    l, r_, b_, t_ = -mw / 2, mw / 2, mz - mh / 2, mz + mh / 2
    inside = (hx > l + w * 0.3) & (hx < r_ + w * 0.3) & (hz > b_ + w * 0.3) & (hz < t_ + w * 0.3)
    # Interior oscuro de la boca
    paint(inside.astype(np.float32) * 0.92, color=np.array([0.05, 0.045, 0.04]), sl=sl)
    # 4 dientes triangulares en zigzag colgando desde arriba (como en oso.webp)
    teeth = 4
    ph = ((hx - l) / (mw / teeth)) % 1.0
    tooth_edge = b_ + 0.012 + np.abs(ph - 0.5) * 2.0 * (mh - 0.016)
    tooth_fill = (inside & (hz > tooth_edge + 0.003)).astype(np.float32)
    paint(tooth_fill * 0.86, color=np.array([0.46, 0.41, 0.34]), sl=sl)
    # Trazo negro del zigzag y marco exterior
    zig = [(l + i * mw / (teeth * 2), t_ if i % 2 == 0 else b_ + 0.010) for i in range(teeth * 2 + 1)]
    paint(stroke(zig, 0.008), sl=sl)
    paint(stroke([(l, b_), (l, t_), (r_, t_), (r_, b_), (l, b_)], 0.0085), sl=sl)

    # ---- OREJAS: disco redondo con arco interior dibujado ----
    x0p, y0p, x1p, y1p = region(UV_EAR)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    ex = fu * (2 * EAR_R + 0.03) - EAR_R - 0.015
    ez_ = fv * (EAR_T - EAR_B + 0.03) + EAR_B - 0.015
    ew = wob[sl] * 0.004
    er_dist = np.hypot(ex, np.maximum(0.0, ez_ - EAR_C)) + ew * 0.6
    # Suciedad en el borde exterior redondo
    rim = np.exp(-np.clip(EAR_R - er_dist, 0, None) / 0.016)
    paint(rim * 0.48, color=grime, sl=sl)
    # Arco interior oscuro (semicírculo + base recta sobre la cabeza)
    ir = EAR_R * 0.54
    ib = HEAD_T - 0.005
    in_arch = (er_dist < ir) & (ez_ > ib)
    paint(in_arch.astype(np.float32) * 0.58, color=np.array([0.14, 0.11, 0.09]), sl=sl)
    arch_pts = []
    for i in range(17):
        ang = math.pi * i / 16
        arch_pts.append((ir * math.cos(ang), EAR_C + ir * math.sin(ang)))
    arch_pts = [(ir, ib)] + arch_pts + [(-ir, ib), (ir, ib)]
    paint(stroke(arch_pts, 0.0075, gx=ex, gz=ez_, gw=ew), sl=sl)

    # ---- TORSO FRONTAL: desgaste, bordes oscuros, manchas y marcas sutiles ----
    x0p, y0p, x1p, y1p = region(UV_TORSO_FRONT)
    sl = (slice(y0p, y1p), slice(x0p, x1p))
    fu = (xx[sl] - x0p) / (x1p - x0p)
    fv = (yy[sl] - y0p) / (y1p - y0p)
    tx = fu * (TORSO_W + 0.04) - TORSO_W / 2 - 0.02
    tz = fv * (TORSO_Z[1] - TORSO_Z[0] + 0.04) + TORSO_Z[0] - 0.02
    tw = TORSO_W / 2
    t_edge = np.minimum.reduce([tx + tw, tw - tx, TORSO_Z[1] - tz, tz - TORSO_Z[0]])
    paint(np.exp(-np.clip(t_edge, 0, None) / 0.032) * 0.52, color=grime, sl=sl)
    # Sombra/mugre acumulada en la zona inferior del torso y detrás de los parches
    lower_grime = np.exp(-np.clip(tz - TORSO_Z[0], 0, None) / 0.22) * 0.30
    paint(lower_grime, color=np.array([0.22, 0.17, 0.12]), sl=sl)
    # Grietas/rasgaduras dibujadas en el cartón del torso
    twob = wob[sl] * 0.005
    paint(stroke([(-0.20, 1.32), (-0.06, 1.24), (0.08, 1.28), (0.21, 1.18)], 0.0035,
                 gx=tx, gz=tz, gw=twob), color=grime, strength=0.65, sl=sl)
    paint(stroke([(-0.18, 1.04), (-0.02, 0.99), (0.14, 1.03)], 0.0035,
                 gx=tx, gz=tz, gw=twob), color=grime, strength=0.60, sl=sl)

    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((N, N, 1))], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_oso", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_oso")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.93
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


# ================================================================ esqueleto
def build_rig():
    arm = bpy.data.armatures.new("oso_rig")
    ob = bpy.data.objects.new("oso_rig", arm)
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


def smooth_pos(x, eps=0.06):
    """Aproximación C-infinita de max(0, x) para evitar quiebres de velocidad en el bucle."""
    return 0.5 * (x + math.sqrt(x * x + eps * eps))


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
        """Rotación en ejes del armazón (X: + inclina hacia delante (-Y) un hueso que sube;
        Y: alabeo lateral; Z: giro) convertida al espacio local del hueso."""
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


def pose_idle(P, f, n):
    """Pesado y somnoliento: balanceo lento de lado a lado y cabeceo de sueño."""
    p = f / n
    tau = 2 * math.pi
    sway = math.sin(tau * p)
    # Cabeceo lento con sueño: parte casi erguido en f=0, cae despacio hacia delante y se recupera
    nod = -math.cos(tau * p * 2) - 0.28 * math.sin(tau * p * 4)

    P.loc("hips", x=0.028 * sway, z=-0.008 + 0.008 * math.cos(tau * p * 2))
    P.rot("hips", y=D(3.0) * sway, z=D(1.8) * math.sin(tau * p))
    P.rot("spine", x=D(2.0) + D(1.8) * (1.0 - math.cos(tau * p * 2)) * 0.5, y=D(2.6) * sway)
    P.rot("chest", x=D(2.5) + D(2.2) * (1.0 - math.cos(tau * p * 2 - 0.3)) * 0.5, y=D(3.0) * math.sin(tau * p - 0.3))
    # Cuello y cabeza pesada cabeceando con sueño
    P.rot("neck", x=D(4.0) + D(4.0) * nod, y=D(4.0) * math.sin(tau * p - 0.4))
    P.rot("head", x=D(5.5) + D(7.5) * nod, y=D(10.0) * math.sin(tau * p - 0.5),
          z=D(3.5) * math.sin(tau * p))
    # Orejas redondas con ligero retraso por inercia
    P.rot("ear.L", x=D(3.5) * math.sin(tau * p * 2 - 0.8), y=D(2.5) * math.sin(tau * p - 0.8))
    P.rot("ear.R", x=D(3.5) * math.sin(tau * p * 2 - 0.9), y=D(2.5) * math.sin(tau * p - 0.8))
    # Brazos pesados colgando con ligero péndulo retardado
    for s, nm in ((1, "L"), (-1, "R")):
        P.rot(f"upperarm.{nm}", x=D(-2.0) + D(3.0) * math.sin(tau * p * 2 - 0.6 + s * 0.2),
              y=-s * (D(3.0) + D(2.2) * sway * s))
        P.rot(f"forearm.{nm}", x=D(-6.0) + D(2.5) * math.sin(tau * p * 2 - 1.0))
        P.rot(f"thigh.{nm}", x=D(-2.0), y=-s * D(1.0))
        P.rot(f"shin.{nm}", x=D(4.0))


def pose_walk(P, f, n):
    """Arrastrado y pesado (~1,4 m/s en 36 frames = 1,2 s): zancada lenta, balanceo ancho, pies bajos."""
    p = f / n
    tau = 2 * math.pi
    A = D(22)   # amplitud moderada, paso arrastrado
    K = D(24)   # poca elevación de rodilla (pies pesados que casi arrastran)
    drops = []
    for s, nm, ph in ((1, "L", 0.0), (-1, "R", 0.5)):
        q = p + ph
        # Onda suave asimétrica: empuje pesado y arrastre lento
        a = A * (math.sin(tau * q) + 0.14 * math.sin(2 * tau * q - 0.4))
        swing = smooth_pos(math.cos(tau * q), eps=0.18)
        k = D(6) + K * (swing ** 1.6)
        P.rot(f"thigh.{nm}", x=-a - D(4), y=-s * D(2.5))
        P.rot(f"shin.{nm}", x=k)
        drops.append(leg_drop(a + D(4), k))
        # Brazos gruesos y pesados con retraso respecto al paso
        arm = -a * 0.65
        P.rot(f"upperarm.{nm}", x=arm - D(5), y=-s * D(5.5))
        P.rot(f"forearm.{nm}", x=D(-12) - D(5) * math.sin(tau * q - 0.5))

    # Caderas: peso contundente al apoyar cada pie + balanceo lateral de oso
    bounce = max(drops) - 2 * LEG_LEN - 0.015 * (1.0 - math.cos(2 * tau * p))
    sway = math.sin(tau * p)
    P.loc("hips", x=0.042 * sway, z=bounce)
    P.rot("hips", y=D(6.5) * sway, z=D(7.0) * math.sin(tau * p))
    P.rot("spine", x=D(6.5) + D(2.0) * math.cos(2 * tau * p), y=D(-3.5) * sway, z=D(-5.0) * sway)
    P.rot("chest", x=D(5.5) + D(2.5) * math.cos(2 * tau * p - 0.4), y=D(-4.0) * sway, z=D(-5.5) * sway)
    # Cabeza pesada cabeceando y ladeándose a cada pisotón
    P.rot("neck", x=D(5.0) + D(3.0) * math.cos(2 * tau * p - 0.7), y=D(5.0) * math.sin(tau * p - 0.4))
    P.rot("head", x=D(6.0) + D(5.0) * math.cos(2 * tau * p - 1.0), y=D(9.5) * math.sin(tau * p - 0.6))
    P.rot("ear.L", x=D(5.0) * math.cos(2 * tau * p - 1.3))
    P.rot("ear.R", x=D(5.0) * math.cos(2 * tau * p - 1.5))


def pose_run(P, f, n):
    """Torpe y retumbante (~5 m/s en 20 frames = 0,67 s): carga pesada, pisotones y brazos abiertos."""
    p = f / n
    tau = 2 * math.pi
    A = D(36)   # zancada poderosa pero torpe
    K = D(62)   # rodilla marcada pero pesada
    drops = []
    for s, nm, ph in ((1, "L", 0.0), (-1, "R", 0.5)):
        q = p + ph
        a = A * (math.sin(tau * q) + 0.12 * math.sin(2 * tau * q - 0.3))
        swing = smooth_pos(math.cos(tau * q), eps=0.16)
        k = D(16) + K * (swing ** 1.3)
        P.rot(f"thigh.{nm}", x=-a - D(10), y=-s * D(4.5))
        P.rot(f"shin.{nm}", x=k)
        drops.append(leg_drop(a + D(10), k))
        # Brazos gruesos agitándose abiertos y pesados al cargar
        arm = -a * 1.15
        P.rot(f"upperarm.{nm}", x=arm - D(28),
              y=-s * (D(18) + D(6) * math.sin(2 * tau * q)),
              z=s * (D(10) + D(6) * math.sin(tau * q)))
        P.rot(f"forearm.{nm}", x=D(-46) + D(14) * math.sin(tau * q - 0.3))

    # Pisotón retumbante: hundimiento fuerte al impacto, sin salto ligero de conejo
    stomp = max(drops) - 2 * LEG_LEN - 0.025 * (0.5 + 0.5 * math.cos(2 * tau * p))
    sway = math.sin(tau * p)
    P.loc("hips", x=0.048 * sway, z=stomp)
    P.rot("hips", y=D(8.5) * sway, z=D(10.0) * sway)
    P.rot("spine", x=D(12.0) + D(3.5) * math.cos(2 * tau * p), y=D(-4.5) * sway, z=D(-8.5) * sway)
    P.rot("chest", x=D(13.0) + D(4.5) * math.cos(2 * tau * p - 0.3), y=D(-5.0) * sway, z=D(-9.0) * sway)
    # Cabeza grande mirando al jugador y rebotando con cada zancada pesada
    P.rot("neck", x=D(-12.0) + D(4.5) * math.sin(2 * tau * p), y=D(5.5) * math.sin(tau * p))
    P.rot("head", x=D(-10.0) + D(7.0) * math.sin(2 * tau * p - 0.4), y=D(11.5) * math.sin(tau * p - 0.3))
    P.rot("ear.L", x=D(10.0) + D(10.0) * math.sin(2 * tau * p - 0.8))
    P.rot("ear.R", x=D(10.0) + D(10.0) * math.sin(2 * tau * p - 1.0))


def pose_attack(P, f, n):
    """Abrazo aplastante / golpe con los dos brazos (24 frames = 0,8 s)."""
    # 0 reposo -> 7 abre brazos y echa torso atrás -> 13 embiste y cierra ambos brazos -> 17 aprieta -> 24 vuelve
    keys = [
        (0,  dict(sp=2,   ch=2.5, nk=0,   hd=-2,  uax=-2,  uay=-3,  uaz=0,   fax=-6,  faz=0,   hz=-0.01, thL=-2,  shL=4,  thR=-2, shR=4,  ear=0)),
        (7,  dict(sp=-10, ch=-12, nk=-6,  hd=-10, uax=-82, uay=-12, uaz=48,  fax=-30, faz=-14, hz=-0.04, thL=-12, shL=18, thR=10, shR=12, ear=-16)),
        (13, dict(sp=14,  ch=16,  nk=-4,  hd=-22, uax=-92, uay=18,  uaz=-14, fax=-42, faz=-24, hz=-0.10, thL=-28, shL=42, thR=18, shR=22, ear=22)),
        (17, dict(sp=16,  ch=18,  nk=-2,  hd=-20, uax=-88, uay=22,  uaz=-22, fax=-52, faz=-32, hz=-0.11, thL=-30, shL=44, thR=20, shR=24, ear=14)),
        (24, dict(sp=2,   ch=2.5, nk=0,   hd=-2,  uax=-2,  uay=-3,  uaz=0,   fax=-6,  faz=0,   hz=-0.01, thL=-2,  shL=4,  thR=-2, shR=4,  ear=0)),
    ]
    for (f0, a), (f1, b) in zip(keys[:-1], keys[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            t = t * t * (3 - 2 * t)
            v = {k: a[k] + (b[k] - a[k]) * t for k in a}
            break
    P.loc("hips", z=v["hz"])
    P.rot("hips", z=D(6) * (v["sp"] / 18.0))
    P.rot("spine", x=D(v["sp"]))
    P.rot("chest", x=D(v["ch"]))
    P.rot("neck", x=D(v["nk"]))
    P.rot("head", x=D(v["hd"]), y=D(10) * (v["sp"] / 18.0))
    for s, nm in ((1, "L"), (-1, "R")):
        asym = 1.0 if s > 0 else 0.94
        P.rot(f"upperarm.{nm}", x=D(v["uax"]) * asym, y=s * D(v["uay"]), z=s * D(v["uaz"]))
        P.rot(f"forearm.{nm}", x=D(v["fax"]), z=s * D(v["faz"]))
        P.rot(f"ear.{nm}", x=D(v["ear"]))
    P.rot("thigh.L", x=D(v["thL"]), y=D(-3))
    P.rot("shin.L", x=D(v["shL"]))
    P.rot("thigh.R", x=D(v["thR"]), y=D(3))
    P.rot("shin.R", x=D(v["shR"]))


def pose_stun(P, f, n):
    """Aturdido y herido en el suelo (60 frames = 2,0 s, cíclica): caído de rodillas
    sentado sobre talones, encogido (< 1,2 m), cabeza gacha y ladeada, brazos
    apretando el vientre/pecho heridos, respiración pesada y temblor leve."""
    p = f / n
    tau = 2 * math.pi
    breath = math.sin(tau * p)
    sag = -math.sin(tau * p - 0.35)
    sway = math.sin(tau * p + 0.55)
    head_lag = -math.sin(tau * p - 0.75)
    ear_lag = -math.sin(tau * p - 1.10)
    # Temblor leve y pesado (armónicos suaves k=5,6 modulados por la exhalación)
    env = 0.55 + 0.45 * math.sin(tau * p - 0.7)
    shiver1 = env * math.sin(5 * tau * p + 0.4)
    shiver2 = env * math.sin(6 * tau * p - 0.5)

    # Caderas bajas sobre talones (z≈0,275 m) y desplazadas atrás para centrar el cuerpo en y≈0
    P.loc("hips", x=-0.015 + 0.012 * sway, y=0.22 + 0.005 * sag, z=-0.605 + 0.006 * breath)
    P.rot("hips", x=D(15.0) + D(0.7) * sag, y=D(3.0) + D(1.4) * sway, z=D(-4.0) + D(1.2) * sway)

    # Piernas arrodilladas: rodillas abiertas apoyadas en z≈0, espinillas plegadas a ras del suelo
    P.rot("thigh.L", x=D(-85.0) - D(0.8) * breath, y=D(-18.0) - D(0.8) * sway, z=D(8.0))
    P.rot("shin.L", x=D(161.0) + D(0.8) * breath, y=D(6.0))
    P.rot("thigh.R", x=D(-81.0) - D(0.8) * breath, y=D(16.0) - D(0.8) * sway, z=D(-7.0))
    P.rot("shin.R", x=D(159.0) + D(0.8) * breath, y=D(-6.0))

    # Torso encogido por la puñalada: respiración pesada y temblor contenido
    P.rot("spine", x=D(21.0) + D(1.0) * sag + D(0.4) * shiver1,
          y=D(2.5) + D(1.3) * sway, z=D(-3.0) + D(1.0) * sway)
    P.rot("chest", x=D(24.0) + D(1.3) * sag + D(0.8) * shiver1,
          y=D(3.0) + D(1.4) * sway + D(0.5) * shiver2, z=D(-4.0) + D(1.2) * sway)

    # Cuello y cabeza gacha/ladeada (aturdido), manteniendo altura total < 1,18 m en todo el ciclo
    P.rot("neck", x=D(15.0) + D(1.1) * head_lag + D(0.7) * shiver2,
          y=D(4.5) + D(1.5) * sway + D(0.6) * shiver1, z=D(-3.5) + D(1.0) * sway)
    P.rot("head", x=D(14.0) + D(1.8) * head_lag + D(1.3) * shiver1,
          y=D(13.0) + D(2.2) * math.sin(tau * p + 0.15) + D(1.2) * shiver2,
          z=D(-7.0) + D(1.8) * sway + D(0.8) * shiver1)
    P.rot("ear.L", x=D(7.0) + D(2.4) * ear_lag + D(1.6) * shiver2, y=D(1.8) * sway)
    P.rot("ear.R", x=D(7.0) + D(2.4) * ear_lag + D(1.6) * shiver1, y=D(1.8) * sway)

    # Brazos apretando la herida en el torso: codos ligeramente abiertos para leer la silueta
    # y antebrazos cerrados sobre vientre (izq.) y pecho/costado (dcha.)
    arm_squeeze = math.sin(tau * p - 0.45)
    P.rot("upperarm.L",
          x=D(-50.0) - D(2.5) * arm_squeeze + D(0.9) * shiver1,
          y=D(-12.0) + D(2.0) * arm_squeeze + D(0.7) * shiver2,
          z=D(-24.0) - D(2.0) * arm_squeeze)
    P.rot("forearm.L",
          x=D(-76.0) - D(2.5) * arm_squeeze + D(1.1) * shiver2,
          y=D(18.0),
          z=D(-46.0) - D(2.5) * arm_squeeze + D(0.8) * shiver1)
    P.rot("upperarm.R",
          x=D(-60.0) - D(2.5) * arm_squeeze + D(0.9) * shiver2,
          y=D(14.0) - D(2.0) * arm_squeeze + D(0.7) * shiver1,
          z=D(28.0) + D(2.0) * arm_squeeze)
    P.rot("forearm.R",
          x=D(-82.0) - D(2.5) * arm_squeeze + D(1.1) * shiver1,
          y=D(-20.0),
          z=D(50.0) + D(2.5) * arm_squeeze + D(0.8) * shiver2)


def build_actions(rig):
    P = Poser(rig)
    rig.animation_data_create()
    clips = [
        ("idle", 120, lambda f, n: pose_idle(P, f, n)),     # 4,0 s balanceo lento con sueño
        ("walk", 36, lambda f, n: pose_walk(P, f, n)),      # 1,2 s -> ~1,4 m/s paso pesado
        ("run", 20, lambda f, n: pose_run(P, f, n)),        # 0,67 s -> ~5 m/s carga torpe
        ("attack", 24, lambda f, n: pose_attack(P, f, n)),  # 0,8 s abrazo / golpe doble
        ("stun", 60, lambda f, n: pose_stun(P, f, n)),      # 2,0 s aturdido/herido en el suelo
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


def iter_fcurves(act):
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield from cb.fcurves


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
    ob = bpy.data.objects.new("oso", me)
    sc.collection.objects.link(ob)
    for g in BONES:
        ob.vertex_groups.new(name=g)
    me.materials.append(make_material(make_texture(seed)))

    rig = build_rig()
    ob.parent = rig
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    acts = build_actions(rig)
    sc.frame_start, sc.frame_end = 0, 120

    os.makedirs(os.path.dirname(opt["blend"]), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print("@@BUILD@@", dict(tris=tris, verts=len(me.vertices), bones=len(rig.data.bones),
                            actions=[(a.name, a.frame_range[:]) for a in acts],
                            dims=tuple(round(d, 3) for d in ob.dimensions), blend=opt["blend"]))


if __name__ == "__main__":
    main()
