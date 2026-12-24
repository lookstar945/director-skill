"""Blender 5.3 headless only. Rehearse a seated transfer with two-link arms."""
import bpy
from mathutils import Vector as V
from pathlib import Path
import argparse
import sys
from math import sqrt

p=argparse.ArgumentParser()
p.add_argument("out",type=Path)
p.add_argument("--gap",type=float,default=1.82,help="distance between seated centres")
p.add_argument("--lean",type=float,default=.15)
p.add_argument("--angle",type=float,default=-.35,help="camera start X in metres")
p.add_argument("--render",action="store_true")
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
if not bpy.app.background or bpy.data.filepath:
    raise RuntimeError("仅允许独立空白后台进程")
if not 1.0<a.gap<3 or not 0<=a.lean<=.25:
    raise ValueError("检查座距和探身量")
root=a.out.resolve()
root.mkdir(parents=True,exist_ok=False)
s=bpy.context.scene
for ob in list(s.objects):
    bpy.data.objects.remove(ob,do_unlink=True)
s.frame_start,s.frame_end=1,72
s.render.engine="BLENDER_WORKBENCH"
s.cycles.samples=2
s.display.shading.color_type="MATERIAL"
s.display.shading.light="STUDIO"
s.cycles.use_denoising=True
s.render.fps=18
s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=640,360,100
s.render.image_settings.file_format="PNG"
s.render.filepath=str(root/"frame-")
s.world.color=(.32,.35,.42)
objs={}
def put(name,pos,size,mat,kind="ball",end=None,f=None):
    if name not in objs:
        if kind=="box":bpy.ops.mesh.primitive_cube_add(size=2)
        elif kind=="rod":bpy.ops.mesh.primitive_cylinder_add(vertices=20,radius=1,depth=2)
        else:bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12)
        ob=objs[name]=bpy.context.object
        ob.name=name
        m=bpy.data.materials.get(mat)
        if not m:
            m=bpy.data.materials.new(mat)
            m.diffuse_color=pal[mat]+(1,)
            m.use_nodes=True
            m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=m.diffuse_color
        ob.data.materials.append(m)
    ob=objs[name]
    ob.location=pos
    ob.scale=size
    if end is not None:
        v=V(end)-V(pos)
        ob.location=V(pos)+v/2
        ob.scale.z=v.length/2
        ob.rotation_mode='QUATERNION'
        ob.rotation_quaternion=v.to_track_quat('Z','Y')
    if f:
        for k in ("location","scale","rotation_quaternion"):
            ob.keyframe_insert(data_path=k,frame=f)
pal={"A":(.14,.31,.37),"B":(.73,.40,.19),"pen":(.93,.065,.02),"oak":(.22,.17,.13),"floor":(.44,.43,.38)}
put("floor",(0,0,-.06),(9,9,.06),"floor","box")
for i in range(4):
    for d in [-1,1]:
        put(f"seat{i}.{d}",(d*(a.gap/2+.49),i*1.25,.4),(.78,.3,.05),"oak","box")
        put(f"back{i}.{d}",(d*(a.gap/2+.49),i*1.25+.28,.62),(.78,.04,.28),"oak","box")
bpy.ops.object.light_add(type="AREA",location=(-1,-2,4))
bpy.context.object.data.energy=480
bpy.context.object.data.shape='DISK'
bpy.context.object.data.size=4
bpy.ops.object.camera_add()
cam=s.camera=bpy.context.object
cam.data.lens=43
def ease(f,l,h):
    x=min(1,max(0,(f-l)/(h-l)))
    return x*x*(3-2*x)
def rod(n,u,v,r,m,f):
    put(n,u,(r,r,1),m,"rod",v,f)
for f in range(1,73):
    cam.location=(a.angle*(1-ease(f,6,34)),-4.1+.60*ease(f,6,34),1.46)
    cam.rotation_euler=(V((0,-.1,.78))-cam.location).to_track_quat('-Z','Y').to_euler()
    for k in ("location","rotation_euler"):cam.keyframe_insert(data_path=k,frame=f)
    hands=[]
    for d,m in [(-1,"A"),(1,"B")]:
        x=d*a.gap/2
        t=(ease(f,6,32)-ease(f,44,68)) if d<0 else (ease(f,19,39)-ease(f,46,69))
        u=x-d*a.lean*t
        put(m+" chest",(u,-.05*t,1.02),(.22,.135,.16),m,f=f)
        put(m+" torso",(x,0,.54),(.19,.145,1),m,end=(u,-.05*t,1.14),f=f)
        put(m+" head",(u-d*.04*t,-.05*t,1.30),(.115,.12,.15),m,f=f)
        put(m+" nose",(u-d*(.05+.04*t),-.116-.05*t,1.30),(.026,.023,.022),m,f=f)
        for j in [-1,1]:
            n=m+str(j)
            k=x+j*.11
            rod(n+" thigh",(k,0,.535),(k,-.42,.52),.085,m,f)
            rod(n+" shin",(k,-.42,.52),(k,-.48,.076),.06,m,f)
            put(n+" shoe",(k,-.55,.065),(.08,.145,.06),m,f=f)
            shoulder=V((u+j*.18,-.05*t,1.025))
            hand=V((k,-.34,.655))
            if j==-d:
                hand=hand.lerp(V((d*.057,-.32,.93)),t)
                hands.append(hand)
            v=hand-shoulder
            if v.length>.66:
                raise ValueError(f"第{f}帧 {m} 超出假设臂长，先改座距或走位")
            axis=v.normalized()
            bend=V((j*.25,.20,-1))
            elbow=(shoulder+hand)/2+(bend-axis.dot(bend)*axis).normalized()*sqrt(.33**2-v.length**2/4)
            rod(n+" upper",shoulder,elbow,.061,m,f)
            rod(n+" lower",elbow,hand,.046,m,f)
            put(n+" hand",hand,(.048,.056,.052),m,f=f)
    centre=hands[0]+V((.057,0,0)) if f<=42 else hands[1]-V((.057,0,0))
    if 39<=f<=44 and abs((hands[0]-hands[1]).length-.114)>1e-5:
        raise ValueError("交接未会合")
    rod("pen",centre-V((.105,0,0)),centre+V((.105,0,0)),.018,"pen",f)
s.frame_set(41)
bpy.ops.wm.save_as_mainfile(filepath=str(root/"handoff.blend"))
if a.render:bpy.ops.render.render(animation=True)

