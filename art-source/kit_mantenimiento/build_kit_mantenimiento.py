"""Construye el kit de muebles y objetos "kit_mantenimiento" desde cero por script.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_kit_mantenimiento.py -- \
      [--blend art-source/kit_mantenimiento/kit_mantenimiento.blend] [--seed 42]

Convenciones:
- Metros, escala aplicada (1, 1, 1).
- Frente de cada objeto hacia -Y (=> +Z en glTF); parte trasera hacia +Y (pared).
- Cada uno de los 8 objetos es raíz independiente con nombre exacto, origen en el centro
  de su base (suelo z=0, centrado en X e Y de su huella).
- Un único material M_kit_mantenimiento con un único atlas JPEG 1024x1024 T_kit_mantenimiento.
- Sin esqueleto ni animaciones.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

TEX = 1024

# Índices de tiles en el atlas 1024x1024
TILE_METAL_GRAY = 0     # (0,0) Metal pintado gris con óxido
TILE_METAL_GREEN = 1    # (1,0) Metal pintado verde oliva con óxido
TILE_WOOD = 2           # (2,0) Madera gruesa gastada/manchada
TILE_DARK_IRON = 3      # (3,0) Hierro oscuro / goma / ruedas
TILE_PLASTIC_GRAY = 4   # (0,1) Plástico gris-azul sucio (carro)
TILE_YELLOW = 5         # (1,1) Plástico amarillo gastado (balde/aviso)
TILE_BLUE_DRUM = 6      # (2,1) Plástico azul de bidón
TILE_RED_WORN = 7       # (3,1) Rojo descolorido (caja herramientas / detalles)
TILE_TRASH_BAG = 8      # (0,2) Bolsa de basura oscura arrugada
TILE_PAPER_CLOTH = 9    # (1,2) Papel higiénico / mopa / trapos sucios
TILE_CHEM_LABEL = 10    # (2,2) Botellas / etiquetas químicas sucias / latas
TILE_BRISTLES = 11      # (3,2) Cerdas de escoba / fibras sucias
TILE_SIGN_FACE = 12     # (0..2, 3) Frente/dorso de letrero_mojado (512x256)
TILE_PEGBOARD = 13      # (2..4, 3) Frente de tablero_herramientas (512x256)

TILE_RECTS = {
    TILE_METAL_GRAY:   (0.00, 0.00, 0.25, 0.25),
    TILE_METAL_GREEN:  (0.25, 0.00, 0.50, 0.25),
    TILE_WOOD:         (0.50, 0.00, 0.75, 0.25),
    TILE_DARK_IRON:    (0.75, 0.00, 1.00, 0.25),
    TILE_PLASTIC_GRAY: (0.00, 0.25, 0.25, 0.50),
    TILE_YELLOW:       (0.25, 0.25, 0.50, 0.50),
    TILE_BLUE_DRUM:    (0.50, 0.25, 0.75, 0.50),
    TILE_RED_WORN:     (0.75, 0.25, 1.00, 0.50),
    TILE_TRASH_BAG:    (0.00, 0.50, 0.25, 0.75),
    TILE_PAPER_CLOTH:  (0.25, 0.50, 0.50, 0.75),
    TILE_CHEM_LABEL:   (0.50, 0.50, 0.75, 0.75),
    TILE_BRISTLES:     (0.75, 0.50, 1.00, 0.75),
    TILE_SIGN_FACE:    (0.00, 0.75, 0.50, 1.00),
    TILE_PEGBOARD:     (0.50, 0.75, 1.00, 1.00),
}

TARGETS = {
    "carro_limpieza":       (1.00, 0.55, 1.05),
    "balde_trapeador":      (0.50, 0.40, 1.30),
    "estante_limpieza":     (1.40, 0.45, 1.80),
    "escoba":               (0.35, 0.20, 1.40),
    "bidones":              (0.60, 0.35, 0.50),
    "banco_trabajo":        (1.60, 0.70, 0.90),
    "letrero_mojado":       (0.32, 0.30, 0.62),
    "tablero_herramientas": (1.20, 0.10, 1.90),
}


def parse_args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    opt = {
        "blend": os.path.join(here, "kit_mantenimiento.blend"),
        "seed": "42",
    }
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


# ================================================================ utilidades de geometría
class PropBuilder:
    """Construye mallas cerradas low-poly sin n-gons ni caras coplanares."""

    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.tile_layer = self.bm.faces.layers.int.new("tile")
        self.uv_mode_layer = self.bm.faces.layers.int.new("uv_mode")

    def _tag(self, faces, tile, uv_mode=0, smooth=False):
        for f in faces:
            f[self.tile_layer] = tile
            f[self.uv_mode_layer] = uv_mode
            f.smooth = smooth

    def _apply_xform(self, verts, rot=None, pivot=None, offset=None, jitter=0.0):
        if rot is not None:
            p = Vector(pivot) if pivot is not None else Vector((0, 0, 0))
            R = Euler(rot, "XYZ").to_matrix().to_4x4()
            M = Matrix.Translation(p) @ R @ Matrix.Translation(-p)
            for v in verts:
                v.co = M @ v.co
        if offset is not None:
            dv = Vector(offset)
            for v in verts:
                v.co += dv
        if jitter > 0.0:
            for v in verts:
                v.co += Vector((
                    self.rng.gauss(0, jitter),
                    self.rng.gauss(0, jitter),
                    self.rng.gauss(0, jitter),
                ))

    def box(self, x, y, z, tile, taper_x=0.0, taper_y=0.0, rot=None, pivot=None,
            offset=None, jitter=0.0, special_front_tile=None, special_back_tile=None):
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        cx = 0.5 * (x[0] + x[1])
        cy = 0.5 * (y[0] + y[1])
        for v in verts:
            sx = v.co.x + 0.5
            sy = v.co.y + 0.5
            sz = v.co.z + 0.5
            px = x[0] + sx * (x[1] - x[0])
            py = y[0] + sy * (y[1] - y[0])
            pz = z[0] + sz * (z[1] - z[0])
            if taper_x:
                px = cx + (px - cx) * (1.0 + taper_x * sz)
            if taper_y:
                py = cy + (py - cy) * (1.0 + taper_y * sz)
            v.co = Vector((px, py, pz))
        faces = list({f for v in verts for f in v.link_faces})
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for f in faces:
            f.normal_update()
            if special_front_tile is not None and f.normal.y < -0.6:
                f[self.tile_layer] = special_front_tile
                f[self.uv_mode_layer] = 1
            elif special_back_tile is not None and f.normal.y > 0.6:
                f[self.tile_layer] = special_back_tile
                f[self.uv_mode_layer] = 1
            else:
                f[self.tile_layer] = tile
                f[self.uv_mode_layer] = 0
            f.smooth = False
        self._apply_xform(verts, rot=rot, pivot=pivot, offset=offset, jitter=jitter)
        return verts, faces

    def cylinder(self, center, r_bot, r_top, height, tile, segs=6, axis="Z",
                 rot=None, pivot=None, jitter=0.0, cap_tile=None):
        """Prisma/cilindro cerrado con tapas trianguladas (0 n-gons)."""
        c = Vector(center)
        verts_bot = []
        verts_top = []
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs + math.pi / segs
            ca, sa = math.cos(ang), math.sin(ang)
            if axis == "Z":
                pb = Vector((r_bot * ca, r_bot * sa, -height * 0.5))
                pt = Vector((r_top * ca, r_top * sa, height * 0.5))
            elif axis == "Y":
                pb = Vector((r_bot * ca, -height * 0.5, r_bot * sa))
                pt = Vector((r_top * ca, height * 0.5, r_top * sa))
            else:
                pb = Vector((-height * 0.5, r_bot * ca, r_bot * sa))
                pt = Vector((height * 0.5, r_top * ca, r_top * sa))
            verts_bot.append(self.bm.verts.new(c + pb))
            verts_top.append(self.bm.verts.new(c + pt))

        faces = []
        side_faces = []
        for i in range(segs):
            j = (i + 1) % segs
            f = self.bm.faces.new([verts_bot[i], verts_bot[j], verts_top[j], verts_top[i]])
            side_faces.append(f)
            faces.append(f)

        if axis == "Z":
            cb = self.bm.verts.new(c + Vector((0, 0, -height * 0.5)))
            ct = self.bm.verts.new(c + Vector((0, 0, height * 0.5)))
        elif axis == "Y":
            cb = self.bm.verts.new(c + Vector((0, -height * 0.5, 0)))
            ct = self.bm.verts.new(c + Vector((0, height * 0.5, 0)))
        else:
            cb = self.bm.verts.new(c + Vector((-height * 0.5, 0, 0)))
            ct = self.bm.verts.new(c + Vector((height * 0.5, 0, 0)))

        cap_faces = []
        for i in range(segs):
            j = (i + 1) % segs
            fb = self.bm.faces.new([cb, verts_bot[j], verts_bot[i]])
            ft = self.bm.faces.new([ct, verts_top[i], verts_top[j]])
            cap_faces.extend([fb, ft])
            faces.extend([fb, ft])

        all_verts = verts_bot + verts_top + [cb, ct]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag(side_faces, tile)
        self._tag(cap_faces, cap_tile if cap_tile is not None else tile)
        self._apply_xform(all_verts, rot=rot, pivot=pivot if pivot is not None else c, jitter=jitter)
        return all_verts, faces

    def pole(self, p0, p1, radius, tile, segs=6, r1=None, jitter=0.0):
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        length = d.length
        if length < 1e-5:
            return [], []
        mid = 0.5 * (v0 + v1)
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        verts, faces = self.cylinder(
            (0, 0, 0), radius, r1 if r1 is not None else radius, length, tile, segs=segs
        )
        M = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        for v in verts:
            v.co = M @ v.co
        if jitter > 0:
            self._apply_xform(verts, jitter=jitter)
        return verts, faces

    def hollow_bucket(self, cx, cy, z0, z1, rx_bot, ry_bot, rx_top, ry_top, wall, tile,
                      segs=6, jitter=0.0, rot_z=0.0):
        """Cubo/balde hueco cerrado y manifold."""
        rings = [
            (rx_bot, ry_bot, z0),
            (rx_top, ry_top, z1),
            (max(0.02, rx_top - wall), max(0.02, ry_top - wall), z1),
            (max(0.02, rx_bot - wall), max(0.02, ry_bot - wall), z0 + max(wall, 0.018)),
        ]
        ring_verts = []
        for rx, ry, z in rings:
            rv = []
            for i in range(segs):
                ang = 2.0 * math.pi * i / segs + math.pi / segs + rot_z
                rv.append(self.bm.verts.new((cx + rx * math.cos(ang), cy + ry * math.sin(ang), z)))
            ring_verts.append(rv)

        faces = []
        for r_idx in range(3):
            r0, r1 = ring_verts[r_idx], ring_verts[r_idx + 1]
            for i in range(segs):
                j = (i + 1) % segs
                faces.append(self.bm.faces.new([r0[i], r0[j], r1[j], r1[i]]))

        c_out = self.bm.verts.new((cx, cy, z0))
        c_in = self.bm.verts.new((cx, cy, z0 + max(wall, 0.018)))
        for i in range(segs):
            j = (i + 1) % segs
            faces.append(self.bm.faces.new([c_out, ring_verts[0][j], ring_verts[0][i]]))
            faces.append(self.bm.faces.new([c_in, ring_verts[3][i], ring_verts[3][j]]))

        all_verts = [v for rv in ring_verts for v in rv] + [c_out, c_in]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag(faces, tile)
        if jitter > 0:
            self._apply_xform(all_verts, jitter=jitter)
        return all_verts, faces

    def hollow_rect_bucket(self, cx, cy, z0, z1, hx_bot, hy_bot, hx_top, hy_top, wall, tile, jitter=0.0):
        """Balde comercial rectangular hueco (silueta tipo WaveBrake, solo 56 tris)."""
        def rect_pts(hx, hy, z):
            return [
                Vector((cx - hx, cy - hy, z)),
                Vector((cx + hx, cy - hy, z)),
                Vector((cx + hx, cy + hy, z)),
                Vector((cx - hx, cy + hy, z)),
            ]
        z_in = z0 + max(wall, 0.020)
        rings = [
            rect_pts(hx_bot, hy_bot, z0),
            rect_pts(hx_top, hy_top, z1),
            rect_pts(hx_top - wall, hy_top - wall, z1),
            rect_pts(hx_bot - wall, hy_bot - wall, z_in),
        ]
        rv = [[self.bm.verts.new(p) for p in r] for r in rings]
        faces = []
        for k in range(3):
            for i in range(4):
                j = (i + 1) % 4
                faces.append(self.bm.faces.new([rv[k][i], rv[k][j], rv[k + 1][j], rv[k + 1][i]]))
        faces.append(self.bm.faces.new([rv[0][3], rv[0][2], rv[0][1], rv[0][0]]))
        faces.append(self.bm.faces.new([rv[3][0], rv[3][1], rv[3][2], rv[3][3]]))
        all_verts = [v for r in rv for v in r]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag(faces, tile)
        if jitter > 0:
            self._apply_xform(all_verts, jitter=jitter)
        return all_verts, faces

    def lumpy_bag(self, cx, cy, z0, z1, rx, ry, tile, segs=6, jitter=0.007):
        profile = [
            (0.84, 0.86, 0.00),
            (1.07, 1.05, 0.30),
            (0.99, 0.96, 0.66),
            (0.78, 0.74, 1.00),
        ]
        ring_verts = []
        for sx, sy, t in profile:
            z = z0 + t * (z1 - z0)
            rv = []
            for i in range(segs):
                ang = 2.0 * math.pi * i / segs
                wob = 1.0 + self.rng.uniform(-0.07, 0.07)
                rv.append(self.bm.verts.new((cx + rx * sx * wob * math.cos(ang),
                                             cy + ry * sy * wob * math.sin(ang), z)))
            ring_verts.append(rv)
        faces = []
        for k in range(len(ring_verts) - 1):
            r0, r1 = ring_verts[k], ring_verts[k + 1]
            for i in range(segs):
                j = (i + 1) % segs
                faces.append(self.bm.faces.new([r0[i], r0[j], r1[j], r1[i]]))
        cb = self.bm.verts.new((cx, cy, z0))
        ct = self.bm.verts.new((cx, cy, z1))
        for i in range(segs):
            j = (i + 1) % segs
            faces.append(self.bm.faces.new([cb, ring_verts[0][j], ring_verts[0][i]]))
            faces.append(self.bm.faces.new([ct, ring_verts[-1][i], ring_verts[-1][j]]))
        all_verts = [v for rv in ring_verts for v in rv] + [cb, ct]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag(faces, tile)
        if jitter > 0:
            self._apply_xform(all_verts, jitter=jitter)
        return all_verts, faces

    def spray_bottle(self, cx, cy, z0, h, tile_body, tile_head, rot_z=0.0):
        r = h * 0.165
        body_h = h * 0.64
        neck_h = h * 0.17
        piv = Vector((cx, cy, z0))
        rot = (0.0, 0.0, rot_z)
        self.cylinder((cx, cy, z0 + body_h * 0.5 - 0.004), r, r * 0.78, body_h + 0.008,
                      tile_body, segs=5, rot=rot, pivot=piv)
        self.cylinder((cx, cy, z0 + body_h + neck_h * 0.5 - 0.005), r * 0.42, r * 0.36, neck_h + 0.010,
                      tile_head, segs=4, rot=rot, pivot=piv)
        hz0 = z0 + body_h + neck_h - 0.005
        hz1 = z0 + h
        self.box((cx - r * 0.45, cx + r * 0.45), (cy - r * 1.45, cy + r * 0.75), (hz0, hz1),
                 tile_head, rot=rot, pivot=piv)

    def gallon_jug(self, cx, cy, z0, w, d, h, tile_body, tile_cap, rot_z=0.0):
        """Galón químico sin caras coplanares entre cuerpo, hombro, asa y tapón."""
        piv = Vector((cx, cy, z0))
        rot = (0.0, 0.0, rot_z)
        body_h = h * 0.72
        sh_h = h * 0.20
        self.box((cx - w * 0.5, cx + w * 0.5), (cy - d * 0.5, cy + d * 0.5),
                 (z0 - 0.005, z0 + body_h), tile_body, rot=rot, pivot=piv, jitter=0.0015)
        self.box((cx - w * 0.47, cx + w * 0.47), (cy - d * 0.47, cy + d * 0.47),
                 (z0 + body_h - 0.006, z0 + body_h + sh_h), tile_body,
                 taper_x=-0.36, taper_y=-0.34, rot=rot, pivot=piv)
        nx = cx - w * 0.16
        self.cylinder((nx, cy, z0 + body_h + sh_h + (h - body_h - sh_h) * 0.5 - 0.006),
                      min(w, d) * 0.15, min(w, d) * 0.14, h - body_h - sh_h + 0.012,
                      tile_cap, segs=5, rot=rot, pivot=piv)
        hx0 = cx + w * 0.10
        hx1 = cx + w * 0.44
        self.box((hx0, hx1), (cy - d * 0.15, cy + d * 0.15),
                 (z0 + body_h + sh_h * 0.56, z0 + body_h + sh_h * 0.92),
                 tile_body, rot=rot, pivot=piv)
        self.box((hx1 - w * 0.11, hx1 - 0.004), (cy - d * 0.11, cy + d * 0.11),
                 (z0 + body_h - 0.008, z0 + body_h + sh_h * 0.64),
                 tile_body, rot=rot, pivot=piv)

    def normalize_bounds(self, target_w, target_d, target_h):
        xs = [v.co.x for v in self.bm.verts]
        ys = [v.co.y for v in self.bm.verts]
        zs = [v.co.z for v in self.bm.verts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        min_z, max_z = min(zs), max(zs)
        cx = 0.5 * (min_x + max_x)
        cy = 0.5 * (min_y + max_y)
        sx = target_w / max(max_x - min_x, 1e-5)
        sy = target_d / max(max_y - min_y, 1e-5)
        sz = target_h / max(max_z - min_z, 1e-5)
        for v in self.bm.verts:
            v.co.x = (v.co.x - cx) * sx
            v.co.y = (v.co.y - cy) * sy
            v.co.z = (v.co.z - min_z) * sz

    def to_object(self, name, material, rng, special_bounds=None):
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()

        assign_uvs(me, rng, special_bounds=special_bounds)
        for attr_name in ("tile", "uv_mode"):
            if attr_name in me.attributes:
                me.attributes.remove(me.attributes[attr_name])

        me.materials.append(material)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def assign_uvs(me, rng, special_bounds=None):
    uv_layer = me.uv_layers.new(name="UVMap")
    tile_attr = me.attributes["tile"].data
    mode_attr = me.attributes["uv_mode"].data
    PAD = 0.012

    for poly in me.polygons:
        t = tile_attr[poly.index].value
        mode = mode_attr[poly.index].value
        u0, v0, u1, v1 = TILE_RECTS[t]
        co = [me.vertices[me.loops[li].vertex_index].co for li in poly.loop_indices]

        if mode == 1 and special_bounds is not None and t in special_bounds:
            bx0, bx1, bz0, bz1 = special_bounds[t]
            bw = max(bx1 - bx0, 1e-4)
            bh = max(bz1 - bz0, 1e-4)
            pu0, pv0, pu1, pv1 = u0 + 0.006, v0 + 0.006, u1 - 0.006, v1 - 0.006
            flip_x = poly.normal.y > 0.0
            for li, c in zip(poly.loop_indices, co):
                fx = (c.x - bx0) / bw
                if flip_x:
                    fx = 1.0 - fx
                fz = (c.z - bz0) / bh
                fx = min(max(fx, 0.0), 1.0)
                fz = min(max(fz, 0.0), 1.0)
                uv_layer.data[li].uv = (pu0 + fx * (pu1 - pu0), pv0 + fz * (pv1 - pv0))
            continue

        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        a_idx, b_idx = [(1, 2), (0, 2), (0, 1)][ax]
        pa = [c[a_idx] for c in co]
        pb = [c[b_idx] for c in co]
        min_a, max_a = min(pa), max(pa)
        min_b, max_b = min(pb), max(pb)
        span_a = max_a - min_a
        span_b = max_b - min_b

        pu0, pv0 = u0 + PAD, v0 + PAD
        pw = (u1 - u0) - 2.0 * PAD
        ph = (v1 - v0) - 2.0 * PAD

        scale = 0.24
        wa, wb = span_a * scale, span_b * scale
        sa = (pw / max(span_a, 1e-5)) if wa > pw else scale
        sb = (ph / max(span_b, 1e-5)) if wb > ph else scale
        wa, wb = min(wa, pw), min(wb, ph)

        if wa < 0.008 and span_a > 1e-6:
            sa = 0.008 / span_a
            wa = 0.008
        if wb < 0.008 and span_b > 1e-6:
            sb = 0.008 / span_b
            wb = 0.008

        ou = pu0 + rng.uniform(0.0, max(0.0, pw - wa))
        ov = pv0 + rng.uniform(0.0, max(0.0, ph - wb))
        for li, xa, xb in zip(poly.loop_indices, pa, pb):
            uu = min(max(ou + (xa - min_a) * sa, pu0), pu0 + pw)
            vv = min(max(ov + (xb - min_b) * sb, pv0), pv0 + ph)
            uv_layer.data[li].uv = (uu, vv)


# ================================================================ 8 objetos del kit
def build_carro_limpieza(rng, mat):
    """1. carro_limpieza — 1.00 x 0.55 x 1.05 m."""
    b = PropBuilder(rng)
    b.box((-0.50, 0.42), (-0.275, 0.275), (0.11, 0.17), TILE_PLASTIC_GRAY, jitter=0.002)
    for y_s in (-0.205, 0.205):
        b.cylinder((0.30, y_s, 0.075), 0.075, 0.075, 0.044, TILE_DARK_IRON, segs=5, axis="Y")
        b.box((0.275, 0.325), (y_s - 0.028, y_s + 0.028), (0.068, 0.125), TILE_METAL_GRAY)
        b.cylinder((-0.40, y_s, 0.05), 0.05, 0.05, 0.036, TILE_DARK_IRON, segs=5, axis="Y")
        b.box((-0.42, -0.38), (y_s - 0.023, y_s + 0.023), (0.045, 0.125), TILE_METAL_GRAY)

    for px in (-0.125, 0.245):
        for py in (-0.235, 0.235):
            b.box((px - 0.020, px + 0.020), (py - 0.020, py + 0.020),
                  (0.155, 0.905), TILE_PLASTIC_GRAY, jitter=0.001)

    b.box((-0.155, 0.275), (-0.260, 0.260), (0.50, 0.54), TILE_PLASTIC_GRAY, jitter=0.0015)
    b.box((-0.100, 0.220), (0.228, 0.254), (0.532, 0.585), TILE_PLASTIC_GRAY)

    b.box((-0.165, 0.285), (-0.268, 0.268), (0.85, 0.90), TILE_PLASTIC_GRAY, jitter=0.0015)
    b.box((-0.100, 0.220), (0.235, 0.260), (0.892, 0.955), TILE_PLASTIC_GRAY)
    b.box((-0.158, -0.132), (-0.210, 0.210), (0.892, 0.948), TILE_PLASTIC_GRAY)

    for py in (-0.21, 0.21):
        b.pole((0.245, py, 0.88), (0.48, py, 0.985), 0.015, TILE_PLASTIC_GRAY, segs=4)
    b.pole((0.48, -0.236, 0.985), (0.48, 0.236, 0.985), 0.017, TILE_DARK_IRON, segs=5)
    b.box((0.265, 0.465), (-0.195, 0.195), (0.945, 0.985), TILE_PLASTIC_GRAY,
          rot=(0.0, 0.15, 0.0), pivot=(0.265, 0.0, 0.965))

    b.lumpy_bag(0.37, 0.0, 0.162, 0.955, 0.125, 0.19, TILE_TRASH_BAG, segs=5, jitter=0.006)

    # Balde amarillo delantero (rectangular hueco -> limpio y menos tris)
    b.hollow_rect_bucket(-0.32, 0.01, 0.162, 0.44, 0.112, 0.120, 0.142, 0.150, 0.022,
                         TILE_YELLOW, jitter=0.002)
    b.pole((-0.32, -0.138, 0.425), (-0.20, -0.02, 0.472), 0.007, TILE_METAL_GRAY, segs=4)
    b.pole((-0.32, 0.138, 0.425), (-0.20, 0.02, 0.472), 0.007, TILE_METAL_GRAY, segs=4)
    b.pole((-0.20, -0.04, 0.472), (-0.20, 0.04, 0.472), 0.009, TILE_DARK_IRON, segs=4)

    # Bandeja media: 3 rollos + trapo (sin caras coplanares con la bandeja!)
    b.cylinder((-0.04, 0.06, 0.593), 0.055, 0.055, 0.118, TILE_PAPER_CLOTH, segs=5)
    b.cylinder((0.08, 0.08, 0.593), 0.055, 0.055, 0.118, TILE_PAPER_CLOTH, segs=5)
    b.cylinder((0.02, 0.07, 0.703), 0.054, 0.054, 0.114, TILE_PAPER_CLOTH, segs=5)
    b.box((0.095, 0.215), (-0.268, -0.05), (0.534, 0.568), TILE_PAPER_CLOTH, jitter=0.002)
    b.box((0.105, 0.205), (-0.275, -0.246), (0.37, 0.556), TILE_PAPER_CLOTH, jitter=0.003)

    # Bandeja superior: 2 botellas de spray + galón + rollo
    b.spray_bottle(-0.05, -0.08, 0.896, 0.16, TILE_BLUE_DRUM, TILE_RED_WORN, rot_z=0.3)
    b.spray_bottle(0.08, -0.05, 0.896, 0.155, TILE_CHEM_LABEL, TILE_YELLOW, rot_z=-0.4)
    b.gallon_jug(0.16, 0.10, 0.896, 0.13, 0.11, 0.155, TILE_CHEM_LABEL, TILE_RED_WORN, rot_z=0.15)
    b.cylinder((-0.07, 0.12, 0.960), 0.045, 0.045, 0.132, TILE_PAPER_CLOTH, segs=5)

    b.normalize_bounds(*TARGETS["carro_limpieza"])
    return b.to_object("carro_limpieza", mat, rng)


def build_balde_trapeador(rng, mat):
    """2. balde_trapeador — 0.50 x 0.40 x 1.30 m."""
    b = PropBuilder(rng)
    # 4 rueditas pequeñas (soportes terminan en z=0.068, dentro del fondo sólido del balde)
    for wx in (-0.165, 0.165):
        for wy in (-0.125, 0.125):
            b.cylinder((wx, wy, 0.028), 0.028, 0.028, 0.026, TILE_DARK_IRON, segs=5, axis="Y")
            b.box((wx - 0.016, wx + 0.016), (wy - 0.017, wy + 0.017), (0.025, 0.068), TILE_METAL_GRAY)

    b.hollow_rect_bucket(0.0, 0.0, 0.054, 0.40, 0.195, 0.155, 0.248, 0.198, 0.026,
                         TILE_YELLOW, jitter=0.0015)

    b.box((-0.238, -0.025), (-0.165, 0.165), (0.375, 0.585), TILE_YELLOW, taper_x=-0.10, jitter=0.0015)
    b.box((-0.205, -0.058), (-0.125, 0.125), (0.565, 0.615), TILE_DARK_IRON)
    b.pole((-0.14, -0.155, 0.47), (-0.21, -0.18, 0.72), 0.011, TILE_METAL_GRAY, segs=4)
    b.pole((-0.20, -0.178, 0.68), (-0.225, -0.188, 0.80), 0.018, TILE_DARK_IRON, segs=5)

    b.cylinder((0.035, -0.01, 0.235), 0.105, 0.055, 0.22, TILE_PAPER_CLOTH, segs=6, jitter=0.007)
    b.box((-0.045, 0.125), (-0.085, 0.075), (0.145, 0.315), TILE_BRISTLES, taper_x=-0.24, jitter=0.005)
    b.box((-0.01, 0.085), (-0.042, 0.042), (0.31, 0.38), TILE_RED_WORN,
          rot=(0.06, 0.18, 0.0), pivot=(0.04, 0.0, 0.33))

    p_bot = Vector((0.035, -0.02, 0.32))
    p_top = Vector((0.22, 0.08, 1.29))
    b.pole(p_bot, p_top, 0.015, TILE_WOOD, segs=5)
    b.pole(p_bot.lerp(p_top, 0.90), p_top + Vector((0.004, 0.002, 0.012)), 0.019, TILE_RED_WORN, segs=5)

    b.normalize_bounds(*TARGETS["balde_trapeador"])
    return b.to_object("balde_trapeador", mat, rng)


def build_estante_limpieza(rng, mat):
    """3. estante_limpieza — 1.40 x 0.45 x 1.80 m."""
    b = PropBuilder(rng)
    W, D, H = 1.40, 0.45, 1.80
    hw, hd = W * 0.5, D * 0.5
    post = 0.038

    for sx in (-1, 1):
        for sy in (-1, 1):
            px0 = sx * (hw - post) if sx > 0 else -hw
            px1 = hw if sx > 0 else -hw + post
            py0 = sy * (hd - post) if sy > 0 else -hd
            py1 = hd if sy > 0 else -hd + post
            b.box((px0, px1), (py0, py1), (0.0, H), TILE_METAL_GRAY, jitter=0.0015)

    b.pole((-hw + 0.028, hd - 0.022, 0.16), (hw - 0.028, hd - 0.022, 1.66), 0.009, TILE_METAL_GREEN, segs=4)
    b.pole((hw - 0.028, hd - 0.010, 0.16), (-hw + 0.028, hd - 0.010, 1.66), 0.009, TILE_METAL_GREEN, segs=4)

    shelf_zs = [0.14, 0.65, 1.16, 1.66]
    for i, sz in enumerate(shelf_zs):
        tilt = (rng.uniform(-0.006, 0.006), rng.uniform(-0.005, 0.005), 0.0)
        b.box((-hw + 0.012, hw - 0.012), (-hd + 0.012, hd - 0.012), (sz - 0.032, sz),
              TILE_METAL_GRAY if i % 2 == 0 else TILE_METAL_GREEN,
              rot=tilt, pivot=(0.0, 0.0, sz), jitter=0.0015)

    # Balda 1: galones y latas de pintura
    z1 = 0.136
    b.gallon_jug(-0.50, -0.02, z1, 0.21, 0.17, 0.34, TILE_BLUE_DRUM, TILE_RED_WORN, rot_z=0.08)
    b.gallon_jug(-0.24, 0.03, z1, 0.20, 0.16, 0.32, TILE_YELLOW, TILE_DARK_IRON, rot_z=-0.12)
    b.gallon_jug(0.02, -0.03, z1, 0.19, 0.15, 0.30, TILE_CHEM_LABEL, TILE_BLUE_DRUM, rot_z=0.18)
    b.cylinder((0.30, -0.02, z1 + 0.108), 0.095, 0.095, 0.228, TILE_CHEM_LABEL, segs=5, cap_tile=TILE_METAL_GRAY)
    b.cylinder((0.52, 0.02, z1 + 0.098), 0.09, 0.09, 0.208, TILE_RED_WORN, segs=5, cap_tile=TILE_METAL_GRAY)
    b.cylinder((0.49, 0.01, z1 + 0.275), 0.074, 0.074, 0.165, TILE_METAL_GREEN, segs=5,
               rot=(0.04, -0.05, 0.2), cap_tile=TILE_METAL_GRAY)

    # Balda 2: pila de 5 rollos de papel, caja y trapos
    z2 = 0.646
    for rx in (-0.54, -0.41, -0.28):
        b.cylinder((rx, -0.02, z2 + 0.058), 0.058, 0.058, 0.128, TILE_PAPER_CLOTH, segs=5)
    for rx in (-0.47, -0.34):
        b.cylinder((rx, 0.00, z2 + 0.178), 0.058, 0.058, 0.126, TILE_PAPER_CLOTH, segs=5)
    b.box((-0.14, 0.24), (-0.15, 0.15), (z2 - 0.006, z2 + 0.22), TILE_WOOD,
          rot=(0.0, 0.0, 0.05), pivot=(0.05, 0.0, z2), jitter=0.002)
    b.box((0.32, 0.60), (-0.16, 0.14), (z2 - 0.006, z2 + 0.072), TILE_PAPER_CLOTH, jitter=0.004)
    b.box((0.35, 0.56), (-0.215, -0.105), (z2 + 0.052, z2 + 0.102), TILE_CHEM_LABEL, jitter=0.004)
    b.box((0.38, 0.53), (-0.226, -0.184), (z2 - 0.16, z2 + 0.062), TILE_PAPER_CLOTH, jitter=0.004)

    # Balda 3: sprays, botellas y galón
    z3 = 1.155
    b.spray_bottle(-0.54, -0.05, z3, 0.25, TILE_BLUE_DRUM, TILE_RED_WORN, rot_z=0.25)
    b.spray_bottle(-0.37, 0.02, z3, 0.23, TILE_YELLOW, TILE_DARK_IRON, rot_z=-0.3)
    b.cylinder((-0.20, -0.03, z3 + 0.125), 0.052, 0.042, 0.265, TILE_CHEM_LABEL, segs=5, cap_tile=TILE_RED_WORN)
    b.cylinder((-0.05, 0.04, z3 + 0.105), 0.048, 0.040, 0.225, TILE_RED_WORN, segs=5, cap_tile=TILE_DARK_IRON)
    b.cylinder((0.15, -0.04, z3 + 0.036), 0.045, 0.038, 0.22, TILE_BLUE_DRUM, segs=5, axis="X",
               rot=(0.0, 0.0, 0.35), cap_tile=TILE_YELLOW)
    b.gallon_jug(0.45, 0.0, z3, 0.20, 0.15, 0.31, TILE_CHEM_LABEL, TILE_RED_WORN, rot_z=-0.15)

    # Balda 4: lata, rollos y caja roja
    z4 = 1.655
    b.cylinder((-0.46, 0.0, z4 + 0.062), 0.08, 0.08, 0.138, TILE_METAL_GRAY, segs=5)
    b.cylinder((-0.22, -0.01, z4 + 0.058), 0.06, 0.06, 0.128, TILE_PAPER_CLOTH, segs=5)
    b.box((0.18, 0.56), (-0.13, 0.13), (z4 - 0.006, z4 + 0.135), TILE_RED_WORN,
          rot=(0.0, 0.0, -0.06), pivot=(0.37, 0.0, z4), jitter=0.002)

    b.normalize_bounds(*TARGETS["estante_limpieza"])
    return b.to_object("estante_limpieza", mat, rng)


def build_escoba(rng, mat):
    """4. escoba — 0.35 x 0.20 x 1.40 m."""
    b = PropBuilder(rng)
    # Escoba en lado izquierdo (-X: -0.175..+0.020, separada 8 mm en el suelo de la pala!)
    b.box((-0.175, 0.020), (-0.095, -0.015), (0.0, 0.132), TILE_BRISTLES,
          taper_x=-0.18, taper_y=-0.22, jitter=0.003)
    b.box((-0.155, 0.005), (-0.085, -0.020), (0.122, 0.172), TILE_RED_WORN, jitter=0.002)
    p0 = Vector((-0.072, -0.05, 0.155))
    p1 = Vector((-0.025, 0.085, 1.335))
    b.pole(p0, p1, 0.014, TILE_WOOD, segs=5)
    b.pole(p1 - (p1 - p0).normalized() * 0.012, p1 + (p1 - p0).normalized() * 0.075, 0.020, TILE_RED_WORN, segs=5)

    # Pala recogedora en lado derecho (+X) — cero caras coplanares entre base, respaldo y laterales
    piv = (0.105, -0.055, 0.0)
    b.box((0.032, 0.176), (-0.100, -0.038), (0.000, 0.024), TILE_METAL_GRAY,
          rot=(0.0, 0.0, -0.15), pivot=piv)
    b.box((0.044, 0.164), (-0.062, -0.042), (0.014, 0.172), TILE_METAL_GRAY,
          rot=(0.18, 0.0, -0.15), pivot=piv)
    b.box((0.034, 0.052), (-0.096, -0.048), (0.019, 0.155), TILE_METAL_GRAY,
          rot=(0.15, 0.0, -0.15), pivot=piv)
    b.box((0.156, 0.174), (-0.096, -0.048), (0.019, 0.155), TILE_METAL_GRAY,
          rot=(0.15, 0.0, -0.15), pivot=piv)
    # Mango de la pala inclinado hasta tocar el palo de la escoba
    q0 = Vector((0.102, -0.035, 0.14))
    q1 = Vector((-0.042, 0.048, 0.89))
    b.pole(q0, q1, 0.011, TILE_METAL_GRAY, segs=5)
    b.pole(q1 - (q1 - q0).normalized() * 0.015, q1 + (q1 - q0).normalized() * 0.09, 0.017, TILE_DARK_IRON, segs=5)

    b.normalize_bounds(*TARGETS["escoba"])
    return b.to_object("escoba", mat, rng)


def _add_jerrycan(b, center, rot_euler, tile_body, tile_cap):
    cx, cy, cz = center
    piv = Vector((cx, cy, cz))
    w, d, h = 0.27, 0.22, 0.45
    b.box((cx - w * 0.5, cx + w * 0.5), (cy - d * 0.5, cy + d * 0.5),
          (cz, cz + h * 0.78), tile_body, rot=rot_euler, pivot=piv, jitter=0.0015)
    b.box((cx - w * 0.47, cx + w * 0.47), (cy - d * 0.47, cy + d * 0.47),
          (cz + h * 0.75, cz + h * 0.94), tile_body,
          taper_x=-0.22, taper_y=-0.25, rot=rot_euler, pivot=piv)
    for rz in (0.12, 0.24):
        b.box((cx - w * 0.525, cx + w * 0.525), (cy - d * 0.525, cy + d * 0.525),
              (cz + rz, cz + rz + 0.025), tile_body, rot=rot_euler, pivot=piv)
    # Asa puente (poste vertical sube hasta 0.96, dentro del puente 0.92..1.04 -> 0 coplanares con hombro 0.94!)
    b.box((cx + 0.01, cx + w * 0.41), (cy - 0.034, cy + 0.034),
          (cz + h * 0.92, cz + h * 1.04), tile_body, rot=rot_euler, pivot=piv)
    b.box((cx + w * 0.28, cx + w * 0.39), (cy - 0.025, cy + 0.025),
          (cz + h * 0.80, cz + h * 0.96), tile_body, rot=rot_euler, pivot=piv)
    b.cylinder((cx - w * 0.24, cy, cz + h * 0.99), 0.034, 0.034, 0.06,
               tile_cap, segs=5, rot=rot_euler, pivot=piv)


def build_bidones(rng, mat):
    """5. bidones — 0.60 x 0.35 x 0.50 m."""
    b = PropBuilder(rng)
    _add_jerrycan(b, (-0.16, 0.02, 0.0), (0.0, 0.0, 0.14), TILE_BLUE_DRUM, TILE_RED_WORN)
    _add_jerrycan(b, (0.28, -0.02, 0.08), (0.16, -1.08, -0.25), TILE_BLUE_DRUM, TILE_YELLOW)
    b.normalize_bounds(*TARGETS["bidones"])
    return b.to_object("bidones", mat, rng)


def build_banco_trabajo(rng, mat):
    """6. banco_trabajo — 1.60 x 0.70 x 0.90 m."""
    b = PropBuilder(rng)
    W, D = 1.60, 0.70
    hw, hd = W * 0.5, D * 0.5
    top_z = 0.74
    slab_t = 0.065

    # Tablero de madera gruesa (superficie central completamente despejada y horizontal)
    b.box((-hw, hw), (-hd, hd), (top_z - slab_t, top_z), TILE_WOOD, jitter=0.0005)
    # Faldón metálico remetido bajo el tablero (penetra 8 mm en el tablero)
    b.box((-hw + 0.045, hw - 0.045), (-hd + 0.045, hd - 0.045),
          (top_z - slab_t - 0.055, top_z - slab_t + 0.008), TILE_METAL_GREEN)

    # 4 patas metálicas remetidas respecto al faldón (0 coplanares)
    leg = 0.055
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx = sx * (hw - 0.085)
            ly = sy * (hd - 0.085)
            b.box((lx - leg * 0.5, lx + leg * 0.5), (ly - leg * 0.5, ly + leg * 0.5),
                  (0.0, top_z - slab_t + 0.004), TILE_METAL_GREEN, jitter=0.001)

    # Estante metálico inferior (remetido respecto a caras externas de las patas)
    b.box((-hw + 0.065, hw - 0.065), (-hd + 0.065, hd - 0.065), (0.18, 0.215), TILE_METAL_GRAY, jitter=0.0015)
    b.cylinder((-0.45, 0.02, 0.302), 0.085, 0.085, 0.188, TILE_CHEM_LABEL, segs=5, cap_tile=TILE_METAL_GRAY)

    # --- Tornillo de banco (esquina delantera izquierda, offsets ≥4 mm entre piezas) ---
    vx, vy = -0.63, -0.24
    b.box((vx - 0.090, vx + 0.090), (vy - 0.082, vy + 0.082), (top_z - 0.006, top_z + 0.036), TILE_DARK_IRON)
    b.box((vx - 0.074, vx + 0.074), (vy + 0.012, vy + 0.076), (top_z + 0.028, top_z + 0.146), TILE_DARK_IRON)
    b.box((vx - 0.078, vx + 0.078), (vy - 0.092, vy - 0.026), (top_z + 0.028, top_z + 0.140), TILE_METAL_GRAY)
    b.box((vx - 0.034, vx + 0.034), (vy - 0.098, vy + 0.084), (top_z + 0.048, top_z + 0.090), TILE_DARK_IRON)
    b.pole((vx, vy - 0.082, top_z + 0.070), (vx, vy - 0.145, top_z + 0.070), 0.014, TILE_METAL_GRAY, segs=5)
    b.pole((vx - 0.095, vy - 0.135, top_z + 0.045), (vx + 0.095, vy - 0.135, top_z + 0.095),
           0.009, TILE_METAL_GRAY, segs=4)

    # --- Caja de herramientas roja (lado derecho, z hasta 0.90) ---
    tx0, tx1 = 0.34, 0.75
    ty0, ty1 = -0.02, 0.24
    b.box((tx0, tx1), (ty0, ty1), (top_z - 0.006, top_z + 0.106), TILE_RED_WORN, jitter=0.0015)
    b.box((tx0 - 0.004, tx1 + 0.004), (ty0 - 0.004, ty1 + 0.004),
          (top_z + 0.100, top_z + 0.144), TILE_RED_WORN, taper_y=-0.38, jitter=0.001)
    for cx_c in (tx0 + 0.09, tx1 - 0.09):
        b.box((cx_c - 0.018, cx_c + 0.018), (ty0 - 0.014, ty0 + 0.006),
              (top_z + 0.074, top_z + 0.116), TILE_METAL_GRAY)
    b.box((tx0 + 0.118, tx1 - 0.118), (0.093, 0.127), (top_z + 0.148, top_z + 0.166), TILE_DARK_IRON)
    b.box((tx0 + 0.124, tx0 + 0.142), (0.099, 0.121), (top_z + 0.130, top_z + 0.154), TILE_DARK_IRON)
    b.box((tx1 - 0.142, tx1 - 0.124), (0.099, 0.121), (top_z + 0.130, top_z + 0.154), TILE_DARK_IRON)

    # --- Herramientas en los bordes (centro x:-0.30..+0.25 despejado) ---
    b.pole((-0.66, 0.12, top_z + 0.010), (-0.42, 0.23, top_z + 0.010), 0.013, TILE_WOOD, segs=4)
    b.box((-0.46, -0.39), (0.16, 0.28), (top_z - 0.005, top_z + 0.036), TILE_DARK_IRON,
          rot=(0.0, 0.0, 0.42), pivot=(-0.42, 0.22, top_z))
    b.box((0.37, 0.62), (-0.21, -0.182), (top_z - 0.004, top_z + 0.011), TILE_METAL_GRAY,
          rot=(0.0, 0.0, -0.18), pivot=(0.49, -0.195, top_z))
    b.box((0.34, 0.395), (-0.232, -0.163), (top_z - 0.006, top_z + 0.016), TILE_METAL_GRAY,
          rot=(0.0, 0.0, -0.18), pivot=(0.49, -0.195, top_z))
    b.pole((0.42, -0.28, top_z + 0.008), (0.52, -0.25, top_z + 0.008), 0.012, TILE_YELLOW, segs=5)
    b.pole((0.51, -0.253, top_z + 0.008), (0.67, -0.205, top_z + 0.008), 0.005, TILE_METAL_GRAY, segs=4)

    b.normalize_bounds(*TARGETS["banco_trabajo"])
    return b.to_object("banco_trabajo", mat, rng)


def build_letrero_mojado(rng, mat):
    """7. letrero_mojado — 0.32 x 0.30 x 0.62 m."""
    b = PropBuilder(rng)
    ang = 0.225
    panel_h = 0.56
    # Hoja delantera y hoja trasera
    b.box((-0.16, 0.16), (-0.15, -0.132), (0.0, panel_h), TILE_YELLOW,
          taper_x=-0.26, rot=(-ang, 0.0, 0.0), pivot=(0.0, -0.14, 0.0),
          special_front_tile=TILE_SIGN_FACE)
    b.box((-0.16, 0.16), (0.132, 0.15), (0.0, panel_h), TILE_YELLOW,
          taper_x=-0.26, rot=(ang, 0.0, 0.0), pivot=(0.0, 0.14, 0.0),
          special_back_tile=TILE_SIGN_FACE)
    # Puente superior con hueco de asa (postes remetidos 3 mm en X e Y -> 0 coplanares)
    b.box((-0.112, -0.075), (-0.019, 0.019), (0.535, 0.598), TILE_YELLOW)
    b.box((0.075, 0.112), (-0.019, 0.019), (0.535, 0.598), TILE_YELLOW)
    b.box((-0.116, 0.116), (-0.023, 0.023), (0.592, 0.620), TILE_YELLOW)
    # Barra tope interior
    b.box((-0.09, 0.09), (-0.095, 0.095), (0.22, 0.24), TILE_DARK_IRON)

    b.normalize_bounds(*TARGETS["letrero_mojado"])
    special_bounds = {TILE_SIGN_FACE: (-0.16, 0.16, 0.0, 0.56)}
    return b.to_object("letrero_mojado", mat, rng, special_bounds=special_bounds)


def build_tablero_herramientas(rng, mat):
    """8. tablero_herramientas — 1.20 x 0.10 x 1.90 m."""
    b = PropBuilder(rng)
    W, D, H = 1.20, 0.10, 1.90
    hw = W * 0.5

    # Pies cortos en la base (z: 0.0..0.042, y: -0.05..+0.05) + postes encima (z: 0.036..H)
    for sx in (-1, 1):
        px0 = sx * (hw - 0.045) if sx > 0 else -hw
        px1 = hw if sx > 0 else -hw + 0.045
        b.box((px0, px1), (-0.050, 0.050), (0.0, 0.042), TILE_METAL_GRAY)
        b.box((px0 + 0.003, px1 - 0.003), (-0.020, 0.024), (0.036, H), TILE_METAL_GRAY, jitter=0.0008)

    # Travesaños horizontales (grosor Y distinto a postes -> 0 coplanares)
    b.box((-hw + 0.025, hw - 0.025), (-0.012, 0.016), (0.20, 0.24), TILE_METAL_GRAY)
    b.box((-hw + 0.025, hw - 0.025), (-0.024, 0.028), (0.50, 0.545), TILE_METAL_GREEN)
    b.box((-hw + 0.025, hw - 0.025), (-0.024, 0.028), (H - 0.046, H - 0.004), TILE_METAL_GREEN)

    # Panel perforado principal (z: 0.538..1.862, cara frontal -Y = TILE_PEGBOARD)
    b.box((-hw + 0.036, hw - 0.036), (-0.010, 0.016), (0.538, H - 0.038), TILE_WOOD,
          special_front_tile=TILE_PEGBOARD)

    # Bandeja frontal estrecha (labio frontal desplazado en X e Y -> 0 coplanares)
    b.box((-hw + 0.052, hw - 0.052), (-0.048, -0.006), (0.506, 0.528), TILE_METAL_GRAY)
    b.box((-hw + 0.056, hw - 0.056), (-0.045, -0.034), (0.522, 0.556), TILE_METAL_GRAY)

    # --- Herramientas 3D colgadas del frente (sin caras coplanares entre piezas) ---
    # 1. Serrucho izquierda
    b.box((-0.425, -0.315), (-0.042, -0.004), (1.58, 1.72), TILE_WOOD)
    b.box((-0.440, -0.330), (-0.028, -0.007), (1.16, 1.60), TILE_METAL_GRAY, taper_x=0.35)

    # 2. Llave inglesa centro-derecha
    b.box((0.085, 0.125), (-0.032, -0.005), (1.32, 1.66), TILE_METAL_GRAY)
    b.box((0.065, 0.145), (-0.039, -0.007), (1.63, 1.71), TILE_METAL_GRAY)
    b.box((0.072, 0.138), (-0.039, -0.007), (1.28, 1.35), TILE_METAL_GRAY)

    # 3. Martillo arriba-derecha
    b.box((0.365, 0.405), (-0.036, -0.005), (1.24, 1.65), TILE_WOOD)
    b.box((0.295, 0.475), (-0.046, -0.007), (1.61, 1.69), TILE_DARK_IRON)

    # 4. Dos destornilladores abajo-derecha
    for dx_s, t_handle in ((0.27, TILE_RED_WORN), (0.38, TILE_YELLOW)):
        b.box((dx_s - 0.018, dx_s + 0.018), (-0.040, -0.005), (0.94, 1.08), t_handle)
        b.box((dx_s - 0.006, dx_s + 0.006), (-0.026, -0.007), (0.72, 0.95), TILE_METAL_GRAY)

    # 5. Alicates abajo-izquierda (extremos separados 6 mm -> 0 vértices duplicados)
    b.pole((-0.40, -0.022, 0.75), (-0.364, -0.022, 0.96), 0.011, TILE_RED_WORN, segs=4)
    b.pole((-0.32, -0.022, 0.75), (-0.356, -0.022, 0.96), 0.011, TILE_RED_WORN, segs=4)
    b.box((-0.385, -0.335), (-0.036, -0.006), (0.94, 1.05), TILE_DARK_IRON, taper_x=-0.45)

    b.normalize_bounds(*TARGETS["tablero_herramientas"])
    special_bounds = {TILE_PEGBOARD: (-hw + 0.036, hw - 0.036, 0.538, H - 0.038)}
    return b.to_object("tablero_herramientas", mat, rng, special_bounds=special_bounds)


# ================================================================ textura atlas 1024x1024
def _noise2d(rng, h, w, cells_y, cells_x):
    g = rng.random((cells_y + 1, cells_x + 1)).astype(np.float32)
    iy = np.linspace(0, cells_y, h, dtype=np.float32)
    ix = np.linspace(0, cells_x, w, dtype=np.float32)
    y0 = np.floor(iy).astype(int).clip(0, cells_y - 1)
    x0 = np.floor(ix).astype(int).clip(0, cells_x - 1)
    ty = iy - y0
    tx = ix - x0
    ty = ty * ty * (3.0 - 2.0 * ty)
    tx = tx * tx * (3.0 - 2.0 * tx)
    a = g[y0][:, x0] * (1.0 - tx)[None, :] + g[y0][:, x0 + 1] * tx[None, :]
    c = g[y0 + 1][:, x0] * (1.0 - tx)[None, :] + g[y0 + 1][:, x0 + 1] * tx[None, :]
    return a * (1.0 - ty)[:, None] + c * ty[:, None]


def _fbm(rng, h, w, octaves=((4, 4, 0.5), (12, 12, 0.3), (32, 32, 0.15), (64, 64, 0.08))):
    acc = np.zeros((h, w), dtype=np.float32)
    for cy, cx, wt in octaves:
        acc += _noise2d(rng, h, w, cy, cx) * wt
    lo, hi = acc.min(), acc.max()
    return (acc - lo) / max(hi - lo, 1e-6)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _add_grime_and_scratches(tile, rng, rust_amount=0.0, rust_color=(0.38, 0.16, 0.07),
                             dirt_amount=0.35, scratches=16, scratch_col=(0.56, 0.56, 0.56)):
    h, w, _ = tile.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if dirt_amount > 0:
        n1 = _fbm(rng, h, w)
        dirt_mask = np.clip((n1 - 0.42) * 2.2, 0.0, 1.0) * dirt_amount
        dirt_col = np.array([0.17, 0.14, 0.10], dtype=np.float32)
        tile = tile * (1.0 - dirt_mask[..., None]) + dirt_col * dirt_mask[..., None]
        bot = np.exp(-yy / (h * 0.22)) * (0.28 * dirt_amount)
        tile *= (1.0 - bot[..., None])

    if rust_amount > 0:
        rn = _fbm(rng, h, w, ((5, 5, 0.45), (14, 14, 0.35), (36, 36, 0.20)))
        rm = np.clip((rn - (0.67 - rust_amount * 0.27)) * 4.5, 0.0, 1.0)
        rc = np.array(rust_color, dtype=np.float32)
        rc_var = rc[None, None, :] * (0.75 + 0.5 * _noise2d(rng, h, w, 24, 24)[..., None])
        tile = tile * (1.0 - rm[..., None] * 0.82) + rc_var * (rm[..., None] * 0.82)

    sc = np.array(scratch_col, dtype=np.float32)
    for _ in range(scratches):
        x0, y0 = rng.uniform(0, w), rng.uniform(0, h)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(10, 46)
        x1, y1 = x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln
        lo_x, hi_x = int(max(0, min(x0, x1) - 3)), int(min(w, max(x0, x1) + 3))
        lo_y, hi_y = int(max(0, min(y0, y1) - 3)), int(min(h, max(y0, y1) + 3))
        if hi_x <= lo_x or hi_y <= lo_y:
            continue
        d = _seg_dist(xx[lo_y:hi_y, lo_x:hi_x], yy[lo_y:hi_y, lo_x:hi_x], x0, y0, x1, y1)
        m = np.exp(-(d / 0.65) ** 2) * rng.uniform(0.10, 0.24)
        tile[lo_y:hi_y, lo_x:hi_x] = tile[lo_y:hi_y, lo_x:hi_x] * (1.0 - m[..., None]) + sc * m[..., None]

    tile += rng.normal(0.0, 0.013, (h, w, 1)).astype(np.float32)
    return np.clip(tile, 0.0, 1.0)


def _paint_sign_panel(h, w, rng):
    """Panel 512x256 para letrero_mojado (aspecto compensado para panel físico 0.32x0.56)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    v = yy / h

    n = _fbm(rng, h, w)
    base = np.array([0.78, 0.60, 0.14], dtype=np.float32)
    img = base[None, None, :] * (0.85 + 0.22 * n[..., None])
    ink = np.array([0.07, 0.065, 0.055], dtype=np.float32)

    def fill(mask, col=ink, alpha=0.92):
        m = np.clip(mask, 0.0, 1.0)[..., None] * alpha
        img[:] = img * (1.0 - m) + col * m

    border = ((u < 0.065) | (u > 0.935) | (v < 0.055) | (v > 0.945)) & (
        (u > 0.03) & (u < 0.97) & (v > 0.025) & (v < 0.975))
    fill(border.astype(np.float32), alpha=0.65)

    # Triángulo de advertencia bien proporcionado sobre el panel estrecho (aspecto ~0.57)
    ax, ay = 0.50, 0.88
    bx, by = 0.13, 0.36
    cx, cy = 0.87, 0.36
    d_tri = np.minimum.reduce([
        _seg_dist(u, v, ax, ay, bx, by),
        _seg_dist(u, v, bx, by, cx, cy),
        _seg_dist(u, v, cx, cy, ax, ay),
    ])
    fill(np.clip((0.028 - d_tri) / 0.004 + 0.5, 0.0, 1.0), alpha=0.95)

    # Cabeza redonda compensada por relación física 0.32/0.56
    d_head = np.hypot((u - 0.55) * 0.57, (v - 0.72) * 1.0)
    fill((d_head < 0.034).astype(np.float32), alpha=0.95)
    segs = [
        ((0.52, 0.66), (0.44, 0.52), 0.026),
        ((0.50, 0.62), (0.68, 0.64), 0.016),
        ((0.50, 0.62), (0.34, 0.60), 0.016),
        ((0.44, 0.52), (0.65, 0.43), 0.018),
        ((0.44, 0.52), (0.36, 0.42), 0.018),
        ((0.36, 0.42), (0.27, 0.44), 0.015),
        ((0.24, 0.40), (0.76, 0.40), 0.010),
    ]
    for (p0x, p0y), (p1x, p1y), rad in segs:
        ds = _seg_dist(u, v, p0x, p0y, p1x, p1y)
        fill(np.clip((rad - ds) / 0.003 + 0.5, 0.0, 1.0), alpha=0.95)

    bar1 = (np.abs(u - 0.50) < 0.33) & (np.abs(v - 0.24) < 0.028)
    bar2 = (np.abs(u - 0.50) < 0.24) & (np.abs(v - 0.14) < 0.022)
    wob = _noise2d(rng, h, w, 18, 28)
    fill((bar1 | bar2).astype(np.float32) * (0.55 + 0.45 * wob), alpha=0.80)

    return _add_grime_and_scratches(img, rng, rust_amount=0.0, dirt_amount=0.45, scratches=16,
                                    scratch_col=(0.45, 0.38, 0.16))


def _paint_pegboard_panel(h, w, rng):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    v = yy / h

    n = _fbm(rng, h, w, ((4, 8, 0.45), (12, 24, 0.35), (32, 64, 0.20)))
    base = np.array([0.42, 0.34, 0.24], dtype=np.float32)
    img = base[None, None, :] * (0.82 + 0.28 * n[..., None])

    edge = np.minimum.reduce([u, 1.0 - u, v, 1.0 - v])
    stain = np.exp(-edge / 0.10) * 0.42
    img *= (1.0 - stain[..., None])

    sil_col = np.array([0.13, 0.11, 0.09], dtype=np.float32)
    sil = np.zeros((h, w), dtype=np.float32)

    def add_rect(u0, u1, v0, v1):
        nonlocal sil
        sil = np.maximum(sil, ((u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)).astype(np.float32))

    def add_seg(a, b, r):
        nonlocal sil
        d = _seg_dist(u, v, a[0], a[1], b[0], b[1])
        sil = np.maximum(sil, np.clip((r - d) / 0.003 + 0.5, 0.0, 1.0))

    add_rect(0.13, 0.22, 0.78, 0.90)
    add_rect(0.12, 0.20, 0.46, 0.79)
    add_seg((0.38, 0.48), (0.38, 0.84), 0.022)
    add_rect(0.34, 0.42, 0.80, 0.88)
    add_rect(0.35, 0.41, 0.45, 0.52)
    add_rect(0.57, 0.61, 0.56, 0.86)
    add_rect(0.55, 0.63, 0.83, 0.90)
    add_rect(0.56, 0.62, 0.54, 0.60)
    add_rect(0.805, 0.845, 0.52, 0.85)
    add_rect(0.74, 0.91, 0.81, 0.88)
    add_seg((0.16, 0.15), (0.20, 0.32), 0.014)
    add_seg((0.24, 0.15), (0.20, 0.32), 0.014)
    add_rect(0.18, 0.22, 0.31, 0.39)
    add_rect(0.42, 0.46, 0.12, 0.36)
    add_rect(0.38, 0.50, 0.30, 0.38)
    for du in (0.64, 0.73, 0.83):
        add_rect(du - 0.018, du + 0.018, 0.29, 0.41)
        add_rect(du - 0.006, du + 0.006, 0.12, 0.30)

    wear = 0.65 + 0.35 * _noise2d(rng, h, w, 24, 48)
    m_sil = (sil * wear * 0.72)[..., None]
    img = img * (1.0 - m_sil) + sil_col * m_sil

    gx = (u * 30.0) % 1.0 - 0.5
    gy = (v * 18.0) % 1.0 - 0.5
    hole_d = np.hypot(gx * (512.0 / 30.0), gy * (256.0 / 18.0))
    inside_margin = (u > 0.03) & (u < 0.97) & (v > 0.04) & (v < 0.96)
    holes = ((hole_d < 2.3) & inside_margin).astype(np.float32)
    hole_col = np.array([0.06, 0.05, 0.04], dtype=np.float32)
    img = img * (1.0 - holes[..., None] * 0.88) + hole_col * (holes[..., None] * 0.88)

    return _add_grime_and_scratches(img, rng, rust_amount=0.0, dirt_amount=0.28, scratches=14,
                                    scratch_col=(0.52, 0.45, 0.35))


def make_texture(seed):
    rng = np.random.default_rng(seed)
    N = TEX
    atlas = np.zeros((N, N, 3), dtype=np.float32)
    S = N // 4

    def put_tile(tile_id, arr):
        u0, v0, u1, v1 = TILE_RECTS[tile_id]
        x0, x1 = int(round(u0 * N)), int(round(u1 * N))
        y0, y1 = int(round(v0 * N)), int(round(v1 * N))
        atlas[y0:y1, x0:x1] = arr

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)

    # 0. Metal pintado gris con óxido
    n = _fbm(rng, S, S)
    t0 = np.array([0.40, 0.42, 0.43], dtype=np.float32)[None, None, :] * (0.82 + 0.28 * n[..., None])
    put_tile(TILE_METAL_GRAY, _add_grime_and_scratches(t0, rng, rust_amount=0.52, dirt_amount=0.35, scratches=18))

    # 1. Metal pintado verde oliva con óxido
    n = _fbm(rng, S, S)
    t1 = np.array([0.23, 0.31, 0.22], dtype=np.float32)[None, None, :] * (0.80 + 0.32 * n[..., None])
    put_tile(TILE_METAL_GREEN, _add_grime_and_scratches(t1, rng, rust_amount=0.56, dirt_amount=0.35, scratches=16))

    # 2. Madera gruesa gastada y manchada de aceite
    grain = _fbm(rng, S, S, ((24, 4, 0.50), (48, 8, 0.30), (96, 16, 0.20)))
    t2 = np.array([0.44, 0.31, 0.20], dtype=np.float32)[None, None, :] * (0.72 + 0.45 * grain[..., None])
    for row_y in (64, 128, 192):
        t2[row_y - 1:row_y + 2, :, :] *= 0.55
    put_tile(TILE_WOOD, _add_grime_and_scratches(t2, rng, rust_amount=0.0, dirt_amount=0.50,
                                                 scratches=22, scratch_col=(0.54, 0.43, 0.30)))

    # 3. Hierro oscuro / goma / ruedas
    n = _fbm(rng, S, S)
    t3 = np.array([0.16, 0.165, 0.175], dtype=np.float32)[None, None, :] * (0.78 + 0.35 * n[..., None])
    put_tile(TILE_DARK_IRON, _add_grime_and_scratches(t3, rng, rust_amount=0.22, dirt_amount=0.25,
                                                      scratches=14, scratch_col=(0.35, 0.35, 0.37)))

    # 4. Plástico gris-azul sucio (carro de limpieza)
    n = _fbm(rng, S, S)
    t4 = np.array([0.36, 0.41, 0.46], dtype=np.float32)[None, None, :] * (0.84 + 0.24 * n[..., None])
    put_tile(TILE_PLASTIC_GRAY, _add_grime_and_scratches(t4, rng, rust_amount=0.0, dirt_amount=0.42,
                                                         scratches=16, scratch_col=(0.52, 0.54, 0.56)))

    # 5. Plástico amarillo gastado (balde / aviso)
    n = _fbm(rng, S, S)
    t5 = np.array([0.76, 0.58, 0.14], dtype=np.float32)[None, None, :] * (0.84 + 0.22 * n[..., None])
    put_tile(TILE_YELLOW, _add_grime_and_scratches(t5, rng, rust_amount=0.0, dirt_amount=0.45,
                                                   scratches=16, scratch_col=(0.52, 0.45, 0.24)))

    # 6. Plástico azul de bidón industrial
    n = _fbm(rng, S, S)
    t6 = np.array([0.14, 0.34, 0.56], dtype=np.float32)[None, None, :] * (0.84 + 0.25 * n[..., None])
    chalk = np.clip((_fbm(rng, S, S) - 0.62) * 3.0, 0.0, 1.0) * 0.32
    t6 = t6 * (1.0 - chalk[..., None]) + np.array([0.74, 0.76, 0.74], dtype=np.float32) * chalk[..., None]
    put_tile(TILE_BLUE_DRUM, _add_grime_and_scratches(t6, rng, rust_amount=0.0, dirt_amount=0.32,
                                                      scratches=14, scratch_col=(0.40, 0.52, 0.64)))

    # 7. Rojo descolorido (caja de herramientas / tapones / detalles)
    n = _fbm(rng, S, S)
    t7 = np.array([0.58, 0.17, 0.14], dtype=np.float32)[None, None, :] * (0.82 + 0.28 * n[..., None])
    put_tile(TILE_RED_WORN, _add_grime_and_scratches(t7, rng, rust_amount=0.32, dirt_amount=0.35,
                                                     scratches=16, scratch_col=(0.60, 0.54, 0.50)))

    # 8. Bolsa de basura oscura arrugada (pliegues suaves orgánicos de polietileno)
    warp = _fbm(rng, S, S, ((4, 4, 0.6), (10, 10, 0.4))) * 18.0
    folds = np.sin((xx + warp) * 0.14) * 0.5 + 0.5
    folds2 = _fbm(rng, S, S, ((6, 14, 0.5), (14, 28, 0.35), (28, 48, 0.15)))
    crinkle = np.clip(0.45 * folds + 0.55 * folds2, 0.0, 1.0)
    # Brillos suaves en las crestas de los pliegues
    spec = np.clip((crinkle - 0.62) * 2.8, 0.0, 1.0) ** 1.6
    t8 = np.array([0.11, 0.115, 0.125], dtype=np.float32)[None, None, :] * (0.65 + 0.75 * crinkle[..., None])
    t8 += np.array([0.14, 0.15, 0.16], dtype=np.float32)[None, None, :] * spec[..., None]
    t8 += rng.normal(0.0, 0.008, (S, S, 1)).astype(np.float32)
    put_tile(TILE_TRASH_BAG, np.clip(t8, 0.04, 0.42))

    # 9. Papel higiénico / trapos / mopa sucia
    n = _fbm(rng, S, S)
    t9 = np.array([0.74, 0.70, 0.59], dtype=np.float32)[None, None, :] * (0.82 + 0.26 * n[..., None])
    wet = np.exp(-yy / (S * 0.32)) * 0.42
    t9 = t9 * (1.0 - wet[..., None]) + np.array([0.28, 0.24, 0.19], dtype=np.float32) * wet[..., None]
    put_tile(TILE_PAPER_CLOTH, _add_grime_and_scratches(t9, rng, rust_amount=0.0, dirt_amount=0.35, scratches=8))

    # 10. Etiquetas de productos químicos / latas
    n = _fbm(rng, S, S)
    t10 = np.array([0.66, 0.64, 0.56], dtype=np.float32)[None, None, :] * (0.85 + 0.20 * n[..., None])
    t10[80:168, :, :] = np.array([0.76, 0.72, 0.60], dtype=np.float32) * (0.85 + 0.2 * n[80:168, :, None])
    t10[144:166, :, :] = np.array([0.64, 0.24, 0.14], dtype=np.float32)
    t10[82:96, :, :] = np.array([0.16, 0.30, 0.44], dtype=np.float32)
    for ry in (108, 120, 132):
        t10[ry:ry + 4, 24:220, :] *= 0.45
    put_tile(TILE_CHEM_LABEL, _add_grime_and_scratches(t10, rng, rust_amount=0.18, dirt_amount=0.40, scratches=12))

    # 11. Cerdas de escoba / fibras verticales sucias
    fib = _fbm(rng, S, S, ((4, 48, 0.55), (12, 96, 0.35), (24, 128, 0.15)))
    t11 = np.array([0.52, 0.40, 0.22], dtype=np.float32)[None, None, :] * (0.65 + 0.55 * fib[..., None])
    t11 *= (0.65 + 0.35 * (yy / S)[..., None])
    put_tile(TILE_BRISTLES, _add_grime_and_scratches(t11, rng, rust_amount=0.0, dirt_amount=0.30, scratches=6))

    # 12. Panel letrero_mojado (512x256)
    put_tile(TILE_SIGN_FACE, _paint_sign_panel(S, S * 2, rng))

    # 13. Panel tablero_herramientas (512x256)
    put_tile(TILE_PEGBOARD, _paint_pegboard_panel(S, S * 2, rng))

    atlas = np.clip(atlas, 0.0, 1.0)
    rgba = np.concatenate([atlas, np.ones((N, N, 1), dtype=np.float32)], axis=2)
    im = bpy.data.images.new("T_kit_mantenimiento", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_kit_mantenimiento")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.82
    bsdf.inputs["Metallic"].default_value = 0.06
    return mat


# ================================================================ main
def main():
    opt = parse_args()
    seed = int(opt["seed"])
    rng = random.Random(seed)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0

    im = make_texture(seed)
    mat = make_material(im)

    builders = [
        build_carro_limpieza,
        build_balde_trapeador,
        build_estante_limpieza,
        build_escoba,
        build_bidones,
        build_banco_trabajo,
        build_letrero_mojado,
        build_tablero_herramientas,
    ]

    objs = []
    cursor_x = 0.0
    gap = 0.45
    for fn in builders:
        ob = fn(rng, mat)
        w = ob.dimensions.x
        ob.location = Vector((cursor_x + w * 0.5, 0.0, 0.0))
        cursor_x += w + gap
        objs.append(ob)

    total_w = cursor_x - gap
    for ob in objs:
        ob.location.x -= total_w * 0.5

    bpy.context.view_layer.update()

    blend_path = os.path.abspath(opt["blend"])
    os.makedirs(os.path.dirname(blend_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    blend1 = blend_path + "1"
    if os.path.exists(blend1):
        os.remove(blend1)

    total_tris = 0
    report = []
    for ob in objs:
        me = ob.data
        tris = sum(len(p.vertices) - 2 for p in me.polygons)
        total_tris += tris
        dims = tuple(round(d, 3) for d in ob.dimensions)
        tgt = TARGETS[ob.name]
        errs = tuple(round(abs(a - t), 4) for a, t in zip(dims, tgt))
        report.append((ob.name, dims, tgt, errs, tris))
    print("@@BUILD_KIT@@", {
        "blend": blend_path,
        "total_tris": total_tris,
        "materials": len(bpy.data.materials),
        "images": [(i.name, list(i.size)) for i in bpy.data.images],
        "objects": report,
    })


if __name__ == "__main__":
    main()
