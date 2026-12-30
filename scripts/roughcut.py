#!/usr/bin/env python3
"""Validate a timed edit with optional transitions, split cuts and music and optionally render a local review copy."""
import project_io
import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import editfx


def require(what, why):
    if not what:
        raise ValueError(why)


def number(n):
    require(type(n) in (int, float) and math.isfinite(n), f"无效秒数或参数 {n!r}")
    return float(n)


def span(pair):
    a, b = map(number, pair)
    require(0 <= a < b, f"区间应递增且非负 {pair}")
    return a, b


def run(args):
    if args[0]=="ffmpeg":
        args=[os.environ.get("CINE_FFMPEG") or "ffmpeg", *args[1:]]
    p = subprocess.run(args, capture_output=True, text=True)
    require(p.returncode == 0, p.stderr[:1400] or f"{args[0]} 未完成")
    return p.stdout


def probe(path, kind):
    require(path.is_file(), f"文件缺失 {path}")
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams",
                           "-show_format", "-of", "json", str(path)]))
    s = next((i for i in data["streams"] if i["codec_type"] == kind), None)
    require(s is not None, f"{path} 缺少 {kind}")
    d = float(s.get("duration") or data["format"].get("duration", 0))
    require(d > 0 and math.isfinite(d), f"无法确认时长 {path}")
    audio = next((i for i in data["streams"] if i["codec_type"] == "audio"), None)
    if kind == "video" and audio is not None:
        times = [float(t.get("start_time") or 0) for t in (s, audio)]
        require(abs(times[0] - times[1]) < 0.001, f"{path} 声画起点不同，需按时间戳对齐后再剪")
    return d, audio is not None


def label(value):
    return isinstance(value, str) and bool(value.strip())


def check_story(data, rows):
    """Validate repeated footage, declared screen order, state and prerequisites."""
    clips = data["clips"]
    voices = data.get("voices", [])
    expected = data.get("story")
    if "story" in data:
        require(isinstance(expected, list) and expected and all(map(label, expected)),
                "story 需按放映顺序列出关键事件名")
        require(len(set(expected)) == len(expected), "每次事件须有独立名称")
    else:
        require("after" not in data and not any("cue" in v for v in voices) and
                not any(set(c) & {"events","lane","enter_state","leave_state","gap"}
                        for c in clips), "分线、前置条件或事件检查需要 story 放映顺序")
    events, state, used = [], {}, {}
    for item, row in zip(data["clips"], rows):
        name = row["id"]
        lane = item.get("lane", "主线")
        require(label(lane), f"{name} 缺少分线名")
        last = state.setdefault(lane, {})
        for which in ("enter_state", "leave_state", "gap"):
            fields = item.get(which, {})
            require(isinstance(fields, dict) and all(label(k) and label(v) for k, v in fields.items()),
                    f"{name} {which} 请用非空文字键值")
        before = item.get("enter_state", {})
        for key, value in before.items():
            if key in last and last[key] != value:
                require(key in item.get("gap", {}),
                        f"{name} {lane} 的{key}从 {last[key]} 变为 {value}，缺少交代")
        last.update(before)
        last.update(item.get("leave_state", {}))
        if "replay" in item:
            require(label(item["replay"]), f"{name} 请说明重放理由")
        past = used.setdefault(row["file"], [])
        for a, b, previous in past:
            if max(a, row["src_in"]) < min(b, row["src_out"]) - 1e-6:
                require(label(item.get("replay")), f"{name} 和 {previous} 重复采用同一源画面")
        past.append((row["src_in"], row["src_out"], name))
        require(isinstance(item.get("events", []), list), f"{name} events 须为列表")
        for event in item.get("events", []):
            require(isinstance(event, list) and len(event) == 3 and label(event[0]),
                    f"{name} 事件需为 [名称,源入秒,源出秒]")
            a, b = span(event[1:])
            require(row["src_in"] <= a and b <= row["src_out"],
                    f"{name} 裁掉了事件 {event[0]} 的部分或全部")
            offset = row["dst_in"] - row["src_in"]
            events.append((round(a + offset, 6), event[0], round(b + offset, 6)))
    if expected is None:
        return
    # An audible clue has its own clock. Do not count it again as picture.
    for voice, row in zip(voices, rows[len(clips):]):
        if "cue" in voice:
            require(label(voice["cue"]), f'{row["id"]} 的 cue 需为事件名')
            events.append((row["dst_in"], voice["cue"], row["dst_out"]))

    actual = [e[1] for e in sorted(events, key=lambda e: e[0])]
    require(actual == expected,
            f"关键事件遗漏、重复或放映顺序不符。预期 {expected}，当前 {actual}")

    # Only explicit finish-before-start constraints. Overlaps and flashbacks
    # remain legal for all other pairs, even across different lanes.
    times = {name: (start,end) for start,name,end in events}
    after = data.get("after", {})
    require(isinstance(after,dict), "after 需用事件名映射到前置事件列表")
    for name, prereqs in after.items():
        require(name in times and isinstance(prereqs,list) and prereqs
                and all(label(k) and k in times and k != name for k in prereqs),
                f"{name} 的前置事件无效或不在 story 中")
        for first in prereqs:
            require(times[first][1] <= times[name][0],
                    f"{first} 到 {times[first][1]:g} 秒才结束，{name} 在 {times[name][0]:g} 秒提前开始")


def grade_filter(clip):
    """Explicit, bounded SDR trims only. Never apply a statistical suggestion automatically."""
    if "grade" not in clip:
        return ""
    g=clip["grade"]
    require(isinstance(g,dict) and set(g)=={"sdr","values","reason"} and g["sdr"] is True
            and label(g["reason"]) and isinstance(g["values"],list) and len(g["values"])==3,
            "需核对 SDR、同景依据和三个调色参数")
    bright,contrast,sat=map(number,g["values"])
    require(abs(bright)<=.035 and .94<=contrast<=1.06 and .92<=sat<=1.08,"调色超出轻调范围")
    return f"eq=brightness={bright}:contrast={contrast}:saturation={sat},"


def plan(data, base, media):
    fps = number(data.get("fps", 25))
    require(1 <= fps <= 120, "请提供有效帧率")
    width, height = data.get("size", [1280, 720])
    require(all(type(x) is int and 0 < x <= 8192 and x % 2 == 0
                for x in [width, height]), "画面宽高应为合理的偶数")
    tracks, ids, blocks, intervals = [], set(), [], []
    pictures = {}
    total = 0
    require(isinstance(data["clips"], list) and data["clips"], "计划需要画面")
    voices = data.get("voices", [])
    require(isinstance(voices, list), "voices 须为列表")
    music = editfx.music_items(data)
    silent=data.get("video_only",False)
    require(type(silent) is bool,"video_only 应为布尔值")
    if silent:
        require(not voices and not music and not data.get("lines") and
                data.get("music_mode","off") in ("off","auto"),"纯画面交付不能指定声音或对白")
    for kind, items in [("video", data["clips"]), ("audio", voices), ("music", music)]:
        require(all(isinstance(i, dict) for i in items), f"{kind} 轨道项无效")
        for item in items:
            name = item["id"]
            require(isinstance(name, str) and name.strip() and name not in ids, "编号为空或重复")
            ids.add(name)
            start, end = span(item["src"])
            length = end - start
            require(isinstance(item["file"], str) and item["file"].strip(), f"{name} 文件名为空")
            path = (base / item["file"]).resolve()
            has_audio = None
            if media:
                require(item.get("verified") is True, f"{name} 尚未复核实际事件")
                duration, has_audio = probe(path, "video" if kind == "video" else "audio")
                require(end <= duration + 0.001, f"{name} 超出实长 {duration:.3f}")
            gain = number(item.get("gain", 0 if silent else 1.0))
            require(not silent or (not gain and not item.get("audio_shift")),name+" 纯画面交付与原声冲突")
            require(0 <= gain <= 4, f"{name} 增益异常")
            style, overlap, shift = 'cut', 0., 0.
            if kind == "video":
                grade_filter(item)
                style, overlap, shift = editfx.join(item, tracks[-1] if tracks else None, length, fps)
                total -= overlap
                dest = total
                total += length
                require(length * fps >= 1 - 1e-6, f"{name} 不足一帧")
                pictures[name] = (start, end, dest)
                for zone in item.get("keep", []):
                    a, b = span(zone)
                    require(start <= a < b <= end, f"{name} 剪掉受保护的表演或余韵")
                for zone in item.get("protect", []):
                    a, b = span(zone)
                    blocks.append((dest + a - start, dest + b - start, name))
                    require(has_audio is not False and gain > 0, f"{name} 缺少受保护原声")
            elif kind == "music":
                require(gain > 0, "音乐母带增益为零")
                if "music" in data:
                    require(abs(length - total) < 1e-6, "指定的连续音乐源区间须与片长一致")
                    require(number(item.get("at",0)) == 0, "连续母带从零开始")
                dest = number(item.get("at",0))
            else:
                require(gain > 0, f"{name} 独立人声音量为零")
                require(item["track"] in ("inner", "narration", "adr"), "未知独立轨")
                dest = number(item["at"])
                window_start, window_end = span(item["window"])
                require(window_start <= dest and dest + length <= window_end + 1e-6
                        and window_end <= total + 1e-6, f"{name} 不在可用窗口内")
                require(all(isinstance(item[k], str) and item[k].strip()
                            for k in ("enter", "stress", "exit", "fallback")), f"{name} 缺声画事件")
                intervals.append((dest, dest + length, name))
            if kind in ("audio","music") and "sync" in item:
                sync = item["sync"]
                voice_sec = number(sync["source"])
                clip_sec = number(sync["event"])
                require(sync["clip"] in pictures, f"{name} 找不到对应画面")
                src_in, src_out, dst_in = pictures[sync["clip"]]
                require(src_in <= clip_sec < src_out, f"{name} 画面事件落在采用区间外")
                require(start <= voice_sec < end, f"{name} 声音锚点落在音源采用区间外")
                delta = (dest + voice_sec - start) - (dst_in + clip_sec - src_in)
                require(abs(delta) <= 1/fps+1e-6, f"{name} 声音锚点与画面偏差 {delta:+.3f} 秒，超过一帧")
            tracks.append(dict(id=name, track=item["track"] if kind == "audio" else ("music" if kind == "music" else "picture"),
                               file=str(path), src_in=start, src_out=end,
                               dst_in=round(dest, 6), dst_out=round(dest+length, 6),
                               gain=gain, audio=has_audio, style=style, overlap=overlap, shift=shift,
                               sound_in=start, sound_out=end, zoom='', fade_in=0.,fade_out=0.,origin=''))
    require(total > 0, "缺少画面")
    require(abs(total-number(data["target"])) < 0.001, f"实际计划 {total:.3f} 秒与目标不合")
    editfx.prepare(data["clips"], tracks, media, probe)
    if "rhythm" in data:
        from cutbeats import audit
        audit(data,tracks,blocks)
    for i, (a, b, name) in enumerate(intervals):
        for c, d, other in blocks + intervals[:i]:
            require(min(b,d)-max(a,c) < 1e-6, f"{name} 与 {other} 声音冲突")
    if "signal_review" in data:
        rules=data["signal_review"]
        require(isinstance(rules,dict) and set(rules)<={"holds","compare"} and
                all(isinstance(v,list) for v in rules.values()),"信号复核须用 holds 和 compare 列表")
        for hold in rules.get("holds",[]):
            require(isinstance(hold,dict) and label(hold.get("why")) and "at" in hold
                    and span(hold["at"])[1]<=total+.002,"停顿缺说明或越界")
        for pair in rules.get("compare",[]):
            require(isinstance(pair,dict) and set(pair)=={"reference","candidate"},"缺参照或候选")
            for zone in pair.values():
                a,b=span(zone)
                require(b<=total+.002 and (b-a)*fps>=3-1e-6,"同景采样超界或不足三帧")
    duck = editfx.music_plan(data, tracks, blocks, intervals, total, media)
    check_story(data, tracks)
    return tracks, round(total,6), fps, width, height, duck


def _renderer_flags(binary):
    options=run([binary,"-hide_banner","-h","full"])
    require("-fps_mode" in options, "缺 -fps_mode")
    for target,flag in (("filter=alimiter","latency"),("filter=amix","normalize")):
        require(flag in run([binary,"-hide_banner","-h",target]),"缺 "+flag)
    return "-filter_complex_script" if "-filter_complex_script" in options else "-/filter_complex"


def renderer():
    """Respect an explicit override. Only try a locally installed fallback before rendering."""
    explicit=os.environ.get("CINE_FFMPEG")
    binary=explicit or "ffmpeg"
    try:
        return binary,_renderer_flags(binary)
    except (ValueError,OSError) as error:
        if explicit:
            raise ValueError(f"CINE_FFMPEG 指定版本不可用，{error}") from error
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            fallback=get_ffmpeg_exe()
            require(Path(fallback).is_file(),"找不到备用程序")
            option=_renderer_flags(fallback)
        except (ImportError,RuntimeError,ValueError,OSError) as fallback_error:
            raise ValueError(f"默认 FFmpeg 不可用，{error}。请设置兼容的 CINE_FFMPEG。备用检查 {fallback_error}") from error
        print(f"默认 FFmpeg 不兼容，合成使用 {fallback}",file=sys.stderr)
        return fallback,option


def render(spec, rows, total, fps, w, h, duck, out):
    require(not out.exists(), "输出目录已存在，请使用新目录")
    binary,graph_option=renderer()
    out.mkdir(parents=True)
    items = spec["clips"] + spec.get("voices", [])
    items += editfx.music_items(spec)
    for item, row in zip(items, rows):
        item["file"] = row["file"]
    (out/"plan.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out/"timeline.csv").open("w", newline="", encoding="utf-8-sig") as f:
        cw = csv.DictWriter(f, fieldnames=rows[0].keys())
        cw.writeheader()
        cw.writerows(rows)
    # Convert each source independently so video and native sound travel together.
    cmd = [binary, "-v", "error", "-nostdin", "-n", "-filter_complex_threads","2"]
    graph, voices, separate = [], [], []
    sample_count = round(48000 * total)
    silent=spec.get("video_only",False)
    stems = [] if silent else [out / "native.wav"]
    normal = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    for i, r in enumerate(rows):
        cmd += ["-i", r["file"]]
        a, b = r["src_in"], r["src_out"]
        # Use absolute sample boundaries so fractional seconds do not accumulate drift.
        left = round(48000 * r["dst_in"])
        samples = round(48000 * r["dst_out"]) - left
        require(samples > 0, f'{r["id"]} 不足一个音频采样')
        g = r["gain"]
        sa,sb = r["sound_in"],r["sound_out"]
        if r["track"] == "picture":
            samples = round(48000*(r["dst_out"]+sb-b))-round(48000*(r["dst_in"]+sa-a))
            require(samples>0, "声桥使同期声消失")
        sound = (f"[{i}:a:0]asetpts=PTS-STARTPTS,atrim=start={sa}:end={sb},asetpts=PTS-STARTPTS,"
                 f"{normal},volume={g},apad=whole_len={samples}" if r["audio"] else
                 f"anullsrc=r=48000:cl=stereo,{normal}")
        sound += f",atrim=end_sample={samples},asetpts=N/SR/TB"
        if r["track"] == "picture":
            # Round cumulative boundaries once. Rounding each clip length independently
            # lets cuts drift away from native sound when source frame rates differ.
            frames = round(r["dst_out"] * fps) - round(r["dst_in"] * fps)
            require(frames > 0, f'{r["id"]} 无可用输出帧')
            # Preserve the gap from the requested in point to the first usable
            # frame. Rebasing that frame to zero loses time at every short cut.
            graph.append(f"[{i}:v:0]setpts=PTS-STARTPTS,settb=AVTB,trim=start={a}:end={b},"
                         f"setpts=PTS-{round(a*1000000)},fps={fps}:start_time=0:eof_action=pass,"
                         f"trim=end_frame={frames},setpts=PTS-STARTPTS,"
                         +grade_filter(spec["clips"][i])
                         +f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                         f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
                         +editfx.zoom_filter(r,frames,fps,w,h)
                         +f",fps={fps}:eof_action=pass[v{i}]")
            if not silent:
                graph.append(sound + f"[a{i}]")
        else:
            if r["track"]=="music":
                sound += editfx.music_filter(r, duck)
            graph.append(sound + f",adelay={left}S:all=1,apad=whole_len={sample_count},"
                         f"atrim=end_sample={sample_count},asetpts=N/SR/TB,asplit=2[t{i}][s{i}]")
            voices.append(f"[t{i}]")
            stems.append(out / f'{i:03d}-{r["track"]}.wav')
            separate += ["-map", f"[s{i}]", "-c:a", "pcm_s24le", str(stems[-1])]
    editfx.join_graph(graph, rows[:len(spec["clips"])],fps,silent)
    if not silent:
        graph.append("[base]"+"".join(voices)+f"amix=inputs={len(voices)+1}:duration=first:normalize=0,"
                 "alimiter=limit=0.94:latency=1[mix]")
    # Use a filter file to avoid length limits on complex timelines.
    script = out/"filters.txt"
    script.write_text(";\n".join(graph),encoding="utf-8")
    mux=["-an"] if silent else ["-map","[mix]","-c:a","aac","-b:a","192k"]
    native=[] if silent else ["-map","[native]","-c:a","pcm_s24le",str(out/"native.wav")]
    run(cmd + [graph_option,str(script),"-map","[pic]",
               "-r",str(fps),"-fps_mode","cfr","-c:v","libx264","-preset","veryfast","-crf","18"] + mux +
               ["-movflags","+faststart","-t",str(total),str(out/"review.mp4")] + native + separate)
    actual, has_audio = probe(out/"review.mp4","video")
    require(abs(actual-total) <= 1/fps+0.002 and has_audio!=silent, "粗剪时长或音轨异常，需复核")
    if not silent:
        mixed, _ = probe(out/"review.mp4", "audio")
        require(abs(mixed-total) <= 0.025, "混音长度异常，需复核")
    for stem in stems:
        seconds, _ = probe(stem, "audio")
        require(abs(round(seconds * 48000) - sample_count) <= 1,
                f"{stem.name} 长度异常，需复核")
    count = int(run(["ffprobe","-v","error","-select_streams","v:0","-count_frames",
                     "-show_entries","stream=nb_read_frames","-of","csv=p=0",str(out/"review.mp4")]).strip())
    require(count==round(total*fps), f"导出 {count} 帧，预计 {round(total*fps)} 帧，请复核实际素材")
    script.unlink()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--render", type=Path, metavar="NEW_DIRECTORY")
    args = p.parse_args()
    spec = project_io.read(args.plan)
    require(isinstance(spec, dict), "计划须为 JSON 对象")
    result = plan(spec, args.plan.resolve().parent, bool(args.render))
    if args.render:
        render(spec, *result, args.render.resolve())
    print(json.dumps(dict(duration=result[1], rendered=bool(args.render),
                          timeline=result[0]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError) as exc:
        sys.exit(f"检查未通过，{exc}")
