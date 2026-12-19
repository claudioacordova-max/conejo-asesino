"""Laberinto de papel | Blender 5.3
blender -b --factory-startup --python-exit-code 1 --python build_tema_archivo.py
Se regenera sin archivos externos. Metros, frente -Y, una malla por prop.
"""
import json
import math
import random
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
GLB = HERE.parents[1] / "public" / "models" / "tema_archivo.glb"
TEX = 1024
DIMS = {
    "torre_cajas_a": (.90, .90, 2.10),
    "torre_cajas_b": (.90, .80, 1.60),
    "pila_expedientes": (.80, .60, .80),
    "expedientes_suelo": (1.40, 1., .06),
    "pared_pistas": (2.20, .08, 1.40),
    "caja_abierta": (.80, .70, .40),
}
UV = {}


# Ruido interpolado y octavas del kit de mobiliario kit_archivo.
def _noise(rng, size, cells):
    g = rng.random((cells + 1, cells + 1)).astype(np.float32)
    idx = np.linspace(0, cells, size, dtype=np.float32)
    i0 = np.floor(idx).astype(int).clip(0, cells - 1)
    t = idx - i0
    t = t * t * (3.0 - 2.0 * t)
    a = g[i0][:, i0] * (1.0 - t)[None, :] + g[i0][:, i0 + 1] * t[None, :]
    c = g[i0 + 1][:, i0] * (1.0 - t)[None, :] + g[i0 + 1][:, i0 + 1] * t[None, :]
    return a * (1.0 - t)[:, None] + c * t[:, None]


def _fbm(rng, h, w, octaves=((4, .42), (12, .28), (32, .18), (96, .12))):
    out = np.zeros((h, w), np.float32)
    for n, weight in octaves:
        out += _noise(rng, max(h, w), n)[:h, :w] * weight
    return (out - out.min()) / max(np.ptp(out), 1e-6)


def make_texture(seed):
    rng = np.random.default_rng(seed)
    atlas = np.full((TEX, TEX, 3), 96., dtype=np.float32)
    ink, bone, rust = (43, 35, 29), (207, 190, 152), (118, 46, 31)

    # Coordenadas de dibujo normalizadas, con el origen arriba a la izquierda.
    def tile(name, x0, y0, w, h, base):
        nonlocal c, x, y, fb, edge, grit
        UV[name] = ((x0+5)/TEX, 1-(y0+h-5)/TEX, (x0+w-5)/TEX, 1-(y0+5)/TEX)
        c = atlas[y0:y0+h, x0:x0+w]
        yy, xx = np.mgrid[:h, :w].astype(np.float32)
        x, y = (xx-5)/(w-10), (yy-5)/(h-10)
        edge = np.minimum.reduce((x, y, 1-x, 1-y))
        fb = _fbm(rng, h, w)
        grit = rng.normal(0, 1, (h, w))
        c[:] = base

    c = x = y = fb = edge = grit = None

    def tint(mask, color, a=1.):
        mix = np.clip(mask * a, 0, 1)[..., None]
        c[:] = c * (1-mix) + np.asarray(color) * mix

    def rect(l, t, r, b, color, a=1.):
        tint((x >= l) & (x <= r) & (y >= t) & (y <= b), color, a)

    def oval(cx, cy, rx, ry, color, a=1.):
        tint(((x-cx)/rx)**2 + ((y-cy)/ry)**2 <= 1, color, a)

    def poly(points, color, a=1.):
        inside = np.zeros(x.shape, bool)
        for (u,v), (p,q) in zip(points, points[1:]+points[:1]):
            if q != v:
                inside ^= ((v > y) != (q > y)) & (x < u+(y-v)*(p-u)/(q-v))
        tint(inside, color, a)

    def line(u,v,p,q,r,color,a=1.):
        f = np.clip(((x-u)*(p-u)+(y-v)*(q-v))/((p-u)**2+(q-v)**2), 0, 1)
        tint((x-u-f*(p-u))**2 + (y-v-f*(q-v))**2 < r*r, color, a)

    def age(strength=1.):
        stain = np.clip((.34-fb)*2, 0, .52)
        border = np.clip((.052-edge)*10 + (fb-.5)*.22, 0, .46)
        c[:] *= (1+strength*(.27*(fb-.5)-.48*border-.37*stain+.05*grit))[...,None]
        tint((edge < .014+.011*grit) & (fb > .40), bone, .41*strength)
        tint((grit > 2.05+fb) | ((fb < .28) & (grit < -1.4)), ink, .58*strength)

    def bars(l,t,w,n,step,opacity=.6):
        # Solo bloques de tinta interrumpidos, sin glifos.
        for k in range(n):
            j = t+step*k
            if rng.random() < .1:
                continue
            ln = rng.uniform(.45, .99)*w
            tint((x>l) & (x<l+ln) & (y>j) & (y<j+.009) & (grit>-.88), ink, opacity)

    # Tres copias fotográficas en papel de fibra, con el edificio al fondo.
    for i, name in enumerate(("gato", "conejo", "oso")):
        tile(name, 208*i, 0, 208, 256, bone)
        paper = c.copy()
        c[:] = (np.array([179,164,135]) * (.48+.58*fb)[...,None])
        for a in (.08,.74):
            rect(a,.09,a+.17,.90,ink,.53)
            rect(a+.02,.10,a+.165,.86,ink,.53)
        for u in (.04,.25,.87,.99):
            line(.49,.54,u,.91,.006,ink,.65)
        for v in (.12,.21,.25,.67,.71):
            line(.02,v,.97,v-.064,.005,ink,.24)
        light = np.exp(-((x-.51)**2/.073+(y-.34)**2/.18))
        c[:] += light[...,None]*71
        # Torso, hombros y cabeza de cartón recortado.
        black, lit = (25,22,19), (56,49,39)
        poly([(.29,.66),(.69,.64),(.79,.97),(.22,.97)],black)
        poly([(.13,.92),(.19,.68),(.28,.66),(.20,.99)],black)
        poly([(.71,.65),(.82,.67),(.89,.95),(.77,.96)],black)
        rect(.415,.51,.585,.75,black)
        if i == 0:
            poly([(.17,.4),(.13,.095),(.41,.29),(.66,.25),(.89,.10),(.81,.43)],black)
            poly([(.175,.19),(.31,.29),(.20,.31)],lit)
        elif i == 1:
            poly([(.30,.39),(.235,.112),(.25,.064),(.36,.058),(.415,.36)],black)
            poly([(.54,.365),(.604,.062),(.706,.078),(.719,.127),(.65,.39)],black)
            line(.319,.102,.37,.31,.014,lit)
            line(.652,.11,.59,.34,.013,lit)
        else:
            for u in (.26,.728):
                oval(u,.235,.133,.12,black)
                oval(u,.228,.084,.073,lit)
                oval(u,.234,.062,.059,black)
        offset = [.0,.061,-.023][i]
        hx, hy = x, y
        y = y - offset + (.5-x)*[-.10,.074,.033][i]
        poly([(.174,.254),(.79,.247),(.826,.504),(.69,.615),(.30,.61),(.163,.528)],black)
        poly([(.176,.256),(.79,.248),(.77,.276),(.233,.296),(.19,.51)],lit)
        for u in (.354,.634):
            if i == 0:
                oval(u,.396,.039,.032,bone)
            elif i == 1:
                rect(u-.06,.376,u+.06,.409,bone)
            else:
                oval(u,.41,.063,.021,bone)
                rect(u-.068,.37,u+.068,.408,black)
        for k in range(4):
            u=.326+k*.082
            poly([(u,.505),(u+.035,.543),(u+.078,.503)],(152,135,110))
        if i == 0:
            for s in (-1,1):
                for k in range(3):
                    line(.50+s*.251,.46+k*.028,.50+s*.444,.411+k*.068,.008,black)
        x,y = hx,hy
        c[:] *= np.clip(1.22-1.55*((x-.52)**2+(y-.47)**2),.27,1)[...,None]
        c[:] += (grit*8)[...,None]
        for _ in range(9):
            u,v = rng.random(2)
            line(u,v,u+.005,v+.14,.002,bone,.42)
        rim = (edge<.048) | (y>.872)
        c[rim] = paper[rim]
        age(.76)

    tile("corcho",624,0,400,256,(116,81,54))
    c[:] *= (.85+.32*_noise(rng,400,158)[:256]+.13*grit)[...,None]
    for _ in range(130):
        u,v = rng.random(2)
        oval(u,v,.004,.006,ink,.7)
    age(1.3)

    for i,name in enumerate(("acta","diario","nota","plano","ficha")):
        tile(name,i*204,256,204 if i<4 else 208,240,
             [bone,(183,164,129),(202,168,101),(160,149,122),(192,178,148)][i])
        if i == 1:
            rect(.052,.065,.94,.08,ink)
            rect(.074,.111,.85,.168,ink,.85)
            rect(.072,.183,.64,.215,ink,.8)
            rect(.08,.26,.50,.526,ink,.82)
            for j in range(4):
                rect(.125+j*.09,.29,.174+j*.09,.512,bone,.32)
            bars(.535,.27,.42,9,.029,.85)
            for l in (.072,.522):
                bars(l,.562,.404,13,.029,.84)
        elif i == 2:
            for j in range(6):
                v=.20+j*.10
                u=.13
                for k in range(int(rng.integers(4,10))):
                    p=u+rng.uniform(.028,.097)
                    line(u,v,p,v+rng.uniform(-.033,.035),.006,ink,.88)
                    u=p
            line(.10,.78,.62,.73,.009,rust)
            line(.15,.81,.64,.756,.005,rust)
        elif i == 3:
            for j in range(5):
                for k in range(4):
                    u,v=.06+j*.18,.11+k*.2
                    rect(u,v,u+.149,v+.17,ink,.70)
                    rect(u+.012,v+.012,u+.137,v+.158,bone,.83)
                    rect(u+.055,v-.005,u+.12,v+.022,bone)
            line(.11,.22,.49,.22,.012,rust)
            line(.49,.22,.49,.615,.012,rust)
            line(.49,.615,.82,.615,.012,rust)
            tint(abs(np.hypot(x-.81,y-.63)-.106)<.013,rust)
        else:
            rect(.093,.117,.513,.157,ink,.91)
            rect(.092,.185,.892,.196,ink,.74)
            bars(.097,.235,.80,6,.033)
            bars(.097,.523,.795,10,.032)
            if i == 4:
                rect(.11,.292,.426,.488,ink)
                rect(.16,.58,.84,.609,ink,.92)
                rect(.16,.66,.56,.686,ink,.93)
            else:
                for k in range(3):
                    oval(.047,.17+.324*k,.014,.011,ink,.84)
                rect(.647,.07,.906,.151,rust,.81)
                rect(.66,.082,.89,.137,bone,.9)
                ring=np.hypot(x-.696,y-.75)
                tint(abs(ring-.202+.015*fb)<.012,(105,67,38),.48)
        age(.9)

    # Cartón, esquinas rozadas, asas estampadas y etiquetas arrancadas.
    for i,name in enumerate(("caja","vieja","kraft")):
        tile(name,336*i,496,336 if i<2 else 352,224,
             [(126,102,73),(103,83,61),(133,107,75)][i])
        c[:] *= (1+.026*np.sin(y*256)-np.clip(.29-y,.0,.29)
                 -np.clip(y-.75+(fb-.5)*.32,0,.35))[...,None]
        for u in (.047,.944):
            rect(u,0,u+.008,1,ink,.37)
            rect(u+.008,0,u+.012,1,bone,.29)
        for _ in range(15):
            u,v = rng.random(2)
            line(u,v,u+rng.uniform(-.15,.15),v+.14,.0028,bone,.36)
        if i != 2:
            for r,col in ((.085,(164,132,94)),(.074,(51,38,27)),(.058,(19,15,13))):
                tint((np.maximum(abs(x-.5)-.099,0)*1.5)**2+(y-.28)**2<r*r,col)
            l = .224 if i==0 else .319
            y = y+(x-.45)*(.021 if i==0 else -.068)
            rect(l-.01,.457,l+.546,.84,ink,.78)
            rect(l,.45,l+.535,.812,bone)
            rect(l+.023,.477,l+.509,.78,ink)
            rect(l+.03,.493,l+.501,.764,(193,174,136))
            for v in (.563,.644,.721):
                rect(l+.059,v,l+.47,v+.009,ink,.78)
            rect(l+.058,.52,l+.21,.555,ink,.84)
            if i==1:
                rect(.087,-.03,.18,.98,(171,133,77),.72)
                poly([(.709,.813),(.856,.667),(.872,.84)],(100,79,53))
                poly([(.706,.81),(.848,.667),(.712,.68)],(148,122,83))
            else:
                rect(.646,.607,.727,.755,rust,.68)
        age(1.26)

    for i,name in enumerate(("ocre","oliva","tabaco","arena","tapa")):
        tile(name,i*200,720,200 if i<4 else 224,192,
             [(162,123,72),(92,92,68),(119,68,44),(171,146,103),(116,93,66)][i])
        if i<4:
            rect(.043,0,.052,1,ink,.6)
            rect(.064,0,.071,1,bone,.48)
            rect(.134,.105,.665,.29,bone,.88)
            rect(.175,.155,.465,.18,ink,.85)
            rect(.174,.213,.57,.229,ink,.74)
            if i in (1,2):
                rect(.757,0,.81,1,ink,.76)
                rect(.765,0,.79,1,(166,121,67),.7)
        else:
            rect(0,.42,1,.59,(167,131,81),.83)
            rect(0,.49,1,.505,ink,.64)
            rect(0,.59,1,.602,ink,.5)
        age(1.15)
    for name,u,w,base in (
        ("cantos",0,288,(182,162,128)),("madera",288,224,(73,52,36)),
        ("borde",512,224,(144,117,83)),("sombra",736,108,(64,47,32)),
        ("hilo",844,84,(194,19,12)),("chinche",928,48,(137,18,10)),
        ("laton",976,48,(190,140,77))):
        tile(name,u,912,w,112,base)
        if name=="cantos":
            c[:] *= rng.uniform(.62,1.19,(112,1,1))
            for v in (.08,.31,.62,.883):
                rect(0,v,1,v+.022,ink,.72)
        if name in ("madera","borde"):
            c[:] *= (.92+.16*_fbm(rng,112,w) + rng.uniform(-.07,.07,(112,1)))[...,None]
            rect(0,.88,1,.94,ink,.55)
            rect(0,.085,1,.105,bone,.56)
        age(.35 if u>=844 else 1.)
    rgba = np.ones((TEX,TEX,4),np.float32)
    rgba[:,:,:3] = np.clip(atlas[::-1]/255.,0.,1.)
    im = bpy.data.images.new("T_tema_archivo",TEX,TEX,alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "JPEG"
    im.pack()
    return im


def make_material(im):
    mat = bpy.data.materials.new("M_tema_archivo")
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    tex.location = (-400,200)
    nt.links.new(tex.outputs["Color"],bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .84
    bsdf.inputs["Metallic"].default_value = .025
    mat.use_backface_culling = True
    return mat


def pose(x=0,y=0,z=0,yaw=0):
    return Matrix.Translation((x,y,z)) @ Matrix.Rotation(math.radians(yaw),4,'Z')


def rect(w,d,cut=0):
    a,b = w/2,d/2
    if cut:
        return [(-a+cut,-b),(a-cut,-b),(a,-b+cut),(a,b-cut),
                (a-cut,b),(-a+cut,b),(-a,b-cut),(-a,-b+cut)]
    return [(-a,-b),(a,-b),(a,b),(-a,b)]


class MeshKit:
    """Caras planas con UV por esquina. Las transformaciones se hornean en la malla."""
    def __init__(self):
        self.verts = []
        self.faces = []
        self.uv = []
        self.m = Matrix.Identity(4)

    def face(self, pts, tex, uv=None):
        if not tex:
            return
        if uv is None:
            uv = [(0,0),(1,0),(1,1),(0,1)]
        l,b,r,t = UV[tex]
        start = len(self.verts)
        self.verts.extend(self.m @ Vector(p) for p in pts)
        self.faces.append(list(range(start,len(self.verts))))
        self.uv.extend((l+(r-l)*u,b+(t-b)*v) for u,v in uv)

    def solid(self, outline, z, top, side, cap=None, front=None, bottom=None, back=None):
        n = len(outline)
        low = [(x,y,z) for x,y in outline]
        high = [(x,y,top) for x,y in outline]
        for i in range(n):
            j = (i+1)%n
            tex = (front if i==0 else back if i==n//2 else None) or side
            self.face([low[i],low[j],high[j],high[i]],tex)
        w = max(x for x,y in outline)-min(x for x,y in outline)
        d = max(y for x,y in outline)-min(y for x,y in outline)
        uv = [(.5+x/w,.5+y/d) for x,y in outline]
        self.face(high,cap or side,uv)
        self.face(low[::-1],bottom or side,uv[::-1])

    def box(self,x,y,z,w,d,h,side,cap=None,front=None,cut=0,back=None):
        old = self.m
        self.m = old @ pose(x,y,z)
        self.solid(rect(w,d,cut),0,h,side,cap,front,back=back)
        self.m = old

    def patch(self,x,y,z,w,d,tex):
        self.face([(x+u,y+v,z) for u,v in rect(w,d)],tex)

    def fit(self,name,mat,collection,x):
        pts = np.array(self.verts)
        lo,hi = pts.min(axis=0),pts.max(axis=0)
        pts = (pts-[(hi[0]+lo[0])/2,(hi[1]+lo[1])/2,lo[2]])*DIMS[name]/(hi-lo)
        if name == "pared_pistas":
            pts[:,2] += .80
        me = bpy.data.meshes.new(name)
        # Compartir vértices físicos manteniendo las discontinuidades de UV y de normal.
        ids = {}
        for p in map(tuple,pts):
            ids.setdefault(p,len(ids))
        vertices = [ids[tuple(p)] for p in pts]
        me.from_pydata(list(ids),[],[[vertices[i] for i in f] for f in self.faces])
        layer = me.uv_layers.new(name="UVMap")
        layer.uv.foreach_set("vector",np.array(self.uv,dtype=np.float32).ravel())
        me.materials.append(mat)
        me.update()
        assert not me.validate(verbose=True), name
        ob = bpy.data.objects.new(name,me)
        collection.objects.link(ob)
        ob.location.x = x
        return ob


FOLDERS = ("ocre","oliva","tabaco","arena")
DOCS = ("acta","ficha","plano","diario")


def archive_box(m,w,d,h,kind):
    # Esquinas chaflanadas y labio saliente de la tapa.
    lip = .056
    m.box(0,0,0,w,d,h-lip,"kraft","sombra",kind or "kraft",cut=.013,back="kraft")
    m.box(0,0,h-lip,w+.023,d+.023,lip,"borde","tapa",cut=.018)
    # Restos de cinta doblados sobre las paredes laterales.
    for s in (-1,1):
        old=m.m
        m.m=old @ pose(s*w/2,0,h-lip,s*90)
        length=h*(.61 if kind=="vieja" else .23)
        m.face([(-.077*d,-.001,-length),(.075*d,-.001,-length+.016),
                (.075*d,-.001,0),(-.077*d,-.001,0)],"ocre",
               [(.16,.12),(.67,.12),(.67,.65),(.16,.65)])
        m.m=old
    if not kind:
        # Una caja vuelta de lado, atada con dos cinchas.
        for x in (-w*.31,w*.31):
            for z0,z1,y in ((0,h-lip,-d/2-.001),(h-lip,h,-d/2-.012)):
                m.face([(x-.015,y,z0),(x+.015,y,z0),(x+.015,y,z1),(x-.015,y,z1)],"sombra")
            m.patch(x,0,h+.00045,.03,d+.023,"sombra")


def open_top(m,w,d,h):
    t=.014
    m.box(0,0,0,w,d,t,"kraft","sombra")
    for s in (-1,1):
        m.box(0,s*(d-t)/2,t,w,t,h-t,"sombra","borde",
              "vieja" if s<0 else "sombra",back="kraft" if s>0 else "sombra")
        m.box(s*(w-t)/2,0,t,t,d-2*t,h-t,"kraft","borde")
    old=m.m
    # El pie de cada legajo descansa en el fondo. Las bocas se abren en abanico.
    for k in range(8):
        a = (k-3.5)
        y0 = a*.045
        height = [.37,.425,.398,.49,.436,.454,.393,.38][k]
        width = [.386,.345,.427,.338,.408,.332,.42,.37][k]
        offset = [.048,.086,-.045,-.033,.045,-.091,.012,-.068][k]
        shear=Matrix.Identity(4)
        shear[1][2]=a*.056
        shear[0][2]=(.045 if k%2 else -.038)
        m.m=old @ pose(offset,y0,t) @ shear
        m.box(0,0,0,width,.026,height,"cantos","cantos",
              ("ocre","acta","oliva","ficha","tabaco","acta","arena","oliva")[k],back="arena")
        if k%2==0:
            m.box(width*(.23 if k==0 else -.26),0,height,.107,.009,.026,"borde")
    m.m=old
    # Dos solapas abatidas con el canto del cartón a la vista.
    for s,angle in ((-1,56),(1,71)):
        m.m=old @ pose(s*w/2,0,h) @ Matrix.Rotation(math.radians(s*angle),4,'Y')
        m.box(-s*.006,0,0,.012,d-.03,.132,"kraft","borde")
    m.m=old


def tower(short):
    m=MeshKit()
    # Alturas y pendientes comunes a la tapa y a la base que descansa sobre ella.
    if short:
        levels=[(-.13,.01,4,.64,.57,.375,-.023),
                (-.060,-.022,-12,.60,.55,.362,-.066),
                (.028,.045,9,.612,.52,.356,-.118),
                (.137,.002,-9,.578,.49,.298,-.118)]
    else:
        levels=[(-.028,.002,-4,.668,.644,.42,0),
                (.014,.01,12,.627,.632,.393,.021),
                (-.041,-.042,-9,.66,.597,.432,-.013),
                (-.005,.014,-16,.615,.616,.40,-.028),
                (.052,.049,8,.631,.586,.455,-.032)]
    z=prev=0
    for i,(x,y,yaw,w,d,h,slope) in enumerate(levels):
        m.m=pose(x,y,z,yaw)
        start=len(m.verts)
        if short and i==3:
            open_top(m,w,d,h)
        else:
            kind=("caja","vieja",None,"caja","vieja")[i]
            archive_box(m,w,d,h,kind if not short else ("vieja","caja","caja")[i])
        for v in m.verts[start:]:
            v.z += v.x*(prev+(slope-prev)*(v.z-z)/h)
        z+=h+(.00045 if i==2 and not short else 0)
        prev=slope
    return m


def file_pack(m,w,d,h,idx,tab=True):
    cover=FOLDERS[idx%4]
    m.box(0,0,0,w,d,h,"cantos",cover)
    # Ceja de la carpeta y cubierta que sobresale del papel.
    m.box(0,0,h,w+.009,d+.009,.006,"borde",cover)
    if idx%3==0:
        # Lomo plegado de color con un tejuelo opaco.
        y=-d/2-.0007
        m.face([(-w/2,y,0),(w/2,y,0),(w/2,y,h),(-w/2,y,h)],cover,
               [(0,.22),(1,.22),(1,.62),(0,.62)])
        m.face([(-w*.37,y-.0006,h*.18),(w*.04,y-.0006,h*.18),
                (w*.04,y-.0006,h*.83),(-w*.37,y-.0006,h*.83)],"arena",
               [(.13,.70),(.67,.70),(.67,.91),(.13,.91)])
    if tab:
        m.box((idx%3-1)*w*.274,-d*.5-.016,h,.092,.023,.006,"borde","arena")
    return h+.006


def stacks():
    m=MeshKit()
    rng=random.Random(153)
    # Dos columnas al fondo y legajos bajos en primer plano.
    for x,y,base,turn,n,total in ((-.208,.134,0,4,11,.80),
                                  (.199,.151,0,-5,7,.477),
                                  (.052,-.183,0,-6,4,.225)):
        z=base
        sizes=[rng.uniform(.036,.092) for _ in range(n)]
        for j,size in enumerate(sizes):
            yaw=rng.uniform(-9,9)+turn*(j/n)
            off=.009*math.sin(j*1.7)
            m.m=pose(x+off,y+.008*math.sin(j),z,yaw)
            h=total*size/sum(sizes)-.006
            z+=file_pack(m,rng.uniform(.308,.339),rng.uniform(.212,.239),h,
                         j+n,tab=j%3!=1)
        m.m=m.m @ pose(.027,0,h+.006,6)
        m.patch(0,0,.0006,.232,.183,{11:"diario",7:"acta",4:"ficha"}[n])
    return m


def leaf(m,x,y,z,w,d,yaw,tex,lift=0):
    """Hoja con esquina en dos planos. La cara impresa conserva la continuidad de UV."""
    old=m.m
    m.m=old @ pose(x,y,z,yaw)
    if lift:
        a,b=w/2,d/2
        m.face([(-a,-b,0),(a,-b,0),(a,.28*b,0),(.18*a,b,0),(-a,b,0)],
               tex,[(0,0),(1,0),(1,.64),(.59,1),(0,1)])
        pts=[(a,.28*b,0),(.92*a,.93*b,lift),(.18*a,b,0)]
        uv=[(1,.64),(1,1),(.59,1)]
        m.face(pts,tex,uv)
    else:
        m.patch(0,0,0,w,d,tex)
    m.m=old


def scattered():
    m=MeshKit()
    # Tapas dobles, pliegue central y pestaña.
    for x,y,angle,index in ((-.278,.118,-14,0),(.30,-.154,19,2)):
        m.m=pose(x,y,0,angle)
        for s in (-1,1):
            m.box(s*.134,0,0,.265,.347,.005,"borde",FOLDERS[index])
        m.box(0,0,0,.003,.347,.003,"sombra")
        m.box(.284,.092,0,.035,.112,.005,"borde","arena")
        leaf(m,.119,-.008,.0057,.208,.295,-6,DOCS[index],.032 if index==2 else 0)
        leaf(m,-.111,.017,.0057,.214,.269,9,DOCS[index+1])
        leaf(m,-.164,-.015,.007,.148,.166,-13,"nota",.021)
    m.m=pose()
    for x,y,w,d,yaw,tex,z,lift in [
        (-.535,-.254,.219,.301,158,"ficha",0,.034),
        (-.302,-.322,.154,.182,12,"nota",0,0),
        (.26,.326,.199,.278,-27,"diario",0,.031),
        (.53,.255,.215,.29,14,"acta",0,.048),
        (.044,.356,.136,.166,-17,"oso",0,0),
        (-.564,.34,.134,.162,17,"gato",.008,0),
        (-.158,-.213,.204,.27,-30,"acta",.009,0),
        (.009,.079,.219,.278,22,"ficha",.01,.05),
        (.508,-.283,.182,.272,36,"diario",.009,.044),
        (.345,-.341,.124,.155,-11,"conejo",.011,0)]:
        leaf(m,x,y,z+.001,w,d,yaw,tex,lift)
    return m


def board():
    m=MeshKit()
    wall = Matrix.Rotation(math.pi/2,4,'X')
    m.m=wall
    m.box(0,.70,0,2.2,1.40,.042,"madera","corcho")
    for s in (-1,1):
        m.box(0,.70+s*.673,.042,2.2,.054,.026,"madera","madera")
        m.box(s*1.073,.70,.042,.054,1.292,.026,"madera","madera")
        m.box(0,.70+s*.642,.042,2.092,.008,.014,"borde","laton")
    # Coordenadas de los papeles y negativos, de atrás hacia delante.
    cards = [
        (-.84,.89,.301,.52,8,"diario"),(-.48,.60,.26,.37,-5,"ficha"),
        (-.31,1.086,.29,.415,12,"acta"),(.28,1.028,.32,.41,-9,"diario"),
        (.766,.96,.407,.495,6,"plano"),(.49,.36,.299,.457,-11,"ficha"),
        (-.70,.319,.37,.39,-5,"plano"),(-.188,.31,.40,.343,6,"diario"),
        (.859,.266,.246,.297,4,"acta"),
        (-.507,1.12,.187,.172,-8,"nota"),(.862,.673,.192,.184,-6,"nota"),
        (-.376,.348,.173,.17,13,"nota"),(.241,.262,.213,.197,11,"nota"),
        (-.681,.824,.419,.494,9,"gato"),(.618,.765,.399,.494,-9,"oso"),
        (-.019,.771,.478,.63,-4,"conejo")]
    def overlaps(p,q):
        for corners in (p,q):
            for i in (0,1):
                axis=corners[i+1]-corners[i]
                a=[v.dot(axis) for v in p]
                b=[v.dot(axis) for v in q]
                if min(a)>max(b) or min(b)>max(a):
                    return False
        return True

    # Toda hoja descansa en el corcho o en la hoja más alta que cubre.
    layers=[]
    for x,y,w,d,a,tex in cards:
        corners=[pose(x,y,0,a) @ Vector((u,v,0)) for u,v in rect(w,d)]
        z=max((top for poly,top in layers if overlaps(poly,corners)),default=.042)
        layers.append((corners,z+.0017))
        m.m=wall @ pose(x,y,z,a)
        m.box(0,0,0,w,d,.0017,"arena",tex)
    # El hilo discurre por encima del papel, sujeto por chinches de cabeza facetada.
    pins=[(-.845,1.147),(-.51,1.16),(-.742,.60),(-.837,.366),
          (-.38,.39),(-.155,1.056),(.286,1.18),(.81,1.11),(.857,.725),
          (.654,.548),(.248,.308),(.111,.496),(-.162,.503),(.802,.261)]
    edges=[(0,5),(0,2),(1,4),(1,5),(2,5),(2,10),(2,3),(3,12),
           (4,12),(4,10),(5,6),(6,7),(7,11),(7,8),(8,9),(6,9),
           (9,11),(9,13),(10,13),(10,11),(12,11)]
    for i,(a,b) in enumerate(edges):
        p,q=Vector(pins[a]),Vector(pins[b])
        v=q-p
        m.m=wall @ pose(*((p+q)/2),.055+.00039*i,math.degrees(math.atan2(v.y,v.x)))
        m.patch(0,0,0,v.length,.012,"hilo")
    for x,y in pins:
        m.m=wall @ pose(x,y)
        ring=[(.016*math.cos(i*math.pi/3),.016*math.sin(i*math.pi/3)) for i in range(6)]
        m.solid(ring,.042,.074,"chinche","hilo")
        m.patch(-.003,.003,.0745,.008,.008,"laton")
    return m


def overturned():
    m=MeshKit()
    old=pose(.038,.124,0,-11)
    m.m=old
    w,d,h,t=.536,.379,.4,.014
    # La pared de la caja volcada es ahora su suelo. Hueco abierto hacia -Y.
    m.box(0,0,0,w,d,t,"borde","sombra")
    m.box(0,0,h-t,w,d,t,"borde","caja")
    m.box(0,(d-t)/2,t,w,t,h-2*t,"kraft","borde","sombra")
    for s in (-1,1):
        m.box(s*(w-t)/2,-t/2,t,t,d-t,h-2*t,"kraft","borde","borde")
        m.m=old @ pose(s*(w-t)/2,-d/2,t,s*38)
        m.box(0,-.064,0,t,.128,h-2*t,"kraft","borde","borde")
        m.m=old
    # El último legajo descansa simultáneamente en los dos montones:
    # en el canto delantero de la pila interior y en la tapa de la exterior.
    z=t
    for i,(x,y,yaw,thick) in enumerate(((.012,.016,-3,.042),(-.035,.004,4,.038),
                                        (.035,-.033,0,.046))):
        m.m=old @ pose(x,y,z,yaw)
        z+=file_pack(m,.344,.268,thick,1+i,tab=i!=2)
    below=.001
    for i,(x,y,angle) in enumerate(((-.054,-.374,10),(.048,-.351,-6))):
        m.m=old @ pose(x,y,below,angle)
        below+=file_pack(m,.317,.222,.022,i+2)
    front=-.414
    shear=Matrix.Identity(4)
    shear[2][1]=(z-below)/(-.033-.268/2-.0045-front)
    m.m=old @ pose(-.023,front,below) @ shear @ pose(0,.1595)
    file_pack(m,.298,.319,.022,4,tab=False)
    m.patch(.008,-.02,.0287,.237,.25,"ficha")
    m.m=old
    leaf(m,.219,-.423,.0007,.198,.225,-28,"diario",.021)
    leaf(m,-.199,-.428,.0007,.184,.24,155,"acta",.029)
    return m


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.context.preferences.filepaths.file_preview_type='NONE'
    sc=bpy.context.scene
    sc.unit_settings.system="METRIC"
    sc.unit_settings.scale_length=1.
    coll=bpy.data.collections.new("tema_archivo")
    sc.collection.children.link(coll)
    mat=make_material(make_texture(42))
    roots=[]
    for name,m,x in zip(DIMS,[tower(False),tower(True),stacks(),scattered(),board(),overturned()],
                        [-3.35,-2.15,-1.05,.29,2.36,4.08]):
        roots.append(m.fit(name,mat,coll,x))
    bpy.context.view_layer.update()
    tris={o.name:sum(len(f.vertices)-2 for f in o.data.polygons) for o in roots}
    print("Triangulos",tris,sum(tris.values()),flush=True)
    assert sum(tris.values())<=3000
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            space=area.spaces.active
            space.shading.color_type='TEXTURE'
            space.region_3d.view_location=(.2,0,1.)
            space.region_3d.view_distance=7.4
            space.region_3d.view_rotation=Matrix.Rotation(math.radians(74),3,'X').to_quaternion()
    bpy.ops.export_scene.gltf(filepath=str(GLB),export_format="GLB",export_yup=True,
        export_texcoords=True,export_normals=True,export_tangents=False,
        export_animations=False,export_cameras=False,export_lights=False,
        export_image_format="JPEG",export_jpeg_quality=72,export_image_quality=72,
        export_draco_mesh_compression_enable=False)
    data=GLB.read_bytes()
    spec=json.loads(data[20:20+struct.unpack_from("<I",data,12)[0]])
    print("GLB",len(data),"bytes",spec["images"],flush=True)
    assert len(data)<=450000 and len(spec["images"])==len(spec["materials"])==1
    assert spec["images"][0]["mimeType"]=="image/jpeg"
    # Conservar en el .blend el mismo JPEG que en el juego, sin recomprimirlo.
    view=spec["bufferViews"][spec["images"][0]["bufferView"]]
    start=28+struct.unpack_from("<I",data,12)[0]+view.get("byteOffset",0)
    jpeg=data[start:start+view["byteLength"]]
    assert jpeg.startswith(b"\xff\xd8")
    tex=next(n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE')
    generated=tex.image
    packed=bpy.data.images.new("atlas",1,1,alpha=False)
    packed.source='FILE'
    packed.pack(data=jpeg,data_len=len(jpeg))
    assert tuple(packed.size)==(TEX,TEX)
    tex.image=packed
    bpy.data.images.remove(generated)
    packed.name="T_tema_archivo"
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/"tema_archivo.blend"),compress=True)


if __name__=="__main__":
    main()
