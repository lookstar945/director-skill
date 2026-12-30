"""Convert a chosen local video interval to a silent animated GIF. Never overwrite a file."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from roughcut import number, require


def inspect(path):
    data=subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
            "-count_frames","-show_entries","stream=codec_type,codec_name,width,height,nb_read_frames:format=duration",
            "-of","json",str(path)])
    return json.loads(data)


def video_window(path):
    """Use the video track, not a possibly longer audio track."""
    args=["ffprobe","-v","error","-protocol_whitelist","file,pipe","-select_streams","v:0","-show_entries"]
    info=json.loads(subprocess.check_output(args+["stream=start_time,duration","-of","json",str(path)]))
    require(info.get("streams"),"源文件没有画面")
    video=info["streams"][0]
    start=float(video.get("start_time",0))
    if video.get("duration"):
        return start,float(video["duration"])
    # Matroska often has no per-stream duration. Read timestamps without decoding.
    end=start
    with subprocess.Popen(args+["packet=pts_time,duration_time","-of","csv=p=0",str(path)],
                          stdout=subprocess.PIPE,text=True) as proc:
        for line in proc.stdout:
            pair=line.strip().split(",")[:2]
            if len(pair)==2 and "N/A" not in pair:
                end=max(end,float(pair[0])+float(pair[1]))
        require(proc.wait()==0 and end>start,"无法核对源片画面时长")
    return start,end-start


def loop_note(ffmpeg, path, count, ticks):
    """Report exact holds across the decoded seam, including variable GIF delays."""
    try:
        raw=subprocess.check_output([ffmpeg,"-v","error","-nostdin","-protocol_whitelist","file,pipe",
            "-ignore_loop","1","-i",str(path),"-enc_time_base","1:100","-pix_fmt","rgba",
            "-f","framehash","pipe:1"],stderr=subprocess.PIPE)
        pts=[(int(row[2]),row[5].strip()) for line in raw.splitlines() if line.startswith(b"0,")
             for row in (line.split(b","),)]
        if b"#tb 0: 1/100" not in raw.splitlines() or len(pts)!=count or pts[0][0]!=0:
            return ""
    except (subprocess.CalledProcessError, ValueError, IndexError):
        return ""
    if pts[0][1]!=pts[-1][1]:
        return ""
    other=[i for i,(_,h) in enumerate(pts) if h!=pts[0][1]]
    if not other:
        return "解码后整段画面相同。若需要动作，核对选段与帧率。"
    head,tail=other[0],other[-1]+1
    held=ticks-pts[tail][0]+pts[head][0]
    return f"循环处尾{count-tail}帧与头{head}帧同画，连停{held/100:.2f}秒。匀速动作复查是否多剪进一帧。"


def hold_samples(clock, keep, start, seconds, count, ticks):
    """Constrain only the requested samples. Source times are relative to the video track."""
    pins={}
    for t in keep:
        t=number(t)
        us=round((t-start)*1000000)
        require(t>=start and 0<=us<round(seconds*1000000),"保留时刻须在所选源片区间内，不含出点")
        # Preserve the in-point. Put a later pose on the nearest remaining sample.
        i=min(count-1,max(int(us>0),int(us*count/(seconds*1000000)+.5)))
        require(i not in pins or pins[i]==us,"两个保留时刻落在同一输出帧，请提高帧率或只留一个")
        pins[i]=us
    # fps rounds up. The last frame at or before the requested time must
    # land no later than i, and every later source frame strictly after i.
    for i,us in sorted(pins.items()):
        edge=i*ticks*10000//count
        clock+=f";st(0,if(lte(PTS,{us}),min(ld(0),{edge}),max(ld(0),{edge+1})))"
    return clock, {i:round(start+us/1000000,6) for i,us in sorted(pins.items())}


def convert(source, output, *, start=0, seconds=None, fps=20, width=480, keep=()):
    source=Path(source).resolve(strict=True)
    output=Path(output).absolute()
    require(source.is_file() and source.suffix.lower() in (".mp4",".mov",".webm",".mkv",".avi",".m4v"),
            "请选择获准使用的本地视频")
    require(output.suffix.lower()==".gif" and output.parent.is_dir() and not output.exists(),
            "请选择已有目录中的新 .gif 文件")
    require(type(width) is int and width>=2 and type(fps) is int and 1<=fps<=50,
            "宽度至少 2 像素，GIF 帧率须为 1 到 50 的整数")
    start=number(start)
    require(start>=0,"入点不可为负")
    offset,extent=video_window(source)
    seconds=extent-start if seconds is None else number(seconds)
    require(seconds>0 and start+seconds<=extent+.001,"区间无效或超出源片画面时长")
    # GIF delays are integer hundredths. Space the samples over exactly one loop.
    ticks=int(seconds*100+.500000001)
    count=min(int(seconds*fps+.500000001),ticks//2)
    require(count>=2,"有效区间不足两帧")
    last=ticks-((count-1)*ticks+count//2)//count
    args=[os.environ.get("CINE_FFMPEG") or "ffmpeg","-v","error","-nostdin","-n","-protocol_whitelist","file,pipe",
          "-ss",str(max(0,start-1)),"-noaccurate_seek","-copyts","-i",str(source)]
    # Keep the pose displayed at the in-point, including inside a long hold.
    # An inner change can land on the nearest sample, but never advance by
    # more than half the incoming gap or half a GIF sample. This prevents
    # alternating 3/1 steps with 48 -> 24 fps on millisecond time bases.
    at=round((offset+start)*1000000)
    end=round((offset+start+seconds)*1000000)
    gap=f"min(PTS-PREV_INPTS,{end-at}/{count})/2"
    clock=f"if(isnan(PREV_INPTS)+lte(PTS,0),0,max(1,(PTS-{gap})*{ticks*10000}/{end-at}))"
    if keep:
        clock,pins=hold_samples(f"st(0,{clock})",keep,start,seconds,count,ticks)
    filters=(f"settb=AVTB,trim=end_pts={end},setpts=PTS-({at}),"
             f"setpts='{clock}',"
             f"fps={count*100}/{ticks}:start_time=0:round=up:eof_action=pass,"
             f"tpad=stop_mode=clone:stop={count},trim=end_frame={count},scale={width}:-1:flags=lanczos")
    graph=f"[0:v:0]{filters},split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle[v]"
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        temp=Path(folder)/"loop.gif"
        subprocess.run(args+["-filter_complex",graph,"-map","[v]","-an","-loop","0","-final_delay",str(last),str(temp)],check=True)
        data=inspect(temp)
        streams=data["streams"]
        require(len(streams)==1 and streams[0].get("codec_name")=="gif" and streams[0]["width"]==width,
                "未得到目标尺寸的单视频 GIF")
        frames=int(streams[0].get("nb_read_frames") or 0)
        duration=float(data["format"]["duration"])
        require(frames==count and abs(duration*100-ticks)<.01,"输出帧数或播放时长有偏差，核对源片和入点")
        note=loop_note(args[0],temp,count,ticks)
        with temp.open("rb") as reader,output.open("xb") as writer:
            shutil.copyfileobj(reader,writer)
    result=dict(path=str(output),frames=frames,duration=duration,width=width,
                height=streams[0]["height"],bytes=output.stat().st_size,
                review="已核格式和帧数。"+note+"按目标尺寸连放三轮，复看尾首动作、轮廓和闪色。")
    if keep:
        result["kept_source_seconds"]=pins  # Output frame numbers start at zero.
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--seconds",type=float)
    p.add_argument("--fps",type=int,default=20)
    p.add_argument("--width",type=int,default=480)
    p.add_argument("--keep",type=float,action="append",help="保留视频轨某一源秒的姿势，可重复指定")
    print(json.dumps(convert(**vars(p.parse_args())),ensure_ascii=False,indent=2))
