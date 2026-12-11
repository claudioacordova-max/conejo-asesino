"""Construye el kit de muebles «kit_archivo» (sala de archivo y armarios metálicos)
para el juego de terror en tercera persona (Three.js / R3F).

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_kit_archivo.py -- \
      [--blend art-source/kit_archivo/kit_archivo.blend] [--seed 42]

Convenciones:
- Metros, escala aplicada (1,1,1), rotación (0,0,0).
- Frente hacia -Y en Blender (=> +Z en glTF); parte trasera en +Y (contra la pared).
- Un solo material M_kit_archivo con una sola textura atlas T_kit_archivo (1024x1024 JPEG).
- 6 objetos raíz independientes con nombres exactos, origen en el centro de su base (z=0):
    1. armario (1.00 x 0.60 x 2.00) + hijas armario_puerta_L, armario_puerta_R (origen en bisagra)
    2. estanteria (2.00 x 0.45 x 2.20)
    3. estanteria_caida (2.00 x 0.45 x 2.20)
    4. cajas_archivo (0.80 x 0.45 x 0.70)
    5. papeles_suelo (1.20 x 0.80 x 0.12)
    6. mueble_fichero (0.90 x 0.50 x 1.10)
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

# ================================================================ regiones del atlas UV
# (u0, v0, u1, v1) con margen de sangrado interno para evitar bleeding de mipmaps
UV_LOCKER_EXT = (0.01, 0.52, 0.45, 0.99)      # metal verde-gris oxidado (armario ext + puertas)
UV_DRAWER_GRID = (0.48, 0.74, 0.74, 0.99)     # rejilla 5x5 de cajoncitos de fichero
UV_WOOD = (0.48, 0.52, 0.74, 0.72)            # madera oscura envejecida (mueble fichero)
UV_SHELF_METAL = (0.76, 0.75, 0.99, 0.99)     # metal gris oxidado (estanterías)
UV_DARK_INT = (0.76, 0.64, 0.87, 0.73)        # metal oscuro interior / huecos de cajón
UV_TRIM_METAL = (0.88, 0.64, 0.99, 0.73)      # tiradores, bisagras, barra, latón sucio
UV_JACKET = (0.76, 0.52, 0.99, 0.62)          # tela sucia de chaqueta vieja
UV_BOX_FRONT = (0.01, 0.25, 0.47, 0.49)       # cartón caja archivo con etiqueta y asa
UV_BOX_PLAIN = (0.01, 0.01, 0.47, 0.23)       # cartón liso/tapa con cinta
UV_BINDERS = (0.50, 0.26, 0.99, 0.49)         # 8 lomos de archivadores de colores apagados
UV_PAPER = (0.50, 0.01, 0.74, 0.24)           # papeles amarillentos con texto y manchas
UV_FOLDER = (0.76, 0.01, 0.99, 0.24)          # carpetas manila y cantos de papel apilado


def parse_args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    opt = {
        "blend": os.path.join(here, "kit_archivo.blend"),
        "seed": "42",
    }
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


# ================================================================ textura procedural
def _noise(rng, size, cells):
    g = rng.random((cells + 1, cells + 1)).astype(np.float32)
    idx = np.linspace(0, cells, size, dtype=np.float32)
    i0 = np.floor(idx).astype(int).clip(0, cells - 1)
    t = idx - i0
    t = t * t * (3.0 - 2.0 * t)
    a = g[i0][:, i0] * (1.0 - t)[None, :] + g[i0][:, i0 + 1] * t[None, :]
    c = g[i0 + 1][:, i0] * (1.0 - t)[None, :] + g[i0 + 1][:, i0 + 1] * t[None, :]
    return a * (1.0 - t)[:, None] + c * t[:, None]


def _fbm(rng, h, w, octaves=((4, 0.5), (12, 0.3), (32, 0.15), (96, 0.05))):
    s = max(h, w)
    out = np.zeros((h, w), np.float32)
    for cells, weight in octaves:
        n = _noise(rng, s, cells)[:h, :w]
        out += n * weight
    mn, mx = out.min(), out.max()
    return (out - mn) / max(mx - mn, 1e-6)


def _pix_rect(uv):
    u0, v0, u1, v1 = uv
    # pequeño margen extra para sangrado
    x0 = max(0, int(math.floor(u0 * TEX)) - 3)
    y0 = max(0, int(math.floor(v0 * TEX)) - 3)
    x1 = min(TEX, int(math.ceil(u1 * TEX)) + 3)
    y1 = min(TEX, int(math.ceil(v1 * TEX)) + 3)
    return x0, y0, x1, y1


def make_texture(seed):
    rng = np.random.default_rng(seed)
    N = TEX
    img = np.full((N, N, 3), 0.15, dtype=np.float32)

    def fill_region(uv, fn):
        x0, y0, x1, y1 = _pix_rect(uv)
        h, w = y1 - y0, x1 - x0
        img[y0:y1, x0:x1] = fn(h, w)

    # 1) Metal verde-gris abollado y oxidado (armario exterior + puertas)
    def paint_locker_ext(h, w):
        fb = _fbm(rng, h, w, ((4, 0.40), (12, 0.30), (36, 0.20), (110, 0.10)))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        vn = yy / max(h - 1, 1)  # 0 abajo, 1 arriba
        un = xx / max(w - 1, 1)
        # base gris verdoso apagado con manchas irregulares de desgaste y polvo
        base = np.array([0.23, 0.29, 0.25], np.float32)
        c = base[None, None, :] * (0.72 + 0.44 * fb)[..., None]
        # chorretones verticales rotos por ruido 2D (no rayas uniformes)
        st_1d = _fbm(rng, 12, w, ((6, 0.5), (24, 0.35), (64, 0.15)))[0:1, :]
        st_mod = _fbm(rng, h, w, ((6, 0.6), (18, 0.4)))
        streaks = st_1d * (0.35 + 0.65 * st_mod)
        c *= (0.86 + 0.24 * streaks)[..., None]
        # manchas grandes de humedad/pintura decolorada
        fade = np.clip((_fbm(rng, h, w, ((5, 0.6), (14, 0.4))) - 0.56) * 2.5, 0.0, 0.5)
        c = c * (1.0 - fade[..., None]) + np.array([0.30, 0.33, 0.29], np.float32) * fade[..., None]
        # óxido fuerte irregular en la base (vn < 0.22), bordes y manchas salpicadas
        rust_n = _fbm(rng, h, w, ((5, 0.42), (16, 0.33), (52, 0.25)))
        bot_rust = np.clip((0.20 - vn) * 4.8 + (rust_n - 0.44) * 2.1, 0.0, 1.0)
        patch_rust = np.clip((rust_n - 0.62) * 3.6, 0.0, 1.0)
        edge_d = np.minimum(un, 1.0 - un)
        edge_rust = np.clip((0.08 - edge_d) * 7.0 + (rust_n - 0.52) * 2.2, 0.0, 0.75)
        # chorretones de óxido bajo las rejillas (vn ~ 0.62..0.76)
        vent_drip = np.exp(-((vn - 0.68) / 0.08) ** 2) * np.clip((streaks - 0.42) * 3.2, 0.0, 0.85)
        rust_mask = np.clip(np.maximum.reduce([bot_rust, patch_rust, edge_rust]) + vent_drip * 0.6, 0.0, 0.92)
        rust_col = np.array([0.34, 0.14, 0.06], np.float32) * (0.65 + 0.70 * fb)[..., None]
        c = c * (1.0 - rust_mask[..., None]) + rust_col * rust_mask[..., None]
        # pintura descascarada y rayones claros/oscuros
        for _ in range(140):
            x = int(rng.integers(4, w - 4))
            y = int(rng.integers(4, h - 4))
            dx = int(rng.integers(-34, 34))
            dy = int(rng.integers(-22, 22))
            steps = max(abs(dx), abs(dy), 1)
            xs = np.clip(np.linspace(x, x + dx, steps).astype(int), 0, w - 1)
            ys = np.clip(np.linspace(y, y + dy, steps).astype(int), 0, h - 1)
            col = np.array([0.44, 0.45, 0.42], np.float32) if rng.random() < 0.4 else np.array([0.14, 0.09, 0.06], np.float32)
            c[ys, xs] = c[ys, xs] * 0.42 + col * 0.58
        # suciedad alrededor de la altura del tirador (vn ~ 0.52)
        grime = np.exp(-((vn - 0.52) / 0.09) ** 2) * np.exp(-((un - 0.88) / 0.14) ** 2)
        c *= (1.0 - 0.38 * grime)[..., None]
        # marco sombreado sutil en bordes laterales
        c *= (0.80 + 0.20 * np.clip(edge_d / 0.05, 0.0, 1.0))[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_LOCKER_EXT, paint_locker_ext)

    # 2) Rejilla 5x5 de cajoncitos de madera (mueble_fichero frente)
    def paint_drawer_grid(h, w):
        fb = _fbm(rng, h, w, ((6, 0.4), (20, 0.35), (64, 0.25)))
        # vetas horizontales de madera envejecida
        grain = _fbm(rng, h, max(w // 6, 8), ((8, 0.5), (32, 0.5)))
        grain = np.repeat(grain, int(math.ceil(w / grain.shape[1])), axis=1)[:, :w]
        base = np.array([0.27, 0.18, 0.11], np.float32)
        c = base[None, None, :] * (0.72 + 0.36 * grain + 0.16 * fb)[..., None]
        cols, rows = 5, 5
        cw, rh = w / cols, h / rows
        for r in range(rows):
            for col in range(cols):
                x0, x1 = int(col * cw), int((col + 1) * cw)
                y0, y1 = int(r * rh), int((r + 1) * rh)
                # ligera variación de tono por cajón
                tone = rng.uniform(0.84, 1.14)
                c[y0:y1, x0:x1] *= tone
                # ranura oscura perimetral del cajón
                pad = max(2, int(cw * 0.06))
                c[y0:y0 + pad, x0:x1] *= 0.28
                c[y1 - pad:y1, x0:x1] *= 0.35
                c[y0:y1, x0:x0 + pad] *= 0.32
                c[y0:y1, x1 - pad:x1] *= 0.32
                # bisel superior claro
                c[y1 - pad - 2:y1 - pad, x0 + pad:x1 - pad] *= 1.18
                # porta-etiquetas de latón sucio (arriba del centro)
                lx0 = x0 + int((x1 - x0) * 0.22)
                lx1 = x0 + int((x1 - x0) * 0.78)
                ly0 = y0 + int((y1 - y0) * 0.48)
                ly1 = y0 + int((y1 - y0) * 0.78)
                brass = np.array([0.46, 0.37, 0.19], np.float32)
                c[ly0:ly1, lx0:lx1] = brass * rng.uniform(0.85, 1.1)
                # tarjetita amarillenta dentro del marco
                if rng.random() > 0.12:
                    c[ly0 + 3:ly1 - 3, lx0 + 3:lx1 - 3] = np.array([0.68, 0.62, 0.48], np.float32) * rng.uniform(0.85, 1.05)
                    # rayitas de texto
                    mid_y = (ly0 + ly1) // 2
                    c[mid_y:mid_y + 2, lx0 + 6:lx1 - 6] *= 0.45
                else:
                    # etiqueta rota/ausente
                    c[ly0 + 3:ly1 - 3, lx0 + 3:lx1 - 3] *= 0.35
                # tirador metálico inferior
                px0 = x0 + int((x1 - x0) * 0.36)
                px1 = x0 + int((x1 - x0) * 0.64)
                py0 = y0 + int((y1 - y0) * 0.20)
                py1 = y0 + int((y1 - y0) * 0.34)
                c[py0:py1, px0:px1] = np.array([0.36, 0.29, 0.16], np.float32)
                c[py0 - 2:py0, px0:px1] *= 0.35
        # polvo y humedad general en parte baja
        yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        damp = np.clip((0.30 - yy) * 2.2, 0.0, 0.45)
        c *= (1.0 - damp)[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_DRAWER_GRID, paint_drawer_grid)

    # 3) Madera envejecida oscura (lados, tapa, patas y cajones abiertos)
    def paint_wood(h, w):
        fb = _fbm(rng, h, w, ((5, 0.45), (16, 0.35), (48, 0.20)))
        grain = _fbm(rng, h, max(w // 8, 8), ((6, 0.5), (28, 0.35), (80, 0.15)))
        grain = np.repeat(grain, int(math.ceil(w / grain.shape[1])), axis=1)[:, :w]
        base = np.array([0.24, 0.16, 0.10], np.float32)
        c = base[None, None, :] * (0.68 + 0.42 * grain + 0.22 * fb)[..., None]
        # manchas de humedad / madera aglomerada hinchada en bordes
        stain = np.clip((fb - 0.58) * 2.6, 0.0, 0.55)
        c = c * (1.0 - stain[..., None] * 0.45) + np.array([0.10, 0.08, 0.06]) * stain[..., None] * 0.45
        # arañazos
        for _ in range(45):
            y = int(rng.integers(2, h - 2))
            x0 = int(rng.integers(0, w - 20))
            ln = int(rng.integers(8, 42))
            c[y:min(h, y + 2), x0:min(w, x0 + ln)] *= 1.25
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_WOOD, paint_wood)

    # 4) Metal gris con óxido más marcado (estanterías)
    def paint_shelf_metal(h, w):
        fb = _fbm(rng, h, w, ((5, 0.4), (18, 0.35), (56, 0.25)))
        base = np.array([0.30, 0.32, 0.33], np.float32)
        c = base[None, None, :] * (0.68 + 0.44 * fb)[..., None]
        # manchas de óxido visibles en penumbra
        rn = _fbm(rng, h, w, ((5, 0.4), (16, 0.35), (52, 0.25)))
        rmask = np.clip((rn - 0.48) * 3.2, 0.0, 0.88)
        rust = np.array([0.38, 0.15, 0.06], np.float32) * (0.70 + 0.55 * fb)[..., None]
        c = c * (1.0 - rmask[..., None]) + rust * rmask[..., None]
        # polvo grisáceo-beige
        dust = np.clip((fb - 0.62) * 2.0, 0.0, 0.32)
        c = c * (1.0 - dust[..., None]) + np.array([0.40, 0.37, 0.31]) * dust[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_SHELF_METAL, paint_shelf_metal)

    # 5) Interior oscuro del armario y huecos de fichero
    def paint_dark_int(h, w):
        fb = _fbm(rng, h, w, ((4, 0.5), (16, 0.35), (48, 0.15)))
        base = np.array([0.09, 0.10, 0.095], np.float32)
        c = base[None, None, :] * (0.65 + 0.65 * fb)[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_DARK_INT, paint_dark_int)

    # 6) Metal sucio / latón / cromado oxidado (tiradores, barra, bisagras)
    def paint_trim(h, w):
        fb = _fbm(rng, h, w, ((4, 0.5), (16, 0.5)))
        base = np.array([0.46, 0.42, 0.33], np.float32)
        c = base[None, None, :] * (0.70 + 0.45 * fb)[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_TRIM_METAL, paint_trim)

    # 7) Tela vieja de chaqueta colgada (oliva-marrón desgastada con pliegues y solapa oscura)
    def paint_jacket(h, w):
        fb = _fbm(rng, h, w, ((6, 0.45), (20, 0.35), (64, 0.20)))
        folds = _fbm(rng, 10, w, ((6, 0.6), (18, 0.4)))
        folds = np.repeat(folds[0:1, :], h, axis=0)
        base = np.array([0.21, 0.19, 0.14], np.float32)
        c = base[None, None, :] * (0.62 + 0.36 * fb + 0.28 * folds)[..., None]
        # leve polvo en los hombros (arriba)
        yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        dust = np.clip((yy - 0.72) * 2.0, 0.0, 0.32)
        c = c * (1.0 - dust[..., None]) + np.array([0.38, 0.36, 0.31]) * dust[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_JACKET, paint_jacket)

    # 8) Caja de archivo de cartón: frente con etiqueta, asa troquelada y humedad
    def paint_box_front(h, w):
        fb = _fbm(rng, h, w, ((5, 0.45), (16, 0.35), (48, 0.20)))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        # leve acanalado horizontal de cartón corrugado
        flute = 0.03 * np.sin(yy * 1.1)
        base = np.array([0.48, 0.39, 0.28], np.float32)
        c = base[None, None, :] * (0.78 + 0.30 * fb + flute)[..., None]
        # mancha de humedad en la parte baja
        vn = yy / max(h - 1, 1)
        damp = np.clip((0.28 - vn + (fb - 0.5) * 0.22) * 3.0, 0.0, 0.42)
        c *= (1.0 - damp)[..., None]
        # etiqueta blanca amarillenta impresa en el centro-abajo
        lx0, lx1 = int(w * 0.20), int(w * 0.80)
        ly0, ly1 = int(h * 0.18), int(h * 0.58)
        label_col = np.array([0.74, 0.69, 0.56], np.float32)
        c[ly0:ly1, lx0:lx1] = label_col * (0.86 + 0.18 * fb[ly0:ly1, lx0:lx1])[..., None]
        # borde negro fino y rayas de archivo en la etiqueta
        b = 3
        ink = np.array([0.16, 0.14, 0.12], np.float32)
        c[ly0:ly0 + b, lx0:lx1] = ink
        c[ly1 - b:ly1, lx0:lx1] = ink
        c[ly0:ly1, lx0:lx0 + b] = ink
        c[ly0:ly1, lx1 - b:lx1] = ink
        for row_f in (0.28, 0.38, 0.48):
            ry = int(h * row_f)
            c[ry:ry + 2, lx0 + 14:lx1 - 14] = ink * 1.4
        # asa ovalada troquelada oscura arriba
        cx, cy = w * 0.50, h * 0.76
        rx, ry_ = w * 0.14, h * 0.065
        hole = (((xx - cx) / rx) ** 2 + ((yy - cy) / ry_) ** 2) < 1.0
        rim = (((xx - cx) / (rx + 4)) ** 2 + ((yy - cy) / (ry_ + 4)) ** 2) < 1.0
        c[rim] *= 0.68
        c[hole] = np.array([0.07, 0.06, 0.05], np.float32)
        # borde sombra tapa
        c[int(h * 0.90):, :] *= 0.82
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_BOX_FRONT, paint_box_front)

    # 9) Cartón liso / tapa / cinta de embalaje
    def paint_box_plain(h, w):
        fb = _fbm(rng, h, w, ((5, 0.45), (16, 0.35), (56, 0.20)))
        yy = np.mgrid[0:h, 0:w][0].astype(np.float32)
        base = np.array([0.45, 0.37, 0.26], np.float32)
        c = base[None, None, :] * (0.78 + 0.32 * fb + 0.025 * np.sin(yy * 1.1))[..., None]
        # cinta de embalar marrón amarillenta por el centro
        ty0, ty1 = int(h * 0.44), int(h * 0.56)
        tape = np.array([0.55, 0.44, 0.26], np.float32)
        c[ty0:ty1, :] = c[ty0:ty1, :] * 0.35 + tape * 0.65
        c[ty0:ty0 + 2, :] *= 0.72
        c[ty1 - 2:ty1, :] *= 0.72
        # bordes oscurecidos
        c[:6, :] *= 0.75
        c[-6:, :] *= 0.75
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_BOX_PLAIN, paint_box_plain)

    # 10) 8 lomos de archivadores de colores apagados con etiqueta y ojal metálico
    def paint_binders(h, w):
        fb = _fbm(rng, h, w, ((6, 0.45), (20, 0.35), (64, 0.20)))
        palette = [
            (0.28, 0.33, 0.24),  # verde oliva apagado
            (0.20, 0.26, 0.33),  # azul pizarra viejo
            (0.37, 0.20, 0.19),  # burdeos sucio
            (0.46, 0.39, 0.23),  # ocre mostaza apagado
            (0.24, 0.25, 0.26),  # gris carbón
            (0.23, 0.33, 0.33),  # verde azulado apagado
            (0.44, 0.41, 0.35),  # beige grisáceo
            (0.32, 0.24, 0.18),  # marrón archivo
        ]
        c = np.zeros((h, w, 3), np.float32)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nb = len(palette)
        sw = w / nb
        for i, col in enumerate(palette):
            x0, x1 = int(i * sw), int((i + 1) * sw)
            col_a = np.array(col, np.float32)
            c[:, x0:x1] = col_a[None, None, :] * (0.76 + 0.36 * fb[:, x0:x1])[..., None]
            # sombra lateral de separación entre archivadores
            c[:, x0:min(w, x0 + 3)] *= 0.35
            c[:, max(0, x1 - 3):x1] *= 0.42
            # desgaste arriba y abajo
            c[:10, x0:x1] *= 0.65
            c[-10:, x0:x1] *= 0.72
            # etiqueta amarillenta en el tercio superior
            ly0, ly1 = int(h * 0.56), int(h * 0.84)
            lx0, lx1 = x0 + 5, x1 - 5
            if lx1 > lx0:
                lbl = np.array([0.74, 0.69, 0.55], np.float32) * rng.uniform(0.86, 1.04)
                c[ly0:ly1, lx0:lx1] = lbl * (0.85 + 0.22 * fb[ly0:ly1, lx0:lx1])[..., None]
                # rayitas de texto
                for rf in (0.64, 0.71, 0.78):
                    ry = int(h * rf)
                    c[ry:ry + 2, lx0 + 4:lx1 - 4] *= 0.38
            # ojal circular para el dedo en el tercio inferior
            cx, cy = (x0 + x1) * 0.5, h * 0.24
            r = (x1 - x0) * 0.17
            dist = np.hypot(xx[:, x0:x1] - cx, yy[:, x0:x1] - cy)
            ring = (dist < r + 2.5) & (dist >= r)
            hole = dist < r
            sub = c[:, x0:x1]
            sub[ring] = np.array([0.52, 0.49, 0.42], np.float32)
            sub[hole] = np.array([0.08, 0.08, 0.08], np.float32)
            c[:, x0:x1] = sub
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_BINDERS, paint_binders)

    # 11) Papeles amarillentos con texto mecanografiado y manchas
    def paint_paper(h, w):
        fb = _fbm(rng, h, w, ((4, 0.45), (14, 0.35), (48, 0.20)))
        base = np.array([0.74, 0.68, 0.53], np.float32)
        c = base[None, None, :] * (0.82 + 0.24 * fb)[..., None]
        # bordes más oscuros y amarillentos (oxidación del papel)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ed = np.minimum.reduce([xx / w, (w - xx) / w, yy / h, (h - yy) / h])
        c *= (0.76 + 0.24 * np.clip(ed / 0.10, 0.0, 1.0))[..., None]
        # líneas de texto mecanografiado apagado
        for row in range(18, h - 20, 9):
            if rng.random() < 0.2:
                continue
            x0 = int(w * 0.12)
            x1 = int(w * rng.uniform(0.45, 0.88))
            mask = rng.random(x1 - x0) > 0.22
            line_col = c[row:row + 2, x0:x1] * 0.52
            c[row:row + 2, x0:x1][:, mask] = line_col[:, mask]
        # mancha de humedad / café
        cx, cy = w * 0.68, h * 0.32
        dist = np.hypot(xx - cx, yy - cy)
        ring = np.exp(-((dist - 28.0) / 5.5) ** 2) * 0.28 + np.exp(-(dist / 32.0) ** 2) * 0.10
        c = c * (1.0 - ring[..., None]) + np.array([0.42, 0.31, 0.18]) * ring[..., None]
        # sello rojo apagado
        sx0, sx1, sy0, sy1 = int(w * 0.56), int(w * 0.82), int(h * 0.72), int(h * 0.82)
        c[sy0:sy1, sx0:sx1] = c[sy0:sy1, sx0:sx1] * 0.75 + np.array([0.55, 0.22, 0.18]) * 0.25
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_PAPER, paint_paper)

    # 12) Carpetas manila y cantos de hojas apiladas
    def paint_folder(h, w):
        fb = _fbm(rng, h, w, ((5, 0.45), (16, 0.35), (48, 0.20)))
        base = np.array([0.60, 0.51, 0.34], np.float32)
        c = base[None, None, :] * (0.78 + 0.30 * fb)[..., None]
        # líneas finas horizontales en la mitad inferior para cantos de pila de papeles
        half = h // 2
        for y in range(0, half, 3):
            c[y:y + 1, :] = np.array([0.74, 0.68, 0.54], np.float32) * rng.uniform(0.85, 1.05)
            if y + 1 < half:
                c[y + 1:y + 2, :] *= 0.62
        # mancha de suciedad en carpeta superior
        c[half:, :] *= (0.85 + 0.25 * fb[half:, :])[..., None]
        return np.clip(c, 0.0, 1.0)

    fill_region(UV_FOLDER, paint_folder)

    img = np.clip(img, 0.0, 1.0)
    rgba = np.concatenate([img, np.ones((N, N, 1), np.float32)], axis=2)
    im = bpy.data.images.new("T_kit_archivo", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_kit_archivo")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.78
    bsdf.inputs["Metallic"].default_value = 0.06
    return mat


# ================================================================ utilidades de malla y UV
class MeshKit:
    """Constructor de malla con regiones UV etiquetadas por cara (cero n-gons, normales limpias)."""

    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.uv_layer = self.bm.loops.layers.uv.verify()

    def _map_faces_box(self, faces, uv_rect, jitter_uv=False, align_z=False, z_range=(0.0, 2.0)):
        u0, v0, u1, v1 = uv_rect
        du, dv = u1 - u0, v1 - v0
        for f in faces:
            f.smooth = False
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            a, b = [(1, 2), (0, 2), (0, 1)][ax]
            cos_ = [l.vert.co for l in f.loops]
            pa = [c[a] for c in cos_]
            pb = [c[b] for c in cos_]
            mn_a, mx_a = min(pa), max(pa)
            mn_b, mx_b = min(pb), max(pb)
            span_a = max(mx_a - mn_a, 1e-5)
            span_b = max(mx_b - mn_b, 1e-5)
            ou = self.rng.uniform(0.0, 0.15) if jitter_uv else 0.0
            ov = self.rng.uniform(0.0, 0.15) if jitter_uv else 0.0
            for l, c in zip(f.loops, cos_):
                fu = (c[a] - mn_a) / span_a
                if align_z and b == 2:
                    fv = max(0.0, min(1.0, (c.z - z_range[0]) / max(z_range[1] - z_range[0], 1e-5)))
                else:
                    fv = (c[b] - mn_b) / span_b
                if jitter_uv:
                    u = u0 + (ou + fu * 0.85) * du
                    v = v0 + (ov + fv * 0.85) * dv
                else:
                    u = u0 + fu * du
                    v = v0 + fv * dv
                l[self.uv_layer].uv = (u, v)

    def _map_faces_direct(self, faces, uv_rect, axis_u=0, axis_v=2, bounds=None):
        """Mapea directamente dos ejes locales al rectángulo UV (ideal para frentes con etiqueta o rejilla)."""
        u0, v0, u1, v1 = uv_rect
        all_co = [l.vert.co for f in faces for l in f.loops]
        if bounds is None:
            ua = [c[axis_u] for c in all_co]
            va = [c[axis_v] for c in all_co]
            lo_u, hi_u = min(ua), max(ua)
            lo_v, hi_v = min(va), max(va)
        else:
            lo_u, hi_u, lo_v, hi_v = bounds
        su = max(hi_u - lo_u, 1e-5)
        sv = max(hi_v - lo_v, 1e-5)
        for f in faces:
            f.smooth = False
            for l in f.loops:
                fu = max(0.0, min(1.0, (l.vert.co[axis_u] - lo_u) / su))
                fv = max(0.0, min(1.0, (l.vert.co[axis_v] - lo_v) / sv))
                l[self.uv_layer].uv = (u0 + fu * (u1 - u0), v0 + fv * (v1 - v0))

    def box(self, x, y, z, uv_rect, rot=(0, 0, 0), pivot=None, cuts=0, jitter=0.0,
            jitter_uv=False, align_z=False, z_range=(0.0, 2.0), front_uv=None):
        """Crea una caja en [x0,x1]x[y0,y1]x[z0,z1], opcionalmente rotada y abollada."""
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        for v in verts:
            sx, sy, sz = v.co.x + 0.5, v.co.y + 0.5, v.co.z + 0.5
            v.co = Vector((
                x[0] + sx * (x[1] - x[0]),
                y[0] + sy * (y[1] - y[0]),
                z[0] + sz * (z[1] - z[0]),
            ))
        faces = list({f for v in verts for f in v.link_faces})
        if cuts > 0:
            edges = list({e for f in faces for e in f.edges})
            r = bmesh.ops.subdivide_edges(self.bm, edges=edges, cuts=cuts, use_grid_fill=True)
            verts = list({v for v in verts if v.is_valid} | {
                v for v in r["geom"] if isinstance(v, bmesh.types.BMVert) and v.is_valid})
            faces = list({f for v in verts for f in v.link_faces})
        if jitter > 0.0:
            for v in verts:
                v.co += Vector((
                    self.rng.uniform(-jitter, jitter),
                    self.rng.uniform(-jitter, jitter),
                    self.rng.uniform(-jitter, jitter),
                ))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for f in faces:
            f.normal_update()
        # asignar UVs antes de rotar para mantener orientación natural
        if front_uv is not None:
            front_f = [f for f in faces if f.normal.y < -0.5]
            other_f = [f for f in faces if f not in front_f]
            if front_f:
                self._map_faces_direct(front_f, front_uv, axis_u=0, axis_v=2)
            if other_f:
                self._map_faces_box(other_f, uv_rect, jitter_uv=jitter_uv, align_z=align_z, z_range=z_range)
        else:
            self._map_faces_box(faces, uv_rect, jitter_uv=jitter_uv, align_z=align_z, z_range=z_range)

        if any(abs(a) > 1e-6 for a in rot):
            c = Vector(pivot) if pivot is not None else Vector(((x[0] + x[1]) * 0.5, (y[0] + y[1]) * 0.5, (z[0] + z[1]) * 0.5))
            R = Euler(rot, "XYZ").to_matrix()
            for v in verts:
                v.co = c + R @ (v.co - c)
            for f in faces:
                f.normal_update()
        return verts, faces

    def hollow_box(self, x, y, z, open_face, wall, uv_ext, uv_int, base_h=None, top_h=None,
                   rot=(0, 0, 0), pivot=None, dent_sides=0.0):
        """Crea una caja hueca 100% manifold (sin z-fighting ni caras ocultas) abierta por
        open_face ('-Y' para armario/cajón frontal, '+Z' para caja abierta o cajón superior).
        """
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        for v in verts:
            sx, sy, sz = v.co.x + 0.5, v.co.y + 0.5, v.co.z + 0.5
            v.co = Vector((
                x[0] + sx * (x[1] - x[0]),
                y[0] + sy * (y[1] - y[0]),
                z[0] + sz * (z[1] - z[0]),
            ))
        faces = list({f for v in verts for f in v.link_faces})
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for f in faces:
            f.normal_update()

        if open_face == "-Y":
            target_f = min(faces, key=lambda f: f.normal.y)
            bh = base_h if base_h is not None else wall
            th = top_h if top_h is not None else wall
            # marco frontal con grosor preciso: extrude_discrete_faces sustituye target_f
            ret = bmesh.ops.extrude_discrete_faces(self.bm, faces=[target_f])
            inner_f = ret["faces"][0]
            for v in inner_f.verts:
                v.co.x = x[0] + wall if v.co.x < (x[0] + x[1]) * 0.5 else x[1] - wall
                v.co.z = z[0] + bh if v.co.z < (z[0] + z[1]) * 0.5 else z[1] - th
                v.co.y = y[0]
            rim_verts = list(inner_f.verts)
            # segunda extrusión discreta hacia el fondo (+Y): elimina inner_f y evita bordes no-manifold
            ret2 = bmesh.ops.extrude_discrete_faces(self.bm, faces=[inner_f])
            back_f = ret2["faces"][0]
            new_verts = list(back_f.verts)
            for v in new_verts:
                v.co.y = y[1] - wall
            int_set = {back_f} | {f for v in new_verts for f in v.link_faces}
            all_f = list({f for v in (list(verts) + rim_verts + new_verts) if v.is_valid for f in v.link_faces})
            ext_f = [f for f in all_f if f not in int_set]
        elif open_face == "+Z":
            target_f = max(faces, key=lambda f: f.normal.z)
            ret = bmesh.ops.extrude_discrete_faces(self.bm, faces=[target_f])
            inner_f = ret["faces"][0]
            for v in inner_f.verts:
                v.co.x = x[0] + wall if v.co.x < (x[0] + x[1]) * 0.5 else x[1] - wall
                v.co.y = y[0] + wall if v.co.y < (y[0] + y[1]) * 0.5 else y[1] - wall
                v.co.z = z[1]
            rim_verts = list(inner_f.verts)
            ret2 = bmesh.ops.extrude_discrete_faces(self.bm, faces=[inner_f])
            bot_f = ret2["faces"][0]
            new_verts = list(bot_f.verts)
            for v in new_verts:
                v.co.z = z[0] + wall
            int_set = {bot_f} | {f for v in new_verts for f in v.link_faces}
            all_f = list({f for v in (list(verts) + rim_verts + new_verts) if v.is_valid for f in v.link_faces})
            ext_f = [f for f in all_f if f not in int_set]
        else:
            raise ValueError(open_face)

        # abolladura leve en paredes exteriores si se pide (subdividiendo laterales exteriores)
        if dent_sides > 0.0 and open_face == "-Y":
            side_ext = [f for f in ext_f if abs(f.normal.x) > 0.8 and f.calc_area() > 0.4]
            if side_ext:
                poked = bmesh.ops.poke(self.bm, faces=side_ext)
                for v in poked["verts"]:
                    v.co.x += self.rng.uniform(-dent_sides, dent_sides)
                    v.co.z += self.rng.uniform(-0.08, 0.08)
                ext_f = [f for f in ext_f if f.is_valid] + list(poked["faces"])

        all_f = [f for f in ext_f if f.is_valid] + [f for f in int_set if f.is_valid]
        bmesh.ops.recalc_face_normals(self.bm, faces=all_f)
        for f in all_f:
            f.normal_update()

        self._map_faces_box([f for f in ext_f if f.is_valid], uv_ext, align_z=(open_face == "-Y"), z_range=z)
        self._map_faces_box([f for f in int_set if f.is_valid], uv_int)

        if any(abs(a) > 1e-6 for a in rot):
            vs = list({v for f in all_f for v in f.verts})
            c = Vector(pivot) if pivot is not None else Vector(((x[0] + x[1]) * 0.5, (y[0] + y[1]) * 0.5, (z[0] + z[1]) * 0.5))
            R = Euler(rot, "XYZ").to_matrix()
            for v in vs:
                v.co = c + R @ (v.co - c)
            for f in all_f:
                f.normal_update()
        return all_f

    def cylinder(self, p0, p1, radius, segs, uv_rect):
        """Cilindro cerrado entre p0 y p1."""
        p0, p1 = Vector(p0), Vector(p1)
        axis = p1 - p0
        length = axis.length
        ret = bmesh.ops.create_cone(
            self.bm, cap_ends=True, cap_tris=True, segments=segs,
            radius1=radius, radius2=radius, depth=length,
        )
        verts = ret["verts"]
        q = Vector((0, 0, 1)).rotation_difference(axis.normalized())
        mid = (p0 + p1) * 0.5
        M = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(self.bm, matrix=M, verts=verts)
        faces = list({f for v in verts for f in v.link_faces})
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for f in faces:
            f.normal_update()
        self._map_faces_box(faces, uv_rect)
        return verts, faces

    def to_object(self, name, mat, location=(0, 0, 0)):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        ob.location = Vector(location)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def binder_uv(idx):
    """Sub-rectángulo del lomo de archivador i (0..7) dentro de UV_BINDERS."""
    u0, v0, u1, v1 = UV_BINDERS
    du = (u1 - u0) / 8.0
    pad = 0.002
    return (u0 + idx * du + pad, v0 + 0.004, u0 + (idx + 1) * du - pad, v1 - 0.004)


def binder_span_uv(i0, count):
    """Sub-rectángulo que abarca 'count' lomos seguidos (para bloques de archivadores)."""
    u0, v0, u1, v1 = UV_BINDERS
    du = (u1 - u0) / 8.0
    i0 = i0 % (8 - count + 1)
    return (u0 + i0 * du + 0.002, v0 + 0.004, u0 + (i0 + count) * du - 0.002, v1 - 0.004)


# ================================================================ 1. armario + puertas
def build_armario(rng, mat, pos):
    """Armario metálico de 2 puertas 1.00 x 0.60 x 2.00, hueco por dentro (escondite),
    con barra de colgar, chaqueta vieja colgada y dos puertas hijas con rejillas a 1.45-1.70 m.
    """
    mk = MeshKit(rng)
    # Cuerpo hueco manifold: X [-0.50, +0.50], Y [-0.260, +0.300], Z [0.00, 2.00]
    # Las puertas cerradas ocupan Y [-0.282, -0.262] y sus tiradores llegan a Y=-0.300 -> 1.00 x 0.60 x 2.00 exacto.
    mk.hollow_box(
        x=(-0.500, 0.500), y=(-0.260, 0.300), z=(0.000, 2.000),
        open_face="-Y", wall=0.026, base_h=0.070, top_h=0.032,
        uv_ext=UV_LOCKER_EXT, uv_int=UV_DARK_INT, dent_sides=0.005,
    )
    # Barra metálica horizontal de colgar a z=1.84 (encastrada 5 mm en paredes interiores)
    mk.cylinder((-0.478, 0.04, 1.84), (0.478, 0.04, 1.84), radius=0.014, segs=6, uv_rect=UV_TRIM_METAL)
    # Chaqueta vieja colgada en percha con silueta clara de abrigo (hombros caídos, torso, mangas, cuello),
    # ladeada hacia la pared derecha (+X) dejando amplio espacio de pie a la izquierda (-0.47..+0.08)
    # Gancho + percha triangular
    mk.box((0.26, 0.285), (0.024, 0.056), (1.76, 1.856), UV_TRIM_METAL)
    mk.box((0.11, 0.43), (0.012, 0.068), (1.715, 1.765), UV_TRIM_METAL, rot=(0.0, 0.04, 0.26))
    # Hombros anchos en cuña
    mk.box((0.09, 0.44), (-0.01, 0.10), (1.60, 1.73), UV_JACKET,
           rot=(0.02, 0.05, 0.26), cuts=1, jitter=0.008)
    # Torso abierto de la chaqueta (2 faldones con abertura central oscura para que se lea como chaqueta)
    mk.box((0.12, 0.26), (-0.02, 0.11), (1.06, 1.63), UV_JACKET,
           rot=(0.04, 0.04, 0.24), cuts=1, jitter=0.010)
    mk.box((0.27, 0.42), (-0.01, 0.12), (1.04, 1.64), UV_JACKET,
           rot=(-0.03, 0.06, 0.28), cuts=1, jitter=0.010)
    # Dos mangas colgando hacia abajo por los lados
    mk.box((0.05, 0.14), (-0.03, 0.06), (1.14, 1.66), UV_JACKET,
           rot=(-0.06, 0.12, 0.20), cuts=1, jitter=0.007)
    mk.box((0.38, 0.45), (0.02, 0.12), (1.12, 1.66), UV_JACKET,
           rot=(0.05, -0.06, 0.30), cuts=1, jitter=0.007)
    # Cuello doblado oscuro
    mk.box((0.21, 0.33), (-0.01, 0.09), (1.70, 1.77), UV_DARK_INT, rot=(0.0, 0.04, 0.26))

    armario = mk.to_object("armario", mat, location=pos)

    # Puertas hijas con origen en la bisagra exterior del frente:
    # armario_puerta_L: lado -X, bisagra en (-0.500, -0.282, 0.0), se extiende hacia +X
    # armario_puerta_R: lado +X, bisagra en (+0.500, -0.282, 0.0), se extiende hacia -X
    for side, name in ((-1, "armario_puerta_L"), (1, "armario_puerta_R")):
        dmk = MeshKit(rng)
        if side == -1:
            dx0, dx1 = 0.003, 0.495
            handle_x = (0.435, 0.462)
            vent_x = (0.075, 0.425)
            hinge_x = (0.000, 0.016)
        else:
            dx0, dx1 = -0.495, -0.003
            handle_x = (-0.462, -0.435)
            vent_x = (-0.425, -0.075)
            hinge_x = (-0.016, 0.000)

        # Hoja principal de puerta (2 cm de grosor, y=0.000..0.020), ligeramente abollada
        verts, faces = dmk.box(
            (dx0, dx1), (0.000, 0.020), (0.068, 1.970),
            UV_LOCKER_EXT, cuts=2, jitter=0.0, align_z=True, z_range=(0.0, 2.0),
        )
        for v in verts:
            if (dx0 + 0.05 < v.co.x < dx1 - 0.05) and (0.20 < v.co.z < 1.85):
                v.co.y += rng.uniform(-0.003, 0.004)
        bmesh.ops.recalc_face_normals(dmk.bm, faces=faces)

        # Fondo oscuro detrás de las rejillas (encastrado 4 mm en la puerta para 0 z-fighting)
        dmk.box((vent_x[0] - 0.005, vent_x[1] + 0.005), (-0.004, 0.006), (1.445, 1.705), UV_DARK_INT)

        # 5 lamas horizontales de ventilación inclinadas a la altura de los ojos (1.45 - 1.70 m)
        for k in range(5):
            lz = 1.462 + k * 0.052
            dmk.box(
                vent_x, (-0.015, 0.007), (lz, lz + 0.022),
                UV_LOCKER_EXT, rot=(math.radians(-26), 0.0, 0.0),
                align_z=True, z_range=(0.0, 2.0),
            )

        # Portatarjeta / número de armario arriba de las rejillas
        cx = (dx0 + dx1) * 0.5
        dmk.box((cx - 0.055, cx + 0.055), (-0.005, 0.006), (1.76, 1.83), UV_PAPER)

        # Tirador vertical + placa de cerradura (altura ~1.04 m; llega hasta local y=-0.018 => mundo -0.300)
        dmk.box((handle_x[0] - 0.010, handle_x[1] + 0.010), (-0.006, 0.006), (0.97, 1.15), UV_TRIM_METAL)
        dmk.box((handle_x[0] + 0.004, handle_x[1] - 0.004), (-0.018, -0.002), (1.00, 1.12), UV_TRIM_METAL)

        # 2 bisagras pequeñas en la arista exterior (y=-0.007..0.012 sin coplanar con 0.000/0.020)
        for hz in (0.28, 1.72):
            dmk.box(hinge_x, (-0.007, 0.012), (hz - 0.035, hz + 0.035), UV_TRIM_METAL)

        door = dmk.to_object(name, mat, location=(side * 0.500, -0.282, 0.0))
        door.parent = armario

    return armario


# ================================================================ 2. estanteria
def _build_rack_frame(mk, rng, broken=False):
    """Estructura metálica de 2.00 x 0.45 x 2.20 con 4 postes, refuerzo central y 5 baldas."""
    pw = 0.038
    # 4 postes esquineros apoyados planos en z=0..2.20 (leve torsión en vértices superiores si rota)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0 = -1.000 if sx < 0 else 1.000 - pw
            y0 = -0.225 if sy < 0 else 0.225 - pw
            vs, _ = mk.box((x0, x0 + pw), (y0, y0 + pw), (0.000, 2.200), UV_SHELF_METAL, jitter_uv=True)
            # inclinar levemente la parte alta hacia dentro (sin salirse de la huella ni bajar de z=0)
            bend_x = (-sx) * (rng.uniform(0.004, 0.012) if broken else rng.uniform(0.001, 0.004))
            bend_y = (-sy) * (rng.uniform(0.003, 0.009) if broken else rng.uniform(0.001, 0.003))
            for v in vs:
                if v.co.z > 1.0:
                    v.co.x += bend_x
                    v.co.y += bend_y
    # Poste trasero intermedio en x=0 (lado trasero +Y, separado 3 mm del plano +0.225 para 0 coplanar)
    mk.box((-0.018, 0.018), (0.184, 0.222), (0.000, 2.195), UV_SHELF_METAL, jitter_uv=True)
    # Cruces traseras en X (+Y) en planos Y distintos (0.188..0.200 y 0.197..0.209) -> 0 z-fighting
    for cx in (-0.50, 0.50):
        mk.box((cx - 0.48, cx + 0.48), (0.188, 0.200), (0.98, 1.015), UV_SHELF_METAL,
               rot=(0.0, math.radians(32), 0.0), jitter_uv=True)
        mk.box((cx - 0.48, cx + 0.48), (0.197, 0.209), (0.98, 1.015), UV_SHELF_METAL,
               rot=(0.0, math.radians(-32), 0.0), jitter_uv=True)

    # 5 baldas: z = 0.10, 0.56, 1.02, 1.48, 1.94 (grosor 0.032 m)
    shelf_zs = [0.10, 0.56, 1.02, 1.48, 1.94]
    for idx, sz in enumerate(shelf_zs):
        if broken and idx == 3:
            # Balda #4 descolgada en diagonal: sujeta en x=-0.96 a z=1.49 y apoyada encima de la balda #3 (z=1.055) en x=+0.94
            # (ángulo ~13.2°, sin atravesar físicamente ninguna otra balda!)
            mk.box(
                (-0.96, 0.94), (-0.210, 0.210), (1.262, 1.294),
                UV_SHELF_METAL, rot=(math.radians(2.5), math.radians(13.2), 0.0),
                jitter_uv=True,
            )
        else:
            sag = rng.uniform(-0.006, 0.006) if broken else rng.uniform(-0.002, 0.002)
            mk.box((-0.992, 0.992), (-0.218, 0.218), (sz, sz + 0.032),
                   UV_SHELF_METAL, rot=(0.0, sag, 0.0), jitter_uv=True)
    return shelf_zs


def build_estanteria(rng, mat, pos):
    """Estantería metálica 2.00 x 0.45 x 2.20 de 5 baldas llena de archivadores,
    carpetas inclinadas, cajas de archivo y montones de papel con huecos y desorden.
    """
    mk = MeshKit(rng)
    shelf_zs = _build_rack_frame(mk, rng, broken=False)

    def add_binder_block(x0, x1, z_base, h, depth, idx0, count, tilt_y=0.0, y_shift=0.0):
        # penetra 3 mm en la balda para evitar floating y back-to-back
        mk.box(
            (x0, x1), (-0.210 + y_shift, -0.210 + y_shift + depth), (z_base - 0.003, z_base + h),
            UV_FOLDER, rot=(0.0, tilt_y, 0.0),
            front_uv=binder_span_uv(idx0, count),
        )

    def add_archive_box(x0, x1, z_base, h=0.25, y0=-0.205, y1=0.190, yaw=0.0):
        mk.box((x0, x1), (y0, y1), (z_base - 0.003, z_base + h - 0.03), UV_BOX_PLAIN,
               rot=(0.0, 0.0, yaw), front_uv=UV_BOX_FRONT)
        # tapa ligeramente saliente
        mk.box((x0 - 0.006, x1 + 0.006), (y0 - 0.006, y1 + 0.006), (z_base + h - 0.036, z_base + h),
               UV_BOX_PLAIN, rot=(0.0, 0.0, yaw))

    def add_paper_stack(x0, x1, z_base, h=0.12, y0=-0.195, y1=0.14):
        mk.box((x0, x1), (y0, y1), (z_base - 0.003, z_base + h), UV_FOLDER,
               rot=(0.0, 0.0, rng.uniform(-0.08, 0.08)))
        # hoja superior amarillenta ligeramente ladeada
        mk.box((x0 + 0.01, x1 - 0.01), (y0 + 0.01, y1 - 0.01), (z_base + h - 0.002, z_base + h + 0.012),
               UV_PAPER, rot=(0.0, 0.0, rng.uniform(-0.18, 0.18)))

    # Balda 0 (z=0.132): 3 cajas de archivo grandes + pila de papel + hueco
    z0 = shelf_zs[0] + 0.032
    add_archive_box(-0.94, -0.56, z0, h=0.29, yaw=0.03)
    add_archive_box(-0.50, -0.10, z0, h=0.28, yaw=-0.04)
    add_paper_stack(0.02, 0.34, z0, h=0.15)
    add_archive_box(0.42, 0.86, z0, h=0.31, yaw=0.02)

    # Balda 1 (z=0.592): bloques de archivadores + carpetas inclinadas + hueco a la derecha
    z1 = shelf_zs[1] + 0.032
    add_binder_block(-0.95, -0.63, z1, 0.33, 0.31, 0, 4)
    add_binder_block(-0.62, -0.34, z1, 0.32, 0.30, 4, 3, y_shift=0.015)
    # archivador inclinado apoyado contra el bloque (y_shift para evitar cara frontal coplanar)
    add_binder_block(-0.30, -0.23, z1, 0.32, 0.29, 2, 1, tilt_y=math.radians(-18), y_shift=0.007)
    # hueco central con papeles horizontales
    add_paper_stack(-0.08, 0.26, z1, h=0.11)
    add_binder_block(0.34, 0.70, z1, 0.33, 0.31, 1, 4)
    add_binder_block(0.73, 0.80, z1, 0.31, 0.29, 6, 1, tilt_y=math.radians(-22), y_shift=0.008)

    # Balda 2 (z=1.052): muy llena en centro e izquierda, archivadores de colores apagados
    z2 = shelf_zs[2] + 0.032
    add_binder_block(-0.94, -0.60, z2, 0.33, 0.30, 3, 4)
    add_binder_block(-0.56, -0.49, z2, 0.32, 0.29, 0, 1, tilt_y=math.radians(-14), y_shift=0.008)
    add_archive_box(-0.34, 0.06, z2, h=0.26, yaw=-0.05)
    add_binder_block(0.14, 0.46, z2, 0.34, 0.31, 5, 3)
    add_binder_block(0.47, 0.85, z2, 0.32, 0.30, 0, 4, y_shift=0.012)
    add_binder_block(0.88, 0.94, z2, 0.31, 0.29, 3, 1, tilt_y=math.radians(-11), y_shift=0.006)

    # Balda 3 (z=1.512): mezcla de archivadores, pila gruesa y caja pequeña
    z3 = shelf_zs[3] + 0.032
    add_paper_stack(-0.92, -0.60, z3, h=0.18)
    add_binder_block(-0.52, -0.18, z3, 0.33, 0.30, 2, 4)
    add_binder_block(-0.14, -0.07, z3, 0.32, 0.29, 7, 1, tilt_y=math.radians(-24), y_shift=0.009)
    add_binder_block(0.16, 0.44, z3, 0.33, 0.31, 4, 3, tilt_y=math.radians(8), y_shift=0.005)
    add_archive_box(0.54, 0.92, z3, h=0.25, yaw=0.04)

    # Balda 4 superior (z=1.972): cajas bajas y pilas (hasta z=2.195 sin pasar de 2.20)
    z4 = shelf_zs[4] + 0.032
    add_archive_box(-0.90, -0.48, z4, h=0.21, yaw=-0.03)
    add_paper_stack(-0.32, 0.06, z4, h=0.14)
    add_archive_box(0.22, 0.62, z4, h=0.22, yaw=0.05)
    add_paper_stack(0.68, 0.94, z4, h=0.10)

    return mk.to_object("estanteria", mat, location=pos)


# ================================================================ 3. estanteria_caida
def build_estanteria_caida(rng, mat, pos):
    """Variante 2.00 x 0.45 x 2.20 de pie: baldas medio vacías, una balda descolgada en diagonal
    y papeles/archivadores cayendo dentro de la misma huella.
    """
    mk = MeshKit(rng)
    shelf_zs = _build_rack_frame(mk, rng, broken=True)

    # Pocos objetos dispersos en las baldas intactas
    # Balda 0 (z=0.132): caja aplastada, archivadores tumbados y montón de papeles caídos
    z0 = shelf_zs[0] + 0.032
    mk.box((-0.90, -0.52), (-0.19, 0.18), (z0 - 0.003, z0 + 0.24), UV_BOX_PLAIN,
           rot=(0.04, -0.06, 0.08), front_uv=UV_BOX_FRONT)
    mk.box((-0.44, -0.14), (-0.18, 0.14), (z0 - 0.003, z0 + 0.08), UV_FOLDER,
           rot=(0.0, 0.0, 0.22), front_uv=binder_uv(2))
    # Montón de papeles caídos al suelo bajo la balda derecha (z>=0, sin coplanaridad ni bajando de z=0)
    for k in range(6):
        px = 0.10 + k * 0.14
        py = rng.uniform(-0.11, 0.05)
        vs, _ = mk.box((px - 0.10, px + 0.10), (py - 0.075, py + 0.075),
                       (0.002 + k * 0.011, 0.014 + k * 0.011),
                       UV_PAPER if k % 2 == 0 else UV_FOLDER,
                       rot=(rng.uniform(-0.06, 0.06), rng.uniform(-0.08, 0.08), rng.uniform(-0.5, 0.5)))
        mnz = min(v.co.z for v in vs)
        if mnz < 0.0:
            for v in vs:
                v.co.z -= mnz

    # Balda 1 (z=0.592): extremo bajo donde se apoya la balda diagonal + archivadores derrumbados
    z1 = shelf_zs[1] + 0.032
    mk.box((-0.92, -0.68), (-0.20, 0.10), (z1 - 0.003, z1 + 0.31), UV_FOLDER,
           rot=(0.0, math.radians(-16), 0.0), front_uv=binder_span_uv(1, 3))
    # Archivadores caídos de lado en el extremo derecho
    mk.box((0.28, 0.60), (-0.17, 0.12), (z1 - 0.003, z1 + 0.09), UV_FOLDER,
           rot=(0.05, 0.02, -0.25), front_uv=binder_uv(4))
    mk.box((0.52, 0.86), (-0.18, 0.10), (z1 + 0.06, z1 + 0.15), UV_FOLDER,
           rot=(-0.08, 0.18, 0.18), front_uv=binder_uv(0))
    # Papeles apilados caóticos donde aterriza la balda diagonal
    for k in range(4):
        mk.box((0.18 + k * 0.12, 0.42 + k * 0.12), (-0.18, 0.08),
               (z1 + 0.08 + k * 0.025, z1 + 0.105 + k * 0.025),
               UV_PAPER, rot=(rng.uniform(-0.12, 0.12), rng.uniform(-0.25, 0.15), rng.uniform(-0.4, 0.4)))

    # Balda 2 (z=1.052): casi vacía a la izquierda, 2 archivadores caídos y montón de hojas donde apoya la balda diagonal
    z2 = shelf_zs[2] + 0.032
    mk.box((-0.90, -0.82), (-0.20, 0.09), (z2 - 0.003, z2 + 0.31), UV_FOLDER,
           rot=(0.0, math.radians(-26), 0.0), front_uv=binder_uv(5))
    mk.box((-0.72, -0.44), (-0.17, 0.11), (z2 - 0.003, z2 + 0.08), UV_FOLDER,
           rot=(0.0, 0.0, 0.30), front_uv=binder_uv(3))
    # Papeles y carpetas acumuladas en el extremo derecho de la balda 2 bajo la caída de la balda 3
    for k in range(3):
        mk.box((0.46 + k * 0.12, 0.72 + k * 0.12), (-0.18, 0.10),
               (z2 - 0.002 + k * 0.016, z2 + 0.016 + k * 0.016),
               UV_PAPER if k % 2 == 0 else UV_FOLDER,
               rot=(rng.uniform(-0.08, 0.08), rng.uniform(-0.12, 0.12), rng.uniform(-0.4, 0.4)))

    # Balda 3 descolgada en diagonal: ángulo +13.2° en Y (izquierda alta ~1.50, derecha apoyada en balda 2 ~1.06)
    ang = math.radians(13.2)
    # Altura de la cara superior de la balda diagonal a lo largo de s: z(s) = 1.294 - s*tan(13.2°)
    for s, w_item, h_item, is_paper in (
        (-0.56, 0.24, 0.18, False),   # caja deslizando arriba-izquierda
        (-0.20, 0.26, 0.032, True),   # fajo de papeles resbalando
        (0.10, 0.25, 0.022, True),    # carpeta abierta cayendo
        (0.38, 0.24, 0.018, True),    # papeles saliendo hacia abajo
        (0.64, 0.24, 0.020, True),    # cascada de hojas aterrizando sobre balda 2
    ):
        cz = 1.294 - s * math.tan(ang) + h_item * 0.45
        if is_paper:
            mk.box((s - w_item * 0.5, s + w_item * 0.5), (-0.17, 0.09),
                   (cz - h_item * 0.5, cz + h_item * 0.5),
                   UV_PAPER if s > 0 else UV_FOLDER,
                   rot=(rng.uniform(-0.08, 0.12), ang + rng.uniform(-0.06, 0.10), rng.uniform(-0.28, 0.28)))
        else:
            mk.box((s - w_item * 0.5, s + w_item * 0.5), (-0.18, 0.15),
                   (cz - h_item * 0.5, cz + h_item * 0.5),
                   UV_BOX_PLAIN, rot=(0.03, ang, 0.08), front_uv=UV_BOX_FRONT)

    # Balda 4 superior (z=1.972): solo una caja olvidada y una carpeta tumbada
    z4 = shelf_zs[4] + 0.032
    mk.box((-0.86, -0.46), (-0.19, 0.16), (z4 - 0.003, z4 + 0.21), UV_BOX_PLAIN,
           rot=(0.0, 0.0, 0.09), front_uv=UV_BOX_FRONT)
    mk.box((0.52, 0.84), (-0.16, 0.11), (z4 - 0.003, z4 + 0.05), UV_PAPER, rot=(0.0, 0.0, -0.18))

    return mk.to_object("estanteria_caida", mat, location=pos)


# ================================================================ 4. cajas_archivo
def build_cajas_archivo(rng, mat, pos):
    """Pila de 4 cajas de archivo de cartón 0.80 x 0.45 x 0.70, una abierta con carpetas asomando."""
    mk = MeshKit(rng)

    def closed_box(cx, cy, z0, w, d, h, yaw, tilt=(0.0, 0.0)):
        # cuerpo de la caja (sin jitter en base para apoyar plano en z=0)
        vs1, _ = mk.box((cx - w * 0.5, cx + w * 0.5), (cy - d * 0.5, cy + d * 0.5), (z0, z0 + h - 0.044),
                        UV_BOX_PLAIN, rot=(tilt[0], tilt[1], yaw), front_uv=UV_BOX_FRONT)
        # tapa de cartón ligeramente más ancha
        vs2, _ = mk.box((cx - w * 0.5 - 0.007, cx + w * 0.5 + 0.007),
                        (cy - d * 0.5 - 0.007, cy + d * 0.5 + 0.007),
                        (z0 + h - 0.050, z0 + h),
                        UV_BOX_PLAIN, rot=(tilt[0], tilt[1], yaw))
        mnz = min(v.co.z for v in vs1 + vs2)
        if z0 == 0.0 and mnz < 0.0:
            for v in vs1 + vs2:
                v.co.z -= mnz

    # Fila inferior: 2 cajas con huella total 0.80 x 0.45 exacto (incluyendo giro y tapa)
    closed_box(-0.198, 0.004, 0.000, w=0.360, d=0.398, h=0.290, yaw=math.radians(2.8))
    closed_box(0.196, -0.004, 0.000, w=0.364, d=0.400, h=0.300, yaw=math.radians(-3.0))

    # Caja 3 (arriba-izquierda, cerrada y algo torcida, penetrando 4 mm en las de abajo)
    closed_box(-0.180, 0.010, 0.286, w=0.355, d=0.380, h=0.280, yaw=math.radians(-5.5))

    # Caja 4 (arriba-derecha, ABIERTA hueca con carpetas y papeles asomando hasta z=0.70)
    ox0, ox1 = 0.020, 0.365
    oy0, oy1 = -0.185, 0.185
    oz0, oz1 = 0.296, 0.558
    mk.hollow_box(
        (ox0, ox1), (oy0, oy1), (oz0, oz1),
        open_face="+Z", wall=0.016,
        uv_ext=UV_BOX_FRONT, uv_int=UV_BOX_PLAIN,
        rot=(0.0, 0.0, math.radians(3.5)),
    )
    # Tapa suelta apoyada de lado sobre la caja 3 (sin superar z=0.68)
    mk.box((-0.33, -0.03), (-0.16, 0.17), (0.564, 0.612),
           UV_BOX_PLAIN, rot=(math.radians(7), math.radians(-10), math.radians(12)))

    # Carpetas finas manila y hojas amarillentas asomando en abanico desde dentro de la caja abierta (hasta z=0.70)
    folders = [
        (0.075, 0.095, -0.13, 0.13, 0.36, 0.665, -0.06, -0.15, 0.06, UV_FOLDER),
        (0.115, 0.132, -0.14, 0.13, 0.36, 0.692, 0.05, -0.08, -0.08, UV_PAPER),
        (0.155, 0.176, -0.12, 0.14, 0.36, 0.678, -0.04, 0.02, 0.09, UV_FOLDER),
        (0.200, 0.218, -0.13, 0.13, 0.36, 0.698, 0.07, 0.08, -0.05, UV_PAPER),
        (0.245, 0.266, -0.12, 0.14, 0.36, 0.668, -0.08, 0.14, 0.10, UV_FOLDER),
        (0.285, 0.305, -0.11, 0.12, 0.36, 0.648, 0.06, 0.20, -0.06, UV_PAPER),
    ]
    for fx0, fx1, fy0, fy1, fz0, fz1, rx, ry, rz, uvr in folders:
        mk.box((fx0, fx1), (fy0, fy1), (fz0, fz1), uvr, rot=(rx, ry, rz))

    return mk.to_object("cajas_archivo", mat, location=pos)


# ================================================================ 5. papeles_suelo
def build_papeles_suelo(rng, mat, pos):
    """Montón plano de papeles y carpetas desparramados por el suelo: 1.20 x 0.80 x 0.12,
    pocos triángulos, cero z-fighting, todas las islas conectadas en mancha continua.
    """
    mk = MeshKit(rng)
    # Hojas finas (5-12 mm) con orientaciones bien separadas en (rx, ry) -> 0 pares coplanares
    sheets = [
        # (cx, cy, w, d, z0, h, rx, ry, rz, uv)
        (-0.425, -0.16, 0.32, 0.24, 0.000, 0.005, 0.032, 0.048, 0.14, UV_PAPER),
        (0.425, 0.19, 0.32, 0.25, 0.000, 0.006, -0.044, -0.030, -0.18, UV_FOLDER),
        (-0.17, -0.255, 0.34, 0.26, 0.000, 0.006, 0.050, -0.028, 0.09, UV_FOLDER),
        (0.15, 0.245, 0.34, 0.27, 0.000, 0.007, -0.026, 0.046, -0.12, UV_PAPER),
        # Conexión continua por todo el centro
        (-0.23, -0.04, 0.36, 0.28, 0.006, 0.008, 0.058, -0.062, 0.31, UV_FOLDER),
        (0.23, 0.04, 0.36, 0.28, 0.009, 0.008, -0.060, 0.054, -0.24, UV_PAPER),
        (0.00, -0.05, 0.38, 0.29, 0.015, 0.014, 0.022, 0.068, -0.15, UV_FOLDER),
        # Segundo nivel del montón central
        (-0.08, 0.04, 0.32, 0.24, 0.029, 0.014, -0.045, 0.095, 0.38, UV_PAPER),
        (0.10, -0.05, 0.30, 0.23, 0.038, 0.014, -0.088, 0.084, -0.44, UV_FOLDER),
        (-0.02, 0.00, 0.28, 0.22, 0.054, 0.012, 0.096, 0.064, 0.22, UV_PAPER),
        # Carpeta medio doblada / hojas en la cima hasta z=0.118
        (-0.04, 0.02, 0.25, 0.19, 0.072, 0.010, 0.155, -0.115, -0.28, UV_FOLDER),
        (0.04, -0.02, 0.24, 0.18, 0.084, 0.008, -0.170, 0.125, 0.46, UV_PAPER),
        # Hojas adicionales hacia las esquinas manteniendo contacto con el montón
        (-0.33, 0.11, 0.28, 0.22, 0.004, 0.006, -0.066, 0.042, -0.38, UV_PAPER),
        (0.33, -0.15, 0.28, 0.22, 0.007, 0.006, 0.064, -0.048, 0.34, UV_FOLDER),
    ]
    for cx, cy, w, d, z0, h, rx, ry, rz, uvr in sheets:
        vs, _ = mk.box((cx - w * 0.5, cx + w * 0.5), (cy - d * 0.5, cy + d * 0.5), (z0, z0 + h),
                       uvr, rot=(rx, ry, rz))
        mnz = min(v.co.z for v in vs)
        if mnz < 0.0:
            for v in vs:
                v.co.z -= mnz

    # Ajustar suavemente a la huella exacta 1.20 x 0.80 x 0.12 con min_z = 0.0
    all_v = list(mk.bm.verts)
    mn_x = min(v.co.x for v in all_v)
    mx_x = max(v.co.x for v in all_v)
    mn_y = min(v.co.y for v in all_v)
    mx_y = max(v.co.y for v in all_v)
    mx_z = max(v.co.z for v in all_v)
    sx = 1.20 / max(mx_x - mn_x, 1e-5)
    sy = 0.80 / max(mx_y - mn_y, 1e-5)
    sz = 0.12 / max(mx_z, 1e-5)
    cx0 = (mn_x + mx_x) * 0.5
    cy0 = (mn_y + mx_y) * 0.5
    for v in all_v:
        v.co.x = (v.co.x - cx0) * sx
        v.co.y = (v.co.y - cy0) * sy
        v.co.z = v.co.z * sz

    return mk.to_object("papeles_suelo", mat, location=pos)


# ================================================================ 6. mueble_fichero
def build_mueble_fichero(rng, mat, pos):
    """Mueble fichero de madera tipo biblioteca 0.90 x 0.50 x 1.10 con muchos cajoncitos
    (rejilla 5x5), varios sacados con fichas asomando y 1-2 cajones caídos en el suelo.
    """
    mk = MeshKit(rng)

    # Patas de madera (4 patas z=0.00..0.24) + travesaño inferior
    # Cuerpo del mueble ocupa X [-0.435, +0.435], Y [-0.12, +0.25], Z [0.22, 1.06]
    # La zona delantera Y [-0.25, -0.12] queda para cajones sacados y cajón en el suelo -> huella 0.90 x 0.50 x 1.10
    leg_w = 0.052
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx = -0.415 if sx < 0 else 0.415 - leg_w
            ly = -0.105 if sy < 0 else 0.235 - leg_w
            mk.box((lx, lx + leg_w), (ly, ly + leg_w), (0.000, 0.240), UV_WOOD, jitter_uv=True)
    # Faldón inferior que une las patas
    mk.box((-0.410, 0.410), (-0.095, 0.225), (0.185, 0.235), UV_WOOD, jitter_uv=True)

    # Carcasa principal de madera (back en +0.245, separado 5 mm de la cornisa en +0.250 -> 0 z-fighting)
    mk.box(
        (-0.435, 0.435), (-0.120, 0.245), (0.220, 1.060),
        UV_WOOD, front_uv=UV_DRAWER_GRID,
    )

    # Cornisa superior sobresaliente (0.90 m de ancho exacto, hasta z=1.10 y y=+0.250)
    mk.box((-0.450, 0.450), (-0.145, 0.250), (1.055, 1.100), UV_WOOD, jitter_uv=True)
    # Moldura fina bajo la rejilla de cajones (back en +0.240, distinto de carcasa y faldón)
    mk.box((-0.445, 0.445), (-0.135, 0.240), (0.215, 0.245), UV_WOOD, jitter_uv=True)

    # Coordenadas de la rejilla 5x5 sobre el frente X [-0.435, 0.435], Z [0.22, 1.06]
    cols, rows = 5, 5
    gx0, gx1 = -0.435, 0.435
    gz0, gz1 = 0.220, 1.060
    cw = (gx1 - gx0) / cols
    rh = (gz1 - gz0) / rows

    def cell_box(col, row):
        x0 = gx0 + col * cw + 0.008
        x1 = gx0 + (col + 1) * cw - 0.008
        z0 = gz0 + row * rh + 0.008
        z1 = gz0 + (row + 1) * rh - 0.008
        return x0, x1, z0, z1

    def drawer_cell_uv(col, row):
        u0, v0, u1, v1 = UV_DRAWER_GRID
        du = (u1 - u0) / 5.0
        dv = (v1 - v0) / 5.0
        return (u0 + col * du + 0.002, v0 + row * dv + 0.002, u0 + (col + 1) * du - 0.002, v0 + (row + 1) * dv - 0.002)

    # 2 huecos oscuros donde faltan cajones (sacados del todo y tirados en el suelo)
    for col, row in ((1, 1), (3, 3)):
        x0, x1, z0, z1 = cell_box(col, row)
        mk.box((x0, x1), (-0.125, -0.114), (z0, z1), UV_DARK_INT)

    # 5 cajoncitos sacados hacia delante (-Y) con frente etiquetado, tirador y fichas amarillentas dentro
    pulled = [
        (0, 4, 0.095, 0.02),
        (2, 3, 0.118, 0.07),
        (4, 2, 0.075, 0.02),
        (0, 1, 0.108, 0.05),
        (3, 0, 0.085, 0.03),
    ]
    for col, row, pull, droop in pulled:
        x0, x1, z0, z1 = cell_box(col, row)
        mk.box((x0, x1), (-0.125, -0.114), (z0, z1), UV_DARK_INT)
        dy0 = max(-0.238, -0.120 - pull)
        dy1 = -0.105
        mk.hollow_box(
            (x0 + 0.005, x1 - 0.005), (dy0 + 0.015, dy1), (z0 + 0.005, z1 - 0.024),
            open_face="+Z", wall=0.010, uv_ext=UV_WOOD, uv_int=UV_DARK_INT,
            rot=(droop, 0.0, 0.0), pivot=((x0 + x1) * 0.5, dy1, z0),
        )
        # frente del cajón con textura de cajoncito (portaetiquetas de latón + tarjetita!)
        mk.box((x0, x1), (dy0, dy0 + 0.018), (z0, z1), UV_WOOD,
               rot=(droop, 0.0, 0.0), pivot=((x0 + x1) * 0.5, dy1, z0),
               front_uv=drawer_cell_uv(col, row))
        cx = (x0 + x1) * 0.5
        mk.box((cx - 0.024, cx + 0.024), (dy0 - 0.010, dy0 + 0.004), (z0 + 0.028, z0 + 0.048),
               UV_TRIM_METAL, rot=(droop, 0.0, 0.0), pivot=(cx, dy1, z0))
        # bloques de fichas de cartulina amarillenta asentados dentro del fondo (z0+0.011 dentro del grosor z0+0.005..0.015)
        for k in range(2):
            fy = dy0 + 0.030 + k * 0.032
            if fy + 0.016 < dy1:
                mk.box((x0 + 0.016, x1 - 0.016), (fy, fy + 0.016), (z0 + 0.011, z1 - 0.012),
                       UV_PAPER, rot=(droop + rng.uniform(-0.14, 0.14), rng.uniform(-0.05, 0.05), 0.0),
                       pivot=((x0 + x1) * 0.5, dy1, z0))

    # 2 cajones caídos en el suelo apoyados junto a las patas (base en z=0.003 para 0 coplanar con patas en z=0.0)
    fs1 = mk.hollow_box(
        (-0.376, -0.218), (-0.230, -0.035), (0.003, 0.125),
        open_face="+Z", wall=0.012, uv_ext=UV_WOOD, uv_int=UV_DARK_INT,
        rot=(0.0, 0.0, math.radians(-12)),
    )
    vs_fc1, _ = mk.box((-0.345, -0.230), (-0.19, -0.08), (0.019, 0.138), UV_PAPER, rot=(0.20, -0.09, -0.18))
    mn_fc1 = min(v.co.z for v in vs_fc1)
    if mn_fc1 < 0.004:
        for v in vs_fc1:
            v.co.z += (0.004 - mn_fc1)
    vs_p1, _ = mk.box((-0.24, -0.05), (-0.21, -0.06), (0.005, 0.017), UV_PAPER, rot=(0.025, -0.025, 0.34))
    mn1 = min(v.co.z for v in vs_p1)
    if mn1 < 0.001:
        for v in vs_p1:
            v.co.z += (0.001 - mn1)

    fs2 = mk.hollow_box(
        (0.228, 0.382), (-0.226, -0.042), (0.003, 0.125),
        open_face="+Z", wall=0.012, uv_ext=UV_WOOD, uv_int=UV_DARK_INT,
        rot=(0.0, math.radians(8), math.radians(14)),
    )
    vs2 = list({v for f in fs2 for v in f.verts})
    mnz2 = min(v.co.z for v in vs2)
    if mnz2 < 0.002:
        for v in vs2:
            v.co.z += (0.002 - mnz2)
    vs_p2, _ = mk.box((0.08, 0.27), (-0.21, -0.06), (0.006, 0.018), UV_PAPER, rot=(-0.03, 0.025, -0.26))
    mn2 = min(v.co.z for v in vs_p2)
    if mn2 < 0.001:
        for v in vs_p2:
            v.co.z += (0.001 - mn2)

    return mk.to_object("mueble_fichero", mat, location=pos)


# ================================================================ utilidades de medida
def combined_bbox(root):
    obs = [root] + [c for c in root.children_recursive if c.type == "MESH"]
    pts = []
    for o in obs:
        M = root.matrix_world.inverted() @ o.matrix_world
        for v in o.data.vertices:
            pts.append(M @ v.co)
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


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

    # Colocados en fila separados en X (en Y=0, Z=0)
    roots = [
        build_armario(rng, mat, pos=(-4.6, 0.0, 0.0)),
        build_estanteria(rng, mat, pos=(-2.4, 0.0, 0.0)),
        build_estanteria_caida(rng, mat, pos=(0.2, 0.0, 0.0)),
        build_cajas_archivo(rng, mat, pos=(2.1, 0.0, 0.0)),
        build_papeles_suelo(rng, mat, pos=(3.6, 0.0, 0.0)),
        build_mueble_fichero(rng, mat, pos=(5.2, 0.0, 0.0)),
    ]

    bpy.context.view_layer.update()

    os.makedirs(os.path.dirname(os.path.abspath(opt["blend"])), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    # Eliminar .blend1 si existiera
    b1 = opt["blend"] + "1"
    if os.path.exists(b1):
        os.remove(b1)

    report = {}
    total_tris = 0
    for r in roots:
        lo, hi = combined_bbox(r)
        dims = hi - lo
        all_obs = [r] + [c for c in r.children_recursive if c.type == "MESH"]
        tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in all_obs)
        total_tris += tris
        report[r.name] = {
            "dims": tuple(round(d, 4) for d in dims),
            "lo": tuple(round(x, 4) for x in lo),
            "hi": tuple(round(x, 4) for x in hi),
            "tris": tris,
            "children": [c.name for c in r.children],
        }
    print("@@BUILD@@", {"total_tris": total_tris, "blend": opt["blend"], "objects": report})


if __name__ == "__main__":
    main()
