"""Construye el aliado "zorro" desde cero: malla de papel/cartón facetada, textura
procedural (papel arrugado + cara pintada a mano), esqueleto de 18 huesos y 5 acciones.

Uso (Blender 5.3, modo de fondo):
  blender --background --factory-startup --python-exit-code 1 --python build_zorro.py -- \
      [--blend art-source/zorro/zorro.blend] [--glb public/models/zorro.glb] [--seed 31]

Convenciones: metros, origen entre los pies (suelo z=0), frente hacia -Y (=> +Z en glTF).
Una malla "zorro" con piel sobre la armadura "zorro_rig"; un material M_zorro con T_zorro.
Acciones (30 fps, sin root motion): idle, walk, run, stun (cíclicas), attack (una vez, 0,8 s).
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

# Metros. Los dos huesos auxiliares whisker se conservan por compatibilidad con el gato.
LEG_LEN, LEG_X, ARM_X = .395, .099, .262
EAR_CX, EAR_X_TIP, EAR_T = .223, .359, 2.30
WHISKER_Y, WHISKER_Z = -.08, 1.72
BONES = {
    "root": ((0, 0, 0), (0, 0, 0.25), None),
    "hips": ((0, 0, 0.79), (0, 0, 0.95), "root"),
    "spine": ((0, 0, 0.95), (0, 0, 1.14), "hips"),
    "chest": ((0, 0, 1.14), (0, 0, 1.36), "spine"),
    "neck": ((0, 0, 1.36), (0, 0, 1.57), "chest"),
    "head": ((0, 0, 1.57), (0, 0, 1.99), "neck"),
    "ear.L": ((EAR_CX, 0, 1.935), (EAR_X_TIP, 0, EAR_T), "head"),
    "ear.R": ((-EAR_CX, 0, 1.935), (-EAR_X_TIP, 0, EAR_T), "head"),
    "whisker.L": ((0.295, WHISKER_Y, WHISKER_Z), (0.47, WHISKER_Y, WHISKER_Z), "head"),
    "whisker.R": ((-0.295, WHISKER_Y, WHISKER_Z), (-0.47, WHISKER_Y, WHISKER_Z), "head"),
    "upperarm.L": ((ARM_X, 0, 1.333), (ARM_X, 0, 1.03), "chest"),
    "forearm.L": ((ARM_X, 0, 1.03), (ARM_X, 0, 0.735), "upperarm.L"),
    "upperarm.R": ((-ARM_X, 0, 1.333), (-ARM_X, 0, 1.03), "chest"),
    "forearm.R": ((-ARM_X, 0, 1.03), (-ARM_X, 0, 0.735), "upperarm.R"),
    "thigh.L": ((LEG_X, 0, 0.79), (LEG_X, 0, LEG_LEN), "hips"),
    "shin.L": ((LEG_X, 0, LEG_LEN), (LEG_X, 0, 0.03), "thigh.L"),
    "thigh.R": ((-LEG_X, 0, 0.79), (-LEG_X, 0, LEG_LEN), "hips"),
    "shin.R": ((-LEG_X, 0, LEG_LEN), (-LEG_X, 0, 0.03), "thigh.R"),
}
def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    game = os.path.abspath(os.path.join(here, "..", ".."))
    opt = {"blend": os.path.join(here, "zorro.blend"),
           "glb": os.path.join(game, "public", "models", "zorro.glb"), "seed": "31"}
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
        self.bm.normal_update()
        for v in sorted(verts, key=lambda p: tuple(p.co)):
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


    def solid(self, name, bone, coords, polygons):
        verts = [self.bm.verts.new(p) for p in coords]
        faces = [self.bm.faces.new([verts[i] for i in poly]) for poly in polygons]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._finish(verts, faces, name, lambda co: bone, 0, 0)

    def shell(self, name, bone, front, back, panels=None):
        n = len(front)
        faces = list(panels or [tuple(range(n))]) + [tuple(range(n, n*2))]
        for i in range(n):
            j = (i+1) % n
            faces.append((i, j, j+n, i+n))
        self.solid(name, bone, front+back, faces)

    def head(self):
        # Frente plegada por el centro. El puente y los dos planos de las
        # mejillas convergen en el hocico, unos 13 cm delante de los ojos.
        half = [(0,-.122,2.012),(.091,-.117,2.006),(.376,-.094,1.889),
                (.378,-.103,1.764),(.472,-.088,1.744),(.375,-.103,1.677),
                (.426,-.092,1.639),(0,-.185,1.505)]
        front = half + [(-x,y,z) for x,y,z in half[-2:0:-1]]
        back = [(x*.968, .112, 1.77+(z-1.77)*.976) for x,y,z in front]
        coords = front + back + [(0,-.153,1.731),(0,-.263,1.623)]
        panels = []
        for sign in (1,-1):
            idx = [i*sign % 14 for i in range(8)] + [28,29,len(coords),len(coords)+1]
            coords.extend([(.083*sign,-.151,1.729),(.043*sign,-.245,1.616)])
            for poly in [(0,1,10,8),(1,2,3,10),(8,10,11,9),(10,3,11),
                         (3,4,5),(3,5,11),(5,6,7,11),(11,7,9)]:
                panels.append(tuple(idx[i] for i in poly))
        panels.append(tuple(range(14,28)))
        for i in range(14):
            j = (i+1) % 14
            panels.append((i,j,j+14,i+14))
        self.solid("mask", "head", coords, panels)
        nose = [(-.044,1.621),(-.032,1.631),(.032,1.631),(.044,1.621),
                (.011,1.574),(0,1.57),(-.011,1.574)]
        self.shell("nose","head",[(x*.85,-.284,z) for x,z in nose],
                   [(x,-.207,z) for x,z in nose])
        for s, side in ((1,"L"),(-1,"R")):
            ear = [(.061,1.972),(.366,1.858),(.359,2.30)]
            self.shell("ear."+side,"ear."+side,[(s*x,-.077,z) for x,z in ear],
                       [(s*x,-.009,z) for x,z in ear])

    def scarf(self):
        # Una sola pieza cerrada. En el centro los pliegues se abren en V.
        # La cara interior salva las esquinas del cuello y baja por delante
        # del pecho. La vuelta trasera queda sobre la caja del torso.
        rows = [[] for _ in range(9)]
        for i in range(-9,10):
            t = i/9
            v = 1-abs(t)
            fray = self.rng.uniform(-.008,.006) if v else 0
            if i in (-5,-2,0,4):
                fray -= .018
            hem = 1.383-.229*v+fray
            for row,(w,d,z) in zip(rows,[
                (.12,.109,1.416-.012*v),(.152,.139,1.428-.045*v),
                (.159,.160,1.407-.078*v+.003*math.sin(t*5)),(.153,.154,1.402-.089*v),
                (.162,.176,1.398-.116*v),(.159,.164,1.392-.127*v+.007*math.sin(t*3)),
                (.146,.157,hem),(.143,.145,hem+.003),(.135,.141,1.386-.012*v)]):
                row.append((t*w,-d-.013*v,z+.003*t))
        for x,y in [(1,0),(1,.77),(.72,1),(0,1),(-.72,1),(-1,.77),(-1,0)]:
            for row,(w,d,z) in zip(rows,[
                (.121,.117,1.413),(.152,.14,1.428),(.159,.146,1.407),
                (.153,.143,1.402),(.162,.153,1.398),(.159,.149,1.392),
                (.146,.144,1.375),(.143,.137,1.374),(.135,.126,1.376)]):
                row.append((x*w,y*d,z+.001*x))
        n = self.scarf_count = len(rows[0])
        def at(j,i):
            return (j%len(rows))*n+i%n
        quads = [(at(j,i),at(j,i+1),at(j+1,i+1),at(j+1,i))
                 for j in range(len(rows)) for i in range(n)]
        self.solid("folds","chest",[p for row in rows for p in row],quads)
        # La vuelta superior acompaña al cuello y la inferior descansa en el pecho.
        for v in self.bm.verts:
            if v.co.z > 1.398 and any(f[self.part] == len(self.parts)-1 for f in v.link_faces):
                weight = min(.34, (v.co.z-1.398)*13)
                v[self.dl][self.groups.index("neck")] = weight
                v[self.dl][self.groups.index("chest")] = 1-weight

    def mesh(self):
        me = bpy.data.meshes.new("zorro")
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        return me



def build_geometry(rng):
    b = Builder(rng)
    b.head()
    b.scarf()
    b.box("neck",(-.095,.095),(-.075,.075),(1.34,1.595),"neck",1,.002,None,.003)
    b.box("torso",(-.191,.191),(-.12,.12),(.742,1.365),
          lambda p: "hips" if p.z < .91 else "spine" if p.z < 1.11 else "chest",
          2,.004,(-.048,.033),.006)
    for s, side in ((1,"L"),(-1,"R")):
        for part, center, w, depth, z in [
                ("upperarm", ARM_X, .064,.071,(1.014,1.365)),
                ("forearm", ARM_X, .063,.069,(.73,1.048)),
                ("thigh", LEG_X,.071,.074,(.382,.816)),
                ("shin", LEG_X,.069,.076,(0,.425))]:
            name = part+"."+side
            x = s*center
            b.box(name,(x-w,x+w),(-depth,depth),z,name,1,.0026,None,.003)
        # Pivotes de cartón ocultos en los encuentros, visibles al flexionar.
        for joint, x, z, w, parent in [
                ("shoulder", s*.201, 1.313, .037, "chest"),
                ("knee", s*LEG_X, LEG_LEN, .049, "thigh."+side)]:
            b.box(joint+"."+side,(x-w,x+w),(-w,w),(z-w,z+w),parent,0,.001,None,0)
    for v in b.bm.verts:
        # Chaflán interior del hombro para dejar paso al brazo al girar.
        if v.co.z > 1.30 and abs(v.co.x)<ARM_X and any(
                b.parts[f[b.part]].startswith("upperarm.") for f in v.link_faces):
            v.co.x += math.copysign(.014,v.co.x)
        if v.co.z < .018:
            v.co.z = 0
        if 1.35 < v.co.z < 1.38 and any(
                b.parts[f[b.part]] == "torso" for f in v.link_faces):
            v.co.z = 1.372
        if v.co.z < .44 and abs(v.co.y) > .05 and any(
                b.parts[f[b.part]].startswith("shin.") for f in v.link_faces):
            v.co.y = math.copysign(.076,v.co.y)
    return b



# Atlas en píxeles, origen inferior izquierdo. Una isla continua por cara
# de caja, con dobleces, suciedad de contacto y costuras en los puños.
TILES = {"torso":(8,8,242,384), "neck":(260,8,380,169),
         "thigh":(397,8,489,282),"shin":(505,8,597,276),
         "upperarm":(613,8,704,230),"forearm":(721,8,812,219)}
CLOTH = (830,8,1016,260)
RUST = (260,306,1016,594)
PAPER = (10,404,239,594)


def assign_uvs(b, me, rng):
    uv = me.uv_layers.new(name="UVMap")
    parts = me.attributes["part"].data
    bounds = {}
    for p in me.polygons:
        name = b.parts[parts[p.index].value]
        bounds.setdefault(name,[]).extend(tuple(me.vertices[i].co) for i in p.vertices)
    scarf_start = next(p.index for p in me.polygons if b.parts[parts[p.index].value]=="folds")
    for p in me.polygons:
        name = b.parts[parts[p.index].value]
        part = name.split(".")[0]
        points = [me.vertices[i].co for i in p.vertices]
        n = p.normal
        ax = max(range(3),key=lambda i:abs(n[i]))
        u,v = [(1,2),(0,2),(0,1)][ax]
        box = np.array(bounds[name])
        lo, hi = box.min(0), box.max(0)
        def project(c):
            if name == "mask" and all(pt.y < 0 for pt in points):
                return 337+c.x*680, 620+(c.z-1.485)*730
            if name == "nose":
                return 318+c.x*470, 221+(c.z-1.6)*470
            if part == "ear" and n.y < -.8:
                return 695+(abs(c.x)-.048)*900, 618+(c.z-1.834)*840
            if part in TILES and ax != 2:
                area = TILES[part]
            elif name == "folds":
                area = CLOTH
            elif name == "mask" and (p.center.z > 1.738 or n.y > .8):
                area = RUST
            else:
                area = PAPER
            x0,y0,x1,y1 = area
            a = (c[u]-lo[u])/(hi[u]-lo[u])
            h = (c[v]-lo[v])/(hi[v]-lo[v])
            if name.endswith(".R"):
                a = 1-a
            if name == "folds":
                # Sombra pintada entre las dos vueltas del pañuelo.
                band = (p.index-scarf_start)//b.scarf_count
                if band == 5:
                    return x0+a*(x1-x0), 147+105*h
                return x0+a*(x1-x0), 12+min(band,4)*26+h*21
            return x0+a*(x1-x0), y0+h*(y1-y0)
        for li,c in zip(p.loop_indices,points):
            x,y = project(c)
            uv.data[li].uv = (x/TEX,y/TEX)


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
    base = np.array([0.737, 0.673, 0.58])
    lum = 0.80 + 0.28 * n + rng.normal(0, 0.025, (N, N))
    img = base[None, None, :] * lum[..., None]

    # pliegues de papel doblado
    for _ in range(340):
        x0, y0 = rng.uniform(0, N, 2)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(20, 165)
        x1, y1 = x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln
        lo_x, hi_x = int(max(0, min(x0, x1) - 6)), int(min(N, max(x0, x1) + 6))
        lo_y, hi_y = int(max(0, min(y0, y1) - 6)), int(min(N, max(y0, y1) + 6))
        if hi_x <= lo_x or hi_y <= lo_y:
            continue
        d = _seg_dist(xx[lo_y:hi_y, lo_x:hi_x], yy[lo_y:hi_y, lo_x:hi_x], x0, y0, x1, y1)
        dark = np.exp(-(d / 0.9) ** 2) * rng.uniform(0.07, 0.20)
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


    # Aristas rotas de papel abollado: distancias a dos semillas vecinas
    # en una retícula irregular, con sombra y luz a cada lado de la arruga.
    grain = _noise(rng,N,296)-.5
    warp = _noise(rng,N,84)-.5
    for count in (24,49):
        x = (xx+4*warp+grain)*count/N
        y = (yy+3*grain+2*warp)*count/N
        gx,gy = x.astype(int)+1,y.astype(int)+1
        dx,dy = rng.uniform(.05,.95,(2,count+3,count+3))
        near = far = np.full_like(x,100.)
        for i in (-1,0,1):
            for j in (-1,0,1):
                d = np.hypot(x-gx+1-i-dx[gy+j,gx+i],y-gy+1-j-dy[gy+j,gx+i])
                far = np.minimum(far,np.maximum(near,d))
                near = np.minimum(d,near)
        crease = (far-near)*N/count
        img *= (1+(.68+warp)*(.14*np.exp(-((crease-2)/1.34)**2)
                                -.39*np.exp(-(crease/1.16)**2)))[...,None]
    img *= (1-.40*np.clip((grain+.76*warp-.315)*3,0,1))[...,None]
    ink = np.array([.072,.056,.044])
    rust = np.array([.958,.696,.486])
    for part,(x0,y0,x1,y1) in TILES.items():
        sl = np.s_[y0-6:y1+6,x0-6:x1+6]
        u,v = xx[sl]-x0,yy[sl]-y0
        w,h = x1-x0,y1-y0
        edge = np.minimum.reduce([u,w-u,v,h-v])+2*grain[sl]+3*warp[sl]
        aged = 1-.42*np.exp(-abs(edge)/5)+.13*np.exp(-((edge-4)/1.6)**2)
        aged -= .14*np.exp(-np.abs(u-w*.51+warp[sl]*2)/1.15)
        if part in ("forearm","shin"):
            seam = v-(.41 if part=="forearm" else .30)*h+1.6*warp[sl]
            aged *= 1-.49*np.exp(-abs(seam)/1.95)+.17*np.exp(-((seam-2)/1.7)**2)
            aged *= 1-.30*(seam<0)*np.exp(-abs(u-w*.5)/2)
        if part == "neck":
            aged *= .81
        if part == "torso":
            aged *= 1-.29*np.exp(-abs(v-h)/58)
            aged -= .22*np.clip((21-v+warp[sl]*38+grain[sl]*11)/8,0,1)
        img[sl] *= aged[...,None]
    img[180:280,260:380] *= [.125,.112,.103]
    img[300:601,252:] *= rust
    cloth = np.s_[:275,822:]
    for j, shade in enumerate([.81,1,.84,.96,.85]):
        img[9+j*26:35+j*26,822:] *= shade
    img[cloth] *= [.863,.49,.328]
    img[cloth] *= (1+.057*np.sin(yy[cloth]*1.96+warp[cloth]*2)+.045*np.cos(xx[cloth]*2)
                   -.28*np.exp(-abs(yy[cloth]-9)/16))[...,None]

    # Pintura de la máscara. Las coordenadas son las de la geometría en XZ.
    sl = np.s_[606:,:680]
    x = (xx[sl]-337)/680
    a = abs(x)
    z = (yy[sl]-620)/730+1.485
    wob = warp[sl]*.002+grain[sl]*.0012
    def paint(mask, color, strength=1.):
        m = np.clip(mask,0,1)[...,None]*strength
        img[sl] = img[sl]*(1-m)+color*m

    def line(points,width,mirror=True):
        d = np.full_like(x,1.)
        for p,q in zip(points,points[1:]):
            d = np.minimum(d,_seg_dist(a if mirror else x,z,*p,*q))
        return np.clip(.5+(width-d+wob)*730,0,1)

    seam = 1.616+(a-.043)*.442
    seam = np.minimum(seam,1.764-(a-.378)*.21)
    cream = z < seam+wob
    img[sl] *= np.where(cream[...,None],[1.145,1.155,1.153],rust)
    img[sl] *= (1-.20*np.exp(-abs(z-seam)/.005)+.13*np.exp(-((z-seam+.004)/.002)**2))[...,None]
    edge = np.minimum.reduce([abs(z-2.012+.06*a),abs(z-1.505-.314*a),abs(a-.377)+np.maximum(1.765-z,0)])
    img[sl] *= (1-.24*np.exp(-edge/.012))[...,None]
    paint(line([(0,2.012),(0,1.731)],.0015),ink,.4)
    paint(line([(.043,1.616),(.083,1.729),(.093,1.744)],.0017),ink,.54)
    paint(line([(.085,2.006),(.377,1.889)],.003),ink,.8)
    # Ojo almendrado, tinta cargada en el párpado superior y pupila vertical.
    t = (a-.079)/.193
    ridge = np.clip(4*t*(1-t),0,1)
    center = 1.727+.072*t
    top = center+.042*ridge**1.23
    bottom = center-.027*ridge
    d = np.minimum.reduce([top-z,z-bottom,t*.20,(1-t)*.20])+wob
    paint(np.exp(-np.maximum(0,-d)/.011),ink,.51)
    paint((d>-.0045),ink,.98)
    ivory = np.array([.884,.812,.681])
    paint(d>.001,ivory*(.99-.42*np.exp(-np.maximum(top-z,0)/.018)+grain[sl]*.085)[...,None])
    iris = np.hypot((a-.151+.10*(z-1.763))/.020,(z-1.763)/.036)
    paint((iris<1+wob*15)*(d>-.002),ink)
    paint(np.hypot(a-.145,z-1.776)<.0034,[.63,.53,.395],.65)
    paint(line([(0,1.598),(0,1.537)],.0028),ink)
    for sign, lift in ((-1,0),(1,.011)):
        path = [(0,1.545),(.024,1.535),(.060,1.537),(.095,1.552+lift),
                (.129,1.582+lift),(.145,1.606+lift)]
        paint(line(path,.0036)*(x*sign>=0),ink)
        paint(line([(.142,1.604+lift),(.151,1.608+lift)],.0028)*(x*sign>=0),ink)

    sl = np.s_[606:,680:]
    x = (xx[sl]-695)/900+.048
    z = (yy[sl]-618)/840+1.834
    corners = [(.144,1.998),(.314,1.934),(.314,2.188)]
    inside = _point_in_tri(x,z,*corners)
    dist = np.minimum.reduce([_seg_dist(x,z,*p,*q) for p,q in zip(corners,corners[1:]+corners[:1])])
    img[sl] *= np.where(inside[...,None],[.365,.337,.314],[1.038,.94,.831])
    paint(dist<.003,ink,.88)
    img[sl] *= (1-.25*np.exp(-abs(z-2.046+.41*x)/.017))[...,None]
    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((N, N, 1))], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_zorro", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_zorro")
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
    arm = bpy.data.armatures.new("zorro_rig")
    ob = bpy.data.objects.new("zorro_rig", arm)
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



def plant(P, side, forward, height, lift, lean):
    """Dos eslabones. Compensa la esquina inferior de la caja al girar la tibia."""
    drop = height-lift
    for _ in range(9):
        phi = math.atan2(forward,drop)
        half = math.acos(min(1,math.hypot(forward,drop)/(2*LEG_LEN)))
        drop = height-lift-.076*abs(math.sin(phi-half))
    P.rot("thigh."+side,x=-phi-half-lean)
    P.rot("shin."+side,x=2*half)


def pose_idle(P,f,n):
    phase = math.tau*f/n
    breath,scan = math.sin(phase),math.sin(phase+.24)
    h = .775+.006*breath
    lean = D(2+breath)
    P.loc("hips",x=.009*scan,z=h-.79)
    P.rot("hips",x=lean)
    P.rot("chest",x=D(1),y=D(-1.2*scan))
    P.rot("neck",x=-lean,z=D(4*scan))
    P.rot("head",x=D(-1+1.8*breath),y=D(3*scan),z=D(11*scan+2*math.sin(phase*2)))
    for s,side in ((1,"L"),(-1,"R")):
        plant(P,side,s*.054,h,0,lean)
        P.rot("upperarm."+side,x=D(1+s*4+1.7*breath),y=-s*D(3))
        P.rot("forearm."+side,x=D(-8+2*breath))
        P.rot("ear."+side,x=D(-2+2*breath),y=s*D(2*math.sin(phase+s)))


def stride(P,f,n,running):
    # En apoyo, el pie retrocede exactamente a la velocidad de autor.
    # En vuelo, interpolación cúbica con velocidad continua en ambos extremos.
    p = f/n
    v,duty = (5.,.28) if running else (1.4,.50)
    travel = v*n/FPS
    amplitude = travel*duty/2
    bounce = math.sin(math.tau*p)**2
    h = (.635+.097*bounce) if running else (.746-.056*bounce)
    lean = D(16+2*bounce if running else 5)
    swing = math.cos(math.tau*p)
    P.loc("hips",z=h-.79,x=(.012 if running else .021)*swing)
    P.rot("hips",x=lean)
    P.rot("spine",z=D(4*swing))
    P.rot("chest",x=D(2),z=D(3*swing))
    P.rot("neck",x=-lean*.63,z=D(-3*swing))
    P.rot("head",x=-lean*.37+D(1.5*bounce),y=D(2*swing),z=D(-4*swing))
    for s,side in ((1,"L"),(-1,"R")):
        q = (p+duty/2+(0 if s==1 else .5))%1
        if q < duty:
            y,lift = amplitude-travel*q,0
        else:
            t = (q-duty)/(1-duty)
            arc = math.sin(math.pi*t)
            y = -amplitude+travel*(t*t*(3-2*t)-(1-duty)*t)
            lift = arc**2*(.30*(1+.40*math.cos(math.pi*t)) if running else .115)
        plant(P,side,y,h,lift,lean)
        beat = math.sin(math.tau*p)*s
        arm = (1-45*beat) if running else (-3-23*beat)
        P.rot("upperarm."+side,x=D(arm)-lean,y=-s*D(6 if running else 3))
        P.rot("forearm."+side,x=D(-47-13*beat if running else -11-5*beat))
        P.rot("ear."+side,x=D(-9+4*bounce if running else -2+1*bounce))


def pose_attack(P,f,n):
    # Anticipación abierta, barrido rápido hacia dentro y frenada de la mano vacía.
    # f, altura, avance de cadera, inclinación, torsión, brazo D, apertura, barrido, codo, brazo I
    poses = [(0,.775,0,2,0,-3,3,0,-8,5),
             (7,.674,-.063,10,-23,26,36,0,-64,-31),
             (11,.657,-.038,14,-18,-40,57,-26,-48,-37),
             (15,.691,.134,22,22,-81,6,-12,-9,44),
             (18,.669,.096,19,26,-56,9,-4,-16,38),
             (24,.775,0,2,0,-3,3,0,-8,5)]
    for a,b in zip(poses,poses[1:]):
        if a[0] <= f <= b[0]:
            t = (f-a[0])/(b[0]-a[0])
            t = t*t*(3-2*t)
            h,reach,tilt,twist,arm,spread,yaw,elbow,left = [v+(w-v)*t for v,w in zip(a[1:],b[1:])]
            break
    lean = D(tilt)
    P.loc("hips",y=-reach,z=h-.79)
    P.rot("hips",x=lean)
    P.rot("spine",z=D(twist*.48))
    P.rot("chest",z=D(twist*.52))
    P.rot("neck",x=-lean*.6,z=-D(twist*.55))
    P.rot("head",x=-lean*.38,y=D(-twist*.15),z=-D(twist*.45))
    P.rot("upperarm.R",x=D(arm)-lean,y=D(spread),z=D(yaw))
    P.rot("forearm.R",x=D(elbow))
    P.rot("upperarm.L",x=D(left)-lean,y=-D(7))
    P.rot("forearm.L",x=D(-12-abs(twist)*.72))
    for s,side in ((1,"L"),(-1,"R")):
        plant(P,side,s*.054-reach,h,0,lean)
        P.rot("ear."+side,x=-lean*.42)


def pose_stun(P,f,n):
    # Descanso de rodillas. Espinillas horizontales, manos sueltas a los lados.
    breath = math.sin(math.tau*f/n)
    a = D(61-1.9*breath)
    lean = D(24-2*breath)
    h = .076+LEG_LEN*math.cos(a)
    P.loc("hips",y=LEG_LEN*math.sin(a)-.19,z=h-.79)
    P.rot("hips",x=lean)
    P.rot("spine",x=D(3-breath))
    P.rot("chest",x=D(3-breath))
    P.rot("neck",x=D(5))
    P.rot("head",x=D(8-2*breath),y=D(-4),z=D(-5))
    for s,side in ((1,"L"),(-1,"R")):
        P.rot("thigh."+side,x=-a-lean)
        P.rot("shin."+side,x=a+math.pi/2)
        P.rot("upperarm."+side,x=D(-34+s*3+2*breath),y=-s*D(5))
        P.rot("forearm."+side,x=D(-13+breath))
        P.rot("ear."+side,y=s*D(6-breath),x=D(-7))


def iter_fcurves(act):
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield from cb.fcurves


def build_actions(rig):
    P = Poser(rig)
    rig.animation_data_create()
    clips = [
        ("idle",90,lambda f,n:pose_idle(P,f,n)),
        ("walk",30,lambda f,n:stride(P,f,n,False)),
        ("run",16,lambda f,n:stride(P,f,n,True)),
        ("attack",24,lambda f,n:pose_attack(P,f,n)),
        ("stun",96,lambda f,n:pose_stun(P,f,n)),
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
    ob = bpy.data.objects.new("zorro", me)
    sc.collection.objects.link(ob)
    for g in BONES:
        ob.vertex_groups.new(name=g)
    me.materials.append(make_material(make_texture(seed)))

    rig = build_rig()
    ob.parent = rig
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    acts = build_actions(rig)
    sc.frame_start, sc.frame_end = 0, 96
    sc.frame_set(0)
    bpy.context.preferences.filepaths.save_version = 0

    os.makedirs(os.path.dirname(opt["blend"]), exist_ok=True)
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    os.makedirs(os.path.dirname(opt["glb"]), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=opt["glb"], export_format="GLB",
        export_animation_mode="ACTIONS", export_frame_range=False, export_force_sampling=True,
        export_optimize_animation_size=True, export_image_format="JPEG", export_image_quality=72,
        export_optimize_animation_keep_anim_armature=False,
        export_meshopt_compression_enable=False, export_draco_mesh_compression_enable=False)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print("@@BUILD@@", dict(tris=tris, verts=len(me.vertices), bones=len(rig.data.bones),
                            actions=[(a.name, a.frame_range[:]) for a in acts],
                            dims=tuple(round(d, 3) for d in ob.dimensions), blend=opt["blend"]))


if __name__ == "__main__":
    main()
