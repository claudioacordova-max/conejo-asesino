"""El día en que todos se fueron. Blender 5.3, unidades en metros, frente -Y.

blender -b --factory-startup --python-exit-code 1 -P build_tema_oficina.py
Opcionales después de -- : --blend ruta.blend --glb ruta.glb --seed 42
"""

import argparse
import json
import math
import random
import struct
import sys
import tempfile
from math import sin, cos, pi, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

TEX = 1024
TILES = {}
INK = ['lacre', 'petroleo', 'ocre']
# Ruido de valor y pátina de kit_oficina.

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



def paint(rng, w, h, rgb, kind):
    y, x = np.mgrid[:h, :w].astype(np.float32)
    x, y = x / w, y / h
    u, v = (x*w-5)/(w-10), (y*h-5)/(h-10)
    mottling = _fbm(rng, h, w, [(4, 6, .4), (12, 14, .3), (34, 45, .2), (79, 97, .1)])
    grain = rng.normal(0, .036, (h, w))
    rough = mottling + grain
    img = np.ones((h, w, 3)) * rgb

    def print_ink(mask, col, opacity=1):
        t = (np.clip(mask, 0, 1)*opacity)[..., None]
        img[:] = img*(1-t) + t*np.array(col)

    def rings(px, py, r, ratio, strength):
        d = np.hypot((u-px)*ratio, v-py) / r + (rough-.5)*.19
        print_ink(np.exp(-((d-1)/.085)**2)*.8 + .23*(d<1), (81, 49, 24), strength)

    def star(a, b, s, col, ratio=1):
        dx, dy = (u-a)*ratio, v-b
        p = np.arctan2(dx, dy)
        radius = .43 / np.cos((p % (tau/5) - pi/5)*1.75)
        print_ink(np.hypot(dx, dy) < radius*s, col, .88)

    cream = (235, 206, 143)
    if kind in ('mantel','faldon'):
        d = np.minimum.reduce((2*u, 2-2*u, v, 1-v)) if kind=='mantel' else v
        print_ink((abs(d-.08)<.012) | (abs(d-.11)<.005), (108,58,39), .76)
        # Marcas de antiguos pliegues de embalaje, cercos de café y derrames secos.
        for a in (.25,.5,.75):
            img *= (1-.13*np.exp(-((u-a)/.004)**2)+.1*np.exp(-((u-a-.006)/.004)**2))[...,None]
        if kind=='mantel':
            for args in [(.32,.23,.086,2,.89),(.336,.24,.083,2,.38),(.76,.69,.074,2,.87),
                         (.13,.6,.063,2,.8),(.65,.22,.057,2,.65)]:
                rings(*args)
            img *= (1-.16*np.exp(-((v-.5)/.008)**2))[...,None]
        else:
            img *= (.78+.22*np.minimum(1,v*6)+.084*np.sin(87*u+3*mottling))[...,None]
        for _ in range(8):
            a,b = rng.random(2)
            d = np.hypot((u-a)*w/h,v-b)+rough*.13
            print_ink(np.clip((rng.uniform(.09,.25)-d)*25,0,1),(91,57,30),rng.uniform(.18,.58))
            for _ in range(7):
                dx,dy = rng.normal(0,.108,2)
                print_ink(np.hypot((u-a)*w/h-dx,v-b-dy)<rng.uniform(.005,.027),(73,44,27),.5)
    elif kind == 'rejilla':
        strips = ((u*24)%1 < .62) & (u>.06) & (u<.94)
        mask = ((v>.56)&(v<.88)) | ((v>.41)&(v<.51))
        print_ink(strips & mask, (41,32,23), .93)
        print_ink(((u*24)%1 >.84) & mask, (223,206,173), .55)
    elif kind in ('torta', 'corte'):
        t = v + .075*(mottling-.5)
        print_ink((abs(t-.31)<.046)|(abs(t-.6)<.04), (204,161,106))
        lip = .87 if kind=='corte' else .79-.19*(.5+.5*np.cos(6*pi*u))**3
        print_ink(t>lip, (224,196,151))
        print_ink((t<.095), (61,34,22))
        img *= (1+grain*2.7)[...,None]
    elif kind == 'vaso':
        print_ink((abs(v-.23)<.04)|(abs(v-.8)<.016)|(abs(v-.32)<.012), (121,58,41))
        for a in (.15,.5,.85):
            star(a,.56,.145,(131,64,46))
    elif kind == 'latex':
        # Pliegues radiales que convergen en la boquilla del globo.
        t = u*12+.22*np.sin(v*8+u*21)+.14*rough
        f = np.abs((t%1)-.5)
        img *= (.81+.26*np.sin(v*pi) + (np.exp(-((f-.14)/.09)**2)*.3
                -.46*np.exp(-(f/.09)**2)) * (1-np.clip(v*1.55,0,1)))[...,None]
        print_ink(np.hypot((u-.3)*2.4,v-.68)<.09, (238,212,169), .32)
        if rgb[0]==155:
            star(.75,.56,.197,(215,175,112),1.83)
    elif kind == 'bandera':
        d = np.minimum(v*.5-abs(u-.5), 1-v)
        print_ink((d<.009) | (abs(d-.039)<.005), cream, .79)
        star(.5,.61,.196,cream)
        print_ink((abs(v-.9)<.014),cream,.76)
    elif kind == 'gorro':
        print_ink((abs(v-.072)<.046)|(abs(v-.16)<.012)|(abs(v-.83)<.02),cream)
        for j in range(5):
            star(.1+.2*j, .36+.19*(j%2), .092, cream)
            print_ink(np.hypot(u-.1-.2*j, v-.7+.38*(j%2))<.027,cream)
    elif kind == 'glaseado':
        rings(.5,.5,.415,1,.48)
        for _ in range(16):
            a,b=rng.random(2)
            print_ink(_seg_dist(u,v,a,b,a+rng.normal(0,.08),b+rng.normal(0,.08))<.005,(109,69,39),.53)
    # Desconchados, arañazos y polvo. Las orillas del papel pierden tinta.
    edge = np.minimum.reduce((u,v,1-u,1-v))
    print_ink((edge < .022+rough*.027)&(rough>(.68 if kind=='latex' else .53)),(219,191,143),.55)
    for _ in range(w//15):
        a,b = rng.random(2)
        print_ink(_seg_dist(u,v,a,b,a+rng.normal(0,.074),b+rng.normal(0,.058))<.0028,(238,212,164),.4)
    img *= (.73+.52*mottling+grain)[...,None]
    print_ink(rough<.215, (64,38,21),.5)
    return _add_grime(img/255, rng, strength=.43, spots=13).clip(0,1)


def make_texture(seed):
    rng = np.random.default_rng(seed)
    atlas = np.ones((TEX,TEX,4), np.float32)

    def tile(key,x,y,w,h,col,kind=None):
        TILES[key] = (x+5,y+5,w-10,h-10)
        atlas[y:y+h,x:x+w,:3] = paint(rng,w,h,col,kind or key)

    tile('mantel',0,768,512,256,(195,170,128))
    tile('faldon',0,640,512,128,(189,164,127))
    tile('torta',0,512,256,128,(108,61,36))
    tile('corte',256,512,128,128,(125,74,41))
    tile('vaso',384,512,128,128,(202,182,143))
    tile('plastico',512,768,256,256,(167,150,119))
    tile('rejilla',768,768,256,256,(150,133,104))
    for i,(name,c) in enumerate([
        ('papel',(213,191,151)),('metal',(82,78,64)),('carbon',(39,32,25)),('oro',(190,142,71)),
        ('miga',(99,57,36)),('glaseado',(226,195,147)),('sombra',(119,100,72)),('goma',(59,55,48))]):
        tile(name,512+i%4*128,512+i//4*128,128,128,c)
    for i,col in enumerate([(155,66,51),(64,103,115),(190,136,52)]):
        tile(INK[i],256*i,256,256,256,col,'latex')
        tile('b'+INK[i],256*i,0,256,256,col,'bandera')
        if i<2:
            tile('g'+INK[i],768,256*i,256,256,col,'gorro')
    name='T_tema_oficina'
    im=bpy.data.images.new(name,TEX,TEX,alpha=False)
    im.pixels.foreach_set(atlas.clip(0,1).ravel())
    im.file_format='JPEG'
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/(name+'.jpg')
        im.filepath_raw=str(path)
        im.save(quality=77)
        bpy.data.images.remove(im)
        im=bpy.data.images.load(str(path))
        im.name=name
        im.pack()
        im.filepath='//'+path.name
    return im


def material(name, im=None):
    mat=bpy.data.materials.new(name)
    nt=mat.node_tree
    shader=next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED')
    shader.inputs['Roughness'].default_value=.84 if im else .32
    if im:
        tex=nt.nodes.new('ShaderNodeTexImage')
        tex.image=im
        tex.location=(-480,230)
        nt.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
    else:
        shader.inputs['Base Color'].default_value=(.008,.011,.010,1)
    return mat


# Constructor por objeto con UV por esquina. Las láminas de papel se ven por ambas caras.
QUAD=[(0,0),(1,0),(1,1),(0,1)]


class KitBuilder:
    def __init__(self, seed):
        self.verts={}
        self.faces=[]
        self.uv=[]
        self.rng=random.Random(seed)

    def face(self,pts,tile,uv=None):
        p=[tuple(v) for v in pts]
        self.faces.append([self.verts.setdefault(v,len(self.verts)) for v in p])
        if tile is None:
            self.uv.extend(uv)
            return
        if uv is None:
            # Proyección plana de cada pieza en una fracción del atlas.
            a,b,c=map(Vector,p[:3])
            n=(b-a).cross(c-a)
            i,j=[k for k in range(3) if k!=max(range(3),key=lambda k:abs(n[k]))]
            coords=[]
            for k in (i,j):
                m=min(q[k] for q in p)
                size=max(q[k] for q in p)-m
                scale=min(.92,.28+size*1.6)
                offset=self.rng.uniform(0,1-scale)
                coords.append([offset+scale*(q[k]-m)/max(size,1e-8) for q in p])
            uv=zip(*coords)
        x,y,w,h=TILES[tile]
        self.uv.extend([((x+u*w)/TEX,(y+v*h)/TEX) for u,v in uv])

    def bridge(self,low,high,tile,span=None,repeat=1,closed=True):
        count=len(low) if closed else len(low)-1
        for i in range(count):
            j=(i+1)%len(low)
            uv=None
            if span:
                a,b=span
                u=(i%repeat)/repeat
                v=(i%repeat+1)/repeat
                uv=[(u,a),(v,a),(v,b),(u,b)]
            self.face([low[i],low[j],high[j],high[i]],tile,uv)

    def box(self,center,dims,tile,angle=0):
        x,y,z=center
        a,b,c=[s/2 for s in dims]
        def ring(h):
            return [(x+i*cos(angle)-j*sin(angle),y+i*sin(angle)+j*cos(angle),z+h)
                    for i,j in [(-a,-b),(a,-b),(a,b),(-a,b)]]
        lo,hi=ring(-c),ring(c)
        self.face(lo[::-1],tile)
        self.bridge(lo,hi,tile)
        self.face(hi,tile)

    def rod(self,p,q,r,tile,n=5,r2=None,cap=True):
        a,b=Vector(p),Vector(q)
        axis=(b-a).normalized()
        u=axis.orthogonal().normalized()
        v=axis.cross(u)
        radial=[u*cos(i*tau/n)+v*sin(i*tau/n) for i in range(n)]
        lo=[a+d*r for d in radial]
        hi=[b+d*(r if r2 is None else r2) for d in radial]
        self.bridge(lo,hi,tile)
        if cap:
            self.face(lo[::-1],tile)
            self.face(hi,tile)

    def ribbon(self,path,width,tile,front=False):
        p=list(map(Vector,path))
        axis=Vector((0,-1,0) if front else (0,0,1))
        edges=[]
        for i,v in enumerate(p):
            t=(p[min(i+1,len(p)-1)]-p[max(i-1,0)]).normalized()
            d=axis.cross(t).normalized()*width*.5
            edges.append((v-d,v+d))
        for a,b in zip(edges,edges[1:]):
            self.face([a[0],b[0],b[1],a[1]],tile)

    def finish(self,name,mat,offset,parent=None):
        me=bpy.data.meshes.new(name)
        vertices=np.array(list(self.verts))
        if parent is None:
            center=(vertices.min(axis=0)+vertices.max(axis=0))*.5
            center[2]=vertices[:,2].min()
            vertices-=center
        me.from_pydata(vertices.tolist(),[],self.faces)
        assert not me.validate(), name
        layer=me.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv',np.array(self.uv,dtype=np.float32).ravel())
        me.materials.append(mat)
        me.update()
        obj=bpy.data.objects.new(name,me)
        bpy.context.collection.objects.link(obj)
        obj.parent=parent
        obj.location=offset
        print(name, len(me.loop_triangles), 'tris', tuple(round(v,4) for v in obj.dimensions))
        return obj


def ring(x,y,z,r,n,angle=0,ry=None):
    return [(x+r*cos(angle+i*tau/n),y+(ry if ry else r)*sin(angle+i*tau/n),z) for i in range(n)]


def plate(b,x,y,r,n):
    base=ring(x,y,.7506,r*(.90 if n==16 else .75),n)
    edge=ring(x,y,.768,r,n)
    b.face(base,'papel')
    b.bridge(ring(x,y,.75,r*.71,n),base,'sombra')
    b.bridge(base,edge,'papel')
    b.bridge(edge,ring(x,y,.768,r*1.055,n),'oro')


def table(b):
    # Bastidores en tijera, travesaños y pivotes de acero oxidado.
    b.box((0,0,.722),(1.54,.747,.05),'sombra')
    for y in (-.297,.297):
        for sign in (-1,1):
            a=sign*.59
            d=y+sign*.023
            b.rod((a,d,.022),(-a,d,.696),.025,'metal',6)
            b.box((a,d,.019),(.094,.065,.038),'goma')
        b.rod((0,y-.057,.359),(0,y+.057,.359),.037,'sombra',8)
    for sign in (-1,1):
        b.rod((sign*.5,-.297+sign*.023,.073), (sign*.5,.297+sign*.023,.073),.015,'metal')
    # Mantel continuo con orillas dobladas y rasgadas en los pliegues.
    b.face([(-.78,-.38,.75),(.78,-.38,.75),(.78,.38,.75),(-.78,.38,.75)],'mantel',QUAD)
    corners=[(-.78,-.38),(.78,-.38),(.78,.38),(-.78,.38)]
    for k,(x,y) in enumerate(corners):
        xx,yy=corners[(k+1)%4]
        length=math.hypot(xx-x,yy-y)
        top,hem=[],[]
        folds=[0,.033,.075,.19,.31,.37,.38,.405,.57,.68,.78,.88,.91,.955,1] if k%2==0 else [0,.09,.24,.5,.72,.93,1]
        for i,t in enumerate(folds):
            a,c=x+(xx-x)*t,y+(yy-y)*t
            top.append((a,c,.75))
            f=.011+(.012 if i%2 else -.009)
            h=.564+.046*sin(t*5+k)+b.rng.uniform(-.025,.024)
            if t==.38:
                h+=.081
            if i in (0,len(folds)-1):
                hem.append((math.copysign(.804,a),math.copysign(.405,c),.444+.021*(a>0)))
            else:
                hem.append((a+(yy-y)/length*f,c-(xx-x)/length*f,h))
        for i,(u,v) in enumerate(zip(folds,folds[1:])):
            b.face([hem[i],hem[i+1],top[i+1],top[i]],'faldon',[(u,0),(v,0),(v,1),(u,1)])

    # Falta un sector grande. El glaseado se descascara a lo largo del corte.
    x,y=-.06,.035
    plate(b,x,y,.228,16)
    angles=[-.54+i*.32 for i in range(13)]
    radii=[.19+b.rng.uniform(-.007,.007) for _ in angles]
    bottom=[(x+r*cos(t),y+r*sin(t),.7506) for t,r in zip(angles,radii)]
    top=[(a,c,.887+b.rng.uniform(-.005,.005)) for a,c,_ in bottom]
    b.bridge(bottom,top,'torta',(0,1),4,False)
    middle=(x-.025,y+.025,.884)
    for i in range(len(top)-1):
        p=[middle,top[i],top[i+1]]
        b.face(p,'glaseado',[(.5+(a-x)/.41,.5+(c-y)/.41) for a,c,_ in p])
    for j in (0,-1):
        p=[(middle[0],middle[1],.7506),bottom[j],top[j],middle]
        b.face(p if j==0 else p[::-1],'corte',QUAD if j==0 else QUAD[::-1])
    for i in range(0,13,2):
        a,c,h=top[i]
        b.rod((.92*a+.08*x,.92*c+.08*y,h-.006),(.92*a+.08*x,.92*c+.08*y,h+.014),.021,'papel',5,.011)
    # Restos de cobertura caídos sobre la bandeja.
    for dx,dy,r in [(.07,-.106,.018),(-.088,-.127,.022),(.048,-.125,.011)]:
        b.rod((x+dx,y+dy,.7506),(x+dx+.005,y+dy,.76),r,'sombra',5,r*.6)
    for dx,dy,lean,h,color in [(-.104,.03,-.018,.977,0),(-.018,.109,.008,.989,2),(.092,.048,.024,.966,1)]:
        a,c=x+dx,y+dy
        b.rod((a,c,.879),(a+lean,c,h),.011,INK[color],6,.0095)
        b.rod((a+lean,c,h),(a+lean+.005,c,h+.012),.0028,'carbon',3)
    for a,c in [(-.517,-.122),(.448,.157),(.386,-.19)]:
        plate(b,a,c,.125,10)
    for a,c,h in [(-.648,.182,.119),(-.332,.227,.107),(.626,-.07,.123)]:
        lo=ring(a,c,.75,.039,9)
        hi=ring(a,c,.75+h,.053,9)
        b.bridge(lo,hi,'vaso',(0,1),3)
        b.bridge(hi,ring(a,c,.755+h,.055,9),'papel')
        b.face(ring(a,c,.754,.0395,9),'sombra')
    for a,c,z in [(-.507,-.13,.751),(.446,.155,.751),(.391,-.184,.751),
                  (-.05,-.088,.751),(.163,-.154,.75),(.25,.117,.75)]:
        for _ in range(4):
            px=a+b.rng.uniform(-.045,.045)
            py=c+b.rng.uniform(-.029,.029)
            r=b.rng.uniform(.005,.021)
            base=ring(px,py,z,r,3,b.rng.random())
            for i in range(3):
                b.face([base[i-1],base[i],(px,py,z+r*.84)],'miga')


def balloon_floor(b):
    # Cinco cámaras de látex vencidas. Cada contorno se estrecha en el nudo.
    blobs=[(-.344,.13,.149,.106,1.25,.85,0),(-.05,.228,.156,.191,.35,.80,1),
           (.302,.102,.157,.093,-.91,.86,2),(-.175,-.151,.165,.076,-2.33,.82,2),
           (.181,-.182,.165,.104,-2.02,.77,0)]
    for idx,(x,y,r,h,angle,aspect,color) in enumerate(blobs):
        def pt(a,c,z):
            return (x+a*cos(angle)-c*sin(angle),y+c*cos(angle)+a*sin(angle),z)
        # Costillas desiguales y pequeños hundimientos en la corona.
        n=12
        rim,shoulder,cap=[],[],[]
        for i in range(n):
            t=i*tau/n
            k=.98 if i%2 else .90
            a=r*cos(t)*(1.23 if i==0 else 1)
            c=r*aspect*sin(t)*(1-.29*cos(t))
            rim.append(pt(a*k,c*k,0 if i%3 else .006))
            shoulder.append(pt(a*.969,c*1.046,h*(.36+.13*(i%2))*(1-.66*cos(t))))
            cap.append(pt(a*.56-r*.19,c*.64,h*(.803-.079*(i%2)-.184*cos(t)+.056*sin(3*t+idx))))
        tile=INK[color]
        b.bridge(rim,shoulder,tile,(0,.28),n)
        b.bridge(shoulder,cap,tile,(.28,.72),n)
        for i in range(n):
            b.face([cap[i-1],cap[i],pt(-r*.23,0,h*(1.035 if idx==1 else .84))],tile,[(.36,.66),(.59,.66),(.5,.95)])
        b.face(rim[::-1],tile)
        start=pt(1.07*r,0,.014)
        knot=pt(1.31*r,0,.017)
        b.rod(start,knot,.007,tile,5,.017)
        b.rod(start,pt(1.14*r,0,.015),.014,'oro',6,.014)
        trails=[
            [(-.332,.337),(-.422,.373),(-.496,.336),(-.47,.299),(-.424,.312),(-.449,.349)],
            [(.177,.33),(.23,.388),(.32,.398),(.412,.35),(.448,.27),(.493,.285)],
            [(.478,-.11),(.49,-.217),(.403,-.291),(.32,-.288),(.333,-.345),(.408,-.365)],
            [(-.351,-.352),(-.442,-.314),(-.476,-.205),(-.401,-.133),(-.365,-.166),(-.404,-.205)],
            [(-.013,-.393),(-.12,-.366),(-.128,-.322),(-.083,-.312),(-.048,-.352)]]
        b.ribbon([pt(1.115*r,0,.009)]+[(a,c,.001+.003*(i%2)) for i,(a,c) in enumerate(trails[idx])],.011,'papel' if idx%2 else 'oro')


def loose_balloon(b):
    # Saquito de lastre fruncido, cabo libre y cinta que ondula bajo el globo.
    base=ring(-.061,-.015,0,.071,8)
    waist=ring(-.061,-.015,.057,.083,8,.19)
    cinch=ring(-.061,-.015,.124,.019,8)
    b.face(base[::-1],'sombra')
    b.bridge(base,waist,'sombra')
    b.bridge(waist,cinch,'oro')
    b.bridge(cinch,ring(-.061,-.015,.16,.058,8,.26),'papel')
    b.rod((-.061,-.015,.111),(-.061,-.015,.127),.029,'lacre',8,.025)
    path=[(-.06,0,.123),(-.088,.003,.218),(-.09,.008,.299),(-.066,.014,.409),
          (.004,.021,.552),(.04,.007,.661),(.044,-.002,.732),(.021,-.006,.81),(-.018,0,.889)]
    b.ribbon(path,.013,'papel',True)
    b.ribbon([path[0],(.013,0,.131),(.053,0,.082),(.047,0,.035),(.087,0,.007)],.014,'lacre',True)
    b.rod((-.018,0,.851),(-.018,0,.902),.024,'lacre',7,.009)
    b.rod((-.018,0,.877),(-.018,0,.892),.016,'oro',7)
    prev=None
    for j,(x,z,r,t) in enumerate([(-.018,.884,.011,0),(-.009,.926,.068,.12),(.001,1.01,.138,.29),
                                   (.009,1.122,.173,.52),(.015,1.215,.154,.73),(.019,1.28,.092,.9)]):
        row=[]
        for i in range(12):
            a=i*tau/12
            d=r*(1-(i%2)*[0,.31,.19,.048,.012,.023][j])
            row.append((x+d*cos(a),d*sin(a),z+.009*sin(3*a+j)*sin(pi*t)))
        if prev:
            b.bridge(prev,row,'lacre',(oldt,t),12)
        prev,oldt=row,t
    for i in range(12):
        b.face([row[i-1],row[i],(.02,0,1.3)],'lacre',[(.3,.89),(.48,.89),(.4,1)])


def garland(b):
    points=[(-1.29,2.294),(-.95,2.159),(-.59,2.068),(-.224,2.039),
            (.15,2.072),(.516,2.155),(.878,2.279),(1.015,1.944),(1.064,1.59),
            (1.043,1.215),(1.104,.857),(1.19,.5),(1.148,.151)]
    b.ribbon([(x,.027,z) for x,z in points]+[(1.221,.007,.019),(1.3,-.013,.006)],.021,'sombra',True)
    for x,z in (points[0],points[6]):
        b.rod((x,.04,z),(x,-.008,z),.022,'metal',7)
    for i,((x,z),(xx,zz)) in enumerate(zip(points,points[1:])):
        dx,dz=xx-x,zz-z
        length=math.hypot(dx,dz)
        depth=.323 if i<6 else .281
        def flag(u,v,y):
            return (x+dx*u+dz/length*depth*v,y,z+dz*u-dx/length*depth*v)
        a,c=flag(.081,0,.026),flag(.919,0,.026)
        fold=flag(.5,0,.026)
        tip=flag(.5+.096*sin(i*2),1,-.019+.017*cos(i*5))
        peak=flag(.49,.37,-.034+.006*sin(i))
        if i==6:
            # El banderín del giro se dobla al bajar, libre del tramo horizontal.
            tip=(.806,-.031,1.909)
            peak=(.893,-.038,2.056)
        col='b'+INK[[0,2,1,2,0,1,0,2,1,0,1,2][i]]
        outline=[a,fold,c,tip]
        uv=[(0,1),(.5,1),(1,1),(.5,0)]
        for j in range(4):
            b.face([outline[j],outline[j-1],peak],col,[uv[j],uv[j-1],(.5,.63)])


def hats(b):
    # Elástico, borde impreso y pompón de papel picado.
    x,y=-.134,.05
    base=ring(x,y,.001,.105,12)
    top=ring(x+.017,y,.171,.012,12)
    b.bridge(base,top,'gpetroleo',(0,1),6)
    b.bridge(ring(x,y,.001,.109,12),ring(x,y,.009,.107,12),'oro')
    def pom(p):
        a,c,h=p
        waist=ring(a,c,h,.026,8)
        for i in range(8):
            for side in (-1,1):
                b.face([waist[i-1],waist[i],(a,c,h+side*.024)][::side],'oro' if i%2 else 'papel')
    pom((x+.017,y,.183))
    # Gorrito caído, boca oval vencida y punta doblada hacia un lado.
    rim,mid,end=[],[],[]
    for i in range(12):
        a=tau*i/12
        rim.append((.2+.072*cos(a),-.105+.105*cos(a),.033+.032*sin(a)))
        mid.append((.128+.044*cos(a),-.044+.064*cos(a),.018+.017*sin(a)+.012*((i+1)%2)))
        end.append((.056+.007*cos(a),.045+.011*cos(a),.025+.009*sin(a)))
    b.bridge(rim,mid,'glacre',(0,.46),6)
    b.bridge(mid,end,'glacre',(.46,1),6)
    pom((.05,.054,.025))
    trails=[
        ('oro',[(-.214,-.026),(-.28,-.061),(-.294,-.131),(-.237,-.169),(-.198,-.125),
                (-.232,-.099),(-.249,-.132),(-.202,-.206),(-.109,-.243),(-.034,-.215),(.02,-.159)]),
        ('lacre',[(-.183,.145),(-.104,.228),(-.024,.241),(.012,.195),(-.013,.168),(-.046,.194),(-.008,.227),(.089,.197),(.121,.145)]),
        ('petroleo',[(.269,-.003),(.295,.062),(.242,.14),(.19,.126),(.172,.076),(.225,.063),(.244,.122),(.192,.205),(.13,.246)])]
    for tile,path in trails:
        b.ribbon([(a,c,.001 if i%3 or i in (0,len(path)-1) else .016) for i,(a,c) in enumerate(path)],.016,tile)
    b.ribbon([(-.12,-.051,.006),(-.083,-.103,.002),(-.009,-.11,.002),(.004,-.028,.002),(-.036,.01,.005)],.005,'sombra')


def crt(b):
    # Pie giratorio y carcasa con frente achaflanado, junta y respiraderos.
    b.box((0,-.022,.014),(.324,.291,.028),'sombra')
    b.box((0,-.022,.032),(.333,.3,.017),'plastico')
    b.rod((0,-.033,.04),(0,-.033,.079),.128,'goma',12,.107)
    def bezel(y,w,lo,hi,d):
        return [(x,y,z) for x,z in [(-w+d,lo),(w-d,lo),(w,lo+d),(w,hi-d),
                                     (w-d,hi),(-w+d,hi),(-w,hi-d),(-w,lo+d)]]
    front=bezel(-.22,.24,.082,.441,.014)
    shoulder=bezel(-.202,.25,.074,.45,.017)
    seam=bezel(-.092,.25,.074,.45,.017)
    join=bezel(-.086,.246,.078,.446,.016)
    back=bezel(-.081,.246,.078,.446,.016)
    tube=bezel(.081,.164,.119,.396,.02)
    tail=bezel(.225,.146,.131,.381,.02)
    b.bridge(shoulder,front,'plastico')
    b.bridge(seam,shoulder,'plastico')
    b.bridge(join,seam,'sombra')
    b.bridge(back,join,'goma')
    b.bridge(tube,back,'plastico')
    for i in range(8):
        j=(i+1)%8
        if i in (2,6):
            b.face([tail[i],tail[j],tube[j],tube[i]],'rejilla',[(1,0),(1,1),(0,1),(0,0)])
        else:
            b.face([tail[i],tail[j],tube[j],tube[i]],'plastico')
    b.face(tail[::-1],'plastico')
    inner=bezel(-.22,.211,.139,.415,.017)
    lip=bezel(-.201,.202,.15,.404,.016)
    seal=bezel(-.199,.198,.154,.4,.014)
    b.bridge(front,inner,'plastico')
    b.bridge(inner,lip,'sombra')
    b.bridge(lip,seal,'carbon')
    # El vidrio es un rectángulo independiente apenas detrás de la junta.
    b.box((.137,-.222,.11),(.155,.004,.034),'sombra')
    for i in range(3):
        b.box((.081+i*.03,-.225,.11),(.021,.007,.014),'plastico')
    b.box((.188,-.225,.11),(.033,.009,.023),'goma')
    b.box((.035,-.222,.11),(.012,.006,.007),'petroleo')
    b.face([(-.205,-.221,.091),(-.062,-.221,.091),(-.062,-.221,.125),(-.205,-.221,.125)],
           'rejilla',[(0,.54),(1,.54),(1,.9),(0,.9)])


def main():
    opts=argparse.ArgumentParser()
    here=Path(__file__).resolve().parent
    opts.add_argument('--blend',type=Path,default=here/'tema_oficina.blend')
    opts.add_argument('--glb',type=Path,default=here.parents[1]/'public/models/tema_oficina.glb')
    opts.add_argument('--seed',type=int,default=42)
    args=opts.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    sc=bpy.context.scene
    sc.unit_settings.system='METRIC'
    sc.unit_settings.scale_length=1
    mat=material('M_tema_oficina',make_texture(args.seed))
    layout=[
        ('mesa_cumple',table,-2.92),('globos_desinflados',balloon_floor,-1.37),
        ('globo_flojo',loose_balloon,-.44),('guirnalda_caida',garland,1.33),
        ('gorros_fiesta',hats,3.21),('monitor_estatica',crt,4.08)]
    for i,(name,build,x) in enumerate(layout):
        b=KitBuilder(args.seed+i)
        build(b)
        root=b.finish(name,mat,(x,0,0))
    screen=KitBuilder(args.seed)
    screen.face([(-.201,0,-.124),(.201,0,-.124),(.201,0,.124),(-.201,0,.124)],None,QUAD)
    screen.finish('monitor_pantalla',material('M_pantalla'),(0,-.1964,.277),root)
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            view=area.spaces.active
            view.shading.color_type='TEXTURE'
            view.region_3d.view_distance=7.2
            view.region_3d.view_location=(0,0,.78)
            view.region_3d.view_rotation=Vector((-.18,1,-.4)).to_track_quat('-Z','Y')
    args.blend.parent.mkdir(parents=True,exist_ok=True)
    args.glb.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.blend.resolve()))
    bpy.ops.export_scene.gltf(filepath=str(args.glb.resolve()),export_format='GLB',
        export_image_format='AUTO',export_yup=True,export_animations=False,export_cameras=False,
        export_lights=False,export_draco_mesh_compression_enable=False,export_meshopt_compression_enable=False)
    data=args.glb.read_bytes()
    doc=json.loads(data[20:20+struct.unpack_from('<I',data,12)[0]])
    tris=sum(doc['accessors'][p['indices']]['count']//3 for m in doc['meshes'] for p in m['primitives'])
    print('TOTAL',tris,'tris,',len(data),'bytes',doc['images'])
    assert tris<=3000 and len(data)<=450000
    assert len(doc['images'])==1 and doc['images'][0]['mimeType']=='image/jpeg'
    assert len(doc['materials'])==2 and len(doc['meshes'])==7
    assert all(set(p['attributes'])=={'POSITION','NORMAL','TEXCOORD_0'}
               for mesh in doc['meshes'] for p in mesh['primitives'])


if __name__=='__main__':
    main()

