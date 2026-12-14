"""Cuchillo del conejo asesino (referencia: art-source/referencias/conejo-cuchillo.webp).

Hoja de acero de 22 cm (4 cm de ancho junto a la guarda, lomo casi recto, filo curvo hasta la punta y un bisel
más claro), guarda negra rectangular que sobresale a ambos lados y mango negro de 11 cm. Low-poly (~84 tri).

Ejes del cuchillo (Blender): origen en el centro del mango (punto de agarre), hoja hacia +Z (=> +Y en glTF),
ancho en X (filo hacia +X, lomo hacia -X), grosor en Y.

Este módulo lo usan dos scripts:
  - build_conejo.py importa make_knife_mesh() y knife_patch() para ponerlo en la mano del conejo
    (mismo cuchillo, con los parches de color dentro del atlas del conejo).
  - Ejecutado solo, construye el cuchillo suelto (cuchillo.blend) para exportar public/models/cuchillo.glb:
      blender --background --factory-startup --python-exit-code 1 --python build_cuchillo.py -- \
          [--blend art-source/cuchillo/cuchillo.blend]
Materiales: 0 = mango y guarda (negro mate), 1 = hoja (metálico 0.85, rugosidad 0.35). Una textura pequeña.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

# ---------------------------------------------------------------- medidas (m), escala 1 = tamaño real
HANDLE_L, HANDLE_W, HANDLE_T = 0.11, 0.026, 0.020
GUARD_H, GUARD_W, GUARD_T = 0.016, 0.076, 0.022
BLADE_L, BLADE_TH = 0.22, 0.005
BLADE_X = 0.003            # eje de la hoja (centro de la guarda)
SPINE_X = -0.017           # lomo
EDGE_X0 = 0.023            # filo junto a la guarda (ancho 4 cm)
TIP_X = -0.007             # la punta queda cerca del lomo
BEVEL_W = 0.0075           # ancho del bisel
STATIONS = (0.0, 0.3, 0.55, 0.75, 0.9)

# Disposición del parche de color (coordenadas normalizadas dentro del parche: u0, v0, u1, v1)
P_BLACK = (0.02, 0.02, 0.28, 0.98)
P_STEEL = (0.34, 0.02, 0.70, 0.98)
P_BEVEL = (0.76, 0.02, 0.98, 0.98)


def _spine(t):
    return SPINE_X + (TIP_X - SPINE_X) * max(0.0, (t - 0.7) / 0.3) ** 1.5


def _edge(t):
    return TIP_X + (EDGE_X0 - TIP_X) * math.sqrt(max(0.0, 1 - t ** 2.4))


def knife_patch(n, seed=11):
    """Parche RGB (sRGB, n x n, filas de abajo arriba como los píxeles de Blender): negro, acero y bisel."""
    rng = np.random.default_rng(seed)
    img = np.zeros((n, n, 3), np.float32)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / n
    # negro mate con algo de desgaste
    img[:] = 0.055 + rng.normal(0, 0.008, (n, n, 1))

    def rect(r):
        u0, v0, u1, v1 = r
        return (xx >= u0) & (xx < u1) & (yy >= v0) & (yy < v1)

    # acero: cepillado a lo largo de la hoja (v) y manchas apagadas
    brush = rng.normal(0, 1, (1, n)).repeat(n, 0)
    stain = np.zeros((n, n), np.float32)
    for _ in range(6):
        cx, cy, r = rng.uniform(0.3, 0.75), rng.uniform(0, 1), rng.uniform(0.04, 0.12)
        stain += np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)) * rng.uniform(0.2, 0.5)
    steel = np.array([0.66, 0.68, 0.70])
    lum = 1.0 + 0.035 * brush - 0.18 * np.clip(stain, 0, 1) + rng.normal(0, 0.012, (n, n))
    m = rect(P_STEEL)
    img[m] = (steel[None, :] * lum[m][:, None])
    bevel = np.array([0.86, 0.87, 0.88])
    m = rect(P_BEVEL)
    img[m] = bevel[None, :] * (1.0 + 0.02 * brush[m] + rng.normal(0, 0.01, m.sum()))[:, None]
    return np.clip(img, 0, 1)


def _map(rect, uv_rect, fu, fv):
    """(fu, fv) en 0..1 dentro de una región del parche -> UV del atlas."""
    u0, v0, u1, v1 = rect
    a0, b0, a1, b1 = uv_rect
    pu = u0 + fu * (u1 - u0)
    pv = v0 + fv * (v1 - v0)
    return (a0 + pu * (a1 - a0), b0 + pv * (b1 - b0))


def make_knife_mesh(name="cuchillo", scale=1.0, uv_rect=(0.0, 0.0, 1.0, 1.0)):
    """Malla del cuchillo con UVMap y dos ranuras de material (0 negro, 1 hoja).
    uv_rect: dónde está el parche de knife_patch() dentro de la imagen (u0, v0, u1, v1)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    faces = []  # (face, kind)

    def box(x0, x1, y0, y1, z0, z1):
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res["verts"]:
            v.co = Vector((x0 + (v.co.x + 0.5) * (x1 - x0), y0 + (v.co.y + 0.5) * (y1 - y0),
                           z0 + (v.co.z + 0.5) * (z1 - z0)))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            faces.append((f, "black"))

    h0 = -HANDLE_L / 2
    # mango (algo más estrecho junto a la guarda) y guarda
    box(-HANDLE_W / 2, HANDLE_W / 2, -HANDLE_T / 2, HANDLE_T / 2, h0, -h0)
    box(BLADE_X - GUARD_W / 2, BLADE_X + GUARD_W / 2, -GUARD_T / 2, GUARD_T / 2, -h0, -h0 + GUARD_H)
    zb = -h0 + GUARD_H - 0.002  # la hoja nace dentro de la guarda

    # hoja: por estación S+ S- B+ B- E (lomo, línea del bisel, filo)
    rings = []
    for t in STATIONS:
        z = zb + t * BLADE_L
        xs, xe = _spine(t), _edge(t)
        bw = min(BEVEL_W, 0.45 * (xe - xs))
        xb = xe - bw
        hs = BLADE_TH / 2
        hb = hs * 0.8
        rings.append([bm.verts.new(c) for c in ((xs, hs, z), (xs, -hs, z), (xb, hb, z), (xb, -hb, z), (xe, 0, z))])
    tip = bm.verts.new((TIP_X, 0, zb + BLADE_L))
    S, Sm, B, Bm, E = range(5)
    quads = [((S, Sm), "steel"), ((Sm, Bm), "steel"), ((Bm, E), "bevel"), ((E, B), "bevel"), ((B, S), "steel")]
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for (a, b), kind in quads:
            faces.append((bm.faces.new([r0[a], r0[b], r1[b], r1[a]]), kind))
    r0 = rings[-1]
    for (a, b), kind in quads:
        faces.append((bm.faces.new([r0[a], r0[b], tip]), kind))
    base = rings[0]
    faces.append((bm.faces.new([base[i] for i in (S, B, E, Bm, Sm)]), "steel"))
    bmesh.ops.recalc_face_normals(bm, faces=[f for f, _ in faces])

    # UVs: hoja proyectada de frente (x -> u, z -> v); negro, a una sola zona
    xmin, xmax = SPINE_X, EDGE_X0
    for f, kind in faces:
        f.material_index = 0 if kind == "black" else 1
        f.smooth = False
        for lp in f.loops:
            c = lp.vert.co
            if kind == "black":
                fu = (c.x + GUARD_W / 2) / GUARD_W * 0.8 + 0.1 + (0.05 if c.y > 0 else 0)
                fv = (c.z - h0) / (HANDLE_L + GUARD_H)
                lp[uvl].uv = _map(P_BLACK, uv_rect, min(max(fu, 0.02), 0.98), min(max(fv, 0.02), 0.98))
            else:
                fu = (c.x - xmin) / (xmax - xmin)
                fv = (c.z - zb) / BLADE_L
                rect = P_BEVEL if kind == "bevel" else P_STEEL
                lp[uvl].uv = _map(rect, uv_rect, min(max(fu, 0.0), 1.0), min(max(fv, 0.0), 1.0))
    for v in bm.verts:
        v.co *= scale
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    return me


def blade_material(image, name="M_cuchillo"):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.35
    return mat


def _black_material(image):
    mat = bpy.data.materials.new("M_cuchillo_mango")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.8
    return mat


def patch_image(name, n):
    px = knife_patch(n)
    rgba = np.concatenate([px, np.ones((n, n, 1), np.float32)], axis=2)
    im = bpy.data.images.new(name, n, n, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    opt = {"blend": os.path.join(here, "cuchillo.blend")}
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    sc = bpy.context.scene
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", 1.0
    im = patch_image("T_cuchillo", 128)
    me = make_knife_mesh("cuchillo")
    me.materials.append(_black_material(im))
    me.materials.append(blade_material(im))
    ob = bpy.data.objects.new("cuchillo", me)
    sc.collection.objects.link(ob)
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print("@@KNIFE@@", dict(tris=tris, verts=len(me.vertices), dims=tuple(round(d, 3) for d in ob.dimensions),
                            blend=opt["blend"]))


if __name__ == "__main__":
    main()
