"""Local visual evidence for moving details. Reacquisition is a proposal only."""
from pathlib import Path
import sys
from roughcut import require,number,label

W,H=384,216


def backend():
    global cv,np
    try:
        import cv2 as cv
        import numpy as np
    except ImportError:
        folder=Path.home()/".codex/cinematic-director-rea"/("py%d%d"%sys.version_info[:2])
        if folder.is_dir() and str(folder) not in sys.path:
            sys.path.append(str(folder))
        try:
            import cv2 as cv
            import numpy as np
        except ImportError as e:
            raise ValueError("跟踪需要 OpenCV 和 NumPy。可继续使用普通 handoff 分区复看。") from e


def pixels(box):
    x,y,w,h=map(number,box)
    require(0<=x<x+w<=1 and 0<=y<y+h<=1 and w*W>=10 and h*H>=10,
            "跟踪框需在画面内且至少覆盖十个采样点的宽和高")
    left,top=round(x*W),round(y*H)
    return left,top,round((x+w)*W)-left,round((y+h)*H)-top


def norm(box):
    return [round(v/n,6) for v,n in zip(box,(W,H,W,H))]


def crop(gray,box):
    x,y,w,h=box
    return gray[y:y+h,x:x+w]


def match(gray,template,box):
    x,y,w,h=box
    pad=max(w,h,24)
    a,b=max(0,x-pad),max(0,y-pad)
    area=gray[b:y+h+pad,a:x+w+pad]
    scores=cv.matchTemplate(area,template,cv.TM_CCOEFF_NORMED)
    _,score,_,(u,v)=cv.minMaxLoc(scores)
    scores[max(0,v-h//2):v+h//2+1,max(0,u-w//2):u+w//2+1]=-1
    unique=score-float(scores.max())>.09
    return score,unique,(a+u,b+v,w,h)


def flow(prev,gray,box):
    x,y,w,h=box
    pts=cv.goodFeaturesToTrack(crop(prev,box),50,.018,3,blockSize=3)
    if pts is None or len(pts)<4:
        return None
    pts+=np.float32([x,y])
    params=dict(winSize=(13,13),maxLevel=2)
    dst,s,_=cv.calcOpticalFlowPyrLK(prev,gray,pts,None,**params)
    back,r,_=cv.calcOpticalFlowPyrLK(gray,prev,dst,None,**params)
    good=(s.ravel()>0)&(r.ravel()>0)&(np.linalg.norm((pts-back).reshape(-1,2),axis=1)<1.25)
    if good.sum()<max(4,.5*len(pts)):
        return None
    offsets=(dst-pts).reshape(-1,2)[good]
    step=np.median(offsets,axis=0)
    if (np.linalg.norm(offsets-step,axis=1)<2.5).sum()<max(3,.65*len(offsets)):
        return None
    return x+round(float(step[0])),y+round(float(step[1]))


def track(frames,times,cuts,config):
    """Fixed-size screen patches, with independent source-frame anchors."""
    backend()
    require(isinstance(config,dict) and 1<=len(config)<=6,"一次跟踪一至六个细节")
    require(len(times)==len(frames) and len(times)<=720,"请按镜段拆分跟踪，单次不超过720帧")
    result={}
    for name,spec in config.items():
        require(label(name) and isinstance(spec,dict), "跟踪需名称和初始框")
        require(not set(spec)-{"box","anchors"} and "box" in spec,name+" 需初始框 box 和可选 anchors")
        anchors={0:(pixels(spec["box"]),"initial")}
        for a in spec.get("anchors",[]):
            n=a["n"]
            require(type(n) is int and 0<n<len(times) and n not in anchors and label(a.get("why")),
                    name+" 重定位须给区间内帧号和可见依据")
            anchors[n]=(pixels(a["box"]),a["why"])
        events=[]
        trace=[]
        mode="lost"
        hit=None
        for i,(gray,t) in enumerate(zip(frames,times)):
            old=mode
            score=None
            why=""
            if i in anchors:
                box,why=anchors[i]
                template=crop(gray,box).copy()
                require(template.std()>5 and template.shape==(box[3],box[2]),name+" 初始框过平或越界，换用有结构的局部")
                mode="anchor"
                hit=None
            elif i in cuts or old=="cut":
                mode="cut"
                hit=None
            else:
                score,unique,loc=match(gray,template,box)
                if old in ("anchor","follow"):
                    estimate=flow(frames[i-1],gray,box)
                    consistent=estimate is not None and max(abs(estimate[k]-loc[k]) for k in (0,1))<=3
                    if unique and score>=.67 and consistent:
                        box=loc
                        mode="follow"
                    else:
                        mode="lost"
                        hit=None
                else:
                    stable=hit and max(abs(hit[k]-loc[k]) for k in (0,1))<=5
                    hit=loc if unique and score>=.84 else None
                    mode="suggest" if hit and stable else "lost"
            rec=dict(n=i,pts=t,status=mode)
            if score is not None:
                rec["similarity"]=round(score,4)
            if mode in ("anchor","follow"):
                rec["box"]=norm(box)
            elif mode=="suggest":
                rec["suggested_box"]=norm(hit)
            if why:
                rec["why"]=why
            if mode!=old or mode=="anchor":
                events.append(rec)
            trace.append(rec)
        result[name]=dict(events=events,trace=trace,final=mode)
    return result


def run(path,window,times,cuts,config):
    import framepick
    import json,subprocess
    require(len(times)<=720,"跟踪请选不超过720帧的采用区间")
    pts,raw=framepick.decode(path,window,None,scale=(W,H),limit=721)
    require(pts==times and len(raw)==len(pts)*W*H,"跟踪与源帧时间不一致")
    # Keep native modules out of the long-running stdio host. A failed import
    # must not block subsequent project calls or change the host import path.
    header=json.dumps([times,cuts,config],allow_nan=False).encode("ascii")+b"\n"
    try:
        proc=subprocess.run([sys.executable,"-E","-s","-B",str(Path(__file__).resolve())],
                            input=header+raw,capture_output=True,timeout=60)
    except subprocess.TimeoutExpired as e:
        raise ValueError("跟踪超时，缩短片段后重试") from e
    require(proc.returncode==0,proc.stderr.decode("utf8","replace")[-400:] or "跟踪进程未完成")
    return json.loads(proc.stdout)


if __name__=="__main__":
    import faulthandler,json
    faulthandler.dump_traceback_later(50,exit=True)
    try:
        backend()
        timestamps,boundaries,settings=json.loads(sys.stdin.buffer.readline())
        data=np.frombuffer(sys.stdin.buffer.read(),dtype=np.uint8).reshape(-1,H,W)
        result=track(data,timestamps,boundaries,settings)
        sys.stdout.buffer.write(json.dumps(result,allow_nan=False).encode("ascii"))
    except (ValueError,KeyError,TypeError) as exc:
        sys.stderr.buffer.write(str(exc).encode("utf8"))
        raise SystemExit(1)
    finally:
        faulthandler.cancel_dump_traceback_later()


def safe_ids(tracks,ids):
    # A later loss, even after the candidate, can change the outgoing state.
    return [i for i in ids if all(t["trace"][i]["status"] in ("anchor","follow")
            and all(p["status"]=="follow" for p in t["trace"][i+1:]) for t in tracks.values())]
