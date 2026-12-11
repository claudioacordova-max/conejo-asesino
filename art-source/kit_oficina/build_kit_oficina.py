"""Construye el kit de muebles 'kit_oficina' (oficinas abandonadas de los años 90).

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_kit_oficina.py -- \
      [--blend art-source/kit_oficina/kit_oficina.blend] [--seed 42]

Convenciones:
- Unidades en metros, escala aplicada (1, 1, 1).
- Frente de cada objeto hacia -Y (=> +Z en glTF); parte trasera hacia +Y.
- Cada objeto es un nodo raíz independiente con nombre exacto del encargo y origen en
  el centro de su base (z = 0, centrado en X e Y de su huella).
- Un solo material (M_kit_oficina) y un solo atlas procedural JPEG 1024x1024 (T_kit_oficina).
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

# Regiones del atlas UV: (u0, v0, u1, v1)
TILES = {
    "wood_veneer":  (0.000, 0.500, 0.500, 1.000),  # 512x512 chapa madera aglomerada gastada
    "wood_dark":    (0.500, 0.750, 0.750, 1.000),  # 256x256 interior oscuro (hueco escritorio)
    "metal_green":  (0.750, 0.750, 1.000, 1.000),  # 256x256 metal gris verdoso oxidado
    "plastic_beige": (0.500, 0.500, 0.750, 0.750), # 256x256 plástico beige amarillento 90s
    "crt_screen":   (0.750, 0.500, 1.000, 0.750),  # 256x256 pantalla CRT negra rota
    "whiteboard":   (0.000, 0.000, 0.500, 0.500),  # 512x512 pizarra sucia con rayones
    "fabric_chair": (0.500, 0.250, 0.750, 0.500),  # 256x256 tapiz roto con espuma amarilla
    "keyboard":     (0.750, 0.250, 1.000, 0.500),  # 256x256 teclado 90s sucio
    "paper":        (0.500, 0.000, 0.625, 0.250),  # 128x256 papeles amarillentos con texto
    "folder":       (0.625, 0.000, 0.750, 0.250),  # 128x256 carpetas manila/oliva viejas
    "dark_metal":   (0.750, 0.125, 0.875, 0.250),  # 128x128 metal oscuro / ruedas / cables
    "pot":          (0.875, 0.1875, 1.000, 0.250), # 128x64  macetero terracota sucio
    "soil":         (0.875, 0.125, 1.000, 0.1875), # 128x64  tierra seca agrietada
    "stem_bark":    (0.750, 0.0625, 0.875, 0.125), # 128x64  tallos y ramas secas
    "mug_ceramic":  (0.750, 0.000, 0.875, 0.0625), # 128x64  taza cerámica vieja manchada
    "dead_leaf":    (0.875, 0.000, 1.000, 0.125),  # 128x128 hojas secas marchitas
}
TILE_NAMES = list(TILES.keys())
TILE_IDX = {k: i for i, k in enumerate(TILE_NAMES)}

# Modos UV por cara: 0=triplanar dentro del tile, 1=planar frontal (X,Z), 2=planar superior (X,Y)
UV_BOX = 0
UV_FRONT = 1
UV_TOP = 2


def parse_args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    opt = {
        "blend": os.path.join(here, "kit_oficina.blend"),
        "seed": "42",
    }
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


# ================================================================ textura atlas procedural
def _noise(rng, h, w, cy, cx):
    g = rng.random((cy + 1, cx + 1))
    iy = np.linspace(0, cy, h)
    ix = np.linspace(0, cx, w)
    y0 = np.floor(iy).astype(int).clip(0, cy - 1)
    x0 = np.floor(ix).astype(int).clip(0, cx - 1)
    ty = iy - y0
    tx = ix - x0
    ty = ty * ty * (3 - 2 * ty)
    tx = tx * tx * (3 - 2 * tx)
    a = g[y0][:, x0] * (1 - tx)[None, :] + g[y0][:, x0 + 1] * tx[None, :]
    b = g[y0 + 1][:, x0] * (1 - tx)[None, :] + g[y0 + 1][:, x0 + 1] * tx[None, :]
    return a * (1 - ty)[:, None] + b * ty[:, None]


def _fbm(rng, h, w, octaves):
    acc = np.zeros((h, w), np.float32)
    tot = 0.0
    for cy, cx, weight in octaves:
        acc += _noise(rng, h, w, cy, cx) * weight
        tot += weight
    acc /= max(tot, 1e-6)
    return (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _add_grime(img, rng, strength=0.35, color=(0.16, 0.13, 0.10), spots=18):
    h, w, _ = img.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    mask = np.zeros((h, w), np.float32)
    for _ in range(spots):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(min(h, w) * 0.04, min(h, w) * 0.22)
        mask += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * rng.uniform(0.15, 0.5)
    mask *= 0.5 + 0.9 * _noise(rng, h, w, 14, 14)
    mask = np.clip(mask, 0, 0.85) * strength
    c = np.array(color, np.float32)
    return img * (1 - mask[..., None]) + c * mask[..., None]


def _make_wood(rng, h, w, dark=False):
    # Veta horizontal con distorsión suave + bordes aglomerados pelados
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    warp = _fbm(rng, h, w, [(4, 3, 0.6), (12, 8, 0.3), (32, 20, 0.1)])
    grain = np.sin((v * 28.0 + warp * 4.2) * math.pi) * 0.5 + 0.5
    fine = _fbm(rng, h, w, [(96, 12, 0.7), (180, 24, 0.3)])
    base = np.array([0.11, 0.085, 0.065] if dark else [0.40, 0.28, 0.18], np.float32)
    vein = np.array([0.07, 0.055, 0.04] if dark else [0.27, 0.18, 0.11], np.float32)
    t = 0.55 * grain + 0.45 * fine
    img = base[None, None, :] * (1 - t[..., None] * 0.55) + vein[None, None, :] * (t[..., None] * 0.55)
    # Rayones y polvo
    img *= (0.88 + 0.24 * _fbm(rng, h, w, [(6, 6, 0.6), (20, 20, 0.4)]))[..., None]
    if not dark:
        # Manchas de humedad y anillos de agua/taza
        img = _add_grime(img, rng, strength=0.38, color=(0.18, 0.14, 0.10), spots=28)
        # Bordes descascarados mostrando aglomerado moteado crudo
        edge = np.minimum(v, 1.0 - v)
        chip_n = _fbm(rng, h, w, [(8, 24, 0.6), (24, 64, 0.4)])
        peel = ((edge < 0.055) & (chip_n > 0.52)).astype(np.float32)
        particle = np.array([0.46, 0.37, 0.25], np.float32) * (0.7 + 0.6 * rng.random((h, w, 1)))
        img = img * (1 - peel[..., None] * 0.85) + particle * (peel[..., None] * 0.85)
        # Sombra sutil en borde de chapa despegada
        rim = np.exp(-((edge - 0.055) / 0.015) ** 2) * (chip_n > 0.48) * 0.35
        img *= (1 - rim[..., None])
    else:
        # Chorretones oscuros verticales para hueco sombrío
        drip = _fbm(rng, h, w, [(4, 32, 0.7), (10, 64, 0.3)])
        img *= (0.75 + 0.35 * drip)[..., None]
    return np.clip(img, 0, 1)


def _make_metal_green(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    base = np.array([0.30, 0.37, 0.32], np.float32)
    n = _fbm(rng, h, w, [(5, 5, 0.5), (16, 16, 0.35), (48, 48, 0.15)])
    img = base[None, None, :] * (0.78 + 0.38 * n[..., None])
    # Manchas de óxido concentradas en bordes y esquinas
    edge_d = np.minimum.reduce([u, 1 - u, v, 1 - v])
    rust_field = _fbm(rng, h, w, [(6, 6, 0.5), (18, 18, 0.35), (50, 50, 0.15)])
    rust = np.clip((rust_field - 0.54) * 3.2 + np.exp(-edge_d / 0.10) * 0.55 - 0.12, 0, 1)
    rust_hi = np.array([0.42, 0.19, 0.08], np.float32)
    rust_lo = np.array([0.23, 0.10, 0.05], np.float32)
    r_col = rust_lo + (rust_hi - rust_lo) * _noise(rng, h, w, 24, 24)[..., None]
    img = img * (1 - rust[..., None] * 0.85) + r_col * (rust[..., None] * 0.85)
    # Rayones metálicos finos
    for _ in range(36):
        x0, y0 = rng.uniform(0, w), rng.uniform(0, h)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(12, 70)
        d = _seg_dist(xx, yy, x0, y0, x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln)
        sc = np.exp(-(d / 1.0) ** 2) * rng.uniform(0.18, 0.38)
        img = img * (1 - sc[..., None]) + np.array([0.52, 0.54, 0.50]) * sc[..., None]
    img = _add_grime(img, rng, strength=0.30, color=(0.12, 0.11, 0.09), spots=14)
    return np.clip(img, 0, 1)


def _make_plastic_beige(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    # Plástico 90s beige con amarilleamiento desigual por UV
    n = _fbm(rng, h, w, [(4, 4, 0.55), (14, 14, 0.3), (40, 40, 0.15)])
    clean = np.array([0.66, 0.63, 0.54], np.float32)
    yellow = np.array([0.62, 0.52, 0.34], np.float32)
    img = clean * (1 - n[..., None] * 0.65) + yellow * (n[..., None] * 0.65)
    img += rng.normal(0, 0.012, (h, w, 1))
    # Líneas sutiles de rejilla de ventilación cerca de la parte inferior
    vent = ((v > 0.08) & (v < 0.22) & (u > 0.12) & (u < 0.88) & (((xx.astype(int) // 4) % 2) == 0))
    img[vent] *= 0.52
    img = _add_grime(img, rng, strength=0.32, color=(0.24, 0.20, 0.14), spots=18)
    return np.clip(img, 0, 1)


def _make_crt_screen(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    # Marco interior oscuro + vidrio CRT verdoso-negro con polvo
    img = np.zeros((h, w, 3), np.float32)
    n = _fbm(rng, h, w, [(6, 6, 0.5), (20, 20, 0.35), (60, 60, 0.15)])
    glass = np.array([0.055, 0.08, 0.07], np.float32) * (0.75 + 0.5 * n[..., None])
    # Reflejo tenue polvo en el centro curvo del tubo
    rad = np.hypot((u - 0.5) * 1.15, (v - 0.52) * 1.25)
    dust_glow = np.exp(-(rad / 0.42) ** 2) * 0.055
    img = glass + dust_glow[..., None] * np.array([0.65, 0.72, 0.68])
    # Polvo en esquinas
    corner = np.clip((rad - 0.38) * 2.2, 0, 1)
    img = img * (1 - corner[..., None] * 0.4) + np.array([0.14, 0.13, 0.10]) * (corner[..., None] * 0.35)
    # Grieta radial de pantalla rota (impacto en (0.37, 0.58))
    ix, iy = 0.37 * w, 0.58 * h
    d_imp = np.hypot(xx - ix, yy - iy)
    # Centro astillado negro-blanco
    hole = np.exp(-(d_imp / 7.5) ** 2)
    img = img * (1 - hole[..., None] * 0.9) + np.array([0.02, 0.02, 0.02]) * (hole[..., None] * 0.9)
    # Rayos de fractura
    angles = [0.15, 0.62, 1.18, 1.75, 2.35, 2.95, 3.55, 4.15, 4.80, 5.45, 5.95]
    for a in angles:
        pts = [(ix, iy)]
        cx, cy, ca = ix, iy, a
        segs = rng.integers(3, 6)
        for s in range(segs):
            step = rng.uniform(18, 42)
            ca += rng.uniform(-0.26, 0.26)
            cx, cy = cx + math.cos(ca) * step, cy + math.sin(ca) * step
            pts.append((cx, cy))
        for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
            d = _seg_dist(xx, yy, ax, ay, bx, by)
            bright = np.exp(-(d / 1.35) ** 2) * 0.78
            dark = np.exp(-((d - 1.5) / 1.1) ** 2) * 0.55
            img = img * (1 - dark[..., None]) + np.array([0.62, 0.66, 0.64]) * bright[..., None]
    # Anillos concéntricos de fractura
    for r_ring in (16.0, 34.0):
        ang_px = np.arctan2(yy - iy, xx - ix)
        wob = np.sin(ang_px * 5.0) * 3.0
        ring = np.exp(-((d_imp - r_ring + wob) / 1.2) ** 2) * 0.55
        img = img + np.array([0.52, 0.56, 0.54]) * ring[..., None]
    # Borde exterior beige muy fino para marco biselado interno
    frame = (u < 0.06) | (u > 0.94) | (v < 0.08) | (v > 0.93)
    img[frame] = np.array([0.48, 0.44, 0.35], np.float32) * (0.85 + 0.25 * n[frame, None])
    # Botón encendido y LED apagado abajo a la derecha
    led = (np.hypot(u - 0.86, v - 0.04) < 0.018)
    img[led] = np.array([0.28, 0.08, 0.06], np.float32)
    return np.clip(img, 0, 1)


def _make_whiteboard(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    # Melamina blanca envejecida, sucia y amarillenta en bordes
    n = _fbm(rng, h, w, [(5, 5, 0.5), (16, 16, 0.35), (48, 48, 0.15)])
    base = np.array([0.74, 0.73, 0.67], np.float32)
    img = base[None, None, :] * (0.86 + 0.18 * n[..., None])
    # Manchas de borrado fantasma (azul-gris sucio)
    smudge = _fbm(rng, h, w, [(6, 4, 0.6), (14, 10, 0.4)])
    sm = np.clip((smudge - 0.46) * 1.5, 0, 0.48)
    img = img * (1 - sm[..., None]) + np.array([0.42, 0.45, 0.49]) * sm[..., None]
    # Amarilleamiento y humedad en bordes
    edge = np.minimum.reduce([u, 1 - u, v, 1 - v])
    ey = np.exp(-edge / 0.09) * 0.42
    img = img * (1 - ey[..., None]) + np.array([0.45, 0.40, 0.29]) * ey[..., None]

    # Temblor de trazo a mano alzada para evitar líneas demasiado geométricas
    wob_x = (_fbm(rng, h, w, [(10, 10, 0.6), (28, 28, 0.4)]) - 0.5) * 9.0
    wob_y = (_fbm(rng, h, w, [(12, 12, 0.6), (32, 32, 0.4)]) - 0.5) * 9.0
    wx = xx + wob_x
    wy = yy + wob_y

    def stroke_poly(pts, col, thick=2.4, alpha=0.58):
        d = np.full((h, w), 999.0, np.float32)
        for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
            d = np.minimum(d, _seg_dist(wx, wy, ax * w, ay * h, bx * w, by * h))
        m = np.exp(-(d / thick) ** 2) * alpha * (0.55 + 0.65 * n)
        return m[..., None] * np.array(col, np.float32), m[..., None]

    ink_b = (0.14, 0.21, 0.36)
    ink_r = (0.50, 0.15, 0.13)
    ink_k = (0.14, 0.14, 0.13)

    shapes = [
        # Recuadro organigrama a mano alzada arriba izquierda
        ([(0.10, 0.80), (0.33, 0.82), (0.34, 0.64), (0.11, 0.65), (0.10, 0.80)], ink_b, 2.6, 0.50),
        ([(0.13, 0.74), (0.29, 0.75)], ink_b, 2.0, 0.35),
        ([(0.14, 0.69), (0.26, 0.69)], ink_b, 1.9, 0.32),
        # Flecha curva hacia segundo cuadro
        ([(0.34, 0.73), (0.43, 0.74), (0.51, 0.71)], ink_b, 2.3, 0.46),
        ([(0.47, 0.75), (0.51, 0.71), (0.47, 0.68)], ink_b, 2.2, 0.46),
        # Segundo cuadro tachado nerviosamente en rojo
        ([(0.52, 0.80), (0.74, 0.79), (0.73, 0.62), (0.53, 0.63), (0.52, 0.80)], ink_k, 2.2, 0.44),
        ([(0.50, 0.82), (0.76, 0.60)], ink_r, 3.6, 0.64),
        ([(0.50, 0.61), (0.75, 0.81)], ink_r, 3.4, 0.60),
        # Garabatos de lista y subrayados
        ([(0.11, 0.51), (0.22, 0.52), (0.31, 0.50), (0.44, 0.51)], ink_k, 2.2, 0.46),
        ([(0.12, 0.44), (0.26, 0.43), (0.41, 0.44)], ink_k, 2.1, 0.40),
        ([(0.12, 0.37), (0.24, 0.38), (0.36, 0.36)], ink_b, 2.1, 0.38),
        ([(0.10, 0.25), (0.38, 0.27), (0.16, 0.21), (0.46, 0.23), (0.21, 0.17)], ink_k, 2.3, 0.36),
        # Rayón circular apresurado en rojo abajo derecha
        ([(0.58, 0.36), (0.65, 0.43), (0.75, 0.42), (0.81, 0.34), (0.78, 0.24),
          (0.68, 0.21), (0.59, 0.26), (0.57, 0.35), (0.64, 0.41)], ink_r, 2.7, 0.52),
    ]
    # Marcas de conteo (palotes) inquietantes
    for i in range(5):
        tx = 0.81 + i * 0.022
        shapes.append(([(tx, 0.85), (tx - 0.008, 0.72)], ink_r, 2.2, 0.54))
    shapes.append(([(0.80, 0.75), (0.93, 0.82)], ink_r, 2.4, 0.58))

    for pts, col, th, al in shapes:
        c_add, m = stroke_poly(pts, col, th, al)
        img = img * (1 - m) + c_add
    img = _add_grime(img, rng, strength=0.26, color=(0.28, 0.25, 0.20), spots=18)
    return np.clip(img, 0, 1)


def _make_fabric_chair(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    # Trama de tela oscura gris-oliva
    weave = (np.sin(xx * 1.4) * np.sin(yy * 1.4)) * 0.05
    n = _fbm(rng, h, w, [(6, 6, 0.5), (20, 20, 0.35), (60, 60, 0.15)])
    base = np.array([0.20, 0.23, 0.20], np.float32)
    img = base[None, None, :] * (0.76 + 0.40 * n[..., None] + weave[..., None])
    img = _add_grime(img, rng, strength=0.35, color=(0.10, 0.09, 0.08), spots=16)
    # Dos rasgaduras mostrando espuma amarilla sucia
    wob = (_fbm(rng, h, w, [(10, 10, 0.6), (28, 28, 0.4)]) - 0.5) * 0.12
    foam_tex = np.array([0.58, 0.47, 0.22], np.float32) * (0.72 + 0.55 * rng.random((h, w, 1)))
    for cx, cy, rx, ry, ang in ((0.36, 0.56, 0.14, 0.055, 0.35), (0.68, 0.34, 0.11, 0.045, -0.55)):
        dx = (u - cx) * math.cos(ang) + (v - cy) * math.sin(ang)
        dy = -(u - cx) * math.sin(ang) + (v - cy) * math.cos(ang)
        dist = np.hypot(dx / rx, dy / ry) + wob * 3.5
        rip = (dist < 0.85).astype(np.float32)
        border = ((dist >= 0.85) & (dist < 1.10)).astype(np.float32)
        img = img * (1 - rip[..., None]) + foam_tex * rip[..., None]
        img *= (1 - border[..., None] * 0.68)
    return np.clip(img, 0, 1)


def _make_keyboard(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    img = _make_plastic_beige(rng, h, w)
    # Bandeja oscura bajo teclas
    tray = (u > 0.05) & (u < 0.95) & (v > 0.10) & (v < 0.88)
    img[tray] *= 0.22
    # Filas de teclas beige amarillento
    rows = 5
    cols = 15
    for r in range(rows):
        vy0 = 0.12 + r * 0.15
        vy1 = vy0 + 0.115
        for c in range(cols):
            # Barra espaciadora en fila inferior
            if r == 0 and 4 <= c <= 9:
                if c > 4:
                    continue
                ux0 = 0.07 + 4 * 0.058
                ux1 = 0.07 + 10 * 0.058 - 0.012
            else:
                ux0 = 0.07 + c * 0.058
                ux1 = ux0 + 0.046
            # Dos teclas faltantes para aspecto abandonado
            if (r == 2 and c == 6) or (r == 3 and c == 11):
                continue
            key_m = (u > ux0) & (u < ux1) & (v > vy0) & (v < vy1)
            shade = rng.uniform(0.84, 1.04)
            key_col = np.array([0.64, 0.59, 0.47], np.float32) * shade
            if c in (0, 14) or r == 4:
                key_col *= 0.86  # teclas de función/modificadores más oscuras
            img[key_m] = key_col
    img = _add_grime(img, rng, strength=0.35, color=(0.18, 0.15, 0.11), spots=14)
    return np.clip(img, 0, 1)


def _make_paper(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    n = _fbm(rng, h, w, [(4, 4, 0.5), (14, 14, 0.35), (40, 40, 0.15)])
    img = np.array([0.75, 0.70, 0.59], np.float32)[None, None, :] * (0.86 + 0.20 * n[..., None])
    # Líneas impresas de texto
    for row in np.linspace(0.16, 0.86, 14):
        end_u = rng.uniform(0.45, 0.88)
        ln = (np.abs(v - row) < 0.008) & (u > 0.10) & (u < end_u)
        img[ln] *= 0.48
    # Cerco de café
    r = np.hypot((u - 0.65) * 1.0, (v - 0.32) * 1.6)
    ring = np.exp(-((r - 0.18) / 0.022) ** 2) * 0.45
    img = img * (1 - ring[..., None]) + np.array([0.36, 0.24, 0.13]) * ring[..., None]
    img = _add_grime(img, rng, strength=0.25, color=(0.32, 0.26, 0.18), spots=10)
    return np.clip(img, 0, 1)


def _make_folder(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = yy / h
    n = _fbm(rng, h, w, [(5, 5, 0.6), (18, 18, 0.4)])
    # Bandas de carpetas manila y verde oliva gastado
    top_col = np.array([0.62, 0.51, 0.33], np.float32)
    bot_col = np.array([0.46, 0.48, 0.36], np.float32)
    mix = (v > 0.5).astype(np.float32)[..., None]
    img = (bot_col * (1 - mix) + top_col * mix) * (0.80 + 0.32 * n[..., None])
    img = _add_grime(img, rng, strength=0.30, color=(0.20, 0.16, 0.11), spots=10)
    return np.clip(img, 0, 1)


def _make_simple_noise(rng, h, w, base_col, var=0.25, grime=0.30, extra_col=None, extra_thr=0.65):
    n = _fbm(rng, h, w, [(5, 5, 0.5), (16, 16, 0.35), (42, 42, 0.15)])
    img = np.array(base_col, np.float32)[None, None, :] * (1.0 - var * 0.5 + var * n[..., None])
    if extra_col is not None:
        m = np.clip((_fbm(rng, h, w, [(8, 8, 0.6), (24, 24, 0.4)]) - extra_thr) * 3.5, 0, 0.8)
        img = img * (1 - m[..., None]) + np.array(extra_col, np.float32) * m[..., None]
    img = _add_grime(img, rng, strength=grime, color=(0.12, 0.10, 0.08), spots=10)
    return np.clip(img, 0, 1)


def _make_dead_leaf(rng, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    n = _fbm(rng, h, w, [(6, 6, 0.5), (20, 20, 0.35), (48, 48, 0.15)])
    base = np.array([0.52, 0.41, 0.22], np.float32)
    dark = np.array([0.28, 0.20, 0.11], np.float32)
    img = base * (1 - n[..., None] * 0.50) + dark * (n[..., None] * 0.50)
    # Nervadura central y laterales
    mid = np.exp(-((u - 0.5) / 0.03) ** 2) * 0.40
    ribs = np.exp(-(((np.abs(u - 0.5) * 4.0 + v * 5.0) % 1.0 - 0.5) / 0.08) ** 2) * 0.18
    img *= (1 - (mid + ribs)[..., None])
    return np.clip(img, 0, 1)


def make_texture(seed):
    rng = np.random.default_rng(seed)
    N = TEX
    atlas = np.full((N, N, 3), 0.25, np.float32)

    def place(name, fn):
        u0, v0, u1, v1 = TILES[name]
        x0, y0, x1, y1 = int(round(u0 * N)), int(round(v0 * N)), int(round(u1 * N)), int(round(v1 * N))
        atlas[y0:y1, x0:x1] = fn(rng, y1 - y0, x1 - x0)

    place("wood_veneer", lambda r, h, w: _make_wood(r, h, w, dark=False))
    place("wood_dark", lambda r, h, w: _make_wood(r, h, w, dark=True))
    place("metal_green", _make_metal_green)
    place("plastic_beige", _make_plastic_beige)
    place("crt_screen", _make_crt_screen)
    place("whiteboard", _make_whiteboard)
    place("fabric_chair", _make_fabric_chair)
    place("keyboard", _make_keyboard)
    place("paper", _make_paper)
    place("folder", _make_folder)
    place("dark_metal", lambda r, h, w: _make_simple_noise(r, h, w, (0.14, 0.14, 0.13), 0.25, 0.25, (0.30, 0.14, 0.07), 0.62))
    place("pot", lambda r, h, w: _make_simple_noise(r, h, w, (0.44, 0.27, 0.19), 0.28, 0.35, (0.58, 0.53, 0.45), 0.68))
    place("soil", lambda r, h, w: _make_simple_noise(r, h, w, (0.19, 0.14, 0.10), 0.42, 0.35, (0.10, 0.08, 0.06), 0.58))
    place("stem_bark", lambda r, h, w: _make_simple_noise(r, h, w, (0.38, 0.30, 0.21), 0.35, 0.26, (0.20, 0.16, 0.11), 0.62))
    place("mug_ceramic", lambda r, h, w: _make_simple_noise(r, h, w, (0.76, 0.74, 0.66), 0.15, 0.24, (0.36, 0.23, 0.13), 0.66))
    place("dead_leaf", _make_dead_leaf)

    atlas = np.clip(atlas, 0, 1)
    rgba = np.concatenate([atlas, np.ones((N, N, 1), np.float32)], axis=2)
    im = bpy.data.images.new("T_kit_oficina", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_kit_oficina")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.84
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


# ================================================================ constructor bmesh
class KitBuilder:
    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.tile_layer = self.bm.faces.layers.int.new("tile")
        self.uvmode_layer = self.bm.faces.layers.int.new("uvmode")
        self.part_layer = self.bm.faces.layers.int.new("part")
        self._part_seq = 0

    def _tag_faces(self, faces, tile, uvmode=UV_BOX):
        tid = TILE_IDX[tile]
        pid = self._part_seq
        self._part_seq += 1
        for f in faces:
            f[self.tile_layer] = tid
            f[self.uvmode_layer] = uvmode
            f[self.part_layer] = pid
            f.smooth = False

    def box(self, x0, x1, y0, y1, z0, z1, tile, cuts=0, jitter=0.0, rot=None, pivot=None,
            face_tiles=None, face_uvmodes=None, taper_top=(1.0, 1.0), lock_z_bottom=False,
            lock_z_top=False):
        """Caja cerrada con normales hacia fuera, opción de subdivisión, jitter, inclinación y tapado."""
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        for v in verts:
            sx, sy, sz = v.co.x + 0.5, v.co.y + 0.5, v.co.z + 0.5
            px = x0 + sx * (x1 - x0)
            py = y0 + sy * (y1 - y0)
            pz = z0 + sz * (z1 - z0)
            tx = 1.0 + (taper_top[0] - 1.0) * sz
            ty = 1.0 + (taper_top[1] - 1.0) * sz
            px = cx + (px - cx) * tx
            py = cy + (py - cy) * ty
            v.co = Vector((px, py, pz))
        faces = {f for v in verts for f in v.link_faces}
        bmesh.ops.recalc_face_normals(self.bm, faces=list(faces))

        if cuts > 0:
            edges = list({e for f in faces for e in f.edges})
            sub = bmesh.ops.subdivide_edges(self.bm, edges=edges, cuts=cuts, use_grid_fill=True)
            verts = list({v for v in verts if v.is_valid} | {
                v for v in sub["geom"] if isinstance(v, bmesh.types.BMVert) and v.is_valid})
            faces = {f for v in verts for f in v.link_faces}

        # Asignar tiles antes de rotar para usar normales cardinales locales
        self._tag_faces(faces, tile, UV_BOX)
        if face_tiles or face_uvmodes:
            for f in faces:
                f.normal_update()
                n = f.normal
                key = None
                ax = max(range(3), key=lambda i: abs(n[i]))
                sign = "+" if n[ax] > 0 else "-"
                key = sign + "XYZ"[ax]
                if face_tiles and key in face_tiles:
                    f[self.tile_layer] = TILE_IDX[face_tiles[key]]
                if face_uvmodes and key in face_uvmodes:
                    f[self.uvmode_layer] = face_uvmodes[key]

        if jitter > 0.0:
            for v in verts:
                jz = 0.0 if (lock_z_bottom and abs(v.co.z - z0) < 1e-4) or (lock_z_top and abs(v.co.z - z1) < 1e-4) else self.rng.gauss(0, jitter)
                v.co += Vector((self.rng.gauss(0, jitter), self.rng.gauss(0, jitter), jz))

        if rot is not None:
            piv = Vector(pivot) if pivot is not None else Vector((cx, cy, 0.5 * (z0 + z1)))
            mat = Euler(rot, "XYZ").to_matrix().to_4x4()
            for v in verts:
                v.co = piv + (mat @ (v.co - piv))

        return verts, list(faces)

    def frustum(self, center, r_bot, r_top, z0, z1, sides, tile, top_tile=None, rot=None,
                pivot=None, jitter=0.0):
        """Prisma/cilindro cerrado con tapas trianguladas (sin n-gons)."""
        cx, cy = center
        bot_v, top_v = [], []
        for i in range(sides):
            ang = 2 * math.pi * i / sides
            ca, sa = math.cos(ang), math.sin(ang)
            bot_v.append(self.bm.verts.new((cx + ca * r_bot, cy + sa * r_bot, z0)))
            top_v.append(self.bm.verts.new((cx + ca * r_top, cy + sa * r_top, z1)))
        c_bot = self.bm.verts.new((cx, cy, z0))
        c_top = self.bm.verts.new((cx, cy, z1))
        faces = []
        top_faces = []
        for i in range(sides):
            j = (i + 1) % sides
            faces.append(self.bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]]))
            faces.append(self.bm.faces.new([c_bot, bot_v[j], bot_v[i]]))
            tf = self.bm.faces.new([c_top, top_v[i], top_v[j]])
            faces.append(tf)
            top_faces.append(tf)
        verts = bot_v + top_v + [c_bot, c_top]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag_faces(faces, tile, UV_BOX)
        if top_tile:
            self._tag_faces(top_faces, top_tile, UV_BOX)
        if jitter > 0.0:
            for v in verts:
                jz = 0.0 if abs(v.co.z - z0) < 1e-4 else self.rng.gauss(0, jitter)
                v.co += Vector((self.rng.gauss(0, jitter), self.rng.gauss(0, jitter), jz))
        if rot is not None:
            piv = Vector(pivot) if pivot is not None else Vector((cx, cy, 0.5 * (z0 + z1)))
            mat = Euler(rot, "XYZ").to_matrix().to_4x4()
            for v in verts:
                v.co = piv + (mat @ (v.co - piv))
        return verts, faces

    def tube(self, pts, radii, sides, tile):
        """Tubo cerrado de N lados siguiendo una polilínea 3D (ramas, cables, barras)."""
        pts = [Vector(p) for p in pts]
        rings = []
        prev_u = None
        for idx, (p, r) in enumerate(zip(pts, radii)):
            if idx == 0:
                t = (pts[1] - pts[0]).normalized()
            elif idx == len(pts) - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = ((pts[idx] - pts[idx - 1]).normalized() + (pts[idx + 1] - pts[idx]).normalized())
                if t.length < 1e-6:
                    t = (pts[idx + 1] - pts[idx - 1]).normalized()
                else:
                    t.normalize()
            if prev_u is None:
                ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
                u = t.cross(ref).normalized()
            else:
                u = (prev_u - t * prev_u.dot(t))
                u = u.normalized() if u.length > 1e-6 else t.cross(Vector((1, 0, 0))).normalized()
            v = t.cross(u).normalized()
            prev_u = u
            ring = []
            for k in range(sides):
                ang = 2 * math.pi * k / sides
                ring.append(self.bm.verts.new(p + (u * math.cos(ang) + v * math.sin(ang)) * r))
            rings.append(ring)
        faces = []
        for a, b in zip(rings[:-1], rings[1:]):
            for k in range(sides):
                kn = (k + 1) % sides
                faces.append(self.bm.faces.new([a[k], a[kn], b[kn], b[k]]))
        # Tapas trianguladas
        c0 = self.bm.verts.new(pts[0])
        c1 = self.bm.verts.new(pts[-1])
        for k in range(sides):
            kn = (k + 1) % sides
            faces.append(self.bm.faces.new([c0, rings[0][kn], rings[0][k]]))
            faces.append(self.bm.faces.new([c1, rings[-1][k], rings[-1][kn]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag_faces(faces, tile, UV_BOX)
        return faces

    def leaf(self, origin, direction, length, width, droop, tile="dead_leaf"):
        """Hoja seca cerrada (cuña delgada doblada en V, 8 tris, sin problemas de backface)."""
        o = Vector(origin)
        d = Vector(direction).normalized()
        ref = Vector((0, 0, 1)) if abs(d.z) < 0.92 else Vector((1, 0, 0))
        side = d.cross(ref).normalized()
        up = side.cross(d).normalized()
        if up.z < 0:
            up = -up
            side = -side
        th = 0.0035
        mid = o + d * (length * 0.45) - Vector((0, 0, droop * 0.35))
        tip = o + d * length - Vector((0, 0, droop))
        v_base = self.bm.verts.new(o)
        v_l = self.bm.verts.new(mid - side * (width * 0.5) + up * 0.006)
        v_r = self.bm.verts.new(mid + side * (width * 0.5) + up * 0.006)
        v_top = self.bm.verts.new(mid + up * th)
        v_bot = self.bm.verts.new(mid - up * th)
        v_tip = self.bm.verts.new(tip)
        faces = [
            self.bm.faces.new([v_base, v_r, v_top]),
            self.bm.faces.new([v_base, v_top, v_l]),
            self.bm.faces.new([v_top, v_r, v_tip]),
            self.bm.faces.new([v_top, v_tip, v_l]),
            self.bm.faces.new([v_base, v_bot, v_r]),
            self.bm.faces.new([v_base, v_l, v_bot]),
            self.bm.faces.new([v_bot, v_tip, v_r]),
            self.bm.faces.new([v_bot, v_l, v_tip]),
        ]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._tag_faces(faces, tile, UV_BOX)
        return faces

    def build_object(self, name, mat, scene_x, target_dims, center_xy=True):
        """Finaliza malla, centra huella en origen (z=0), asigna UVs en atlas y crea objeto."""
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        ngons = [f for f in self.bm.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(self.bm, faces=ngons)

        xs = [v.co.x for v in self.bm.verts]
        ys = [v.co.y for v in self.bm.verts]
        zs = [v.co.z for v in self.bm.verts]
        dx = 0.5 * (min(xs) + max(xs)) if center_xy else 0.0
        dy = 0.5 * (min(ys) + max(ys)) if center_xy else 0.0
        dz = min(zs)
        for v in self.bm.verts:
            v.co -= Vector((dx, dy, dz))

        self.bm.normal_update()
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()

        self._assign_uvs(me)
        for aname in ("tile", "uvmode", "part"):
            if aname in me.attributes:
                me.attributes.remove(me.attributes[aname])
        me.materials.append(mat)

        ob = bpy.data.objects.new(name, me)
        ob.location = Vector((scene_x, 0.0, 0.0))
        bpy.context.scene.collection.objects.link(ob)

        dims = tuple(round(d, 3) for d in ob.dimensions)
        tris = sum(len(p.vertices) - 2 for p in me.polygons)
        diffs = tuple(round(dims[i] - target_dims[i], 3) for i in range(3))
        print(f"  [OBJ] {name:16s} dims={dims} target={target_dims} diff={diffs} tris={tris}")
        return ob

    def _assign_uvs(self, me):
        uv = me.uv_layers.new(name="UVMap")
        tile_attr = me.attributes["tile"].data
        mode_attr = me.attributes["uvmode"].data
        part_attr = me.attributes["part"].data
        pad = 0.008  # margen para evitar sangrado entre tiles en mipmaps

        # Agrupar caras por (part, tile, mode, eje) para proyección continua sin costuras en cajas subdivididas
        group_bounds = {}
        poly_keys = []
        for poly in me.polygons:
            tid = tile_attr[poly.index].value
            mode = mode_attr[poly.index].value
            pid = part_attr[poly.index].value
            coords = [me.vertices[me.loops[li].vertex_index].co for li in poly.loop_indices]
            if mode == UV_FRONT:
                key = ("P", pid, tid, mode, 1)
                ax_a, ax_b = 0, 2
            elif mode == UV_TOP:
                key = ("P", pid, tid, mode, 2)
                ax_a, ax_b = 0, 1
            else:
                n = poly.normal
                ax = max(range(3), key=lambda i: abs(n[i]))
                sign = 1 if n[ax] >= 0 else -1
                key = ("B", pid, tid, ax, sign)
                ax_a, ax_b = [(1, 2), (0, 2), (0, 1)][ax]
            poly_keys.append((key, ax_a, ax_b, coords))
            for c in coords:
                pa, pb = c[ax_a], c[ax_b]
                if key not in group_bounds:
                    group_bounds[key] = [pa, pa, pb, pb]
                else:
                    b = group_bounds[key]
                    b[0] = min(b[0], pa)
                    b[1] = max(b[1], pa)
                    b[2] = min(b[2], pb)
                    b[3] = max(b[3], pb)

        group_offsets = {}
        for poly, (key, ax_a, ax_b, coords) in zip(me.polygons, poly_keys):
            tid = tile_attr[poly.index].value
            mode = mode_attr[poly.index].value
            u0, v0, u1, v1 = TILES[TILE_NAMES[tid]]
            du, dv = u1 - u0, v1 - v0
            pu0, pv0 = u0 + du * pad, v0 + dv * pad
            pw, ph = du * (1 - 2 * pad), dv * (1 - 2 * pad)
            a0, a1, b0, b1 = group_bounds[key]
            ra, rb = max(a1 - a0, 1e-5), max(b1 - b0, 1e-5)

            if mode in (UV_FRONT, UV_TOP):
                for li, c in zip(poly.loop_indices, coords):
                    fu = (c[ax_a] - a0) / ra
                    fv = (c[ax_b] - b0) / rb
                    if mode == UV_TOP:
                        fv = 1.0 - fv
                    uv.data[li].uv = (pu0 + fu * pw, pv0 + fv * ph)
            else:
                if key not in group_offsets:
                    scale_m = 1.05
                    su = max(0.18, min(1.0, ra / scale_m))
                    sv = max(0.18, min(1.0, rb / scale_m))
                    ou = self.rng.uniform(0.0, max(0.0, 1.0 - su))
                    ov = self.rng.uniform(0.0, max(0.0, 1.0 - sv))
                    group_offsets[key] = (ou, ov, su, sv)
                ou, ov, su, sv = group_offsets[key]
                for li, c in zip(poly.loop_indices, coords):
                    fu = ou + ((c[ax_a] - a0) / ra) * su
                    fv = ov + ((c[ax_b] - b0) / rb) * sv
                    uv.data[li].uv = (pu0 + fu * pw, pv0 + fv * ph)


# ================================================================ 1. escritorio
def build_escritorio(rng, mat, scene_x):
    """1.60 x 0.80 x 0.76. Escondite: hueco libre >=0.95 x 0.66 x fondo, oscuro."""
    b = KitBuilder(rng)
    # Cubierta: Z=0.695..0.735 (hueco inferior libre = 0.695 m > 0.66 m)
    b.box(-0.80, 0.80, -0.36, 0.395, 0.695, 0.735, "wood_veneer",
          cuts=1, jitter=0.002, lock_z_top=True, face_tiles={"-Z": "wood_dark"})
    # Tira de chapa frontal algo despegada
    b.box(-0.52, -0.14, -0.366, -0.356, 0.698, 0.732, "wood_veneer",
          rot=(0.0, 0.0, math.radians(-2.2)), pivot=(-0.52, -0.36, 0.715))

    # Panel lateral izquierdo hasta el suelo (cara interior +X oscura)
    b.box(-0.79, -0.74, -0.34, 0.385, 0.0, 0.703, "wood_veneer",
          jitter=0.0015, lock_z_bottom=True, face_tiles={"+X": "wood_dark"})
    # Panel lateral derecho hasta el suelo
    b.box(0.74, 0.79, -0.34, 0.385, 0.0, 0.703, "wood_veneer",
          jitter=0.0015, lock_z_bottom=True)
    # Divisor interior de la cajonera (deja hueco de X=-0.74 a X=+0.22 -> 0.96 m ancho!)
    b.box(0.22, 0.26, -0.33, 0.385, 0.0, 0.703, "wood_veneer",
          jitter=0.0015, lock_z_bottom=True, face_tiles={"-X": "wood_dark"})

    # Panel trasero (de modestia) bajando hasta 0.15 m del suelo (cara interior -Y bien oscura)
    b.box(-0.745, 0.225, 0.345, 0.381, 0.15, 0.699, "wood_veneer",
          jitter=0.0015, face_tiles={"-Y": "wood_dark"})

    # Estructura cajonera derecha (X=0.256..0.744): zócalo, fondo y espalda sin caras coplanares
    b.box(0.256, 0.744, -0.30, 0.376, 0.003, 0.065, "wood_dark")
    b.box(0.256, 0.744, 0.348, 0.380, 0.062, 0.698, "wood_veneer", face_tiles={"-Y": "wood_dark"})
    # Hueco interior oscuro de la cajonera
    b.box(0.258, 0.742, -0.18, 0.352, 0.063, 0.693, "wood_dark")

    # 3 cajones (inferior cerrado, medio algo salido con interior hueco, superior cerrado algo torcido)
    # Cajón inferior
    b.box(0.265, 0.735, -0.335, -0.295, 0.075, 0.265, "wood_veneer", jitter=0.001)
    b.box(0.43, 0.57, -0.352, -0.331, 0.158, 0.182, "dark_metal")
    # Cajón medio (salido ~6 cm hacia -Y -> frente y tirador llegan a -0.405, fondo total 0.80 m)
    dy_open = -0.058
    b.box(0.265, 0.735, -0.335 + dy_open, -0.305 + dy_open, 0.28, 0.47, "wood_veneer",
          rot=(0.0, math.radians(-1.0), 0.0))
    b.box(0.43, 0.57, -0.352 + dy_open, -0.328 + dy_open, 0.365, 0.388, "dark_metal")
    # Paredes laterales y fondo del cajón abierto (sin coplanares entre sí)
    b.box(0.275, 0.30, -0.312 + dy_open, -0.16, 0.306, 0.44, "wood_dark")
    b.box(0.70, 0.725, -0.312 + dy_open, -0.16, 0.306, 0.44, "wood_dark")
    b.box(0.278, 0.722, -0.308 + dy_open, -0.164, 0.285, 0.310, "wood_dark")
    # Papel asomando dentro del cajón medio abierto
    b.box(0.36, 0.58, -0.355, -0.20, 0.311, 0.318, "paper",
          rot=(math.radians(6), 0.0, math.radians(14)), face_uvmodes={"+Z": UV_TOP})
    # Cajón superior (cerrado, leve giro)
    b.box(0.265, 0.735, -0.335, -0.295, 0.485, 0.68, "wood_veneer",
          rot=(0.0, math.radians(1.4), 0.0), jitter=0.001)
    b.box(0.43, 0.57, -0.352, -0.331, 0.572, 0.595, "dark_metal")

    # Encima (lado derecho sobre cajonera, dejando libre el centro-izq para el computador):
    # Papeles dispersos (encastrados 3 mm en cubierta para evitar flotación y z-fighting)
    papers = [
        (0.32, 0.52, -0.22, 0.04, 0.731, 0.738, 12.0),
        (0.36, 0.56, -0.18, 0.08, 0.735, 0.742, -8.0),
        (0.18, 0.38, 0.06, 0.30, 0.731, 0.738, 26.0),
    ]
    for x0, x1, y0, y1, z0, z1, ang in papers:
        b.box(x0, x1, y0, y1, z0, z1, "paper",
              rot=(0.0, 0.0, math.radians(ang)), face_uvmodes={"+Z": UV_TOP})

    # Taza vieja tumbada de costado (cuerpo cerámico bien visible de perfil, tope Z=0.785 m)
    mug_c = (0.60, -0.17, 0.759)
    b.frustum((0.60, -0.17), 0.026, 0.027, 0.718, 0.800, 8, "mug_ceramic", top_tile="dark_metal",
              rot=(math.radians(90), 0.0, math.radians(-78)), pivot=mug_c)
    # Asa de la taza visible hacia arriba/costado
    b.box(0.59, 0.625, -0.185, -0.155, 0.772, 0.787, "mug_ceramic",
          rot=(0.0, 0.0, math.radians(-12)), pivot=mug_c)

    return b.build_object("escritorio", mat, scene_x, (1.60, 0.80, 0.76))


# ================================================================ 2. silla
def build_silla(rng, mat, scene_x):
    """0.60 x 0.60 x 0.95. Silla giratoria con ruedas y tapiz roto."""
    b = KitBuilder(rng)
    # Base estrella de 5 patas con ruedas
    b.frustum((0.0, 0.0), 0.045, 0.038, 0.045, 0.095, 8, "dark_metal")
    for i in range(5):
        ang = math.radians(i * 72.0 - 18.0)
        ca, sa = math.cos(ang), math.sin(ang)
        # Pata radial
        p0 = Vector((ca * 0.025, sa * 0.025, 0.072))
        p1 = Vector((ca * 0.268, sa * 0.268, 0.045))
        b.tube([p0, p1], [0.018, 0.013], 4, "dark_metal")
        # Eje y rueda tocando z=0
        wx, wy = ca * 0.268, sa * 0.268
        b.box(wx - 0.012, wx + 0.012, wy - 0.012, wy + 0.012, 0.025, 0.050, "dark_metal")
        b.frustum((wx, wy), 0.022, 0.022, 0.0, 0.032, 6, "dark_metal",
                  rot=(math.radians(90), 0.0, ang), pivot=(wx, wy, 0.022))

    # Pistón central de gas + mecanismo bajo asiento
    b.frustum((0.0, 0.0), 0.026, 0.022, 0.085, 0.44, 8, "dark_metal")
    b.box(-0.09, 0.09, -0.10, 0.12, 0.40, 0.455, "dark_metal")
    # Palanca de altura
    b.box(0.08, 0.19, -0.02, 0.01, 0.415, 0.43, "dark_metal")

    # Asiento acolchado con tapiz roto (mapa continuo en +Z sin costuras)
    seat_rot = (math.radians(-1.5), math.radians(2.2), 0.0)
    b.box(-0.245, 0.245, -0.24, 0.23, 0.445, 0.515, "fabric_chair",
          cuts=1, jitter=0.004, rot=seat_rot, pivot=(0.0, 0.0, 0.48),
          taper_top=(0.94, 0.94), face_tiles={"-Z": "dark_metal"},
          face_uvmodes={"+Z": UV_TOP})

    # Apoyabrazos izquierdo y derecho (alcanzan +-0.30 m -> ancho 0.60 m)
    for s in (-1, 1):
        # Soporte desde mecanismo hacia fuera y arriba
        b.tube([
            (s * 0.08, 0.02, 0.43),
            (s * 0.275, 0.02, 0.46),
            (s * 0.28, 0.02, 0.655),
        ], [0.014, 0.014, 0.014], 4, "dark_metal")
        # Apoyo superior
        b.box(s * 0.28 - 0.022, s * 0.28 + 0.022, -0.16, 0.16, 0.65, 0.68, "dark_metal",
              jitter=0.002)

    # Columna/espina del respaldo
    b.tube([
        (0.0, 0.10, 0.43),
        (0.0, 0.245, 0.47),
        (0.0, 0.268, 0.66),
        (0.0, 0.278, 0.80),
    ], [0.020, 0.018, 0.016, 0.014], 4, "dark_metal")

    # Respaldo acolchado (reclinado 7 grados y levemente ladeado -> tope Z=0.95 m, mapa frontal continuo)
    b.box(-0.225, 0.225, 0.20, 0.275, 0.575, 0.948, "fabric_chair",
          cuts=1, jitter=0.004, rot=(math.radians(-7.0), math.radians(-2.5), 0.0),
          pivot=(0.0, 0.24, 0.76), taper_top=(0.92, 0.88),
          face_tiles={"+Y": "dark_metal"}, face_uvmodes={"-Y": UV_FRONT})

    return b.build_object("silla", mat, scene_x, (0.60, 0.60, 0.95))


# ================================================================ 3. computador
def build_computador(rng, mat, scene_x):
    """0.50 x 0.45 x 0.45. Monitor CRT beige con pantalla negra rota y teclado delante."""
    b = KitBuilder(rng)
    # Base giratoria CRT
    b.box(-0.135, 0.135, -0.055, 0.145, 0.0, 0.042, "plastic_beige",
          taper_top=(0.88, 0.88), lock_z_bottom=True)
    b.frustum((0.0, 0.045), 0.072, 0.065, 0.038, 0.088, 8, "plastic_beige")

    # Cuerpo frontal del CRT (Z=0.085..0.446, Y=-0.072..0.078) sin jitter que choque con el marco
    b.box(-0.203, 0.203, -0.072, 0.078, 0.085, 0.446, "plastic_beige",
          face_tiles={"-Y": "crt_screen"}, face_uvmodes={"-Y": UV_FRONT})
    # Marco saliente alrededor de la pantalla rota (holguras >= 4 mm en todos los ejes)
    b.box(-0.212, 0.212, -0.088, -0.060, 0.414, 0.452, "plastic_beige")
    b.box(-0.212, 0.212, -0.088, -0.060, 0.078, 0.132, "plastic_beige")
    b.box(-0.208, -0.174, -0.083, -0.064, 0.128, 0.418, "plastic_beige")
    b.box(0.174, 0.208, -0.083, -0.064, 0.128, 0.418, "plastic_beige")

    # Carcasa trasera ahusada del tubo CRT (Y: 0.072 .. 0.225)
    f_pts = [(-0.18, 0.072, 0.12), (0.18, 0.072, 0.12), (0.18, 0.072, 0.42), (-0.18, 0.072, 0.42)]
    r_pts = [(-0.115, 0.225, 0.18), (0.115, 0.225, 0.18), (0.115, 0.225, 0.36), (-0.115, 0.225, 0.36)]
    fv = [b.bm.verts.new(p) for p in f_pts]
    rv = [b.bm.verts.new(p) for p in r_pts]
    c_faces = [
        b.bm.faces.new([fv[0], fv[3], fv[2], fv[1]]),
        b.bm.faces.new([rv[0], rv[1], rv[2], rv[3]]),
        b.bm.faces.new([fv[0], fv[1], rv[1], rv[0]]),
        b.bm.faces.new([fv[1], fv[2], rv[2], rv[1]]),
        b.bm.faces.new([fv[2], fv[3], rv[3], rv[2]]),
        b.bm.faces.new([fv[3], fv[0], rv[0], rv[3]]),
    ]
    bmesh.ops.recalc_face_normals(b.bm, faces=c_faces)
    b._tag_faces(c_faces, "plastic_beige", UV_BOX)

    # Teclado 90s delante (cuña inclinada, ligeramente ladeada)
    kb_x0, kb_x1 = -0.25, 0.145
    kb_y0, kb_y1 = -0.225, -0.088
    # Construimos cuña de teclado con cara superior inclinada hacia el usuario (-Y)
    kb_pts = [
        (kb_x0, kb_y0, 0.0), (kb_x1, kb_y0, 0.0), (kb_x1, kb_y1, 0.0), (kb_x0, kb_y1, 0.0),
        (kb_x0 + 0.004, kb_y0 + 0.003, 0.015), (kb_x1 - 0.004, kb_y0 + 0.003, 0.015),
        (kb_x1 - 0.004, kb_y1 - 0.003, 0.034), (kb_x0 + 0.004, kb_y1 - 0.003, 0.034),
    ]
    kv = [b.bm.verts.new(p) for p in kb_pts]
    k_faces = [
        b.bm.faces.new([kv[0], kv[3], kv[2], kv[1]]),  # abajo
        b.bm.faces.new([kv[4], kv[5], kv[6], kv[7]]),  # arriba (teclas)
        b.bm.faces.new([kv[0], kv[1], kv[5], kv[4]]),  # frente
        b.bm.faces.new([kv[2], kv[3], kv[7], kv[6]]),  # atrás
        b.bm.faces.new([kv[3], kv[0], kv[4], kv[7]]),  # izq
        b.bm.faces.new([kv[1], kv[2], kv[6], kv[5]]),  # der
    ]
    kb_piv = Vector((-0.05, -0.155, 0.0))
    kb_mat = Euler((0.0, 0.0, math.radians(2.8)), "XYZ").to_matrix().to_4x4()
    for v in kv:
        v.co = kb_piv + (kb_mat @ (v.co - kb_piv))
    bmesh.ops.recalc_face_normals(b.bm, faces=k_faces)
    b._tag_faces(k_faces, "plastic_beige", UV_BOX)
    k_faces[1][b.tile_layer] = TILE_IDX["keyboard"]
    k_faces[1][b.uvmode_layer] = UV_TOP

    # Ratón beige a la derecha (completa ancho X=0.50 m)
    b.box(0.185, 0.250, -0.195, -0.105, 0.0, 0.028, "plastic_beige",
          taper_top=(0.82, 0.85), lock_z_bottom=True, rot=(0.0, 0.0, math.radians(-11.0)))

    # Cables oscuros conectando teclado y ratón a la base del monitor (evita islas flotantes)
    b.tube([
        (-0.02, -0.095, 0.012),
        (-0.02, -0.055, 0.006),
        (0.01, -0.02, 0.008),
    ], [0.0045, 0.0045, 0.0045], 4, "dark_metal")
    b.tube([
        (0.21, -0.11, 0.010),
        (0.17, -0.04, 0.006),
        (0.11, 0.01, 0.008),
    ], [0.004, 0.004, 0.004], 4, "dark_metal")

    return b.build_object("computador", mat, scene_x, (0.50, 0.45, 0.45))


# ================================================================ 4. archivador
def build_archivador(rng, mat, scene_x):
    """0.50 x 0.65 x 1.35. Archivador metálico 4 cajones, 2º medio abierto con carpetas, abollado y oxidado."""
    b = KitBuilder(rng)
    # Cuerpo metálico: X=-0.25..0.25 (0.50 m), Y=-0.145..0.325 (0.47 m), Z=0.0..1.35
    verts, _ = b.box(-0.25, 0.25, -0.145, 0.325, 0.0, 1.35, "metal_green",
                     cuts=2, jitter=0.0025, lock_z_bottom=True, lock_z_top=True)
    # Abolladuras visibles en esquina superior izquierda y costado derecho
    for v in verts:
        if v.co.x < -0.20 and v.co.z > 0.95 and v.co.z < 1.25 and v.co.y > -0.05 and v.co.y < 0.18:
            v.co.x += 0.022  # abolladura hundida hacia dentro
        if v.co.x > 0.20 and v.co.z > 0.30 and v.co.z < 0.62 and v.co.y > 0.02 and v.co.y < 0.22:
            v.co.x -= 0.018

    # 4 cajones metálicos (de abajo a arriba: 4, 3, 2 abierto, 1)
    # Cajón 4 (inferior, cerrado)
    b.box(-0.228, 0.228, -0.165, -0.135, 0.05, 0.34, "metal_green", jitter=0.0015)
    b.box(-0.055, 0.055, -0.185, -0.160, 0.18, 0.202, "dark_metal")
    b.box(-0.050, 0.050, -0.171, -0.160, 0.245, 0.295, "paper")  # portatarjeta

    # Cajón 3 (ligeramente entreabierto 2 cm)
    b.box(-0.228, 0.228, -0.185, -0.140, 0.37, 0.66, "metal_green", jitter=0.0015)
    b.box(-0.055, 0.055, -0.205, -0.180, 0.50, 0.522, "dark_metal")
    b.box(-0.050, 0.050, -0.191, -0.180, 0.565, 0.615, "paper")

    # Cajón 2 (2º desde arriba: MEDIO ABIERTO, sale hasta Y=-0.325 -> fondo total 0.65 m!)
    y_front = -0.312
    b.box(-0.228, 0.228, y_front, y_front + 0.025, 0.69, 0.98, "metal_green",
          rot=(math.radians(2.0), 0.0, 0.0), jitter=0.0015)
    b.box(-0.055, 0.055, -0.326, y_front + 0.004, 0.82, 0.842, "dark_metal")
    b.box(-0.050, 0.050, y_front - 0.006, y_front + 0.004, 0.885, 0.935, "paper")
    # Caja interior del cajón abierto (laterales y suelo en metal oscuro)
    b.box(-0.215, -0.195, y_front + 0.018, -0.125, 0.70, 0.91, "dark_metal")
    b.box(0.195, 0.215, y_front + 0.018, -0.125, 0.70, 0.91, "dark_metal")
    b.box(-0.210, 0.210, y_front + 0.018, -0.125, 0.695, 0.72, "dark_metal")
    # Carpetas y papeles asomando desordenados del 2º cajón
    folders = [
        (-0.18, 0.17, -0.285, -0.265, 0.715, 1.03, 7.0, -3.0, "folder"),
        (-0.17, 0.18, -0.255, -0.238, 0.715, 1.05, -5.0, 2.5, "paper"),
        (-0.18, 0.16, -0.225, -0.205, 0.715, 1.01, 11.0, 1.5, "folder"),
        (-0.16, 0.18, -0.195, -0.176, 0.715, 1.06, -9.0, -4.0, "folder"),
        (-0.15, 0.15, -0.165, -0.148, 0.715, 1.02, 4.0, 3.0, "paper"),
    ]
    for x0, x1, y0, y1, z0, z1, rx, rz, tl in folders:
        b.box(x0, x1, y0, y1, z0, z1, tl,
              rot=(math.radians(rx), math.radians(rz), 0.0),
              pivot=(0.0, 0.5 * (y0 + y1), 0.75))

    # Cajón 1 (superior, cerrado)
    b.box(-0.228, 0.228, -0.165, -0.135, 1.01, 1.31, "metal_green", jitter=0.0015)
    b.box(-0.055, 0.055, -0.185, -0.160, 1.15, 1.172, "dark_metal")
    b.box(-0.050, 0.050, -0.171, -0.160, 1.215, 1.265, "paper")

    return b.build_object("archivador", mat, scene_x, (0.50, 0.65, 1.35))


# ================================================================ 5. mesa_reuniones
def build_mesa_reuniones(rng, mat, scene_x):
    """2.40 x 1.10 x 0.76. Mesa larga de reuniones sobre cuatro patas, abierta por debajo, papeles encima."""
    b = KitBuilder(rng)
    # Tablero grande (Z=0.710..0.754)
    b.box(-1.20, 1.20, -0.55, 0.55, 0.710, 0.754, "wood_veneer",
          cuts=1, jitter=0.0025, lock_z_top=True, face_tiles={"-Z": "wood_dark"})
    # Faldón estructural retraído bajo el tablero (sin caras coplanares con patas ni esquinas)
    b.box(-1.02, 1.02, -0.405, -0.370, 0.645, 0.715, "wood_dark")
    b.box(-1.02, 1.02, 0.370, 0.405, 0.645, 0.715, "wood_dark")
    b.box(-1.03, -0.995, -0.375, 0.375, 0.649, 0.712, "wood_dark")
    b.box(0.995, 1.03, -0.375, 0.375, 0.649, 0.712, "wood_dark")

    # 4 patas metálicas robustas en las esquinas (entran en tablero y pies sin caras coplanares)
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx, ly = sx * 1.05, sy * 0.42
            b.box(lx - 0.032, lx + 0.032, ly - 0.032, ly + 0.032, 0.020, 0.722, "metal_green",
                  jitter=0.0015)
            b.box(lx - 0.038, lx + 0.038, ly - 0.038, ly + 0.038, 0.0, 0.026, "dark_metal",
                  lock_z_bottom=True)

    # Algunos papeles y una carpeta olvidados encima (separación >= 3 mm de la cubierta)
    sheets = [
        (-0.78, -0.56, -0.22, 0.06, 0.750, 0.757, 15.0, "paper"),
        (-0.72, -0.50, -0.18, 0.10, 0.754, 0.761, -6.0, "paper"),
        (0.32, 0.56, 0.08, 0.38, 0.750, 0.759, -19.0, "folder"),
        (0.42, 0.64, -0.28, -0.02, 0.750, 0.757, 31.0, "paper"),
        (-0.08, 0.14, 0.15, 0.42, 0.750, 0.757, 8.0, "paper"),
    ]
    for x0, x1, y0, y1, z0, z1, ang, tl in sheets:
        b.box(x0, x1, y0, y1, z0, z1, tl,
              rot=(0.0, 0.0, math.radians(ang)), face_uvmodes={"+Z": UV_TOP})

    return b.build_object("mesa_reuniones", mat, scene_x, (2.40, 1.10, 0.76))


# ================================================================ 6. mesa_auxiliar
def build_mesa_auxiliar(rng, mat, scene_x):
    """1.20 x 0.70 x 0.82. Mesa pequeña madera, 4 patas, 1 cajón; centro despejado (llave encima)."""
    b = KitBuilder(rng)
    # Tablero despejado y plano a Z=0.820 exacto para que la llave apoye perfecto
    b.box(-0.60, 0.60, -0.35, 0.35, 0.780, 0.820, "wood_veneer",
          jitter=0.002, lock_z_top=True, face_tiles={"-Z": "wood_dark"})
    # Faldón de madera bajo cubierta
    b.box(-0.54, 0.54, -0.30, 0.30, 0.655, 0.784, "wood_veneer",
          jitter=0.0015, face_tiles={"-Z": "wood_dark"})
    # 1 cajón frontal (-Y), levemente salido 2.5 cm con tirador metálico
    b.box(-0.27, 0.27, -0.332, -0.295, 0.672, 0.765, "wood_veneer",
          rot=(0.0, math.radians(-0.8), 0.0))
    b.box(-0.065, 0.065, -0.350, -0.328, 0.708, 0.730, "dark_metal")

    # 4 patas de madera en esquinas + travesaños laterales bajos (sin caras coplanares con faldón)
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx, ly = sx * 0.505, sy * 0.265
            b.box(lx - 0.028, lx + 0.028, ly - 0.028, ly + 0.028, 0.0, 0.790, "wood_veneer",
                  jitter=0.0015, lock_z_bottom=True)
        # Travesaño lateral conectando pata delantera y trasera
        lx = sx * 0.505
        b.box(lx - 0.016, lx + 0.016, -0.268, 0.268, 0.16, 0.195, "wood_veneer")

    return b.build_object("mesa_auxiliar", mat, scene_x, (1.20, 0.70, 0.82))


# ================================================================ 7. pizarra
def build_pizarra(rng, mat, scene_x):
    """1.50 x 0.55 x 1.80. Pizarra blanca sobre caballete con ruedas, sucia, rayones y hoja pegada."""
    b = KitBuilder(rng)
    # Dos patas horizontales con ruedas (fondo exacto 0.55 m: Y=-0.275..0.275)
    for sx in (-1, 1):
        px = sx * 0.695
        b.box(px - 0.022, px + 0.022, -0.275, 0.275, 0.052, 0.088, "metal_green", jitter=0.001)
        # 2 ruedas por pata
        for sy in (-1, 1):
            wy = sy * 0.225
            b.box(px - 0.013, px + 0.013, wy - 0.014, wy + 0.014, 0.025, 0.056, "dark_metal")
            b.frustum((px, wy), 0.024, 0.024, 0.0, 0.028, 6, "dark_metal",
                      rot=(0.0, math.radians(90), 0.0), pivot=(px, wy, 0.024))
        # Poste vertical (retraído en Y respecto al tablero y entrando 1 cm en el marco superior)
        b.box(px - 0.018, px + 0.018, -0.014, 0.014, 0.084, 1.780, "metal_green", jitter=0.0008)
        # Tirantes diagonales de caballete
        for sy in (-1, 1):
            b.tube([
                (px, sy * 0.21, 0.085),
                (px, sy * 0.012, 0.42),
            ], [0.012, 0.012], 4, "metal_green")

    # Barra transversal inferior uniendo ambos postes
    b.box(-0.70, 0.70, -0.011, 0.011, 0.28, 0.315, "metal_green")

    # Tablero de pizarra blanca (X=-0.73..0.73, Z=0.80..1.79 -> marco alcanza 1.50 x 1.80)
    b.box(-0.725, 0.725, -0.018, 0.020, 0.815, 1.775, "metal_green",
          face_tiles={"-Y": "whiteboard", "+Y": "wood_veneer"},
          face_uvmodes={"-Y": UV_FRONT})
    # Marco metálico perimetral (sin caras coplanares en esquinas)
    b.box(-0.75, 0.75, -0.029, 0.027, 1.770, 1.800, "metal_green")    # superior
    b.box(-0.75, 0.75, -0.029, 0.027, 0.790, 0.820, "metal_green")    # inferior
    b.box(-0.748, -0.718, -0.025, 0.023, 0.817, 1.773, "metal_green") # izquierdo
    b.box(0.718, 0.748, -0.025, 0.023, 0.817, 1.773, "metal_green")   # derecho

    # Bandeja de plumones saliente hacia el frente (-Y) + 1 borrador y 1 plumón
    b.box(-0.56, 0.56, -0.085, -0.024, 0.784, 0.808, "metal_green")
    b.box(-0.34, -0.22, -0.075, -0.032, 0.804, 0.836, "dark_metal")  # borrador
    b.frustum((0.15, -0.055), 0.008, 0.008, 0.76, 0.88, 6, "dark_metal",
              rot=(0.0, math.radians(90), math.radians(6)), pivot=(0.15, -0.055, 0.814))

    # Hoja de papel pegada torcida sobre la pizarra (encastrada 4 mm en -Y=-0.018)
    b.box(0.24, 0.46, -0.023, -0.014, 1.24, 1.52, "paper",
          rot=(0.0, math.radians(7.5), 0.0), pivot=(0.35, -0.0185, 1.38),
          face_uvmodes={"-Y": UV_FRONT})
    # Tira de cinta adhesiva arriba de la hoja
    b.box(0.31, 0.39, -0.027, -0.019, 1.505, 1.532, "plastic_beige",
          rot=(0.0, math.radians(-4.0), 0.0), pivot=(0.35, -0.023, 1.518))

    return b.build_object("pizarra", mat, scene_x, (1.50, 0.55, 1.80))


# ================================================================ 8. planta_seca
def build_planta_seca(rng, mat, scene_x):
    """0.40 x 0.40 x 1.10. Macetero con planta muerta y seca (pocas hojas, ramas caídas)."""
    b = KitBuilder(rng)
    # Macetero octogonal ahusado (diámetro superior ~0.39 m)
    b.frustum((0.0, 0.0), 0.132, 0.184, 0.0, 0.325, 8, "pot", top_tile="soil", jitter=0.002)
    # Borde/labio superior del macetero
    b.frustum((0.0, 0.0), 0.194, 0.198, 0.318, 0.358, 8, "pot", top_tile="soil", jitter=0.002)
    # Montículo de tierra seca agrietada
    b.frustum((0.0, 0.0), 0.175, 0.140, 0.345, 0.368, 8, "soil", jitter=0.003)

    # Tallo principal seco y retorcido hasta Z=1.095 m (grosor legible a 4,5 m en penumbra)
    trunk = [
        (0.00, 0.00, 0.34),
        (0.018, -0.014, 0.54),
        (-0.022, 0.012, 0.74),
        (0.014, -0.020, 0.93),
        (-0.012, -0.032, 1.095),
    ]
    b.tube(trunk, [0.024, 0.020, 0.016, 0.012, 0.007], 5, "stem_bark")

    # Ramas caídas/marchitas que nacen del tallo y se curvan hacia abajo (dentro de +-0.195 m)
    branches = [
        # (puntos 3D, radios, hojas al final: lista de (dir, largo, ancho, caída))
        ([(0.012, -0.01, 0.52), (0.082, -0.058, 0.57), (0.132, -0.088, 0.46)],
         [0.013, 0.009, 0.0055],
         [((0.4, -0.35, -0.85), 0.115, 0.052, 0.075), ((0.15, -0.75, -0.6), 0.095, 0.044, 0.06)]),
        ([(0.005, -0.005, 0.62), (-0.078, -0.065, 0.68), (-0.132, -0.098, 0.55)],
         [0.0125, 0.0085, 0.0055],
         [((-0.45, -0.35, -0.85), 0.115, 0.052, 0.075), ((-0.25, -0.65, -0.7), 0.095, 0.042, 0.06)]),
        ([(-0.015, 0.008, 0.72), (-0.080, 0.072, 0.79), (-0.128, 0.112, 0.66)],
         [0.0115, 0.008, 0.005],
         [((-0.4, 0.45, -0.85), 0.110, 0.050, 0.070), ((-0.6, 0.1, -0.7), 0.092, 0.040, 0.055)]),
        ([(-0.005, 0.002, 0.80), (0.078, 0.065, 0.87), (0.130, 0.098, 0.75)],
         [0.011, 0.0075, 0.005],
         [((0.4, 0.45, -0.85), 0.110, 0.048, 0.070), ((0.55, -0.1, -0.75), 0.090, 0.040, 0.055)]),
        ([(0.008, -0.014, 0.92), (0.072, -0.048, 0.98), (0.115, -0.075, 0.87)],
         [0.0095, 0.0068, 0.0045],
         [((0.4, -0.25, -0.85), 0.105, 0.046, 0.065)]),
        ([(-0.002, -0.022, 1.00), (-0.068, -0.048, 1.05), (-0.108, -0.068, 0.95)],
         [0.009, 0.0065, 0.0042],
         [((-0.4, -0.35, -0.85), 0.102, 0.045, 0.065)]),
    ]
    for pts, rads, leaves in branches:
        b.tube(pts, rads, 4, "stem_bark")
        tip = Vector(pts[-1])
        mid = Vector(pts[1])
        for idx_l, (d, ln, wd, dr) in enumerate(leaves):
            orig = mid.lerp(tip, 0.94) if idx_l == 0 else mid.lerp(tip, 0.55)
            b.leaf(orig, d, ln, wd, dr, "dead_leaf")

    # Dos hojas secas en la copa superior (orígenes separados para evitar vértices duplicados)
    b.leaf((-0.008, -0.028, 1.090), (0.35, 0.5, -0.7), 0.098, 0.044, 0.065, "dead_leaf")
    b.leaf((-0.014, -0.034, 1.078), (-0.5, 0.25, -0.75), 0.092, 0.042, 0.060, "dead_leaf")

    # Dos hojas caídas secas apoyadas sobre la tierra del macetero
    b.leaf((0.04, -0.05, 0.364), (0.7, -0.4, 0.05), 0.090, 0.038, 0.008, "dead_leaf")
    b.leaf((-0.05, 0.04, 0.364), (-0.5, 0.6, 0.05), 0.084, 0.036, 0.007, "dead_leaf")

    return b.build_object("planta_seca", mat, scene_x, (0.40, 0.40, 1.10))


# ================================================================ main
def main():
    opt = parse_args()
    seed = int(opt["seed"])
    rng = random.Random(seed)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0

    im = make_texture(seed)
    mat = make_material(im)

    # Colocar los 8 objetos en fila a lo largo de X con buena separación
    builders = [
        (build_escritorio,     -5.6),
        (build_silla,          -3.9),
        (build_computador,     -2.8),
        (build_archivador,     -1.7),
        (build_mesa_reuniones,  0.4),
        (build_mesa_auxiliar,   2.9),
        (build_pizarra,         4.9),
        (build_planta_seca,     6.5),
    ]
    print("=== Construyendo kit_oficina ===")
    objs = []
    total_tris = 0
    for fn, sx in builders:
        ob = fn(rng, mat, sx)
        objs.append(ob)
        total_tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)

    blend_path = os.path.abspath(opt["blend"])
    os.makedirs(os.path.dirname(blend_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    blend1 = blend_path + "1"
    if os.path.exists(blend1):
        os.remove(blend1)

    print("@@BUILD@@", dict(
        objects=[o.name for o in objs],
        total_tris=total_tris,
        materials=len(bpy.data.materials),
        images=len(bpy.data.images),
        blend=blend_path,
    ))


if __name__ == "__main__":
    main()
