"""Construye el protagonista "guardia de seguridad" desde cero: malla low-poly facetada por
anillos (loft), textura de atlas procedural (uniforme, cara, "SEGURIDAD" en la espalda),
esqueleto de 22 huesos con pesos suaves y 6 acciones.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_guardia.py -- \
      [--blend art-source/guardia/guardia.blend] [--seed 11]

Convenciones: metros, origen entre los pies (suelo z=0), frente hacia -Y (=> +Z en glTF).
Una malla "guardia" con piel sobre la armadura "guardia_rig"; un material M_guardia con T_guardia.
Hueso hoja `linterna_luz` (hijo de hand.R) en la punta de la linterna; su eje +Y local apunta
en la dirección del haz.
Hueso hoja `cuchillo_mano` (hijo de hand.L, peso 0) en el centro del mango que agarra el puño izq.;
su eje +Y local es la dirección de la hoja (en reposo, brazo colgando: hacia delante, -Y del armazón).
Acciones (30 fps, sin root motion): idle, walk, run, sneak (cíclicas), caught (una vez, 1 s),
stab (una vez, 10 fotogramas = 0,33 s; impacto en el 5).
Brazo dcho. firme (etapa 13): en idle, walk, run y sneak sostiene la linterna delante, a la altura del
pecho, con la misma pose y sin balanceo (FIRM_ARM); el juego lo apunta hacia donde mira la cámara.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

FPS = 30
TEX = 1024
TAU = 2 * math.pi
D = math.radians

# ---------------------------------------------------------------- atlas (u0, v0, u1, v1)
UV_TORSO = (0.0, 0.5, 1.0, 1.0)
UV_LEG = (0.0, 0.0, 0.25, 0.5)
UV_ARM = (0.25, 0.0, 0.4375, 0.5)
UV_HEAD = (0.4375, 0.1875, 0.75, 0.5)
UV_CAP = (0.4375, 0.0, 0.75, 0.1875)
UV_SW = (0.75, 0.0, 1.0, 0.5)  # muestras de color planas, 4 x 8
SWATCHES = ["skin", "skin_dark", "boot", "sole", "navy_dark", "visor", "metal_dark", "metal_light",
            "lens", "gold", "radio", "hair", "antenna", "skin_nose", "lace", "spare"]
SKIN = np.array([0.66, 0.47, 0.35])
SWATCH_COL = {
    "skin": SKIN, "skin_dark": SKIN * 0.82, "skin_nose": SKIN * 0.95,
    "boot": np.array([0.07, 0.065, 0.06]), "sole": np.array([0.035, 0.03, 0.03]),
    "navy_dark": np.array([0.08, 0.10, 0.18]), "visor": np.array([0.03, 0.03, 0.04]),
    "metal_dark": np.array([0.10, 0.10, 0.11]), "metal_light": np.array([0.62, 0.62, 0.60]),
    "lens": np.array([0.98, 0.93, 0.72]), "gold": np.array([0.85, 0.66, 0.24]),
    "radio": np.array([0.13, 0.13, 0.14]), "hair": np.array([0.10, 0.075, 0.06]),
    "antenna": np.array([0.05, 0.05, 0.05]), "lace": np.array([0.12, 0.11, 0.10]),
    "spare": np.array([0.5, 0.5, 0.5]),
}

# ---------------------------------------------------------------- proporciones (m)
TORSO_ZB, TORSO_ZT = 0.83, 1.56
HEAD_ZB, HEAD_ZT = 1.50, 1.78
CAP_ZB, CAP_ZT = 1.712, 1.81
LEG_ZB, LEG_ZT = 0.12, 0.99
LEG_X = 0.095
HIP_Z, KNEE_Z, ANKLE_Z = 0.91, 0.49, 0.09
L1, L2 = HIP_Z - KNEE_Z, KNEE_Z - ANKLE_Z
SH = Vector((0.195, 0, 1.42))     # hombro izq.
EL = Vector((0.225, 0, 1.13))     # codo
WR = Vector((0.25, 0, 0.865))     # muñeca
HAND_END = Vector((0.252, 0, 0.765))
FL_X, FL_Y = 0.252, -0.004        # linterna (mano dcha. en x = -FL_X)
FL_TIP_Z = 0.578

BONES = {  # nombre: (cabeza, cola, padre)
    "root": ((0, 0, 0), (0, 0, 0.2), None),
    "hips": ((0, 0, 0.93), (0, 0, 1.06), "root"),
    "spine": ((0, 0, 1.06), (0, 0, 1.24), "hips"),
    "chest": ((0, 0, 1.24), (0, 0, 1.43), "spine"),
    "neck": ((0, 0, 1.45), (0, 0, 1.56), "chest"),
    "head": ((0, 0, 1.56), (0, 0, 1.76), "neck"),
}
for _s, _n in ((1, "L"), (-1, "R")):
    m = Vector((_s, 1, 1))
    BONES[f"clavicle.{_n}"] = ((_s * 0.03, 0, 1.42), tuple(SH * m), "chest")
    BONES[f"upperarm.{_n}"] = (tuple(SH * m), tuple(EL * m), f"clavicle.{_n}")
    BONES[f"forearm.{_n}"] = (tuple(EL * m), tuple(WR * m), f"upperarm.{_n}")
    BONES[f"hand.{_n}"] = (tuple(WR * m), tuple(HAND_END * m), f"forearm.{_n}")
    BONES[f"thigh.{_n}"] = ((_s * LEG_X, 0, HIP_Z), (_s * LEG_X, 0, KNEE_Z), "hips")
    BONES[f"shin.{_n}"] = ((_s * LEG_X, 0, KNEE_Z), (_s * LEG_X, 0, ANKLE_Z), f"thigh.{_n}")
    BONES[f"foot.{_n}"] = ((_s * LEG_X, 0, ANKLE_Z), (_s * LEG_X, -0.13, 0.02), f"shin.{_n}")
BONES["linterna_luz"] = ((-FL_X, FL_Y, FL_TIP_Z), (-FL_X, FL_Y, FL_TIP_Z - 0.1), "hand.R")
KN = (0.252, -0.006, 0.815)       # centro del mango en el puño izq.; hoja hacia -Y (lado del pulgar)
BONES["cuchillo_mano"] = (KN, (KN[0], KN[1] - 0.1, KN[2]), "hand.L")
LEAF_BONES = ("root", "linterna_luz", "cuchillo_mano")  # sin claves de animación


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    opt = {"blend": os.path.join(here, "guardia.blend"), "seed": "11"}
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


def smooth(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def zchain(z, bones, bounds, hws):
    """Pesos por altura: bones[i] arriba de bounds[i-1]; mezcla lineal de ancho 2*hw."""
    c = 0.0
    for b, hw in zip(bounds, hws):
        c += min(1.0, max(0.0, (z - (b - hw)) / (2 * hw)))
    i = min(int(c), len(bones) - 1)
    f = c - i
    w = {bones[i]: 1.0 - f}
    if f > 1e-6 and i + 1 < len(bones):
        w[bones[i + 1]] = f
    return w


def zchain_down(z, bones, bounds, hws):
    """Igual que zchain pero para cadenas que bajan (bounds decrecientes)."""
    c = 0.0
    for b, hw in zip(bounds, hws):
        c += min(1.0, max(0.0, ((b + hw) - z) / (2 * hw)))
    i = min(int(c), len(bones) - 1)
    f = c - i
    w = {bones[i]: 1.0 - f}
    if f > 1e-6 and i + 1 < len(bones):
        w[bones[i + 1]] = f
    return w


def mix(base, extra):
    """Mezcla pesos 'extra' (suma <= 1) escalando 'base'."""
    tot = sum(extra.values())
    out = {k: v * (1 - tot) for k, v in base.items()}
    for k, v in extra.items():
        if v > 0:
            out[k] = out.get(k, 0) + v
    return out


def w_torso(co):
    w = zchain(co.z, ["hips", "spine", "chest", "neck", "head"], [1.06, 1.24, 1.465, 1.545],
               [0.05, 0.05, 0.025, 0.015])
    ax = abs(co.x)
    side = "L" if co.x > 0 else "R"
    extra = {}
    if co.z < 0.93:
        extra[f"thigh.{side}"] = 0.6 * smooth(0.93, 0.85, co.z) * smooth(0.02, 0.10, ax)
    if co.z > 1.32:
        extra[f"clavicle.{side}"] = 0.55 * smooth(1.32, 1.43, co.z) * smooth(0.07, 0.16, ax)
        extra[f"upperarm.{side}"] = 0.35 * smooth(1.30, 1.40, co.z) * smooth(0.15, 0.19, ax)
    return mix(w, extra)


def w_arm(co):
    side = "L" if co.x > 0 else "R"
    return zchain_down(co.z, [f"clavicle.{side}", f"upperarm.{side}", f"forearm.{side}", f"hand.{side}"],
                       [1.445, EL.z, WR.z + 0.01], [0.03, 0.05, 0.012])


def w_leg(co):
    side = "L" if co.x > 0 else "R"
    return zchain_down(co.z, ["hips", f"thigh.{side}", f"shin.{side}"], [0.93, KNEE_Z], [0.06, 0.05])


def w_boot(co):
    side = "L" if co.x > 0 else "R"
    f = min(1.0, max(0.0, (0.03 - co.y) / 0.08)) * (1 - smooth(0.09, 0.14, co.z))
    w = {f"shin.{side}": 1 - f}
    if f > 0:
        w[f"foot.{side}"] = f
    return w


def rigid(bone):
    return lambda co: {bone: 1.0}


# ================================================================ geometría
class Builder:
    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.dl = self.bm.verts.layers.deform.verify()
        self.uvl = self.bm.loops.layers.uv.verify()
        self.groups = list(BONES)

    def weigh(self, verts, wfn):
        for v in verts:
            w = wfn(v.co)
            top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
            s = sum(x for _, x in top) or 1.0
            for k, x in top:
                if x > 1e-4:
                    v[self.dl][self.groups.index(k)] = x / s

    def face(self, verts, uvs):
        f = self.bm.faces.new(verts)
        f.smooth = False
        for lp, uv in zip(f.loops, uvs):
            lp[self.uvl].uv = uv
        return f

    def loft(self, rings, n, wfn, uvf, xa=None, ya=None, p=1.0, phase=0.0, jitter=0.0, caps=(True, True),
             cap_uv=None):
        """rings: [(centro, rx, ry, v)]; anillos perpendiculares al recorrido.
        uvf(ju, v) -> (u, v) atlas; ju en [0, 1] alrededor (0 = eje xa)."""
        X = Vector(xa) if xa else Vector((1, 0, 0))
        grid = []
        for i, (c, rx, ry, _) in enumerate(rings):
            c = Vector(c)
            t = (Vector(rings[min(i + 1, len(rings) - 1)][0]) - Vector(rings[max(i - 1, 0)][0])).normalized()
            if ya:
                ax, ay = X, Vector(ya)
            else:
                ax = (X - t * t.dot(X)).normalized()
                Y = Vector((0, 1, 0))
                ay = (Y - t * t.dot(Y) - ax * ax.dot(Y)).normalized()
            row = []
            for j in range(n):
                th = phase + TAU * j / n
                cx, cy = math.cos(th), math.sin(th)
                px = math.copysign(abs(cx) ** p, cx) * rx
                py = math.copysign(abs(cy) ** p, cy) * ry
                co = c + ax * px + ay * py
                if jitter:
                    co += Vector([self.rng.gauss(0, jitter) for _ in range(3)])
                row.append(self.bm.verts.new(co))
            grid.append(row)
        for i in range(len(rings) - 1):
            v0, v1 = rings[i][3], rings[i + 1][3]
            for j in range(n):
                j1 = (j + 1) % n
                u0, u1 = j / n, (j + 1) / n
                self.face([grid[i][j], grid[i][j1], grid[i + 1][j1], grid[i + 1][j]],
                          [uvf(u0, v0), uvf(u1, v0), uvf(u1, v1), uvf(u0, v1)])
        for k, (idx, on) in enumerate(((0, caps[0]), (-1, caps[1]))):
            if on:
                row = grid[idx]
                vv = rings[idx][3]
                uvs = [cap_uv(j / n, k) if cap_uv else uvf(j / n, vv) for j in range(n)]
                self.face(row, uvs)
        verts = [v for r in grid for v in r]
        self.weigh(verts, wfn)
        return verts

    def solid(self, pts, quads, wfn, uv_of):
        """Sólido a partir de puntos y caras (índices). uv_of(co, normal) -> uv."""
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        for q in quads:
            fv = [vs[i] for i in q]
            nrm = (fv[1].co - fv[0].co).cross(fv[2].co - fv[0].co)
            nrm = nrm.normalized() if nrm.length > 1e-9 else Vector((0, 0, 1))
            self.face(fv, [uv_of(v.co, nrm) for v in fv])
        self.weigh(vs, wfn)
        return vs

    def box(self, center, axes, half, wfn, uv_of, taper=1.0):
        """Caja orientada: axes = (ex, ey, ez), half = (hx, hy, hz); taper escala la cara +ez."""
        c = Vector(center)
        ex, ey, ez = (Vector(a) for a in axes)
        pts = []
        for sz in (-1, 1):
            k = taper if sz > 0 else 1.0
            for sy in (-1, 1):
                for sx in (-1, 1):
                    pts.append(c + ex * (sx * half[0] * k) + ey * (sy * half[1] * k) + ez * (sz * half[2]))
        quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        return self.solid(pts, quads, wfn, uv_of)

    def mesh(self):
        me = bpy.data.meshes.new("guardia")
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        return me


def region_uv(r):
    u0, v0, u1, v1 = r
    pad = 0.5 / TEX
    return lambda ju, v: (u0 + pad + ju * (u1 - u0 - 2 * pad), v0 + pad + v * (v1 - v0 - 2 * pad))


def swatch_rect(name):
    i = SWATCHES.index(name)
    col, row = i % 4, i // 4
    u0, v0, u1, v1 = UV_SW
    w, h = (u1 - u0) / 4, (v1 - v0) / 8
    return (u0 + col * w, v0 + row * h, u0 + (col + 1) * w, v0 + (row + 1) * h)


def swatch_uv(name):
    """uv_of para sólidos: proyección pequeña dentro de la muestra (ruido sutil, sin bordes)."""
    u0, v0, u1, v1 = swatch_rect(name)
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    hw = (u1 - u0) * 0.35

    def f(co, n):
        ax = max(range(3), key=lambda i: abs(n[i]))
        a, b = [(1, 2), (0, 2), (0, 1)][ax]
        return (cu + max(-hw, min(hw, co[a] * 0.6 % 0.2 - 0.1)), cv + max(-hw, min(hw, co[b] * 0.6 % 0.2 - 0.1)))
    return f


def swatch_loft_uv(name):
    u0, v0, u1, v1 = swatch_rect(name)
    m = (u1 - u0) * 0.15
    return lambda ju, v: (u0 + m + ju * (u1 - u0 - 2 * m), v0 + m + v * (v1 - v0 - 2 * m))


HEAD_KNOTS = ([0.0, math.pi, TAU], [0.0, 0.34, 1.0])  # más resolución para la cara (mitad -Y)


def head_uv():
    base = region_uv(UV_HEAD)
    return lambda ju, v: base(float(np.interp(ju * TAU, *HEAD_KNOTS)), v)


def build_geometry(rng):
    b = Builder(rng)
    # ---- torso (camisa, cinturón, pantalón alto y cuello)
    T = [(0.83, .10, .08, .0), (0.86, .15, .11, .01), (0.90, .17, .12, .012), (0.948, .168, .118, .008),
         (0.952, .176, .125, .008), (1.008, .173, .122, .006), (1.012, .164, .115, .006),
         (1.08, .155, .108, .0), (1.16, .16, .112, -.004), (1.24, .168, .118, -.008),
         (1.31, .176, .122, -.01), (1.37, .18, .118, -.006), (1.42, .176, .106, .0),
         (1.455, .13, .085, .005), (1.48, .072, .066, .008), (1.50, .058, .058, .01), (1.56, .052, .054, .01)]
    rings = [((0, cy, z), rx, ry, (z - TORSO_ZB) / (TORSO_ZT - TORSO_ZB)) for z, rx, ry, cy in T]
    b.loft(rings, 14, w_torso, region_uv(UV_TORSO), p=0.85, jitter=0.0015)
    # ---- cabeza
    H = [(1.50, .044, .046, .008), (1.545, .049, .052, .004), (1.56, .062, .080, -.012),
         (1.59, .068, .090, -.010), (1.625, .074, .096, -.006), (1.66, .078, .099, -.002),
         (1.70, .079, .100, .002), (1.735, .075, .095, .004), (1.765, .060, .075, .004),
         (1.778, .035, .045, .004)]
    rings = [((0, cy, z), rx, ry, (z - HEAD_ZB) / (HEAD_ZT - HEAD_ZB)) for z, rx, ry, cy in H]
    b.loft(rings, 12, rigid("head"), head_uv(), p=0.9)
    # nariz
    b.solid([(0, -0.099, 1.660), (-0.017, -0.100, 1.614), (0.017, -0.100, 1.614), (0, -0.124, 1.620)],
            [(3, 0, 1), (3, 2, 0), (3, 1, 2), (0, 2, 1)], rigid("head"), swatch_uv("skin_nose"))
    # orejas
    for s in (1, -1):
        b.box((s * 0.079, 0.01, 1.648), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.008, 0.013, 0.024),
              rigid("head"), swatch_uv("skin_dark"))
    # ---- gorra
    C = [(1.712, .085, .105, .0), (1.745, .088, .108, -.002), (1.785, .095, .116, -.004),
         (1.805, .092, .112, -.004), (1.81, .080, .098, -.004)]
    rings = [((0, cy, z), rx, ry, (z - CAP_ZB) / (CAP_ZT - CAP_ZB)) for z, rx, ry, cy in C]
    b.loft(rings, 12, rigid("head"), region_uv(UV_CAP), p=0.85,
           cap_uv=lambda ju, k: swatch_loft_uv("navy_dark")(0.5, 0.5))
    visor(b)
    # ---- brazos, manos
    for s, nm in ((1, "L"), (-1, "R")):
        m = Vector((s, 1, 1))
        A = [(SH + Vector((-0.005, 0, 0.035)), .052, .058), (SH + Vector((0.0, 0, -0.02)), .058, .062),
             (Vector((0.205, 0, 1.32)), .052, .056), (Vector((0.215, 0, 1.22)), .046, .050),
             (EL, .043, .046), (Vector((0.235, 0, 1.04)), .045, .047), (Vector((0.245, 0, 0.95)), .040, .042),
             (Vector((0.25, 0, 0.885)), .043, .045), (Vector((0.25, 0, 0.872)), .041, .043)]
        z_top, z_bot = A[0][0].z, A[-1][0].z
        rings = [(tuple(c * m), rx, ry, (c.z - z_bot) / (z_top - z_bot)) for c, rx, ry in A]
        b.loft(rings, 10, w_arm, region_uv(UV_ARM), xa=(-s, 0, 0), p=0.9)
        # mano: puño en caja ahusada
        b.box(((WR.x + 0.002) * s, -0.004, 0.818), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.024, 0.044, 0.05),
              rigid(f"hand.{nm}"), swatch_uv("skin"), taper=1.12)
        # pulgar
        b.box(((WR.x - 0.018) * s, -0.04, 0.83), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.011, 0.012, 0.028),
              rigid(f"hand.{nm}"), swatch_uv("skin_dark"))
    flashlight(b)
    # ---- piernas, botas
    Lg = [(0.99, .095, .10, .005), (0.90, .09, .095, .005), (0.80, .08, .085, .004), (0.70, .072, .077, .004),
          (0.60, .064, .068, .004), (0.49, .056, .060, .0), (0.42, .057, .064, .008), (0.32, .054, .058, .006),
          (0.22, .053, .056, .004), (0.135, .057, .059, .004), (0.12, .056, .058, .004)]
    for s, nm in ((1, "L"), (-1, "R")):
        rings = [((s * LEG_X, cy, z), rx, ry, (z - LEG_ZB) / (LEG_ZT - LEG_ZB)) for z, rx, ry, cy in Lg]
        b.loft(rings, 10, w_leg, region_uv(UV_LEG), xa=(-s, 0, 0), p=0.9, jitter=0.001)
        boot(b, s)
    # ---- charreteras con botón
    for s in (1, -1):
        b.solid(*slab_pts([(s * 0.07, -0.032, 1.488), (s * 0.07, 0.032, 1.488),
                           (s * 0.215, 0.036, 1.447), (s * 0.215, -0.036, 1.447)], 0.012),
                lambda co: w_torso(co), swatch_uv("navy_dark"))
        b.box((s * 0.19, -0.0, 1.466), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.009, 0.009, 0.007),
              lambda co: w_torso(co), swatch_uv("gold"))
    # ---- radio en la cadera izq., detrás
    th = D(52)
    rx, ry = 0.176, 0.125
    p0 = Vector((rx * math.cos(th), 0.008 + ry * math.sin(th), 0.0))
    nrm = Vector((math.cos(th) / rx, math.sin(th) / ry, 0)).normalized()
    tan = Vector((-nrm.y, nrm.x, 0))
    c = p0 + nrm * 0.016 + Vector((0, 0, 0.955))
    b.box(c, (tan, nrm, (0, 0, 1)), (0.03, 0.017, 0.05), rigid("hips"), swatch_uv("radio"))
    b.box(c + tan * 0.018 + Vector((0, 0, 0.085)), (tan, nrm, (0, 0, 1)), (0.005, 0.005, 0.04),
          rigid("hips"), swatch_uv("antenna"))
    b.box(c + nrm * 0.018 + Vector((0, 0, 0.02)), (tan, nrm, (0, 0, 1)), (0.018, 0.002, 0.012),
          rigid("hips"), swatch_uv("metal_light"))
    return b


def slab_pts(quad, th):
    """Placa: cuadrilátero (inferior) extruido 'th' hacia arriba."""
    pts = [Vector(p) for p in quad] + [Vector(p) + Vector((0, 0, th)) for p in quad]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return pts, quads


def visor(b):
    """Visera: media elipse delante de la banda, un poco inclinada hacia abajo."""
    k = 7
    inner, outer = [], []
    for i in range(k + 1):
        a = D(200) + D(140) * i / k
        inner.append(Vector((0.083 * math.cos(a), 0.103 * math.sin(a), 1.722)))
        outer.append(Vector((0.098 * math.cos(a), -0.012 + 0.185 * math.sin(a), 1.722 - 0.022 * abs(math.sin(a)))))
    th = 0.007
    pts = inner + outer + [p + Vector((0, 0, th)) for p in inner] + [p + Vector((0, 0, th)) for p in outer]
    N = k + 1
    I, O, It, Ot = 0, N, 2 * N, 3 * N
    quads = []
    for i in range(k):
        quads += [(I + i, O + i, O + i + 1, I + i + 1), (It + i, It + i + 1, Ot + i + 1, Ot + i),
                  (O + i, Ot + i, Ot + i + 1, O + i + 1), (I + i, I + i + 1, It + i + 1, It + i)]
    quads += [(I, It, Ot, O), (I + k, O + k, Ot + k, It + k)]
    b.solid(pts, quads, rigid("head"), swatch_uv("visor"))


def flashlight(b):
    x, y = -FL_X, FL_Y
    R = [(0.872, .015, "metal_dark"), (0.70, .017, "metal_dark"), (0.668, .017, "metal_dark"),
         (0.655, .025, "metal_light"), (0.60, .028, "metal_light"), (FL_TIP_Z + 0.004, .029, "metal_light")]
    rings = [((x, y, z), r, r, 0.0) for z, r, _ in R]
    # cada tramo con su muestra: varias lofts cortas
    for (z0, r0, sw), (z1, r1, _) in zip(R[:-1], R[1:]):
        last = z1 == R[-1][0]
        b.loft([((x, y, z0), r0, r0, 0.0), ((x, y, z1), r1, r1, 1.0)], 8, rigid("hand.R"),
               swatch_loft_uv(sw), caps=(z0 == R[0][0], last),
               cap_uv=(lambda ju, k: swatch_loft_uv("lens")(0.5 + 0.3 * math.cos(ju * TAU),
                                                            0.5 + 0.3 * math.sin(ju * TAU))))
    # lente ligeramente saliente (para que se vea el disco claro)
    b.loft([((x, y, FL_TIP_Z + 0.004), 0.023, 0.023, 0.0), ((x, y, FL_TIP_Z), 0.022, 0.022, 1.0)], 8,
           rigid("hand.R"), swatch_loft_uv("lens"), caps=(False, True),
           cap_uv=lambda ju, k: swatch_loft_uv("lens")(0.5, 0.5))
    _ = rings


def boot(b, s):
    x0 = s * LEG_X
    # caña
    b.loft([((x0, 0.008, 0.075), .05, .054, 0.0), ((x0, 0.008, 0.19), .05, .054, 1.0)], 10, w_boot,
           swatch_loft_uv("boot"), xa=(-s, 0, 0), p=0.8, caps=(False, True))
    # pie: loft hacia -Y con anillos en el plano XZ (rx en X, rz en Z)
    F = [(0.07, .046, .058, .058), (0.035, .052, .075, .075), (-0.03, .054, .058, .058), (-0.10, .052, .042, .042),
         (-0.16, .045, .033, .033), (-0.178, .034, .024, .026)]
    rings = [((x0, y, cz), rx, rz, i / (len(F) - 1)) for i, (y, rx, rz, cz) in enumerate(F)]
    vs = b.loft(rings, 10, w_boot, swatch_loft_uv("boot"), xa=(1, 0, 0), ya=(0, 0, 1), p=0.55)
    for v in vs:
        if v.co.z < 0.0:
            v.co.z = 0.0


def retarget_soles(me):
    """Caras inferiores de las botas a la muestra de suela."""
    uv = me.uv_layers.active
    u0, v0, u1, v1 = swatch_rect("sole")
    for p in me.polygons:
        if p.normal.z < -0.7 and p.center.z < 0.03:
            for li in p.loop_indices:
                uv.data[li].uv = ((u0 + u1) / 2, (v0 + v1) / 2)


# ================================================================ textura
def _noise(rng, w, h, cells):
    g = rng.random((cells + 1, cells + 1))
    ix = np.linspace(0, cells, w)
    iy = np.linspace(0, cells, h)
    x0 = np.floor(ix).astype(int).clip(0, cells - 1)
    y0 = np.floor(iy).astype(int).clip(0, cells - 1)
    tx = ix - x0
    ty = iy - y0
    tx = tx * tx * (3 - 2 * tx)
    ty = ty * ty * (3 - 2 * ty)
    a = g[y0][:, x0] * (1 - tx)[None, :] + g[y0][:, x0 + 1] * tx[None, :]
    c = g[y0 + 1][:, x0] * (1 - tx)[None, :] + g[y0 + 1][:, x0 + 1] * tx[None, :]
    return a * (1 - ty)[:, None] + c * ty[:, None]


def _seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


FONT = {
    "S": [[(1, .85), (.82, 1), (.18, 1), (0, .82), (0, .64), (.18, .52), (.82, .48), (1, .36), (1, .18),
           (.82, 0), (.18, 0), (0, .15)]],
    "E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, .5), (.75, .5)]],
    "G": [[(1, .82), (.82, 1), (.18, 1), (0, .82), (0, .18), (.18, 0), (.82, 0), (1, .18), (1, .45), (.55, .45)]],
    "U": [[(0, 1), (0, .18), (.18, 0), (.82, 0), (1, .18), (1, 1)]],
    "R": [[(0, 0), (0, 1), (.8, 1), (1, .85), (1, .65), (.8, .5), (0, .5)], [(.45, .5), (1, 0)]],
    "I": [[(.5, 0), (.5, 1)], [(.2, 1), (.8, 1)], [(.2, 0), (.8, 0)]],
    "D": [[(0, 0), (0, 1), (.65, 1), (1, .72), (1, .28), (.65, 0), (0, 0)]],
    "A": [[(0, 0), (0, .68), (.3, 1), (.7, 1), (1, .68), (1, 0)], [(0, .42), (1, .42)]],
}


class Painter:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        N = TEX
        self.img = np.zeros((N, N, 3), np.float32)
        self.yy, self.xx = np.mgrid[0:N, 0:N].astype(np.float32)

    def reg(self, r):
        u0, v0, u1, v1 = r
        x0, y0, x1, y1 = int(round(u0 * TEX)), int(round(v0 * TEX)), int(round(u1 * TEX)), int(round(v1 * TEX))
        sl = (slice(y0, y1), slice(x0, x1))
        fu = (self.xx[sl] - x0 + 0.5) / (x1 - x0)
        fv = (self.yy[sl] - y0 + 0.5) / (y1 - y0)
        return sl, fu, fv

    def fabric(self, sl, color, amp=0.10, grain=0.03, cells=(6, 20, 70)):
        h, w = self.img[sl].shape[:2]
        n = sum(_noise(self.rng, w, h, c) * k for c, k in zip(cells, (0.5, 0.3, 0.2)))
        n = (n - n.min()) / (n.max() - n.min() + 1e-9)
        lum = 1 - amp / 2 + amp * n + self.rng.normal(0, grain, (h, w))
        # trama fina de tela
        lum *= 1 + 0.025 * np.sin(np.arange(w)[None, :] * 2.1) * np.sin(np.arange(h)[:, None] * 1.7)
        self.img[sl] = color[None, None, :] * lum[..., None]

    def paint(self, sl, mask, color, strength=1.0):
        m = np.clip(mask, 0, 1)[..., None] * strength
        self.img[sl] = self.img[sl] * (1 - m) + np.asarray(color) * m

    def shade(self, sl, mask, k):
        """Oscurece (k<0) o aclara (k>0) multiplicando."""
        self.img[sl] *= (1 + np.clip(mask, 0, 1) * k)[..., None]


def aa(d, th, px):
    """Máscara antialias de un trazo: d distancia, th medio grosor, px tamaño de píxel (mismas unidades)."""
    return np.clip((th - d) / px + 0.5, 0, 1)


def text_mask(X, Y, text, x0, y0, h, w, gap, th, px):
    """X, Y en metros; texto con la esquina inferior izq. en (x0, y0)."""
    d = np.full(X.shape, 9.0, np.float32)
    for i, ch in enumerate(text):
        ox = x0 + i * (w + gap)
        if X.max() < ox - th or X.min() > ox + w + th:
            continue
        for stroke in FONT[ch]:
            for (ax, ay), (bx, by) in zip(stroke[:-1], stroke[1:]):
                d = np.minimum(d, _seg(X, Y, ox + ax * w, y0 + ay * h, ox + bx * w, y0 + by * h))
    return aa(d, th, px)


def shield_mask(X, Y, cx, cy, w, h):
    """Escudo: rectángulo con punta abajo, centrado en (cx, cy)."""
    lx, ly = (X - cx) / (w / 2), (Y - cy) / (h / 2)
    top = ly < 1.0
    body = (np.abs(lx) < 1.0) & (ly > -0.2)
    tip = (ly <= -0.2) & (np.abs(lx) < (ly + 1.0) / 0.8)
    return ((body | tip) & top).astype(np.float32)


def make_texture(seed):
    P = Painter(seed)
    navy = np.array([0.15, 0.19, 0.33])
    navy_p = np.array([0.10, 0.125, 0.22])
    black = np.array([0.045, 0.042, 0.04])
    gold = SWATCH_COL["gold"]
    silver = np.array([0.7, 0.7, 0.68])
    letter = np.array([0.93, 0.87, 0.58])

    # ---------------- torso
    sl, fu, fv = P.reg(UV_TORSO)
    th = fu * TAU
    z = TORSO_ZB + fv * (TORSO_ZT - TORSO_ZB)
    P.fabric(sl, navy)
    pz = 0.73 / (UV_TORSO[3] - UV_TORSO[1]) / TEX      # m por píxel en v
    pants = z < 0.952
    P.paint(sl, pants.astype(np.float32), navy_p)
    P.img[sl][pants] *= (0.9 + 0.1 * _noise(P.rng, fu.shape[1], fu.shape[0], 40))[pants][..., None]
    # cinturón
    belt = (z >= 0.952) & (z <= 1.008)
    P.paint(sl, belt.astype(np.float32), black)
    P.shade(sl, belt * (np.abs(z - 0.98) > 0.022), 0.6)  # cantos
    P.shade(sl, np.exp(-((z - 1.012) / 0.006) ** 2), -0.45)  # sombra bajo la camisa
    # presillas
    for a in np.linspace(0, TAU, 7)[:-1] + 0.25:
        P.paint(sl, ((np.abs(th - a) < 0.035) & (z > 0.948) & (z < 1.012)).astype(np.float32), navy_p * 0.8)
    # hebilla (frente = 3pi/2)
    front = th - 1.5 * math.pi
    X = front * 0.165
    buckle = (np.abs(X) < 0.032) & (np.abs(z - 0.98) < 0.024)
    P.paint(sl, buckle.astype(np.float32), silver)
    P.paint(sl, ((np.abs(X) < 0.022) & (np.abs(z - 0.98) < 0.014)).astype(np.float32), black * 2)
    # tapeta y botones
    P.paint(sl, ((np.abs(X) < 0.014) & (z > 1.012) & (z < 1.47)).astype(np.float32), navy * 0.8)
    P.paint(sl, ((np.abs(np.abs(X) - 0.014) < 0.0015) & (z > 1.012) & (z < 1.47)).astype(np.float32), navy * 0.55)
    for bz in (1.06, 1.15, 1.24, 1.33, 1.42):
        P.paint(sl, aa(np.hypot(X, (z - bz)), 0.0055, pz), np.array([0.55, 0.55, 0.6]))
    # bolsillos del pecho
    for s in (1, -1):
        cxp = s * 0.088
        lx, lz = X - cxp, z - 1.29
        pocket_edge = (np.abs(np.abs(lx) - 0.042) < 0.002) & (np.abs(lz) < 0.05) | \
                      (np.abs(lz + 0.05) < 0.002) & (np.abs(lx) < 0.042)
        P.paint(sl, pocket_edge.astype(np.float32), navy * 0.5)
        flap = (np.abs(lx) < 0.044) & (lz > 0.02) & (lz < 0.05 - np.abs(lx) * 0.15)
        P.shade(sl, flap.astype(np.float32), 0.15)
        P.paint(sl, (np.abs(lz - 0.02) < 0.0022) * (np.abs(lx) < 0.044), navy * 0.45)
        P.paint(sl, aa(np.hypot(lx, lz - 0.03), 0.004, pz), np.array([0.5, 0.5, 0.55]))
    # placa (pecho izq. = +X): escudo dorado sobre el bolsillo
    bx, bz = 0.088, 1.37
    sh = shield_mask(X, z, bx, bz, 0.05, 0.06)
    P.paint(sl, sh, gold)
    P.shade(sl, shield_mask(X, z, bx, bz, 0.05, 0.06) - shield_mask(X, z, bx, bz, 0.04, 0.05), -0.45)
    star = np.hypot(X - bx, z - bz - 0.004)
    P.paint(sl, aa(star, 0.011, pz), gold * 0.6)
    P.paint(sl, aa(star, 0.006, pz), gold * 1.15)
    # pasador con nombre (pecho dcho.), sin texto
    P.paint(sl, ((np.abs(X + 0.088) < 0.028) & (np.abs(z - 1.36) < 0.007)).astype(np.float32), silver)
    # sombra de axilas y costados
    for a in (0.0, math.pi, TAU):
        P.shade(sl, np.exp(-((th - a) / 0.22) ** 2) * smooth_np(1.22, 1.38, z) * (z < 1.43), -0.35)
    # costuras laterales
    for a in (0.0, math.pi, TAU):
        P.paint(sl, (np.abs(th - a) < 0.012) * (z > 1.012), navy * 0.6, 0.7)
    # cuello: piel arriba, cuello de camisa, escote en V delante
    skin = (z > 1.495) | ((np.abs(X) < (z - 1.40) * 0.45) & (z > 1.40) & (np.abs(front) < 1.2))
    P.paint(sl, skin.astype(np.float32), SKIN)
    collar = (z > 1.455) & (z < 1.505) & ~skin
    P.paint(sl, collar.astype(np.float32), navy * 0.75)
    P.shade(sl, (np.abs(z - 1.455) < 0.003) & (np.abs(front) < 1.5), -0.4)
    P.shade(sl, (z > 1.495) * np.exp(-(z - 1.495) / 0.02), -0.3)
    # canesú de la espalda + SEGURIDAD
    back = th - 0.5 * math.pi
    XB = back * 0.18
    P.paint(sl, (np.abs(z - 1.405) < 0.0025) * (np.abs(back) < 1.2), navy * 0.6)
    txt = "SEGURIDAD"
    lh, lw, gap = 0.058, 0.025, 0.0055
    tw = len(txt) * lw + (len(txt) - 1) * gap
    m = text_mask(XB, z, txt, -tw / 2, 1.27, lh, lw, gap, 0.0065, pz)
    P.paint(sl, m * (np.abs(back) < 1.5), letter)
    # bolsillos traseros del pantalón
    for s in (1, -1):
        lx = XB - s * 0.075
        pk = (np.abs(np.abs(lx) - 0.04) < 0.0022) & (z > 0.875) & (z < 0.94) | \
             (np.abs(z - 0.875) < 0.0022) & (np.abs(lx) < 0.04)
        P.paint(sl, pk * (np.abs(back) < 1.4), navy_p * 0.5)
    # arrugas suaves sobre el cinturón
    wr = _noise(P.rng, fu.shape[1], fu.shape[0], 50)
    P.shade(sl, (wr > 0.62) * smooth_np(1.10, 1.02, z) * (z > 1.012), -0.18)

    # ---------------- piernas (pantalón)
    sl, fu, fv = P.reg(UV_LEG)
    th = fu * TAU
    z = LEG_ZB + fv * (LEG_ZT - LEG_ZB)
    P.fabric(sl, navy_p)
    P.paint(sl, (np.abs(th - 1.5 * math.pi) < 0.03) * (z < 0.9), navy_p * 0.7)   # raya delantera
    P.paint(sl, (np.abs(th - math.pi) < 0.02) * 1.0, navy_p * 0.65)               # costura exterior
    P.shade(sl, np.exp(-((z - 0.135) / 0.012) ** 2), -0.35)                       # dobladillo
    wr = _noise(P.rng, fu.shape[1], fu.shape[0], 30)
    P.shade(sl, (wr > 0.6) * np.exp(-((z - KNEE_Z) / 0.05) ** 2), -0.25)         # arrugas de rodilla
    P.shade(sl, (wr > 0.6) * np.exp(-((z - 0.2) / 0.05) ** 2), -0.2)
    P.shade(sl, np.exp(-((th - 0.0) / 0.4) ** 2) * (z > 0.75), -0.3)              # entrepierna
    P.shade(sl, np.exp(-((th - TAU) / 0.4) ** 2) * (z > 0.75), -0.3)

    # ---------------- brazos (manga larga)
    sl, fu, fv = P.reg(UV_ARM)
    th = fu * TAU
    va = fv
    P.fabric(sl, navy)
    arm_len = 0.62
    pa = arm_len / (TEX * (UV_ARM[3] - UV_ARM[1]))
    P.paint(sl, (va < 0.055) * 1.0, navy * 0.8)                                  # puño
    P.paint(sl, (np.abs(va - 0.055) < 0.004) * 1.0, navy * 0.5)
    P.paint(sl, aa(np.hypot((th - math.pi) * 0.044, (va - 0.028) * arm_len), 0.004, pa), np.array([.55, .55, .6]))
    P.paint(sl, (np.abs(th - 0.0) < 0.03) * 1.0, navy * 0.6)                      # costura interior
    P.paint(sl, (np.abs(th - TAU) < 0.03) * 1.0, navy * 0.6)
    wr = _noise(P.rng, fu.shape[1], fu.shape[0], 24)
    P.shade(sl, (wr > 0.58) * np.exp(-((va - 0.47) / 0.08) ** 2), -0.25)         # arrugas de codo
    P.shade(sl, np.exp(-((th - 0.0) / 0.5) ** 2) * (va > 0.7), -0.3)              # axila
    P.shade(sl, np.exp(-((th - TAU) / 0.5) ** 2) * (va > 0.7), -0.3)
    # parche de hombro (lado exterior = pi): escudo azul con borde dorado y estrella
    Xa = (th - math.pi) * 0.05
    Za = va * arm_len
    pcx, pcz = 0.0, 0.50
    outer = shield_mask(Xa, Za, pcx, pcz, 0.07, 0.085)
    inner = shield_mask(Xa, Za, pcx, pcz, 0.058, 0.073)
    P.paint(sl, outer, gold * 0.9)
    P.paint(sl, inner, np.array([0.08, 0.12, 0.28]))
    st = star_mask(Xa, Za, pcx, pcz + 0.006, 0.02)
    P.paint(sl, st, gold * 1.1)
    P.paint(sl, (np.abs(Za - (pcz + 0.03)) < 0.003) * (np.abs(Xa - pcx) < 0.024), gold * 1.1)

    # ---------------- cabeza
    sl, fu, fv = P.reg(UV_HEAD)
    th = np.interp(fu, HEAD_KNOTS[1], HEAD_KNOTS[0])
    z = HEAD_ZB + fv * (HEAD_ZT - HEAD_ZB)
    P.fabric(sl, SKIN, amp=0.06, grain=0.015)
    ph = (HEAD_ZT - HEAD_ZB) / (TEX * (UV_HEAD[3] - UV_HEAD[1]))
    Xf = (th - 1.5 * math.pi) * 0.078
    frontal = np.cos(th - 1.5 * math.pi) > 0
    # sombreado: mandíbula y bajo la barbilla, mejillas
    P.shade(sl, smooth_np(1.565, 1.545, z), -0.35)
    P.shade(sl, np.exp(-((z - 1.575) / 0.02) ** 2) * (np.abs(Xf) > 0.035) * frontal, -0.12)
    P.shade(sl, np.exp(-(((np.abs(Xf) - 0.04) / 0.015) ** 2 + ((z - 1.63) / 0.015) ** 2)) * frontal, 0.07)
    # barba de pocos días
    P.shade(sl, ((z < 1.60) & (z > 1.552)) * frontal * (np.abs(Xf) < 0.06) *
            (0.8 + 0.4 * P.rng.random(fu.shape)), -0.13)
    # ojos
    for s in (1, -1):
        ex, ez = s * 0.033, 1.668
        dx, dz = Xf - ex, z - ez
        eye = ((dx / 0.016) ** 2 + (dz / 0.0065) ** 2) < 1.0
        P.shade(sl, np.exp(-((dx / 0.022) ** 2 + ((dz + 0.002) / 0.012) ** 2)) * frontal, -0.25)  # cuenca
        P.paint(sl, eye * frontal, np.array([0.86, 0.84, 0.80]))
        P.paint(sl, (((dx - s * -0.002) / 0.0068) ** 2 + (dz / 0.0068) ** 2 < 1.0) * eye * frontal,
                np.array([0.16, 0.10, 0.06]))
        P.paint(sl, aa(np.hypot(dx - s * -0.002, dz), 0.0028, ph) * eye * frontal, np.array([0.02, 0.02, 0.02]))
        P.paint(sl, (np.abs(dz - 0.0062) < 0.0018) * (np.abs(dx) < 0.016) * frontal, np.array([0.12, 0.08, 0.06]))
        # ceja (algo levantada hacia el centro: preocupado)
        bxa, bxb = ex - s * 0.018, ex + s * 0.02
        d = _seg(Xf, z, bxa, 1.6875, bxb, 1.6815)
        P.paint(sl, aa(d, 0.0032, ph) * frontal, np.array([0.12, 0.08, 0.06]))
    # nariz (sombra lateral y aletas) y boca
    P.shade(sl, np.exp(-((Xf / 0.022) ** 2 + ((z - 1.612) / 0.004) ** 2)) * frontal, -0.4)
    d = _seg(Xf, z, -0.019, 1.586, 0.019, 1.588)
    P.paint(sl, aa(d, 0.0022, ph) * frontal, np.array([0.30, 0.15, 0.12]))
    P.shade(sl, np.exp(-((Xf / 0.016) ** 2 + ((z - 1.580) / 0.004) ** 2)) * frontal, -0.15)
    # pelo corto: nuca y lados por encima de las orejas
    back_half = np.sin(th) > 0.3
    hair = ((z > 1.605) & back_half) | ((z > 1.69) & ~frontal) | \
           ((z > 1.655) & (np.abs(np.cos(th)) > 0.93))
    edge = _noise(P.rng, fu.shape[1], fu.shape[0], 60)
    P.paint(sl, hair * (0.85 + 0.15 * edge), SWATCH_COL["hair"])
    P.shade(sl, hair * (edge > 0.55), 0.25)

    # ---------------- gorra
    sl, fu, fv = P.reg(UV_CAP)
    th = fu * TAU
    z = CAP_ZB + fv * (CAP_ZT - CAP_ZB)
    P.fabric(sl, SWATCH_COL["navy_dark"] * 1.3, amp=0.12)
    band = z < 1.747
    P.paint(sl, band * 1.0, black)
    P.paint(sl, (np.abs(z - 1.734) < 0.0025) * 1.0, np.array([0.35, 0.35, 0.36]))   # cordón
    P.shade(sl, (np.abs(z - 1.747) < 0.002) * 1.0, -0.5)
    for a in np.linspace(0, TAU, 7)[:-1]:
        P.shade(sl, (np.abs(th - a) < 0.012) * (z > 1.75), -0.35)                     # costuras
    Xc = (th - 1.5 * math.pi) * 0.09
    pc = (CAP_ZT - CAP_ZB) / (TEX * (UV_CAP[3] - UV_CAP[1]))
    sh = shield_mask(Xc, z, 0.0, 1.765, 0.034, 0.04)
    P.paint(sl, sh, gold)
    P.paint(sl, star_mask(Xc, z, 0.0, 1.767, 0.009), gold * 0.55)
    P.shade(sl, np.exp(-((z - 1.80) / 0.01) ** 2), 0.12)

    # ---------------- muestras
    for name in SWATCHES:
        sl, fu, fv = P.reg(swatch_rect(name))
        P.fabric(sl, SWATCH_COL[name], amp=0.1 if name not in ("lens",) else 0.02, grain=0.02, cells=(3, 8, 20))
    # lente: centro más claro (bombilla)
    sl, fu, fv = P.reg(swatch_rect("lens"))
    P.shade(sl, np.exp(-(((fu - 0.5) / 0.25) ** 2 + ((fv - 0.5) / 0.25) ** 2)), 0.06)

    img = np.clip(P.img, 0, 1)
    rgba = np.concatenate([img, np.ones((TEX, TEX, 1), np.float32)], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_guardia", TEX, TEX, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def smooth_np(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def star_mask(X, Y, cx, cy, r):
    a = np.arctan2(Y - cy, X - cx) - math.pi / 2
    rr = np.hypot(X - cx, Y - cy)
    k = np.cos(5 * a) * 0.5 + 0.5
    return (rr < r * (0.45 + 0.55 * k ** 3)).astype(np.float32)


def make_material(im):
    mat = bpy.data.materials.new("M_guardia")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


# ================================================================ esqueleto
def build_rig():
    arm = bpy.data.armatures.new("guardia_rig")
    ob = bpy.data.objects.new("guardia_rig", arm)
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
    return math.copysign(abs(x) ** k, x)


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
        """Rotación en ejes del armazón (X: - adelanta un hueso que baja / + inclina hacia delante
        uno que sube; Y: alabeo; Z: giro, + gira la cara hacia +X), convertida a espacio local."""
        R = self.rest[bone]
        q = Euler((x, y, z), "XYZ").to_matrix()
        self.rig.pose.bones[bone].rotation_quaternion = (R.inverted() @ q @ R).to_quaternion()

    def loc(self, bone, x=0.0, y=0.0, z=0.0):
        R = self.rest[bone]
        self.rig.pose.bones[bone].location = R.inverted() @ Vector((x, y, z))

    def key(self, f):
        for pb in self.rig.pose.bones:
            if pb.name in LEAF_BONES:
                continue
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if pb.name == "hips":
                pb.keyframe_insert("location", frame=f)


LMAX = (L1 + L2) * 0.995


def leg_ik(fwd, dz):
    """fwd: avance del tobillo respecto a la cadera (+ = delante); dz: cadera - tobillo (> 0).
    Devuelve (a, k): muslo hacia delante y flexión de rodilla (rad)."""
    d = min(math.hypot(fwd, dz), LMAX)
    phi = math.atan2(fwd, dz)
    ca = (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)
    alpha = math.acos(max(-1.0, min(1.0, ca)))
    ck = (L1 * L1 + L2 * L2 - d * d) / (2 * L1 * L2)
    k = math.pi - math.acos(max(-1.0, min(1.0, ck)))
    return phi + alpha, k


def set_legs(P, hip_y, hip_z, feet):
    """feet: {'L': (fy, fz, pitch)} en coordenadas del armazón (y hacia atrás). Cadera en (hip_y, hip_z)."""
    for nm, (fy, fz, pitch) in feet.items():
        a, k = leg_ik(-(fy - hip_y), hip_z - fz)
        P.rot(f"thigh.{nm}", x=-a)
        P.rot(f"shin.{nm}", x=k)
        P.rot(f"foot.{nm}", x=(a - k) + pitch)


def flashlight_arm(P, up=-12.0, fore=-58.0, hand=-2.0, yaw=10.0, bob=0.0):
    P.rot("upperarm.R", x=D(up + bob), z=D(yaw))
    P.rot("forearm.R", x=D(fore))
    P.rot("hand.R", x=D(hand))


# Linterna firme: brazo adelantado, antebrazo casi horizontal, mano delante del pecho y haz al frente.
FIRM_ARM = dict(up=-32.0, fore=-60.0, hand=-2.0, yaw=16.0)
FIRM_CLAVICLE = -3.0


def firm_arm(P):
    flashlight_arm(P, **FIRM_ARM)
    P.rot("clavicle.R", z=D(FIRM_CLAVICLE))


def pose_idle(P, f, n):
    p = f / n
    breath = math.sin(TAU * p * 2)
    P.loc("hips", z=-0.025 + 0.004 * breath, x=0.008 * math.sin(TAU * p))
    hz = HIP_Z - 0.025 + 0.004 * breath
    set_legs(P, 0.0, hz, {"L": (-0.05, ANKLE_Z, 0.0), "R": (0.06, ANKLE_Z, 0.0)})
    P.rot("hips", y=D(1.5) * math.sin(TAU * p))
    P.rot("spine", x=D(4) + D(1.0) * breath)
    P.rot("chest", x=D(2) - D(1.5) * breath, y=D(-1.5) * math.sin(TAU * p))
    # mirada nerviosa: giros con pausas y un vistazo rápido
    yaw = D(32) * ease_snap(math.sin(TAU * p + 0.3), 0.35) + D(10) * math.sin(TAU * 3 * p)
    P.rot("neck", x=D(-2), z=yaw * 0.35)
    P.rot("head", x=D(6) + D(4) * math.sin(TAU * 2 * p + 1), z=yaw * 0.65, y=D(3) * math.sin(TAU * p + 2))
    P.rot("chest", x=D(2) - D(1.5) * breath, z=yaw * 0.2)
    # linterna: firme al frente (el juego la apunta con la cámara)
    firm_arm(P)
    # brazo izq. tenso, algo encogido
    P.rot("clavicle.L", z=D(4) + D(1) * breath)
    P.rot("upperarm.L", x=D(-6) + D(1.5) * math.sin(TAU * p + 1), y=D(4))
    P.rot("forearm.L", x=D(-28))
    P.rot("hand.L", x=D(-5))


def gait(P, f, n, run):
    p = f / n
    T = n / FPS
    v = 4.0 if run else 1.4
    beta = 0.38 if run else 0.62
    S = v * T * beta / 2
    lift = 0.30 if run else 0.075
    base_hz = 0.86 if run else 0.885
    feet = {}
    stance_amt = 0.0
    for nm, ph in (("L", 0.15), ("R", 0.65)):
        s = (p + ph) % 1.0
        if s < beta:
            fwd = S - 2 * S * (s / beta)
            z = ANKLE_Z
            extra = 0.0
            stance_amt = max(stance_amt, math.sin(math.pi * s / beta))
        else:
            sw = (s - beta) / (1 - beta)
            # Hermite: en los extremos la velocidad del pie iguala la del apoyo (sin tirón al pisar)
            m = -2 * S * (1 - beta) / beta * (0.55 if run else 1.0)
            h00, h10 = 2 * sw ** 3 - 3 * sw ** 2 + 1, sw ** 3 - 2 * sw ** 2 + sw
            h01, h11 = -2 * sw ** 3 + 3 * sw ** 2, sw ** 3 - sw ** 2
            fwd = h00 * -S + h10 * m + h01 * S + h11 * m
            hk = math.sin(math.pi * sw) ** (0.8 if run else 1.0)
            z = ANKLE_Z + lift * hk
            extra = D(-12) * math.sin(math.pi * sw) if not run else D(25) * math.sin(math.pi * min(1, sw * 1.4))
        feet[nm] = [fwd, z, extra]
    if run:
        hz = base_hz + 0.045 * (1 - stance_amt) - 0.02 * stance_amt
    else:
        hz = base_hz + 0.012 * math.cos(TAU * 2 * p)
    # si un pie no llega, el tobillo sube (talón o punta), así no se estira la pierna de golpe
    out = {}
    for nm, (fwd, z, extra) in feet.items():
        need = hz - math.sqrt(max(0.0, LMAX ** 2 - fwd ** 2))
        raise_ = max(0.0, need - z)
        z = max(z, need)
        pitch = math.asin(min(1.0, raise_ / 0.14)) * (1.0 if fwd < 0 else -0.7)
        out[nm] = (-fwd, z, pitch + extra)
    P.loc("hips", z=hz - HIP_Z, x=(0.012 if not run else 0.008) * math.sin(TAU * p))
    set_legs(P, 0.0, hz, out)
    sw = math.sin(TAU * p)
    P.rot("hips", z=D(7 if run else 5) * sw, y=D(3) * math.cos(TAU * p) * (1 if run else 0.6))
    lean = D(16) if run else D(6)
    P.rot("spine", x=lean * 0.5, z=-D(6 if run else 3) * sw)
    P.rot("chest", x=lean * 0.5 + D(2) * math.sin(TAU * 2 * p), z=-D(6 if run else 3) * sw)
    if run:
        # huye: mira atrás de vez en cuando, cabeza agitada
        P.rot("neck", x=D(-8), z=D(4) * sw)
        P.rot("head", x=D(-4) + D(5) * math.sin(TAU * 2 * p + 0.8), z=D(6) * math.sin(TAU * p + 1.2))
        a = D(40) * sw
        P.rot("upperarm.L", x=a - D(10), y=D(8))
        P.rot("forearm.L", x=D(-75) + D(15) * math.sin(TAU * p + 0.6))
        P.rot("hand.L", x=D(-10))
        firm_arm(P)
    else:
        # cauteloso: cabeza baja, escudriña; linterna al frente con leve vaivén
        P.rot("neck", x=D(4), z=D(6) * math.sin(TAU * p + 0.5))
        P.rot("head", x=D(4) + D(2) * math.sin(TAU * 2 * p + 0.6), z=D(10) * math.sin(TAU * p + 0.9))
        P.rot("upperarm.L", x=D(14) * sw - D(4), y=D(4))
        P.rot("forearm.L", x=D(-25) + D(3) * sw)
        firm_arm(P)


SNEAK_V = 1.3        # m/s de autor
SNEAK_BETA = 0.62    # fracción de apoyo: los pies pasan mucho tiempo en el suelo
SNEAK_HZ = 0.75      # caderas bajas (caminar: 0,885)


def gait_sneak(P, f, n):
    """Caminar agachado: caderas bajas, rodillas flexionadas, torso inclinado, pasos cortos y cuidadosos
    (el pie sube poco, avanza despacio y se posa suave). En el sitio y cíclico."""
    p = f / n
    T = n / FPS
    S = SNEAK_V * T * SNEAK_BETA / 2
    lift = 0.055
    feet = {}
    for nm, ph in (("L", 0.15), ("R", 0.65)):
        s = (p + ph) % 1.0
        if s < SNEAK_BETA:
            fwd = S - 2 * S * (s / SNEAK_BETA)
            z = ANKLE_Z
            extra = 0.0
        else:
            sw = (s - SNEAK_BETA) / (1 - SNEAK_BETA)
            # Hermite: en los extremos la velocidad del pie iguala la del apoyo (se posa sin tirón)
            m = -2 * S * (1 - SNEAK_BETA) / SNEAK_BETA
            h00, h10 = 2 * sw ** 3 - 3 * sw ** 2 + 1, sw ** 3 - 2 * sw ** 2 + sw
            h01, h11 = -2 * sw ** 3 + 3 * sw ** 2, sw ** 3 - sw ** 2
            fwd = h00 * -S + h10 * m + h01 * S + h11 * m
            z = ANKLE_Z + lift * math.sin(math.pi * sw)
            extra = D(-10) * math.sin(math.pi * sw)   # punta un poco arriba al pasar
        feet[nm] = (fwd, z, extra)
    hz = SNEAK_HZ + 0.008 * math.cos(TAU * 2 * p)
    hy = 0.035  # caderas algo atrás para equilibrar el torso inclinado
    out = {}
    for nm, (fwd, z, extra) in feet.items():
        rel = fwd + hy  # avance del tobillo respecto a la cadera
        need = hz - math.sqrt(max(0.0, LMAX ** 2 - rel ** 2))
        raise_ = max(0.0, need - z)
        z = max(z, need)
        pitch = math.asin(min(1.0, raise_ / 0.14)) * (1.0 if fwd < 0 else -0.7)
        out[nm] = (-fwd, z, pitch + extra)
    P.loc("hips", y=hy, z=hz - HIP_Z, x=0.014 * math.sin(TAU * p))
    set_legs(P, hy, hz, out)
    sw = math.sin(TAU * p)
    P.rot("hips", z=D(4) * sw, y=D(2.5) * math.cos(TAU * p))
    P.rot("spine", x=D(19), z=-D(2) * sw)
    P.rot("chest", x=D(15) + D(1) * math.sin(TAU * 2 * p), z=-D(2) * sw)
    # cabeza erguida hacia delante, escudriña despacio
    P.rot("neck", x=D(-16), z=D(4) * math.sin(TAU * p + 0.5))
    P.rot("head", x=D(-12), z=D(8) * math.sin(TAU * p + 0.9))
    # brazo izq. recogido delante, apenas se mueve
    P.rot("clavicle.L", z=D(3))
    P.rot("upperarm.L", x=D(-22) + D(4) * sw, y=D(4), z=D(-6))
    P.rot("forearm.L", x=D(-62))
    P.rot("hand.L", x=D(-8))
    # linterna firme, con el brazo levantado lo que se inclina el torso: el haz sigue al frente
    flashlight_arm(P, **dict(FIRM_ARM, up=FIRM_ARM["up"] - 28))
    P.rot("clavicle.R", z=D(FIRM_CLAVICLE))


def pose_caught(P, f, n):
    # 0 reposo, 5 sobresalto, 13 paso atrás, 21 agachado cubriéndose, 30 aguanta temblando
    K = [
        (0, dict(hy=0.0, hz=-0.025, ry=0.0, sp=4, ch=2, nk=-2, hd=6, ua=FIRM_ARM["up"], fa=FIRM_ARM["fore"],
                 hd_r=FIRM_ARM["hand"], uz=FIRM_ARM["yaw"],
                 la=-6, lf=-28, lz=0, cr=0)),
        (5, dict(hy=0.03, hz=-0.03, ry=0.0, sp=-10, ch=-8, nk=-8, hd=-14, ua=-40, fa=-60, hd_r=-15, uz=18,
                 la=-35, lf=-55, lz=10, cr=0.0)),
        (13, dict(hy=0.13, hz=-0.09, ry=0.24, sp=-4, ch=-2, nk=-2, hd=-6, ua=-80, fa=-70, hd_r=-15, uz=28,
                  la=-78, lf=-75, lz=28, cr=0.3)),
        (21, dict(hy=0.20, hz=-0.30, ry=0.28, sp=18, ch=10, nk=6, hd=12, ua=-72, fa=-88, hd_r=-10, uz=36,
                  la=-74, lf=-90, lz=36, cr=1.0)),
        (30, dict(hy=0.21, hz=-0.31, ry=0.28, sp=19, ch=11, nk=7, hd=14, ua=-70, fa=-90, hd_r=-10, uz=36,
                  la=-72, lf=-92, lz=36, cr=1.0)),
    ]
    for (f0, a), (f1, b) in zip(K[:-1], K[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            t = t * t * (3 - 2 * t)
            v = {k: a[k] + (b[k] - a[k]) * t for k in a}
            break
    shake = math.sin(f * 2.3) * 1.5 * v["cr"]
    P.loc("hips", y=v["hy"], z=v["hz"])
    hz = HIP_Z + v["hz"]
    # el pie dcho. da un paso atrás (sube a mitad del paso)
    t_step = min(1.0, max(0.0, (f - 5) / 8))
    lift_r = 0.06 * math.sin(math.pi * t_step)
    set_legs(P, v["hy"], hz, {"L": (-0.05, ANKLE_Z, 0.0), "R": (0.06 + v["ry"], ANKLE_Z + lift_r, 0.0)})
    P.rot("spine", x=D(v["sp"]))
    P.rot("chest", x=D(v["ch"] + shake * 0.5))
    P.rot("neck", x=D(v["nk"]))
    P.rot("head", x=D(v["hd"]), z=D(-8) * v["cr"])
    flashlight_arm(P, up=v["ua"], fore=v["fa"], hand=v["hd_r"], yaw=v["uz"] + shake)
    P.rot("clavicle.R", z=D(FIRM_CLAVICLE) * (1 - v["cr"]) + D(-6) * v["cr"])
    P.rot("clavicle.L", z=D(6) * v["cr"])
    P.rot("upperarm.L", x=D(v["la"]), z=D(-v["lz"] - shake))
    P.rot("forearm.L", x=D(v["lf"]))
    P.rot("hand.L", x=D(-15))


# Claves de la estocada: valores en grados salvo hy/hz/lfy/rfy (m) y rfp (rad).
STAB_IDLE = dict(hy=0.0, hz=-0.025, hpz=0, lfy=-0.05, rfy=0.06, rfp=0, sp=4, spz=0, ch=2, chz=4.2,
                 nk=-2, nkz=7.3, hd=9.4, hdz=13.6, cll=4, ua=-4.7, uay=4, uaz=0, fa=-28, hl=-5,
                 fu=FIRM_ARM["up"], ff=FIRM_ARM["fore"], fy=FIRM_ARM["yaw"])  # = idle en su fotograma 0
STAB_KEYS = [
    (0, STAB_IDLE),
    (2, dict(STAB_IDLE, hy=0.025, hz=-0.05, hpz=6, sp=6, spz=5, ch=4, chz=9, nk=0, nkz=-4, hd=4, hdz=-8,
             cll=8, ua=26, uay=8, uaz=4, fa=-100, hl=20, fy=8)),
    (5, dict(STAB_IDLE, hy=-0.14, hz=-0.085, hpz=-5, lfy=-0.36, rfy=0.08, rfp=-0.35, sp=8, spz=-3, ch=6,
             chz=-4, nk=-4, nkz=4, hd=-2, hdz=6, cll=-12, ua=-112, uay=0, uaz=24, fa=-4, hl=82,
             )),
    (7, dict(STAB_IDLE, hy=-0.13, hz=-0.08, hpz=-4, lfy=-0.36, rfy=0.08, rfp=-0.3, sp=8, spz=-2, ch=6,
             chz=-3, nk=-4, nkz=3, hd=-1, hdz=5, cll=-10, ua=-104, uay=1, uaz=21, fa=-12, hl=76,
             )),
    (10, STAB_IDLE),
]


def pose_stab(P, f, n):
    """Estocada con el brazo izq.: 0 idle, 2 carga (brazo atrás, torso gira a la dcha.), 5 impacto (brazo
    extendido, paso adelante con el pie izq., hombro izq. adelantado), 7 aguanta, 10 vuelve a idle."""
    for (f0, a), (f1, b) in zip(STAB_KEYS[:-1], STAB_KEYS[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            t = t * t if f0 == 2 else t * t * (3 - 2 * t)   # el golpe acelera hasta el impacto
            v = {k: a[k] + (b[k] - a[k]) * t for k in a}
            break
    P.loc("hips", y=v["hy"], z=v["hz"])
    hz = HIP_Z + v["hz"]
    # pie izq.: paso adelante entre 1 y 5, vuelve entre 7 y 10 (sube a mitad de cada paso)
    lift = 0.0
    if 1 <= f <= 5:
        lift = 0.07 * math.sin(math.pi * (f - 1) / 4)
    elif 7 <= f <= n:
        lift = 0.05 * math.sin(math.pi * (f - 7) / (n - 7))
    set_legs(P, v["hy"], hz, {"L": (v["lfy"], ANKLE_Z + lift, 0.0), "R": (v["rfy"], ANKLE_Z, v["rfp"])})
    P.rot("hips", z=D(v["hpz"]))
    P.rot("spine", x=D(v["sp"]), z=D(v["spz"]))
    P.rot("chest", x=D(v["ch"]), z=D(v["chz"]))
    P.rot("neck", x=D(v["nk"]), z=D(v["nkz"]))
    P.rot("head", x=D(v["hd"]), z=D(v["hdz"]))
    flashlight_arm(P, up=v["fu"], fore=v["ff"], hand=FIRM_ARM["hand"], yaw=v["fy"])
    P.rot("clavicle.R", z=D(FIRM_CLAVICLE))
    P.rot("clavicle.L", z=D(v["cll"]))
    P.rot("upperarm.L", x=D(v["ua"]), y=D(v["uay"]), z=D(v["uaz"]))
    P.rot("forearm.L", x=D(v["fa"]))
    P.rot("hand.L", x=D(v["hl"]))


def build_actions(rig):
    P = Poser(rig)
    rig.animation_data_create()
    clips = [("idle", 120, lambda f, n: pose_idle(P, f, n)),
             ("walk", 30, lambda f, n: gait(P, f, n, run=False)),     # 1,0 s, zancada 1,4 m -> 1,4 m/s
             ("run", 18, lambda f, n: gait(P, f, n, run=True)),       # 0,6 s, zancada 2,4 m -> 4 m/s
             ("sneak", 28, lambda f, n: gait_sneak(P, f, n)),         # 0,93 s, pasos de 0,6 m -> 1,3 m/s
             ("caught", 30, lambda f, n: pose_caught(P, f, n)),       # 1 s, una vez
             ("stab", 10, lambda f, n: pose_stab(P, f, n))]           # 0,33 s, una vez; impacto en el 5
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
        act.use_cyclic = name not in ("caught", "stab")
        acts.append(act)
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
    retarget_soles(me)
    ob = bpy.data.objects.new("guardia", me)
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
