"""Perro aliado de cartón. Blender 5.3, fábrica limpia, sin dependencias externas.
blender -b -t 4 --factory-startup --python-exit-code 1 -P build_perro.py
Opciones tras --: --seed 13 --blend ruta/perro.blend --glb ruta/perro.glb
Metros, origen entre los pies, frente -Y (+Z en glTF). El fotograma cero es la
primera muestra de cada acción. En attack el impacto está en 15 (0,50 s).
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

FPS, TEX = 30, 1024
LEG = .435
LX, AX = .096, .254
SIDE = ((1, "L"), (-1, "R"))
BONES = {
    "root": ((0, 0, 0), (0, 0, .25), None),
    "hips": ((0, 0, .87), (0, 0, 1.04), "root"),
    "spine": ((0, 0, 1.04), (0, 0, 1.24), "hips"),
    "chest": ((0, 0, 1.24), (0, 0, 1.435), "spine"),
    "neck": ((0, 0, 1.435), (0, 0, 1.635), "chest"),
    "head": ((0, 0, 1.635), (0, 0, 2.16), "neck"),
}
for sign, side in SIDE:
    # Conservar incluso los dos anclajes sin peso del esqueleto del gato.
    BONES["ear." + side] = ((sign*.295, 0, 2.13), (sign*.46, -.04, 1.47), "head")
    BONES["whisker." + side] = ((sign*.293, 0, 1.81), (sign*.44, 0, 1.81), "head")
    BONES["upperarm." + side] = ((sign*AX, 0, 1.394), (sign*AX, 0, 1.01), "chest")
    BONES["forearm." + side] = ((sign*AX, 0, 1.01), (sign*AX, 0, .83), "upperarm." + side)
    BONES["thigh." + side] = ((sign*LX, 0, .87), (sign*LX, 0, LEG), "hips")
    BONES["shin." + side] = ((sign*LX, 0, LEG), (sign*LX, 0, .03), "thigh." + side)


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    game = os.path.abspath(os.path.join(here, "..", ".."))
    opt = {"blend": os.path.join(here, "perro.blend"),
           "glb": os.path.join(game, "public", "models", "perro.glb"), "seed": "13"}
    for i in range(0, len(a) - 1, 2):
        opt[a[i].lstrip("-")] = a[i + 1]
    return opt


# El atlas se especifica en píxeles desde abajo a la izquierda, con sangrado.
PANELS = {
    "head": (12, 490, 510, 1010),
    "muzzle": (545, 713, 1007, 1008),
    "torso": (526, 350, 724, 687),
    "ear.L": (745, 350, 869, 687),
    "ear.R": (888, 350, 1010, 687),
    "nose": (710, 12, 863, 106),
    "brass": (882, 12, 1011, 141),
    "band": (711, 170, 1012, 233),
    "link": (711, 294, 1012, 326),
}
for i, piece in enumerate(("upperarm", "forearm", "thigh", "shin")):
    for j, side in enumerate(("L", "R")):
        x = 11 + (2*i+j)*84
        PANELS[piece+"."+side] = (x, 10, x+68, (198, 104, 214, 218)[i])


class Builder:
    """Piezas cerradas por secciones. Los pliegues y las UV continúan entre caras."""
    def __init__(self, rng):
        self.bm = bmesh.new()
        self.rng = rng
        self.dl = self.bm.verts.layers.deform.verify()
        self.uv = self.bm.loops.layers.uv.verify()

    def solid(self, name, bone, rings, close=False, paint=None):
        bm = self.bm
        rows = []
        for row in rings:
            vs = []
            for co in row:
                v = bm.verts.new(co)
                group = bone(v.co) if callable(bone) else bone
                v[self.dl][list(BONES).index(group)] = 1
                vs.append(v)
            rows.append(vs)
        faces = []
        if not close:
            faces += [bm.faces.new(rows[0][::-1]), bm.faces.new(rows[-1])]
        for a, b in zip(rows, rows[1:] + (rows[:1] if close else [])):
            for j in range(len(a)):
                faces.append(bm.faces.new((a[j-1], a[j], b[j], b[j-1])))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        bm.normal_update()
        coords = np.array([tuple(v.co) for row in rows for v in row])
        lo, hi = coords.min(0), coords.max(0)
        offsets = {(i, s): (self.rng.uniform(8, 430), self.rng.uniform(232, 259))
                   for i in range(3) for s in (-1, 1)}
        for face in faces:
            n = face.normal
            axis = max(range(3), key=lambda i: abs(n[i]))
            a, b = [(1, 2), (0, 2), (0, 1)][axis]
            ox, oy = offsets[axis, 1 if n[axis] > 0 else -1]
            key = paint or (name if n.y < -.68 and name in PANELS else None)
            for loop in face.loops:
                c = loop.vert.co
                if key:
                    x0, y0, x1, y1 = PANELS[key]
                    if key in ("band", "link"):
                        # Proyección cilíndrica continua, costura en la espalda.
                        t = math.atan2(c.x, -c.y)
                        if t > 2.9 and face.calc_center_median().x < 0:
                            t -= math.tau
                        u, v = .5+t/math.tau, (c.z-lo[2])/(hi[2]-lo[2])
                    else:
                        u, v = (c.x-lo[0])/(hi[0]-lo[0]), (c.z-lo[2])/(hi[2]-lo[2])
                    x, y = x0 + (x1-x0)*u, y0 + (y1-y0)*v
                else:
                    scale = min(395, 199/(hi[b]-lo[b]))
                    x, y = min(ox, 490-(hi[a]-lo[a])*scale) + (c[a]-lo[a])*scale, oy + (c[b]-lo[b])*scale
                loop[self.uv].uv = (x/TEX, y/TEX)

    def carton(self, name, bone, levels, noise=.003, bevel=0):
        """Secciones (altura, centro x, centro y, semiancho, semifondo)."""
        rings = []
        for z, x, y, w, d in levels:
            pts = [(-w, -d), (w, -d), (w, d), (-w, d)]
            if bevel:
                h = bevel
                pts = [(-w+h,-d), (w-h,-d), (w,-d+h), (w,d-h),
                       (w-h,d), (-w+h,d), (-w,d-h), (-w,-d+h)]
            def j():
                return self.rng.uniform(-noise, noise)
            rings.append([(x+u+j(), y+v+(j() if z and not name.startswith("shin") else 0), z+j() if 0 < z < 2.2 and z != 1.436 else z)
                          for u, v in pts])
        self.solid(name, bone, rings)

    def plate(self, name, bone, shape, layers, paint):
        # Perfil extruido en Y, con cantos en bisel.
        zc = sum(z for x, z in shape)/len(shape)
        rings = [[(x*r, y, zc+(z-zc)*r) for x, z in shape] for y, r in layers]
        self.solid(name, bone, rings, paint=paint)

    def collar(self):
        def oval(rx, ry, z, count=16):
            return [(rx*math.sin(math.tau*i/count), -ry*math.cos(math.tau*i/count), z)
                    for i in range(count)]
        self.solid("collar", "chest", [oval(*p) for p in [
            (.17,.146,1.4361), (.174,.15,1.445), (.174,.15,1.512),
            (.17,.146,1.522), (.135,.122,1.522), (.135,.122,1.4361)]], True, "band")
        # Chapa biselada y pasador en la cara anterior de la correa.
        def circle(z, radius, count):
            return [(radius*math.cos(math.tau*i/count), z+radius*math.sin(math.tau*i/count))
                    for i in range(count)]
        self.plate("tag", "chest", circle(1.338,.058,20),
                   [(-.132,.93),(-.14,1),(-.151,1),(-.155,.92)], "brass")
        self.plate("pin", "chest", circle(1.468,.019,10),
                   [(-.147,1),(-.163,1),(-.169,.71)], "brass")
        # Argolla en el plano YZ que abraza el canto de la medalla.
        rings = []
        for i in range(12):
            t = math.tau*i/12
            rings.append([(.006*math.cos(a), -.15+(.019+.006*math.sin(a))*math.cos(t),
                           1.42+(.049+.006*math.sin(a))*math.sin(t))
                          for a in (0, math.pi/2, math.pi, -math.pi/2)])
        self.solid("loop", "chest", rings, True, "link")

    def mesh(self):
        me = bpy.data.meshes.new("perro")
        self.bm.normal_update()
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        return me


def build_geometry(rng):
    b = Builder(rng)
    b.carton("head", "head", [
        (1.653,0,0,.282,.139), (1.665,0,0,.295,.152), (1.84,.002,0,.299,.154),
        (2.024,-.002,0,.297,.149), (2.19,0,0,.298,.152), (2.2,0,0,.288,.142)],
        .0027,.011)
    b.carton("muzzle", "head", [
        (1.602,0,-.23,.213,.095), (1.612,0,-.23,.226,.107), (1.734,.001,-.23,.226,.109),
        (1.855,0,-.23,.226,.106), (1.866,0,-.23,.216,.097)], .002,.011)
    b.plate("nose", "head", [(-.088,1.834),(-.076,1.854),(.078,1.854),(.09,1.837),
        (.082,1.779),(.058,1.761),(.021,1.752),(-.017,1.752),(-.061,1.763),(-.085,1.783)],
        [(-.329,.95),(-.37,1),(-.383,.84)], "nose")
    for s, side in SIDE:
        ear = "ear."+side
        # La raíz se pierde dentro del pliegue superior. El extremo queda libre.
        b.carton(ear, ear, [(z,s*x,y,w,d) for z,x,y,w,d in [
            (1.455,.464,-.063,.053,.028), (1.472,.464,-.065,.087,.038),
            (1.54,.466,-.063,.114,.044), (1.633,.462,-.052,.11,.049),
            (1.84,.424,-.018,.092,.049), (2.039,.38,.01,.065,.044),
            (2.12,.34,.009,.061,.043), (2.163,.298,0,.032,.036)]], .004)
    b.carton("neck","neck", [(z,0,0,.077,.062) for z in (1.411,1.539,1.68)])
    b.carton("torso", lambda c: "hips" if c.z < 1.04 else "spine" if c.z < 1.24 else "chest",
             [(z,0,0,w,d) for z,w,d in [
                 (.812,.178,.104),(.827,.185,.112),(.986,.184,.109),(1.135,.18,.109),
                 (1.29,.173,.112),(1.423,.173,.111),(1.436,.164,.103)]], .004,.009)
    b.collar()
    b.carton('shoulders','chest', [(z,0,0,.241,.044) for z in (1.348,1.412)], .001)
    for s, side in SIDE:
        for part, x, d, levels in [
            ("upperarm", AX,.071, [(1.003,.07),(1.142,.068),(1.287,.069),(1.421,.067)]),
            ("forearm", AX,.07, [(.827,.071),(.914,.073),(1.014,.07)]),
            ("thigh", LX,.069, [(.425,.07),(.57,.068),(.744,.071),(.905,.072)]),
            ("shin", LX,.07, [(0,.073),(.117,.072),(.239,.069),(.344,.069),(.444,.068)])]:
            name = part+"."+side
            b.carton(name,name,[(z,s*x,0,w,d) for z,w in levels],.003)
    return b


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

    # papel/cartón arrugado: fBm suave + grano (misma paleta que el conejo)
    n = sum(_noise(rng, N, c) * w for c, w in ((4, 0.5), (12, 0.3), (40, 0.15), (128, 0.08)))
    n = (n - n.min()) / (n.max() - n.min())
    base = np.array([0.735, 0.66, 0.558])
    lum = 0.80 + 0.28 * n + rng.normal(0, 0.025, (N, N))
    img = base[None, None, :] * lum[..., None]

    # pliegues de papel doblado
    for _ in range(358):
        x0, y0 = rng.uniform(0, N, 2)
        ang = rng.uniform(0, math.pi)
        ln = rng.uniform(8, 84)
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

    ink = np.array([0.030, 0.026, 0.022])

    # Fracturas ramificadas, una luz fina en el borde de cada doblez y motas.
    fine = _noise(rng, N, 218)
    cloud = _noise(rng, N, 38)
    wob = _noise(rng, N, 77)-.5
    fold = _noise(rng, N, 26)+.45*cloud+.14*fine
    r = (fold-.74)*55
    relief = .18*np.exp(-((r-1.8)/1.41)**2)-.22*np.exp(-(r/1.12)**2)
    img *= (1+relief*(.35+cloud)+.095*wob+.08*(fine-.5)
            -.215*np.clip((.195-fine-.25*wob)*6,0,1))[...,None]
    paper = img.copy()
    for key, (x0, y0, x1, y1) in PANELS.items():
        sl = np.s_[y0-6:y1+6, x0-6:x1+6]
        x = (xx[sl]-x0)/(x1-x0)
        y = (yy[sl]-y0)/(y1-y0)
        w = wob[sl]
        grain = fine[sl]
        edge = np.minimum.reduce([x,1-x,y*(y1-y0)/(x1-x0),(1-y)*(y1-y0)/(x1-x0)])
        def paint(mask, color=ink, strength=1):
            m = np.clip(mask,0,1)[...,None]*strength
            img[sl] = img[sl]*(1-m)+np.array(color)*m

        def line(points, radius, color=ink, alpha=1):
            d = np.full(x.shape,10.)
            for a,b in zip(points,points[1:]):
                d = np.minimum(d, _seg_dist(x,y,*a,*b))
            paint((radius-d+w*.003)*(x1-x0)+.5,color,alpha)

        if key == "head":
            # Mancha a +X, a la derecha al mirar al perro de frente.
            patch = np.hypot((x-.762+.032*(y-.6))/.238,(y-.637)/.305)+.073*w+.025*(grain-.5)
            img[sl] *= 1-np.clip((1-patch)*70,0,1)[...,None]*np.array([.37,.405,.435])
            paint((.012-abs(patch-1))*85,ink,.57)
            for s,cx,cy in [(-1,.274,.607),(1,.731,.605)]:
                dist = np.hypot(x-cx,(y-cy)*.97)+w*.003
                paint((.119-dist)*500+.5,(.94,.896,.818),.82)
                paint((.007-abs(dist-.119))*500+.5,ink,.98)
                px, py = cx-.012*s, cy-.019
                paint((.063-np.hypot(x-px,(y-py)*.97)+.001*w)*500+.5,ink,.99)
                paint((.008-np.hypot(x-px-.029,y-py-.031))*500+.5,(1,.95,.82),.79)
                # Cejas cortas arqueadas con punta fina.
                t = (x-cx)*s/.107
                arc = .849-.038*t*t-.019*t + (.008 if s<0 else -.006)
                paint(np.clip((.011-.005*t*t-abs(y-arc)+.005*w)*490+.5,0,1)*
                      np.clip((1-abs(t))*32,0,1),ink,.95)
            paint(np.exp(-np.maximum(y-.38,0)*25)*np.clip((.43-abs(x-.5))*24,0,1),
                  (.17,.115,.078),.49)
        elif key == "muzzle":
            points = [(.5+.125*t,.223+.075*t*t+.006*t) for t in np.linspace(-1,1,19)]
            line(points,.013,ink,.96)
            paint(np.exp(-np.maximum(np.hypot((x-.5)/.213,(y-.835)/.199)-.94,0)*6),
                  (.19,.12,.08),.54)
        elif key.startswith("ear"):
            img[sl] *= [.88,.845,.811]
            paint(np.exp(-np.maximum(y,0)*8),(.24,.167,.114),.55)
            paint(np.exp(-abs(x-(.54+.08*w))*39),(.26,.175,.11),.21)
        elif key == "torso":
            paint(np.exp(-abs(y-1)*12),(.18,.127,.083),.58)
            paint(np.exp(-np.hypot((x-.5)*7,(y-.82)*12)**2),(.17,.12,.08),.66)
        elif key in ("band", "link", "rim"):
            base = [.306,.389,.428] if key=="band" else [.41,.319,.221]
            img[sl] = base*(paper[sl]/[.655,.59,.52])**1.25
            border = np.minimum(y,1-y)
            wear = np.clip((.195-grain+.14*w+.38*np.exp(-abs(border)*14))*6,0,1)
            paint(wear,paper[sl]*[.96,.83,.67],.86)
            paint(np.exp(-abs(border-.066)*48),(.855,.761,.6),.67)
            if key=="band":
                paint((np.mod(x*65,1)<.56)*(np.abs(border-.138)<.014),(.157,.139,.111),.63)
            continue
        elif key == "brass":
            radius = np.hypot(x-.5,y-.5)
            img[sl] = [.63,.556,.437]*(.64+.63*y+.11*w+.12*grain)[...,None]
            paint(np.exp(-abs(radius-.422)*90),(.237,.155,.079),.95)
            paint(np.exp(-abs(radius-.452)*85),(.99,.921,.731),.9)
            paint(np.exp(-abs(radius-.382)*110),(.91,.8,.63),.63)
            paint((.057-np.hypot(x-.5,y-.809))*180,(.132,.093,.057),.96)
            paint(np.clip((.21-grain+.21*w)*7,0,1),(.246,.179,.094),.62)
            continue
        elif key=="nose":
            img[sl] *= [.126,.126,.134]
            paint(np.exp(-abs(y-.875)*24)*np.clip(1-abs(x-.5)*2,0,1),(.85,.74,.65),.38)
            paint(np.exp(-abs(x-.52+w*.014)*80),(.006,.005,.004),.69)
            paint(np.clip((.17-grain+.18*w)*12,0,1),(.47,.367,.28),.55)
            continue
        else:
            line([(.478,0),(.492,.48),(.51,1)],.011,(.196,.15,.114),.66)
            if key.startswith("shin"):
                line([(0,.253),(.5,.262),(1,.252)],.008,(.176,.127,.085),.86)
                paint(np.exp(-abs(y)*16),(.22,.151,.092),.69)
        # Desgaste del canto y fibras expuestas.
        paint(np.exp(-np.maximum(0,edge+.024*w)*24)*(.53+.38*grain),(.241,.173,.109),.83)
        paint(np.exp(-abs(edge-.014+w*.012)*200)*grain,(.964,.84,.664),.88)
    img *= (1-.16*(rng.random((N,N))>.991))[...,None]
    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((N, N, 1))], axis=2).astype(np.float32)
    im = bpy.data.images.new("T_perro", N, N, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_perro")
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
    arm = bpy.data.armatures.new("perro_rig")
    ob = bpy.data.objects.new("perro_rig", arm)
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


def legs(P, side, lean, height, y, lift=0):
    """Cinemática inversa sagital. Apoyo en el canto inferior de la caja."""
    sole = 0
    for _ in range(14):
        h = height-lift-sole
        angle = math.atan2(y, h)
        half = math.acos(min(1, math.hypot(y,h)/(2*LEG)))
        sole = .07*abs(math.sin(angle+half))
    P.rot("thigh."+side, x=angle-half-lean)
    P.rot("shin."+side, x=2*half)


def pose_idle(P, f, n):
    t = math.tau*f/n
    breath = math.sin(t*2)
    h, lean = .869, D(2)
    P.loc("hips", z=h-2*LEG)
    P.rot("hips",x=lean)
    P.rot("spine",x=D(.8*breath))
    P.rot("chest",x=D(-.6+breath),z=D(2*math.sin(t)))
    P.rot("neck",x=D(-1-breath))
    P.rot("head",x=D(-.5+1.3*breath), y=D(3+4*math.sin(t)), z=D(11*math.sin(t)-3*math.sin(2*t)))
    for s,side in SIDE:
        legs(P,side,lean,h,0)
        P.rot("upperarm."+side,x=D(-3+s*2*math.sin(t)),y=-s*D(5))
        P.rot("forearm."+side,x=D(-4+1.8*breath))
        P.rot("ear."+side,x=D(2*math.sin(2*t-.8)+s*3*math.cos(t)),y=-s*D(2+1.6*math.sin(t-.5)))


def gait(P, f, n, running):
    # Desplazamiento del apoyo en metros/ciclo. La raíz queda inmóvil.
    stride = (5 if running else 1.4)*n/FPS
    stance = .3375 if running else .52
    t = math.tau*(f/n-stance/2)
    bounce = math.cos(2*t)
    h = .744-.052*bounce if running else .828+.038*bounce
    lean = D(14+2*bounce if running else 4)
    P.loc("hips", z=h-2*LEG)
    P.rot("hips",x=lean)
    P.rot("spine",x=D(2 if running else .8),z=D(3.2*math.sin(t)))
    P.rot("chest",x=D(2 if running else .5),z=D(3*math.sin(t)))
    P.rot("neck",x=-lean*.53)
    P.rot("head",x=-lean*.47+D(1.8*math.sin(2*t-.5)),y=D(3*math.cos(t)),
          z=D(-5*math.sin(t)))
    for s,side in SIDE:
        q = (f/n+(.5 if s<0 else 0))%1
        y = stride*(q-stance/2)
        lift = 0
        if q>stance:
            u = (q-stance)/(1-stance)
            y -= stride*u*u*(3-2*u)
            lift = (.336 if running else .12)*math.sin(math.pi*u)**1.5*(1.2-.69*u)
        legs(P,side,lean,h,y,lift)
        swing = -s*math.sin(t)
        P.rot("upperarm."+side,x=-lean+D((46 if running else 24)*swing+(9 if running else 2)),
              y=-s*D(9 if running else 5))
        P.rot("forearm."+side,x=D(-48+14*swing if running else -12+5*swing))
        P.rot("ear."+side,x=D((23 if running else 4)+(11 if running else 5)*math.sin(2*t-.95)
                               +s*3*math.sin(t)),y=-s*D(4+2*math.sin(2*t-.85)))


def pose_attack(P, f, n):
    # f, altura, avance, inclinación del cuerpo, giro, brazo, codo, orejas
    keys = [(0,.869,0,2,0,-1,-4,0), (6,.684,-.132,14,-8,36,-65,-8),
            (10,.655,-.147,17,-11,44,-83,-4), (13,.71,.095,26,1,-46,-37,21),
            (15,.752,.268,32,8,-83,-7,38), (17,.726,.233,30,7,-78,-8,25),
            (21,.802,.065,12,2,-37,-19,-8), (24,.869,0,2,0,-1,-4,0)]
    for a,b in zip(keys,keys[1:]):
        if a[0]<=f<=b[0]:
            u = (f-a[0])/(b[0]-a[0])
            u = u*u*(3-2*u)
            h, advance, pitch, turn, arm, elbow, ear = [x+(y-x)*u for x,y in zip(a[1:],b[1:])]
            break
    lean = D(pitch)
    P.loc("hips",y=-advance,z=h-2*LEG)
    P.rot("hips",x=lean)
    P.rot("spine",z=D(turn*.48))
    P.rot("chest",z=D(turn*.52))
    P.rot("neck",x=-lean*.43)
    P.rot("head",x=-lean*.51,y=D(3-turn*.42),z=D(-turn))
    for s,side in SIDE:
        legs(P,side,lean,h,advance)
        P.rot("upperarm."+side,x=D(arm-s*turn*.37)-lean,y=-s*D(1+6*max(0,min(1,(arm+72)/46))),z=s*D(2))
        P.rot("forearm."+side,x=D(elbow))
        P.rot("ear."+side,x=D(ear+s*1.5),y=-s*D(5))


def pose_stun(P, f, n):
    """Arrodillado, espinillas apoyadas. Una respiración completa en 3 segundos."""
    t = math.tau*f/n
    breath = math.sin(t)
    thigh = D(62-1.3*breath)
    lean = D(17-2.2*breath)
    P.loc("hips",y=.138,z=.07+LEG*math.cos(thigh)-2*LEG)
    P.rot("hips",x=lean)
    P.rot("spine",x=D(2-breath))
    P.rot("chest",x=D(2-breath))
    P.rot("neck",x=D(3))
    P.rot("head",x=D(10-2*math.sin(t-.6)),y=D(-5+math.cos(t)),z=D(-4))
    for s,side in SIDE:
        P.rot("thigh."+side,x=-thigh-lean)
        P.rot("shin."+side,x=math.pi/2+thigh)
        P.rot("upperarm."+side,x=-lean-D(16+s*3+breath),y=-s*D(5))
        P.rot("forearm."+side,x=D(-17+s*4))
        P.rot("ear."+side,x=D(-27+3*math.sin(t-.6)),y=-s*D(3))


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
        ("walk", 30, lambda f, n: gait(P, f, n, False)),    # zancada ~1,4 m en 1,0 s -> 1,4 m/s
        ("run", 16, lambda f, n: gait(P, f, n, True)),      # ciclo ~2,67 m en 0,53 s -> 5 m/s
        ("attack", 24, lambda f, n: pose_attack(P, f, n)),  # 0,8 s
        ("stun", 90, lambda f, n: pose_stun(P, f, n)),    # descanso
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
    ob = bpy.data.objects.new("perro", me)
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
    bpy.context.preferences.filepaths.save_version = 0
    sc.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=opt["blend"])
    os.makedirs(os.path.dirname(opt["glb"]), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=opt["glb"], export_format="GLB", export_image_format="JPEG",
        export_jpeg_quality=83, export_animation_mode="ACTIONS",
        export_force_sampling=True, export_optimize_animation_size=True,
        export_optimize_animation_keep_anim_armature=False, export_frame_range=False,
        export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=False)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print("@@BUILD@@", dict(tris=tris, verts=len(me.vertices), bones=len(rig.data.bones),
                            actions=[(a.name, a.frame_range[:]) for a in acts],
                            bytes=os.path.getsize(opt["glb"]), dims=tuple(round(d, 3) for d in ob.dimensions), blend=opt["blend"]))


if __name__ == "__main__":
    main()


