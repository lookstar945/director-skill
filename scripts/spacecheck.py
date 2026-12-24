"""Local metric blocking sketch. Level cameras, vertical boxes and point-to-point tests."""
import argparse
from html import escape
import json
from math import dist, hypot, isfinite, radians, tan
from pathlib import Path


def vec(x, n=3):
    if not (isinstance(x,list) and len(x)==n and
            all(type(i) in (int,float) and isfinite(i) and abs(i)<=1e5 for i in x)):
        raise ValueError("检查坐标或尺寸")
    return x


def corners(b):
    x,y,z=vec(b["base"])
    w,d,h=vec(b["size"])
    if min(w,d,h)<=0:
        raise ValueError("尺寸必须大于零")
    return [(x+i*w/2,y+j*d/2,z+k*h) for k in (0,1)
            for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]


def intersects(a,b,box):
    lo,hi=1e-6,1-1e-6
    pts=corners(box)
    for x,y,left,right in zip(a,b,pts[0],pts[6]):
        if abs(y-x)<1e-9:
            if x<left or x>right:
                return False
        else:
            u,v=sorted(((left-x)/(y-x),(right-x)/(y-x)))
            lo,hi=max(lo,u),min(hi,v)
        if lo>hi:
            return False
    return True


def camera(cam):
    x,y,z=vec(cam["at"])
    a,b=vec(cam["toward"],2)
    length=hypot(a-x,b-y)
    angle=vec([cam["hfov"]],1)[0]
    if length<1e-6 or not 5<=angle<=160:
        raise ValueError("检查水平视向和视角")
    dx,dy=(a-x)/length,(b-y)/length
    f=480/tan(radians(angle/2))
    def project(p):
        u,v,h=p[0]-x,p[1]-y,p[2]-z
        depth=u*dx+v*dy
        if depth<=.01:
            return None
        return (480+f*(u*dy-v*dx)/depth,270-f*h/depth,depth)
    return project


def render(doc):
    boxes=doc["boxes"]
    if not boxes or not doc["cameras"]:
        raise ValueError("请提供物件和机位")
    ids=[b["name"] for b in boxes]
    if len(set(ids))!=len(ids):
        raise ValueError("物件名称重复")
    shapes=[corners(b) for b in boxes]
    page=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>空间排练</title><style>body{background:#192127;color:#f2eee7;font:16px/1.65 system-ui;margin:3vw auto;width:92%;max-width:1400px}
h1,h2{font-weight:500}h2{font-size:20px}p{color:#d7c8b2}b{color:#edbc7b}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(450px,100%),1fr));gap:2vw}svg{width:100%;background:#2c393f}text{fill:#faf3df;font:20px system-ui;paint-order:stroke;stroke:#182325;stroke-width:4px}</style>''',
          '<h1>'+escape(doc["title"])+'</h1>',
          '按假设尺寸排练，单位为米。水平机位，16∶9。只验证指定点的距离和直线遮挡，色块为简化体积。']
    for test in doc.get("reach",[]):
        a,b=vec(test["a"]),vec(test["b"])
        cap=vec([test["budget"]],1)[0]
        if cap<=0:
            raise ValueError("距离上限无效")
        gap=dist(a,b)
        result="超出假定距离" if gap>cap+1e-7 else "距离内，仍须检查关节和障碍"
        page.append(f'<p><b>{escape(test["name"])}</b>　{gap:.2f} m ／ 假定可达 {cap:.2f} m　{result}</p>')
    page.append('<main>')
    for cam in doc["cameras"]:
        project=camera(cam)
        polys,labels,logs=[],[],[]
        for i,(box,pts) in enumerate(zip(boxes,shapes)):
            name=escape(ids[i])
            proj=[project(pt) for pt in pts]
            if not all(proj):
                if any(proj):
                    logs.append(name+"跨过机位平面，未绘出")
                continue
            color={"actor":"#c69366","prop":"#709e97","wall":"#77848c"}.get(box.get("kind"),"#77848c")
            for face,k in [((0,1,2,3),.54),((0,1,5,4),.83),((2,3,7,6),.83),
                           ((1,2,6,5),.66),((3,0,4,7),.66),((4,5,6,7),1)]:
                xy=" ".join(f'{proj[m][0]:.2f},{proj[m][1]:.2f}' for m in face)
                dark=''.join(f'{int(int(color[j:j+2],16)*k):02x}' for j in (1,3,5))
                polys.append((sum(proj[m][2] for m in face)/4,
                              f'<polygon fill="#{dark}" stroke="#283538" points="{xy}"/>'))
            if "point" not in box:
                continue
            target=vec(box["point"])
            to=project(target)
            if not to or not(0<=to[0]<=960 and 0<=to[1]<=540):
                logs.append(name+"观察点出画")
                continue
            blocked=[escape(o["name"]) for o in boxes if o is not box and intersects(cam["at"],target,o)]
            logs.append(name+("被"+"、".join(blocked)+"挡住" if blocked else "观察点无遮挡"))
            x,y,_=to
            labels.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{"#ff6464" if blocked else "#ffe687"}"/><text x="{x+9}" y="{y-8}">{name}</text>')
        page.append('<section><h2>'+escape(cam["name"])+f'　{cam["hfov"]}°</h2><svg viewBox="0 0 960 540">'+
                    ''.join(poly for _,poly in sorted(polys,reverse=True))+''.join(labels)+
                    '</svg><p>'+'　'.join(logs)+'</p></section>')
    return ''.join(page)+'</main>交叠面为近似绘制。红点代表可能遮挡，检查实景和完整动作后再选机位。</html>'


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    try:
        html=render(json.loads(args.plan.read_text(encoding="utf-8-sig")))
        if args.out.suffix.lower()!=".html":
            raise ValueError("请给新的 html 文件名")
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as stream:
            stream.write(html)
        print(args.out.resolve())
    except (ValueError,KeyError,TypeError,OSError) as e:
        p.error(str(e))
