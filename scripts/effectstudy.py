"""Procedural 2D compositing study: electrical strike, etched seal and water response.
Standalone Python with NumPy and ffmpeg. No network or input media.
"""
import argparse
from pathlib import Path
import subprocess
import wave


def build(out,seed):
    import numpy as np
    out.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(seed)
    W,H,fps=768,432,24
    floor=320
    y,x=np.mgrid[:floor,:W].astype(np.float32)
    x=(x-W/2)/H
    y=(y-211)/H
    r=np.hypot(x,y)
    a=np.arctan2(y,x)
    def sat(t):
        return np.clip(t,0,1)
    def bell(t,w):
        return np.exp(-np.minimum((t/w)**2,40))
    def smooth(t):
        t=sat(t)
        return t*t*(3-2*t)
    def glow(t):
        return bell(t,.0025)*1.9+bell(t,.009)*.38+bell(t,.032)*.13
    def rgb(c):
        return np.array(c,dtype=np.float32)
    def tint(v,c):
        return v[...,None]*rgb(c)
    blue=(.23,.64,1.)
    amber=(1.,.40,.075)
    grain=rng.normal(0,.05,r.shape).astype('f')
    sky=tint(.12*bell(y,.3)+.015,(.3,.52,.72))
    for i in range(4):
        wavelet=.038*np.sin(14*x+i*3)+.016*np.sin(x*35+9*i)+.007*np.cos(103*x+i)
        sky=np.where((y>wavelet+i*.052-.06)[...,None],tint(.058*bell(y,.35)/(1+i),(.28,.5,.6)),sky)
    def arc(radius,thickness):
        return bell(r-radius,thickness)
    ring=(r>.278)&(r<.361)
    metal=(.14+.16*np.cos(31*a)+.05*np.sin(113*a))*(1+grain)
    metal=.025+np.maximum(.01,metal)*(.18+.65*(.5-.5*np.sin(100*(r-.28))))
    metal+=.30*(arc(.283,.002)+arc(.35,.002)+arc(.332,.001))
    metal+=bell(np.sin(a*18),.075)*arc(.341,.004)*.39
    plate=np.where(ring[...,None],tint(metal,(.8,.54,.29)),sky)
    columns=(abs(x)>.53)&(abs(x)<.715)
    plate=np.where(columns[...,None],tint(.012+.075*bell(abs(x)-.542,.008)+.025*bell(abs(x)-.695,.003),(.8,.72,.62)),plate)
    d=np.abs(x)
    front=((y>.166)&(d<.39))|((y>.196)&(d<.43))|((y>.223)&(d<.48))
    steps=bell(y-.167,.003)+bell(y-.197,.003)+bell(y-.224,.003)
    top=bell(r,.175)
    dust=rng.random((95,4))
    water,j=np.mgrid[0:H-floor,0:W]
    foam=rng.normal(0,.75,j.shape)
    def frame(t):
        dt=t-1.5
        strike=0 if dt<0 else np.exp(-dt*5.4)*(.77+.23*np.cos(47*dt))
        heat=smooth(dt/.58)*(1-smooth((dt-2.55)/1.30))
        rest=.05+.95*smooth(t/1.48)
        flux=rest*(.4+.08*np.sin(21*t))*(1-smooth(dt/.6))
        image=plate.copy()
        image+=tint((strike*1.9+flux*.19)*(.35*top+.21*arc(.29,.05)+.4*ring*bell(y+.265,.15)),blue)
        image+=tint(heat*(.045*top+.24*arc(.281,.024)+.048*arc(.35,.032)),amber)
        image+=tint((heat*.15+strike*.22)*bell(abs(x)-.542,.009),(.93,.71,.48))
        # Coherent branches follow the main channel. Impact is anchored to centre.
        offset=np.linspace(-.50,0,80)
        knots=np.sin(np.linspace(0,np.pi,80))
        path=knots*(.044*np.sin(offset*22+t*3)+rng.normal(0,.013,80))
        end=-.48*(1-smooth(t/1.50))
        arclight=np.zeros_like(r)
        for side in (-1,1):
            track=path*side+side*.105*knots
            xx=np.interp(y[:,0],offset,track).astype("f")[:,None]
            factor=1 if side==1 else .42
            arclight+=glow(x-xx)*(y<end)*(flux+strike*2.1)*factor
        image+=tint(arclight+strike*3.6*bell(r,.055)+strike*.5*bell(y,.005)*bell(x,.48),blue)
        # Engraved concentric dials and a single expanding shock front.
        phase=a+t*.39
        sweep=smooth((dt*2.6-.74*(1+np.cos(a)))*4)
        rays=glow(.065*np.sin(phase*16))*(r>.208)*(r<.237)
        sig=glow(r-.24)+.57*glow(r-.205)+rays*.58
        sig+=.7*glow(r-(.129+.049*np.cos(6*phase)))+glow(r-.052)
        sig+=.42*glow(r-(.128-.049*np.cos(6*phase)))
        image+=tint(heat*sweep*(sig+.19*top)+strike*glow(r-dt*.76),amber)
        for u,v,q,h in dust:
            age=(t*.23+h)%1
            px=int(W*u+7*np.sin(age*6))
            py=int(floor*(1-age))
            if 2<=px<W-2 and 2<=py<floor-2:
                image[py-1:py+1,px-1:px+1]+=rgb(amber)*q*(.09+.6*heat)*np.sin(age*np.pi)
        image=np.where(front[...,None],tint(.013+steps*(.031+heat*.36),amber)+tint(steps*strike*.63,blue),image)
        rip=np.sin(water*.72+3*np.sin(j*.035+water*.09)+t*4)+foam
        idx=np.clip((floor-1-water*2.42+rip*(2+water*.13)).astype(int),0,floor-1)
        reflected=image[idx,np.clip((j+3*rip).astype(int),0,W-1)]*.42
        reflected+=tint(bell(water-42*dt,2)*strike*.55+water*0+.012,blue)
        picture=np.vstack((image,reflected))
        picture=1-np.exp(-picture*1.55)
        return (255*sat(picture)**.51).astype("uint8")
    with subprocess.Popen(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(fps),"-i","-","-c:v","libx264","-pix_fmt","yuv420p","-crf","16",str(out/"light.mp4")],stdin=subprocess.PIPE) as proc:
        for i in range(144):
            proc.stdin.write(frame(i/fps).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("ffmpeg")
    rate=48000
    t=np.arange(6*rate)/rate
    u=np.maximum(0,t-1.5)
    noise=rng.standard_normal(t.shape)
    hit=(t>=1.5)*(.17*noise*np.exp(-34*u)+.37*np.sin(2*np.pi*(49*u+2.2*(1-np.exp(-23*u))))*np.exp(-4*u))
    charge=.044*np.sin(2*np.pi*(103*t+62*t*t))*smooth(t/1.5)*(1-smooth(u/.09))
    ring=sum(.035*np.sin(2*np.pi*f*u)*np.exp(-.62*u) for f in (165,247.5,330,662))*smooth(u/.21)
    for name,samples in [("strike",hit+charge),("seal",ring),("mix",hit+charge+ring)]:
        track=samples*(1-smooth((t-5.25)/.75))
        stereo=np.column_stack([track,.94*track+.14*np.roll(track,1133)])
        with wave.open(str(out/(name+".wav")),"wb") as stream:
            stream.setparams((2,2,rate,0,"NONE",""))
            stream.writeframes((32767*np.clip(stereo,-.98,.98)).astype("<i2").tobytes())
    subprocess.run(["ffmpeg","-v","error","-i",str(out/"light.mp4"),"-i",str(out/"mix.wav"),"-c:v","copy","-c:a","aac",str(out/"effect.mp4")],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    p.add_argument("--seed",type=int,default=12)
    opts=p.parse_args()
    build(opts.output.resolve(),opts.seed)
