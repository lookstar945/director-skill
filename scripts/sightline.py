"""Run with Blender background. Query scene camera and named eye empties against mesh surfaces."""
import bpy
from bpy_extras.object_utils import world_to_camera_view
import csv
from pathlib import Path
import sys


def sample(scene, observers, target, out):
    previous=scene.frame_current
    try:
        with Path(out).open("x",encoding="utf-8-sig",newline="") as stream:
            w=csv.writer(stream)
            w.writerow(["frame","observer","target","first_hit","in_frame","clear"])
            for f in range(scene.frame_start,scene.frame_end+1):
                scene.frame_set(f)
                deps=bpy.context.evaluated_depsgraph_get()
                t=scene.objects[target].evaluated_get(deps)
                pos=t.matrix_world.translation
                for name in observers:
                    obj=(scene.camera if name=="CAM" else scene.objects[name]).evaluated_get(deps)
                    start=obj.matrix_world.translation
                    ray=pos-start
                    if ray.length<.0001:
                        raise ValueError("观察点和目标重叠")
                    hit=scene.ray_cast(deps,start,ray.normalized(),distance=ray.length)
                    first=hit[4].name if hit[0] else ""
                    inside=True
                    if obj.type=="CAMERA":
                        if obj.data.type!="PERSP":
                            raise ValueError("此预演使用透视摄影机")
                        u,v,z=world_to_camera_view(scene,obj,pos)
                        inside=(0<=u<=1 and 0<=v<=1 and obj.data.clip_start<=z<=obj.data.clip_end)
                    w.writerow([f,name,target,first,inside,inside and first in ("",target)])
    finally:
        scene.frame_set(previous)


if __name__=="__main__":
    if not bpy.app.background:
        raise RuntimeError("仅限后台副本")
    out,target,*extra=sys.argv[sys.argv.index("--")+1:]
    sample(bpy.context.scene,["CAM",*extra],target,out)
