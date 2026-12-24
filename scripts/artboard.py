"""Generate a local, read-only review page. Only local image references, no uploads."""
import argparse
from html import escape
import os
from pathlib import Path
from urllib.parse import quote

PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file: 'self'; style-src 'unsafe-inline'">
<title>美术审片台</title>
<style>
*{box-sizing:border-box}
body{background:#18191b;color:#eee9df;margin:0;padding:clamp(16px,3vw,52px);font:16px/1.6 system-ui,sans-serif}
h1{font-size:clamp(24px,3vw,38px);font-weight:550;letter-spacing:.05em;margin:0}
p{color:#bbb9b3;margin:.6em 0 1.25em}label{display:inline-block;padding:.25rem .85rem;border:1px solid #555;border-radius:6px;cursor:pointer;margin:0 1rem .6rem 0}
input{width:1px;opacity:0;position:absolute}input:focus-visible+label{outline:3px solid white}
input:checked+label{color:#202122;background:#dfc394;border-color:#dfc394}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(380px,100%),1fr));gap:1.3rem;margin:1rem 0}
figure{margin:0;min-width:0}figcaption{padding:.6rem 0;overflow-wrap:anywhere;color:#d6d2c9}
b{font-variant-numeric:tabular-nums;margin-right:1em;color:#dfc394}
a{display:grid;align-items:center;background:#292a2d;overflow:hidden;height:clamp(235px,29vw,480px)}
img{display:block;width:100%;height:100%;min-height:0;object-fit:contain;color:#fff}
#gray:checked~main img{filter:grayscale(1)}
#blur:checked~main img{filter:blur(5px)}
#gray:checked~#blur:checked~main img{filter:grayscale(1) blur(5px)}
#small:checked~main a{height:140px}
#small:checked~main{grid-template-columns:repeat(auto-fill,minmax(min(230px,100%),1fr))}
#solo:checked~main{grid-template-columns:1fr}
#solo:checked~main a{height:78vh}
</style>
<h1>美术审片台</h1>
<p>第一眼落在哪里？缩小看轮廓，去色看明暗，虚化看哪些色块在争抢注意力。点图查看原件。</p>
<input type="checkbox" id="gray"><label for="gray">去色</label>
<input type="checkbox" id="blur"><label for="blur">虚化</label>
<input type="radio" name="size" id="small"><label for="small">缩略</label>
<input type="radio" name="size" id="grid" checked><label for="grid">并排</label>
<input type="radio" name="size" id="solo"><label for="solo">大图</label>
<main>CARDS</main>
<p>按选择顺序列出本地原图。显示辅助只用于相互比较，不代表实片构图或最终调色。页面不能脱离源文件单独分发。</p></html>"""


def build(paths, out):
    dest=Path(out).resolve()
    cards=[]
    for i,raw in enumerate(paths,1):
        path=Path(raw).resolve()
        if str(path).startswith(("//","\\\\")) or path.suffix.lower() not in {
                ".png",".jpeg",".jpg",".webp",".avif",".gif",".bmp"}:
            raise ValueError("请选本机可显示的位图 "+path.name)
        if not path.is_file() or path.stat().st_size==0:
            raise ValueError("缺少有效文件 "+path.name)
        try:
            link=quote(Path(os.path.relpath(path,dest)).as_posix(), safe="/")
        except ValueError:  # Different Windows drives
            link=path.as_uri()
        url=escape(link,quote=True)
        title=escape(path.name,quote=True)
        cards.append(f'<figure><a href="{url}" target="_blank" rel="noreferrer">'
                     f'<img src="{url}" alt="{title}"></a><figcaption><b>{i:02}</b>{title}</figcaption></figure>')
    if not cards:
        raise ValueError("至少选择一张图片")
    dest.mkdir(parents=True,exist_ok=True)
    output=dest/"index.html"
    with output.open("x",encoding="utf-8") as f:
        f.write(PAGE.replace("CARDS","\n".join(cards)))
    return output


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",nargs="+",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    try:
        print(build(a.files,a.out))
    except (ValueError,OSError) as e:
        p.error(str(e))

