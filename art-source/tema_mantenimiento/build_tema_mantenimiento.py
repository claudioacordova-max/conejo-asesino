"""Refugio improvisado. Ejecutar con Blender 5.3 en segundo plano:
blender -b --factory-startup --python-exit-code 1 -P build_tema_mantenimiento.py
Opciones tras -- : --seed 42 --blend archivo.blend --glb archivo.glb
Las medidas y las UV se hornean en los vértices. Una malla por objeto.
"""
import argparse
import math
import tempfile
import sys
from pathlib import Path
from math import sin, cos, pi, tau
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
NAME = "tema_mantenimiento"
# ancho, fondo, altura de la geometría, distancia al piso
TARGETS = {
    "colchon_mantas": (1.9, .9, .3, 0),
    "latas_velas": (.6, .5, .2, 0),
    "mochila": (.45, .35, .5, 0),
    "herramientas_colgadas": (1.4, .12, .9, 1.1),
    "marcas_pared": (1.6, .03, 1., .9),
    "barricada": (1.3, .5, 1.5, 0),
}
# Coordenadas en píxeles desde la esquina inferior izquierda.
RECT = dict(wall=(0,0,608,384), bed=(608,0,416,384), wood=(0,384,512,128),
            paint=(0,512,512,128), rug=(512,384,512,256), bag=(0,640,256,192),
            hide=(256,640,256,192), steel=(512,640,256,192), linen=(768,640,256,192),
            iron=(0,832,256,192), tin=(256,832,256,192), wool=(512,832,256,192),
            rope=(768,832,256,192))
# Ruido, suciedad y abrasión de kit_mantenimiento.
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



def texture(seed):
    rng = np.random.default_rng(seed)
    atlas = np.ones((1024,1024,4), dtype=np.float32)
    colors = dict(wall=(176,155,122), bed=(199,180,142), wood=(145,101,65),
                  paint=(100,106,92), rug=(134,72,48), bag=(106,106,73),
                  hide=(76,48,32), steel=(157,154,137), linen=(224,205,165),
                  iron=(49,43,39), tin=(153,144,123), wool=(81,91,91), rope=(188,145,87))
    for key,(left,bot,w,h) in RECT.items():
        y,x = np.mgrid[:h,:w].astype('f')
        f = _fbm(rng,h,w)
        fine = _fbm(rng,h,w,((12,18,.4),(43,57,.3),(98,125,.25)))
        t = np.array(colors[key],dtype='f')/255 * (.58+.51*f+.32*fine)[...,None]
        edge = np.minimum.reduce([x,y,w-1-x,h-1-y])
        def tint(mask,col):
            a = np.clip(mask,0,1)[...,None]
            t[:] = t*(1-a)+np.array(col)/255*a
        def line(a,b,r,c,amount=1):
            x0,y0 = np.maximum(np.floor(np.minimum(a,b)-r-2),0).astype(int)
            x1,y1 = np.minimum(np.ceil(np.maximum(a,b)+r+2),(w,h)).astype(int)
            if x1<=x0 or y1<=y0: return
            sl = np.s_[y0:y1,x0:x1]
            m = np.clip(r+.65-_seg_dist(x[sl],y[sl],*a,*b),0,1)[...,None]*amount
            t[sl] = t[sl]*(1-m)+np.array(c)/255*m
        if key in ('wood','paint'):
            grain = _fbm(rng,h,w,((48,4,.5),(89,8,.3),(125,10,.25)))
            wave = y+5*f+8*grain
            t *= (.66+.61*grain+.065*np.sin(wave*2))[...,None]
            raw = np.clip((fine+.45*f-.88)*6,0,1)
            if key=='paint': tint(raw,(148,107,71))
            for cx,cy in [(112,50),(383,92)]:
                d = np.hypot((x-cx)*.4,y-cy)+grain*3
                t *= (1-.43*np.exp(-d/11)*(1+.8*np.sin(d*1.6)))[...,None]
            for _ in range(48):
                a,b = rng.uniform(0,w),rng.uniform(0,h)
                line((a,b),(a+rng.uniform(10,140),b+rng.uniform(-3,3)),rng.uniform(.25,1.3),
                     (44,28,18) if _%3 else (220,189,132),.52)
            for cx in (35,w-35):
                for cy in (28,h-30):
                    d = np.hypot((x-cx)*.82,(y-cy))
                    tint(np.exp(-d/7)*.91,(43,29,19))
                    tint(d<4.8,(42,38,32))
                    tint((d<3.2)&(y>cy),(149,140,118))
            tint(np.exp(-abs(edge-6)/2.7)*(.32+fine*.45),(229,194,143))
        if key in ('bed','rug','wool','bag','linen','hide'):
            t *= (1+.047*np.sin(x*2.6)+.05*np.cos(y*2.8))[...,None]
            if key=='bed':
                t *= np.where((y%13<2)|(y%13>11),.82,1)[...,None]
                for a,b,r in [(116,104,52),(43,52,22),(78,68,14),(60,239,28),(152,150,23),(95,95,24),(167,68,12),(328,271,48)]:
                    d = np.hypot(x-a,(y-b)*.84)/r+.67*(fine-.5)+.46*(f-.5)
                    tint(.55*np.clip((1.15-d)*5,0,1)+.29*np.exp(-((1-d)*10)**2),(83,51,22))
                for i in range(5):
                    for j in range(4):
                        d = np.hypot(x-46-81*i,y-48-96*j)
                        t *= (1-.48*np.exp(-d/9)-.3*(d<2.8))[...,None]
            if key in ('rug','wool'):
                u,v = (x+f*3)%76,(y+fine*2)%66
                t *= np.where((u<17)|(v<13),.69,1)[...,None]
                tint(((u<3)|(v<2)|((u>21)&(u<23))|((v>16)&(v<18)))*.49,(234,207,153))
                tint(((edge>10)&(edge<17))*.7,(213,177,117))
            if key in ('hide','bag','linen'):
                tint(np.exp(-abs(edge-7)/2.5)*.64,(34,21,13))
                tint(((abs(edge-11)<1.3)&(np.where(abs(x-w/2)/w>abs(y-h/2)/h,y,x)%9<6))*.7,
                     (222,195,143))
        if key=='tin':
            t *= (1+.14*np.cos(y*.47))[...,None]
            lab = (y>33+11*fine)&(y<150+17*fine)&(f+.35*fine>.42)
            tint(lab*.88,(178,149,99))
            tint((lab&((y<55)|(y>135)))*.94,(116,52,31))
            tint((lab&(y>63)&(y<71))*.88,(54,68,58))
            t *= (.66+.5*fine+.2*f)[...,None]
        if key=='rope':
            t *= (.9+.15*np.sin(x*.8+y*.31)+.08*np.sin(x*2+y*.7))[...,None]
        t = _add_grime_and_scratches(t,rng,rust_amount=.09 if key in ('steel','tin') else 0.,
                                      rust_color=(.33,.23,.155),
                                      dirt_amount=.39,scratches=45 if key in ('wall','steel') else 13)
        if key=='steel':
            t = .72*t+.28*np.array([.65,.645,.6])
            t *= (1+.05*np.sin(x*.9+f*5))[...,None]
        if key=='wall':
            tint(np.clip((27-edge+36*(fine-.5)+26*(f-.5))/24,0,1)*.81,(67,45,30))
            tint(np.clip((12-edge+15*(fine-.5))/5,0,1)*.72,(205,175,123))
            for _ in range(28):
                a = rng.uniform(0,w)
                b = rng.choice([0,h])
                for j in range(rng.integers(3,11)):
                    c,d = a+rng.uniform(-11,11),b+rng.uniform(2,12)*(1 if b<h/2 else -1)
                    line((a+1,b),(c+1,d),.6,(222,202,158),.56)
                    line((a,b),(c,d),.7,(43,31,23),.71)
                    a,b = c,d
            # Incisiones irregulares, cuatro palotes y un corte oblicuo.
            for row,count in enumerate((5,5,4)):
                for col in range(count):
                    a = 64+col*103+rng.uniform(-6,6)+row*4
                    b = 267-106*row+rng.uniform(-9,9)
                    for i in range(5):
                        p = a+i*17+rng.uniform(-3,2),b+rng.uniform(-7,6)
                        q = p[0]+rng.uniform(-6,12),b+rng.uniform(63,84)
                        if i==4: p,q = (a-13,b+7),(a+72,b+62)
                        last = p
                        cuts = []
                        for j in range(1,7):
                            pt = tuple(u+(v-u)*j/6+rng.uniform(-1.7,1.7) for u,v in zip(p,q))
                            r = (1.4 if j in (1,6) else 2.8)*rng.uniform(.73,1.25)
                            line(last,pt,r+3.4,(69,47,32),.24)
                            line((last[0]+2,last[1]-2),(pt[0]+2,pt[1]-2),r+1,(241,208,154),.84)
                            cuts.append((last,pt,r))
                            last = pt
                        for a1,a2,r in cuts: line(a1,a2,r,(32,23,16),.96)
            t *= (.88+.24*fine)[...,None]
        atlas[bot:bot+h,left:left+w,:3] = np.clip(t,0,1)
    im = bpy.data.images.new('T_'+NAME,1024,1024,alpha=False)
    im.pixels.foreach_set(atlas.ravel())
    im.file_format = 'JPEG'
    # pack() sobre una imagen generada la codificaría como PNG.
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp)/('T_'+NAME+'.jpg'))
        im.save(filepath=path,quality=80)
        bpy.data.images.remove(im)
        im = bpy.data.images.load(path)
        im.name = 'T_'+NAME
        im.pack()
        im.filepath = '//T_'+NAME+'.jpg'
    return im


def circle(x,y,z,r,n=10):
    return [(x+r*cos(tau*(i+.5)/n),y+r*sin(tau*(i+.5)/n),z) for i in range(n)]

def octagon(x,y,z,w,d,k=.16):
    return [(x+a*w,y+b*d,z) for a,b in
            [(-.5+k,-.5),(.5-k,-.5),(.5,-.5+k),(.5,.5-k),(.5-k,.5),(-.5+k,.5),(-.5,.5-k),(-.5,-.5+k)]]

def map2(points,axes):
    a = np.array(points)[:,axes]
    return (a-a.min(0))/np.maximum(np.ptp(a,axis=0),1e-8)

QUAD = [(0,0),(1,0),(1,1),(0,1)]

class Prop:
    def __init__(self):
        self.faces = []

    def face(self,p,t,uv=None):
        if uv is None:
            if len(p)==4: uv = QUAD
            else:
                axes = tuple(np.argsort(np.ptp(np.array(p),axis=0))[-2:][::-1])
                uv = map2(p,axes)
        x,y,w,h = RECT[t]
        self.faces.append((p,[((x+5+u*(w-10))/1024,(y+5+v*(h-10))/1024) for u,v in uv]))

    def bridge(self,a,b,t,wrap=False):
        n = len(a)
        for i in range(n):
            j = (i+1)%n
            if wrap:
                uv = [(i/n,0),((i+1)/n,0),((i+1)/n,1),(i/n,1)]
            else: uv = QUAD
            self.face([a[i],a[j],b[j],b[i]],t,uv)

    def loft(self,rings,tiles,bottom=None,top=None,wrap=False):
        if bottom: self.face(rings[0][::-1],bottom,map2(rings[0][::-1],(0,1)))
        for a,b,t in zip(rings,rings[1:],tiles):
            self.bridge(a,b,t,wrap)
        if top: self.face(rings[-1],top,map2(rings[-1],(0,1)))

    def panel(self,outline,front,back,t,side=None,uv=None):
        # Se extruye en Y. El contorno se puede inclinar, también su veta.
        if uv is None: uv = map2(outline,(0,1))
        aa = [(x,front(z) if callable(front) else front,z) for x,z in outline]
        bb = [(x,back(z) if callable(back) else back,z) for x,z in outline]
        if sum(a[0]*b[2]-a[2]*b[0] for a,b in zip(aa,aa[1:]+aa[:1]))<0:
            aa,bb,uv = aa[::-1],bb[::-1],uv[::-1]
        self.face(aa,t,uv)
        self.face(bb[::-1],side or t,uv[::-1])
        self.bridge(bb,aa,side or t)

    def beam(self,a,b,w,y,d,t,side=None,chips=False):
        x,z = a
        dx,dz = b[0]-x,b[1]-z
        r = w/math.hypot(dx,dz)
        uv = ([(0,.08),(.93,0),(.98,.09),(.94,.24),(1,.22),(.986,1),(.06,.98),(.03,.86),(0,.89)]
              if chips else QUAD)
        self.panel([(x+u*dx-(v-.5)*dz*r,z+u*dz+(v-.5)*dx*r) for u,v in uv],y-d/2,y+d/2,t,side,uv)

    def tube(self,path,r,t,n=4,closed=False,caps=False):
        # Transporte de la sección a lo largo de una curva en el plano frontal.
        rings = []
        for i,p in enumerate(path):
            a = path[i-1] if i or closed else p
            b = path[(i+1)%len(path)] if i<len(path)-1 or closed else p
            axis = (Vector(b)-Vector(a)).normalized()
            u = axis.cross(Vector((0,1,0))).normalized()
            v = axis.cross(u)
            rings.append([tuple(Vector(p)+r*(u*cos(j*tau/n)+v*sin(j*tau/n))) for j in range(n)])
        if closed: rings.append(rings[0])
        for a,b in zip(rings,rings[1:]): self.bridge(a,b,t)
        if caps:
            self.face(rings[0][::-1],t)
            self.face(rings[-1],t)

    def finish(self,name,mat,col):
        verts,polys,uvs,ids = [],[],[],{}
        for points,uv in self.faces:
            indices = []
            for p in points:
                key = tuple(round(float(c),7) for c in p)
                if key not in ids:
                    ids[key] = len(verts)
                    verts.append(key)
                indices.append(ids[key])
            polys.append(indices)
            uvs.extend(uv)
        v = np.array(verts)
        w,d,h,base = TARGETS[name]
        v = (v-v.min(0))/np.ptp(v,axis=0)*(w,d,h)+(-w/2,-d/2,base)
        me = bpy.data.meshes.new(name)
        me.from_pydata(v.tolist(),[],polys)
        assert not me.validate(verbose=True)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv',np.array(uvs,'f').ravel())
        me.materials.append(mat)
        me.update()
        ob = bpy.data.objects.new(name,me)
        col.objects.link(ob)
        me.calc_loop_triangles()
        assert min(f.area for f in me.loop_triangles)>1e-10
        print(name,len(me.loop_triangles),'tris')
        return ob

def colchon_mantas(b):
    rings = [octagon(0,0,z,w,d,.055) for z,w,d in
             [(0,1.84,.82),(.023,1.89,.87),(.089,1.89,.87),(.101,1.90,.88),(.119,1.84,.83)]]
    b.loft(rings,['hide','linen','rope','linen'],'linen','bed')
    # Almohada hundida con esquinas levantadas y vivo estrecho.
    pillow = []
    for z,w,d in [(.119,.36,.50),(.173,.47,.65),(.183,.47,.65),(.255,.37,.54)]:
        ring = octagon(-.649,.014,z,w,d,.125)
        pillow.append([(x+.15*y,y-.08*(x+.65),z+(.014 if i in (0,2,4,6) and z>.12 else 0))
                       for i,(x,y,z) in enumerate(ring)])
    b.loft(pillow,['linen','rope','linen'],'linen')
    for i,p in enumerate(pillow[-1]):
        b.face([p,pillow[-1][(i+1)%8],(-.65,.04,.218)],'linen')
    # Paño de abajo y manta de cuadros echada en diagonal con borde vuelto.
    for top in (False,True):
        rows = []
        cols = 11 if top else 8
        ys = [-.468,-.456,-.401,-.29,-.18,-.04,.118,.25,.369,.451,.463] if top else [-.448,-.442,-.395,-.21,.02,.21,.38,.441,.447]
        for j,y in enumerate(ys):
            row = []
            for i in range(cols):
                u = i/(cols-1)
                start = (-.223+.13*sin(7*y+1)+.19*y if top else -.28+.040*sin(10*y)+.086*y)
                end = .855+.037*sin(8*y) if top else .913+.014*sin(9*y)
                x = start+(end-start)*u
                if top:
                    x += .036*sin(i*3+4*y)*sin(pi*u)
                    z = .184+.020*sin(i*2.43+j*.78)+.015*cos(i*1.1-j*1.82)
                    z += (.090 if i==1 else .033 if i in (0,2) else 0)+.033*max(0,sin(j*2.7+i))
                    if j==0: z = .024+.022*(1+sin(11*x))
                    if j==1: z = .158+.008*sin(20*x)
                    if j==len(ys)-1: z = .029+.017*sin(13*x)
                else:
                    z = .134+.009*sin(i*2+j)
                    if j in (0,len(ys)-1): z = .070+.013*cos(16*x)
                row.append((x,y,z))
            rows.append(row)
        for j,(a,c) in enumerate(zip(rows,rows[1:])):
            for i in range(cols-1):
                pts = [a[i],a[i+1],c[i+1],c[i]]
                b.face(pts,'rug' if top else 'wool', [((i+u)/(cols-1),(j+v)/(len(ys)-1)) for u,v in QUAD])
        # Remate del dobladillo y caída de los dos costados.
        for k in (0,-1):
            for j,(a,c) in enumerate(zip(rows,rows[1:])):
                p,q = a[k],c[k]
                def hem(p): return (p[0]+(.02 if k==0 else -.018),p[1],min(p[2]-.009,.132 if top else .119))
                face = [p,q,hem(q),hem(p)]
                b.face(face if k==0 else face[::-1],'wool' if not top else 'rug')


def latas_velas(b):
    # Lata volcada, lata con la tapa doblada hacia atrás y otra vacía.
    for x,y,r,h,down in [(-.222,-.05,.074,.144,True),(-.092,.108,.085,.143,False),(.11,.15,.070,.117,False)]:
        def ring(radius,z):
            pts = circle(0,0,z,radius,10)
            if down: return [(x+a+.20*c,y-c+.20*a,r*1.05+v) for a,v,c in pts]
            return [(x+a,y+v,c) for a,v,c in pts]
        rings = [ring(r,0),ring(r,h-.009),ring(r*1.05,h),ring(r*.93,h),ring(r*.93,.006)]
        if down:
            rings.insert(0,ring(r*1.05,-.006))
        b.loft(rings,(['steel'] if down else [])+['tin','steel','steel','iron'],'steel','iron',True)
    x,y = -.092,.108
    lid = [(x+a,y+.082+.47*(v+.074),.143+.67*(v+.074)) for a,v,z in circle(0,0,0,.078)]
    b.face(lid,'steel',map2(lid,(0,1)))
    # Cuchara de mango hundido. La concavidad recoge la luz por facetas.
    b.beam((-.066,.006),(-.174,.184),.013,.084,.007,'steel')
    bowl = [(-.191+.021*cos(a)-.018*sin(a),.084,.206+.012*cos(a)+.031*sin(a)) for a in [i*tau/9 for i in range(9)]]
    for i,p in enumerate(bowl):
        b.face([p,bowl[(i+1)%9],(-.191,.096,.206)],'steel')
    for j,(x,y,r,h) in enumerate([(.204,-.048,.044,.126),(.08,-.128,.048,.064),(.256,-.153,.032,.038)]):
        n = 8
        def wax(z,r): return circle(x,y,z,r,n)
        base = [(x+(a-x)*s,y+(v-y)*s,.003) for i,(a,v,z) in enumerate(wax(0,r*1.43))
                for s in [1+.22*sin(i*4+j)]]
        lip = [(a,v,z+.008*sin(2.2*i+j)) for i,(a,v,z) in enumerate(wax(h,r))]
        b.loft([[(a,v,0) for a,v,z in base],base,wax(.006,r),lip,wax(h-.009,r*.61)],
               ['linen']*4,None,'rope',True)
        b.tube([(x,y,h-.01),(x-.004,y,h+.014)],.0038,'iron',4,caps=True)
        for i in (4,6):
            a,v,z = lip[i]
            b.loft([circle(a,v,z-.38*h,.004,4),circle(a,v,z-.004,.008,4)],['linen'],'linen','linen')

def mochila(b):
    # Lona abombada, abertura oscura, fuelle y solapa a medio cerrar.
    rings = [octagon(x,y,z,w,d,.19) for x,y,z,w,d in
             [(0,0,0,.31,.20),(0,-.013,.049,.37,.24),(-.008,.008,.296,.35,.228),
              (.009,.036,.376,.315,.194),(.009,.036,.387,.316,.195),
              (.009,.036,.381,.277,.161),(.005,.023,.30,.25,.133)]]
    b.loft(rings,['hide','bag','bag','hide','hide','iron'],'hide','iron')
    # Asa y correas para los hombros, arqueadas sobre el dorso.
    b.tube([(-.07,.112,.388),(-.054,.117,.477),(.048,.117,.486),(.071,.114,.39)],.016,'hide')
    for s in (-1,1):
        path = [(s*.10,.103,.375),(s*.117,.152,.336),(s*.158,.166,.182),(s*.18,.111,.061),(s*.136,.029,.042)]
        for p,q in zip(path,path[1:]):
            b.face([(p[0]-.023,*p[1:]),(p[0]+.023,*p[1:]),(q[0]+.023,*q[1:]),(q[0]-.023,*q[1:])],'hide')
    flap = []
    for y,z,w,dx in [(.133,.355,.267,0),(.128,.443,.30,0),(.037,.473,.327,.011),(-.034,.469,.324,.024),(-.061,.44,.277,.032)]:
        flap.append([(dx+w*u,y,z+.08*u*w-.018*abs(u)) for u in (-.5,0,.5)])
    for j,(a,c) in enumerate(zip(flap,flap[1:])):
        for i in range(2):
            b.face([a[i],c[i],c[i+1],a[i+1]],'bag')
    for s in (-1,1):
        x = .098*s
        b.panel([(x-.016,.235),(x+.016,.235),(x+.024,.35),(x-.008,.35)],
                lambda z:-.132+.26*(z-.235),lambda z:-.119+.26*(z-.235),'hide')
        b.panel([(x-.008,.339),(x+.024,.339),(x+.044,.443+s*.008),(x+.012,.443+s*.008)],
                lambda z:-.106+.32*(z-.339),lambda z:-.089+.32*(z-.339),'hide')
        for z,w,d,t in [(.335,.051,.012,'rope'),(.335,.032,.006,'iron')]:
            b.beam((x+.008,z-w*.43),(x+.008,z+w*.43),w,-.115 if t=='rope' else -.124,d,t)
        # Bolsillos laterales con tapa.
        side = [octagon(s*.18,-.008,z,w,d) for z,w,d in
                [(.035,.072,.118),(.21,.103,.154),(.236,.094,.15)]]
        b.loft(side,['bag','hide'],'hide','bag')
    pouch = [octagon(.004,y,z,w,d,.12) for y,z,w,d in
             [(-.128,.039,.246,.067),(-.144,.067,.273,.096),(-.14,.203,.271,.092),
              (-.144,.224,.277,.099),(-.123,.256,.251,.071)]]
    b.loft(pouch,['hide','bag','hide','bag'],'hide','bag')
    b.beam((-.106,.158),(.107,.158),.014,-.192,.008,'iron')
    b.beam((.069,.163),(.057,.122),.014,-.202,.012,'rope')
    b.beam((-.073,.222),(-.079,.173),.015,-.195,.018,'steel')

def herramientas_colgadas(b):
    for z in (.708,.855):
        b.beam((-.70,z),(.70,z),.14,.039,.042,'wood' if z>.8 else 'paint','hide',True)
    def tool(x,pts,t,y=-.008,d=.029):
        b.panel([(x+u,v) for u,v in pts],y-d/2,y+d/2,t)
    for x,z in [(-.532,.752),(-.324,.735),(.079,.796),(.503,.773)]:
        b.beam((x,z-.015),(x,z+.018),.035,-.01,.072,'iron')
    # Llave ajustable, boca abierta y tornillo sin fin.
    x = -.532
    tool(x,[(-.026,.144),(.018,.142),(.031,.18),(.015,.562),(.038,.645),
            (.082,.685),(.088,.73),(.054,.77),(.016,.73),(-.041,.775),
            (-.003,.842),(-.05,.829),(-.102,.773),(-.089,.687),(-.037,.638),
            (-.018,.558),(-.041,.17)],'steel')
    b.beam((x-.012,.20),(x,.577),.014,-.025,.006,'iron')
    b.beam((x-.046,.684),(x+.028,.651),.041,-.029,.015,'iron')
    for i in range(3):
        b.beam((x-.034+.019*i,.663-.008*i),(x-.02+.019*i,.696-.008*i),.01,-.04,.01,'steel')
    # Martillo de uña.
    x = -.246
    b.beam((x-.034,.204),(x,.814),.055,-.002,.038,'wood','hide')
    b.beam((x-.037,.187),(x-.026,.402),.069,-.002,.046,'hide')
    tool(x,[(-.135,.729),(-.098,.729),(-.086,.75),(-.047,.75),(-.037,.73),(.039,.73),
            (.084,.747),(.144,.699),(.121,.765),(.073,.808),(-.04,.823),
            (-.056,.801),(-.09,.801),(-.10,.818),(-.135,.818)],'steel',-.01,.055)
    # Serrucho con hueco real en la empuñadura.
    x = .079
    tooth = [(.058+.062*i/26+(.023 if i%2 else 0),.028+.624*i/26) for i in range(27)]
    tool(x,[(-.044,.018)]+tooth+[(-.088,.685)],'steel',.002,.016)
    tool(x,[(-.111,.628),(.145,.616),(.12,.71),(-.11,.729)],'hide',-.007,.045)
    tool(x,[(-.11,.707),(-.084,.87),(.084,.861),(.12,.696),(.067,.701),
            (.04,.809),(-.043,.817),(-.055,.714)],'wood',-.006,.042)
    # Madeja de cuerda con vuelta de amarre y dos cabos libres.
    for k in range(3):
        path = [(.478+(.125-.023*k)*cos(a)+.025*sin(a),-.013-.016*k,
                 .472+(.327-.022*k)*sin(a)) for a in [tau*i/11 for i in range(11)]]
        b.tube(path,.014,'rope',3,True)
    b.tube([(.435,-.035,.735),(.371,-.041,.482),(.419,-.044,.202),(.378,-.046,0)],.013,'rope',4,caps=True)
    b.tube([(.438,-.028,.748),(.485,-.028,.527),(.452,-.03,.35)],.014,'rope',4,caps=True)
    for i,z in enumerate((.682,.703,.724,.745)):
        b.beam((.372+.009*i,z),(.606-.007*i,z+.014),.020,-.032,.075,'rope' if i!=2 else 'hide')


def marcas_pared(b):
    outline = [(-.798,.038),(-.71,.006),(-.41,.012),(-.369,.043),(-.357,.017),
               (.183,0),(.594,.02),(.65,.064),(.647,.025),(.761,.036),(.794,.116),
               (.782,.24),(.8,.318),(.792,.802),(.754,.839),(.799,.832),
               (.788,.96),(.61,.985),(.585,.951),(.564,.99),(.115,1),(-.398,.981),
               (-.568,.995),(-.721,.978),(-.78,.895),(-.8,.455),(-.764,.388),(-.797,.399)]
    b.panel(outline,-.011,.015,'wall','wood')
    for x in (-.718,.718):
        for z in (.089,.91):
            b.panel([(x+.017*cos(i*tau/6),z+.017*sin(i*tau/6)) for i in range(6)],-.015,-.011,'iron')

def barricada(b):
    # Travesaños clavados al muro, dos diagonales y una silla calzada contra ellos.
    for i,(z,dz) in enumerate([(.24,.06),(.783,-.128),(1.31,.09)]):
        b.beam((-.65,z),(.65,z+dz),.195,.226,.048,'paint' if i==1 else 'wood','hide',True)
    b.beam((-.55,.045),(.464,1.45),.178,.178,.048,'wood','hide',True)
    b.beam((.53,.053),(-.527,1.415),.154,.13,.048,'paint','hide',True)
    # Silla: un pie delantero quebrado, listón astillado y peldaño suelto.
    chair = Prop()
    for s in (-1,1):
        x = .231*s
        chair.beam((x,0),(x,1.044),.056,.17,.056,'wood','hide')
        if s<0: chair.beam((x,-.107),(x,.486),.058,-.206,.058,'wood','hide')
        else:
            chair.panel([(x-.03,.488),(x-.03,.232),(x-.018,.248),(x-.003,.183),
                         (x+.009,.237),(x+.027,.212),(x+.029,.48)],-.235,-.177,'wood','hide')
        chair.beam((x,.392),(x,.458),.041,-.017,.41,'hide')
    for z,y in [(.407,-.203),(.165,.17)]:
        chair.beam((-.23,z),(.23,z),.054,y,.041,'wood','hide')
    chair.beam((-.25,.978),(.25,.978),.134,.166,.056,'wood','hide',True)
    chair.beam((-.23,.644),(.23,.644),.064,.17,.048,'wood','hide')
    for x in (-.126,-.006,.115):
        if x>0:
            chair.panel([(x-.032,.647),(x-.022,.82),(x,.782),(x+.026,.843),(x+.031,.646)],.15,.186,'wood')
        else: chair.beam((x,.65),(x+.012,.935),.047,.17,.033,'wood','hide')
    for i in range(3):
        chair.beam((-.264,.479),(.264,.479),.055,-.167+.165*i,.161,'paint' if i==1 else 'wood','hide')
    # Transformación rígida de la silla. El respaldo toca la diagonal delantera.
    def lean(p):
        x,y,z = p
        return (x-.154,y*cos(.24)+z*sin(.24)-.33,max(0,z*cos(.24)-y*sin(.24)+.039))
    for face,uv in chair.faces:
        b.faces.append(([lean(p) for p in face],uv))
    b.beam((.126,.0275),(.428,.0275),.055,-.505,.055,'wood','hide')

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--seed',type=int,default=42)
    cli.add_argument('--blend',type=Path,default=HERE/(NAME+'.blend'))
    cli.add_argument('--glb',type=Path,default=HERE.parents[1]/'public'/'models'/(NAME+'.glb'))
    opts = cli.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = 'NONE'
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.render.fps = 30
    col = bpy.data.collections.new(NAME)
    sc.collection.children.link(col)
    mat = bpy.data.materials.new('M_'+NAME)
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED')
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = texture(opts.seed)
    tex.location = (-430,200)
    nt.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
    shader.inputs['Roughness'].default_value = .84
    shader.inputs['Metallic'].default_value = .055
    # Las dos caras de los paños, la cuchara y la tapa son visibles.
    mat.use_backface_culling = False
    objects = []
    for build in [colchon_mantas,latas_velas,mochila,herramientas_colgadas,marcas_pared,barricada]:
        b = Prop()
        build(b)
        objects.append(b.finish(build.__name__,mat,col))
    total = sum(len(ob.data.loop_triangles) for ob in objects)
    print('TOTAL',total)
    assert total<=3000
    cursor = -(sum(spec[0] for spec in TARGETS.values())+.32*(len(objects)-1))/2
    for ob in objects:
        w = TARGETS[ob.name][0]
        ob.location.x = cursor+w/2
        cursor += w+.32
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            space = area.spaces.active
            space.shading.color_type = 'TEXTURE'
            space.overlay.show_floor = False
            space.region_3d.view_distance = 7.3
            space.region_3d.view_location = (0,0,.85)
            space.region_3d.view_rotation = Vector((0,1,-.42)).to_track_quat('-Z','Y')
    bpy.ops.wm.save_as_mainfile(filepath=str(opts.blend.resolve()))
    # Disposición en fila solo para el archivo editable. En el juego cada raíz
    # se posiciona por separado, sin transformaciones que hornear al fusionar.
    for ob in objects: ob.location = (0,0,0)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(opts.glb.resolve()),export_format='GLB',
        export_yup=True,export_normals=True,export_texcoords=True,export_tangents=False,
        export_animations=False,export_cameras=False,export_lights=False,export_image_format='JPEG',
        export_jpeg_quality=80,export_image_quality=80,export_draco_mesh_compression_enable=False,
        export_meshopt_compression_enable=False)
    size = opts.glb.stat().st_size
    print('GLB',size,'bytes')
    assert size<=450000

if __name__=='__main__':
    main()

