"""Read measured cuts alongside an optional native EDL. Never infer acting from energy."""
import argparse,csv,json
from statistics import median
from impact import load
from roughcut import require

def describe(path,timeline=None):
    m=load(path)
    r=dict(seconds=m["duration"],detected_segments=len(m["shot_seconds"]),
           median_seconds=median(m["shot_seconds"]),tail_candidates=m.get("tail_candidate_cuts",[]))
    audio=path.with_name(path.name.removesuffix(".measure.json")+".audio.json")
    if audio.is_file():
        d=load(audio)
        require(d["source_sha256"]==m["source_sha256"],"声画测量版本不同")
        r.update(lufs=d.get("integrated_lufs"),sound_share=d.get("voiced_share"))
    if timeline:
        with open(timeline,encoding="utf-8-sig",newline="") as f:
            rows=[x for x in csv.DictReader(f) if x["track"]=="picture"]
        require(rows and abs(float(rows[-1]["dst_out"])-m["duration"])<.1,"剪辑单与影片时长不符")
        r["edit_intervals"]=len(rows)
        boundaries=[float(c["dst_in"]) for c in rows[1:]]
        r["edit_only"]=[t for t in boundaries if not any(abs(t-x)<.1 for x in m["cuts"])]
        r["detector_only"]=[t for t in m["cuts"] if not any(abs(t-x)<.1 for x in boundaries)]
    return r

if __name__=="__main__":
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--ref-edl")
    p.add_argument("--edit")
    a=p.parse_args()
    x,y=describe(a.reference,a.ref_edl),describe(a.candidate,a.edit)
    print(json.dumps(dict(reference=x,candidate=y,delta={k:round(y[k]-x[k],3)
          for k in x if type(x[k]) in (int,float) and type(y.get(k)) in (int,float)}),indent=2))
