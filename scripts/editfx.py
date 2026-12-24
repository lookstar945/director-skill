"""Timeline math shared by the creative and straight edit paths. Times are seconds."""
import math
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def val(x):
    check(type(x) in (float, int) and math.isfinite(x), "秒数与参数须为有限数字")
    return float(x)


def conflict(a, b, c, d):
    return min(b, d) > max(a, c) + 1e-6


def join(clip, previous, length, fps):
    """A visual overlap consumes time. A split edit moves only the audio cut."""
    name = clip['id']
    effect = clip.get('transition', {})
    style = effect.get('type', 'cut')
    seconds = val(effect.get('duration', 0))
    shift = val(clip.get('audio_shift', 0))
    check(style in ('cut','fade','fadeblack','fadewhite','dissolve','smoothleft','smoothright'),
          f"{name} 不支持此转场")
    check((style == 'cut' and seconds == 0) or
          (style != 'cut' and seconds * fps >= 1 - 1e-6), f"{name} 转场时长无效")
    check(not seconds or abs(seconds*fps-round(seconds*fps)) < 1e-5,
          f"{name} 请把转场时长对齐整帧")
    check(not (seconds and shift), f"{name} 同一接点请分开处理叠化与错位声桥")
    check(previous or not (seconds or shift), f"{name} 首镜不能有入场接缝")
    if seconds:
        available = previous['src_out'] - previous['src_in'] - previous['overlap']
        check(min(length,available)-seconds >= 1/fps-1e-6,
              f"{name} 过渡重叠过长，需留出独立画面")
    return style, seconds, shift


def prepare(clips, rows, check_media, probe):
    """Use extra source handles for J/L cuts, never slip an actor's sync."""
    used = {}
    for i, (clip,row) in enumerate(zip(clips,rows)):
        name = row['id']
        prev = rows[i-1] if i else None
        nxt = rows[i+1] if i+1 < len(clips) else None
        a, b = row['src_in'], row['src_out']
        head, tail = row['overlap'], nxt['overlap'] if nxt else 0
        x, y = row['shift'], nxt['shift'] if nxt else 0
        check(max(x,head) + max(-y,tail) < b-a-1e-6, f"{name} 接缝相撞")
        check(a+x >= -1e-6 and row['dst_in']+x >= -1e-6, f"{name} 原声头部余量不足")
        if x or y:
            check((not x or prev) and row['gain'] > 0 and row['audio'] is not False,
                  f"{name} 声桥需要可用原声")
        row['sound_in'] = max(0, a+x)
        row['sound_out'] = b+y
        for window in clip.get("exclude",[]):
            left,right=map(val,window)
            check(0<=left<right,name+" 禁用区间无效")
            check(not conflict(a,b,left,right),name+" 画面采用禁用区间")
            if row["gain"]>0:
                check(not conflict(row["sound_in"],row["sound_out"],left,right),
                      name+" 声桥采用禁用区间")
        if check_media and row['audio'] and row['gain'] > 0:
            d,_ = probe(Path(row['file']), 'audio')
            check(b+y <= d+.001, f"{name} 声桥或同期声超出真实音轨")
        if row['gain'] > 0 and row['audio'] is not False:
            spans = used.setdefault(row['file'],[])
            for begin,end,old in spans:
                if conflict(begin,end,row['sound_in'],row['sound_out']):
                    check(isinstance(clip.get('replay'),str) and clip['replay'].strip(),
                          f"{name} 与 {old} 重复采用同期声，请核查声桥余量")
            spans.append((row['sound_in'],row['sound_out'],name))
        for p,q in clip.get('keep', []):
            check(p >= a+head-1e-6 and q <= b-tail+1e-6, f"{name} 转场遮住受保护表演")
        for p,q in clip.get('protect', []):
            # A split edit may protect a word beyond the selected picture.
            check(p >= row['sound_in']+head-1e-6 and q <= row['sound_out']-tail+1e-6,
                  f"{name} 声桥或转场切掉受保护原声")
        zoom = clip.get('zoom')
        row['zoom'] = ''
        if zoom is not None:
            z0,z1,cx,cy = map(val,zoom)
            check(1 <= min(z0,z1) <= max(z0,z1) <= 10 and 0<=cx<=1 and 0<=cy<=1,
                  f"{name} 推近参数越界")
            row['zoom'] = [z0,z1,cx,cy]


def music_items(spec):
    check(not ('music' in spec and 'score' in spec), "连续母带与乐段表只能选一种")
    if 'music' in spec:
        return [spec['music']]
    cues=spec.get('score', [])
    check(isinstance(cues,list), "score 应为乐段列表")
    return cues


def music_plan(spec, rows, blocks, voices, total, rendering):
    cues = music_items(spec)
    tracks = [r for r in rows if r['track']=='music']
    quiet = spec.get('no_score', [])
    for pair in quiet:
        a,b=map(val,pair)
        check(0<=a<b<=total+1e-6, "留白区超出成片")
    method = spec.get('music_mode','auto')
    check(method in ('auto','off','existing','ai','mixed'), "未知配乐路线")
    check(not (method=='off' and cues), "已指定无配乐")
    if 'music' in spec:
        check(method in ('auto','existing'), "指定其他路线时请用 score 写清来源")
    for i,(item, r) in enumerate(zip(cues,tracks)):
        name = r['id']
        a,b = r['dst_in'],r['dst_out']
        check(0<=a<b<=total+1e-6, f"{name} 音乐超出成片")
        check(not any(conflict(a,b,c,d) for c,d in quiet), f"{name} 侵入配乐留白区")
        origin = item.get('origin','existing')
        check(origin in ('existing','ai') and method in ('auto','mixed',origin), f"{name} 选曲路线错误")
        if 'score' in spec:
            check('origin' in item and 'at' in item, f"{name} 缺来源或入点")
        if rendering:
            check(item.get('cleared') is True and isinstance(item.get('rights'),str)
                  and item['rights'].strip(), f"{name} 需核实使用依据与用途")
        fi,fo=map(val,item.get('fade',[0,0]))
        check(min(fi,fo)>=0 and fi+fo<=b-a+1e-6, f"{name} 淡变长于乐段")
        r.update(fade_in=fi,fade_out=fo,origin=origin)
        for earlier in tracks[:i]:
            c,d=earlier['dst_in'],earlier['dst_out']
            check(c<=a, "score 请按成片入点排序")
            if conflict(a,b,c,d):
                check(c<a and d<b and min(fi,earlier['fade_out'])>=d-a-1e-6,
                      f"{name} 两段音乐相叠，需要覆盖重合区的交叉淡变")
    # Use explicit dialogue and sync windows, independent of background loudness.
    level=val(spec.get('duck_db', 0 if 'music' in spec else 10))
    check(0<=level<=60, "duck_db 范围为 0 到 60")
    spans=[]
    for a,b,_ in sorted(blocks+voices):
        if spans and a<=spans[-1][1]+.12:
            spans[-1][1]=max(b,spans[-1][1])
        else:
            spans.append([a,b])
    return level,spans


def music_filter(row, duck):
    fi,fo=row['fade_in'],row['fade_out']
    a,b=row['dst_in'],row['dst_out']
    filters=''
    if fi:
        filters+=f",afade=t=in:st=0:d={fi}"
    if fo:
        filters+=f",afade=t=out:st={b-a-fo:.9f}:d={fo}"
    db, spans=duck
    if not db:
        return filters
    # Use short frames and time ramps, not the entire native mix as a sidechain.
    terms=[]
    for start,end in spans:
        if conflict(a,b,start-.10,end+.25):
            terms.append(f"clip(min((t-({start-a-.10:.6f}))/0.10,(({end-a+.25:.6f})-t)/0.25),0,1)")
    if terms:
        while len(terms)>1:
            terms=[f"max({u},{v})" for u,v in zip(terms[::2],terms[1::2])]+(terms[-1:] if len(terms)%2 else [])
        filters+=f",asetnsamples=n=240:p=0,volume='1-{1-10**(-db/20):.9f}*({terms[0]})':eval=frame"
    return filters


def zoom_filter(r, frames, fps, w, h):
    if not r['zoom']:
        return ''
    z0,z1,x,y = r['zoom']
    p=f"(on/{max(1,frames-1)})"
    z=f"{z0}+({z1-z0})*{p}*{p}*(3-2*{p})"
    return (f",zoompan=z='{z}':x='clip(iw*{x}-iw/zoom/2,0,iw-iw/zoom)':"
            f"y='clip(ih*{y}-ih/zoom/2,0,ih-ih/zoom)':d=1:s={w}x{h}:fps={fps},setsar=1")


def join_graph(graph, shots, fps, video_only=False):
    """Use one concat for straight cuts and paired picture/sound joins for overlaps."""
    if not any(row['overlap'] for row in shots):
        for typ,label in [('v','pic'),('a','nativepre')]:
            if video_only and typ=='a':
                continue
            pads=''.join(f'[{typ}{i}]' for i in range(len(shots)))
            end=f",setpts=N/({fps}*TB)" if typ=='v' else ''
            graph.append(pads+f"concat=n={len(shots)}:v={int(typ=='v')}:a={int(typ=='a')}{end}[{label}]")
    else:
        video,audio='[v0]','[a0]'
        for i,r in enumerate(shots[1:],1):
            d=r['overlap']
            if d:
                t=round(r['dst_in']*fps)/fps
                v=f"xfade=transition={r['style']}:duration={d:.9f}:offset={t:.9f}"
                samples=round(48000*shots[i-1]['dst_out'])-round(48000*r['dst_in'])
                a=f'acrossfade=ns={samples}'
            else:
                v='concat=n=2:v=1:a=0'
                a='concat=n=2:v=0:a=1'
            graph.append(f"{video}[v{i}]{v},fps={fps}:eof_action=pass[jv{i}]")
            if not video_only:
                graph.append(f"{audio}[a{i}]{a},asetpts=N/SR/TB[ja{i}]")
            video,audio=f'[jv{i}]',f'[ja{i}]'
        graph.append(video+"format=yuv420p[pic]")
        if not video_only:
            graph.append(audio+"anull[nativepre]")
    if not video_only:
        graph.append("[nativepre]asplit=2[native][base]")
