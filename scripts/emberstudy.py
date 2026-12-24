"""Original offline relighting study. Needs ModernGL, NumPy, GL 3.3, FFmpeg."""
import argparse
from pathlib import Path
import subprocess


def build(out,width,still=None):
    import numpy as np
    import moderngl as gl
    if width%32 or not 320<=width<=1920:
        raise ValueError("宽度限 320–1920，32 的倍数")
    if still is not None and not 0<=still<=6:
        raise ValueError('静帧时刻应在 0–6 秒内')
    out.mkdir(parents=True,exist_ok=False)
    height=width*9//16
    ctx=gl.create_standalone_context(require=330)
    noise=ctx.texture3d((64,64,64),4,np.random.default_rng(47).integers(0,256,(64,64,64,4),dtype='u1').tobytes())
    noise.filter=(gl.LINEAR,gl.LINEAR)
    noise.use(0)
    shader=Path(__file__).with_suffix(".glsl").read_text(encoding="utf-8")
    vertex="""#version 330
    out vec2 uv;
    void main(){
        uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
        gl_Position=vec4(uv*2.-1.,0.,1.);
    }"""
    steps=[]
    for phase in ("GEO","FIRE","FINISH"):
        p=ctx.program(vertex_shader=vertex,fragment_shader="#version 330\n#define "+phase+"\n"+shader)
        for i,name in enumerate(["volume","baseTex","bounceTex","localTex","hdrTex"]):
            if name in p:
                p[name].value=i
        steps.append((p,ctx.vertex_array(p,[])))
    def target(count,typ='f2'):
        return ctx.framebuffer([ctx.texture((width,height),4,dtype=typ) for _ in range(count)])
    geo,fire,screen=target(3),target(1),target(1,'f1')
    geo.use()
    steps[0][1].render(vertices=3)
    for i,tex in enumerate([*geo.color_attachments,*fire.color_attachments],1):
        tex.repeat_x=tex.repeat_y=False
        tex.use(i)
    def render(time,lit):
        fire.use()
        p,vao=steps[1]
        p["time"].value=time
        p["lit"].value=lit
        vao.render(vertices=3)
        screen.use()
        steps[2][1].render(vertices=3)
        return screen.read(components=3,alignment=1)
    cmd=["ffmpeg","-nostdin","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}",
         "-framerate","24","-i","pipe:0","-vf","vflip"]
    print(ctx.info["GL_RENDERER"],flush=True)
    for mode in (1,0):
        name=out/("coupled" if mode else "isolated")
        if still is not None:
            subprocess.run([*cmd,"-frames:v","1",str(name.with_suffix(".png"))],input=render(still,mode),check=True)
            continue
        with subprocess.Popen([*cmd,"-c:v","libx264","-crf","16","-preset","fast","-pix_fmt","yuv420p",
                              "-movflags","+faststart",str(name.with_suffix(".mp4"))],stdin=subprocess.PIPE) as proc:
            for frame in range(144):
                proc.stdin.write(render(frame/24,mode))
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("视频编码失败")
        print(name,flush=True)
    ctx.release()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out",type=Path)
    ap.add_argument("--width",type=int,default=960)
    ap.add_argument("--still",type=float)
    args=ap.parse_args()
    build(args.out,args.width,args.still)
