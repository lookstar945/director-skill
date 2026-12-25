"""Transport for trusted provider profiles. No endpoint or secret comes from a project."""
import base64
import json
import mimetypes
import os
import re
import urllib.request as http
from urllib.error import HTTPError
from urllib.parse import urlsplit, quote

from roughcut import require, probe
from project_io import read, unique

FAL = "https://queue.fal.run/"
FAL_HOSTS = ["fal.media", "fal.run", "fal.ai"]
# Presets belong to this adapter only. A project must select a route explicitly.
FAL_MODELS = {
    "fal-still": ("image", "fal-ai/flux/schnell", 0),
    "fal-derive": ("image", "fal-ai/flux-pro/kontext", 1),
    "fal-voice": ("voice", "fal-ai/minimax/speech-2.8-hd", 0),
    "fal-music": ("music", "fal-ai/minimax-music/v2.6", 0),
}
for mode in ("text", "first", "ends", "reference"):
    endpoint = "image" if mode in ("first", "ends") else mode
    FAL_MODELS["fal-" + mode] = ("video", "bytedance/seedance-2.0/" + endpoint + "-to-video",
                                 {"first":1, "ends":2, "reference":9, "text":0}[mode])


def profiles():
    result = {}
    for key, (kind, model, images) in FAL_MODELS.items():
        p = dict(driver="fal", model=model, kind=kind, base=FAL, env="FAL_KEY",
                 hosts=FAL_HOSTS, images=images, audio=0, video=0)
        if kind == "video":
            p.update(mode=key[4:], durations=list(range(4,16)), native=True)
            if key == "fal-reference":
                p.update(audio=3, video=3, total=12)
        result[key] = p
    if os.environ.get("CINE_CONFIG"):
        for key, p in read(os.environ["CINE_CONFIG"]).items():
            require(key not in result and p["driver"] == "queue", "自定义入口重名或协议错误")
            u = urlsplit(p["base"])
            require((u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost","127.0.0.1")))
                    and u.hostname and not (u.username or u.password or u.query or u.fragment), "服务地址无效")
            require(not p.get("anonymous") or u.hostname in ("localhost","127.0.0.1"), "仅本机测试允许匿名")
            result[key] = p
    return result


def validate(p, job):
    kind = job["kind"]
    require(p["kind"] == kind and p["model"].strip(), "模型类型不匹配")
    if p["driver"] != "fal":
        return
    opts = job.get("options", {})
    allowed = {"video":{"aspect_ratio","resolution"}, "voice":{"voice_setting","language_boost"},
               "music":{"is_instrumental","lyrics"}, "image":{"image_size","aspect_ratio"}}[kind]
    require(not set(opts) - allowed, "此 fal 入口不支持所给参数")
    if kind == "voice":
        require(opts.get("voice_setting",{}).get("voice_id"), "须为该发声阶段选定实际 voice_id")
    if kind == "image":
        require(len(job["refs"]) == p["images"], "新制与母图派生需选择各自入口")
        require(("image_size" if p["images"] else "aspect_ratio") not in opts, "图片尺寸参数与入口不符")
    if kind == "video":
        require(opts.get("aspect_ratio") in ("21:9","16:9","4:3","1:1","3:4","9:16","auto"),
                "设置实际画幅")
    if kind == "music":
        require(opts.get("is_instrumental") is True or opts.get("lyrics"), "请指定纯音乐或歌词")


def packet(j):
    return {k:j[k] for k in ("kind","mode","prompt","options","native","seconds","delivery") if k in j}


def make_body(p, job, inputs):
    """Use the exact byte snapshots that were verified by the engine."""
    kind = job["kind"]
    opts = job.get("options", {}).copy()
    if p["driver"] == "queue":
        return dict(packet(job), model=p["model"], inputs=inputs)
    s = job["prompt"]
    if kind == "voice":
        return dict(opts, text=s, output_format="url")
    if kind == "music":
        return dict(opts, prompt=s)
    if kind == "image":
        if inputs:
            return dict(opts, prompt=s, image_url=inputs["@图片1"]["uri"])
        return dict(opts, prompt=s, num_images=1)
    mode = p["mode"]
    if mode == "reference":
        for key, label in (("图片","Image"),("音频","Audio"),("视频","Video")):
            tags = [k for k in inputs if k.startswith("@"+key)]
            if tags:
                opts[label.lower()+"_urls"] = [inputs["@"+key+str(i+1)]["uri"] for i in range(len(tags))]
                s = s.replace("@"+key, "@"+label)
    if mode in ("first","ends"):
        opts["image_url"] = inputs["@图片1"]["uri"]
        s = s.replace("@图片1","首帧")
        if mode == "ends":
            opts["end_image_url"] = inputs["@图片2"]["uri"]
            s = s.replace("@图片2","尾帧")
    return dict(opts, prompt=s, duration=str(int(job["seconds"])), generate_audio=job["native"])


def prepare(p, job, files):
    token = os.getenv(p.get("env") or "CINE_TOKEN", "")
    require(token or (p["driver"]=="queue" and p.get("anonymous") is True), "缺少入口凭据")
    inputs = {}
    duration = {"音频":0,"视频":0}
    require(sum(f.stat().st_size for f in files.values()) <= p.get("max_bytes", 80_000_000),
            "附件超过内联限制，请改用支持文件上传的入口")
    for tag, path in files.items():
        if p["driver"] == "fal" and p.get("mode") == "reference":
            if tag[1:3] in duration:
                duration[tag[1:3]] += probe(path, "audio" if tag.startswith("@音频") else "video")[0]
            require(path.stat().st_size <= {"图片":30,"音频":15,"视频":50}[tag[1:3]]*10**6,
                    "参考文件过大")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        raw = path.read_bytes()
        import hashlib
        inputs[tag] = dict(sha256=hashlib.sha256(raw).hexdigest(),
                           uri="data:"+mime+";base64,"+base64.b64encode(raw).decode())
    if p["driver"]=="fal":
        require(duration["音频"] <= 15 and (not duration["视频"] or 2<=duration["视频"]<=15),
                "参考音视频组合时长不符")
        require(sum(f.stat().st_size for t,f in files.items() if t.startswith("@视频"))<50_000_000,
                "视频参考总大小超限")
    return make_body(p,job,inputs), {k:v["sha256"] for k,v in inputs.items()}


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Declined(ValueError):
    """Explicit refusal or terminal error. A timeout is never a refusal."""


class ContentDeclined(Declined):
    """Only a typed content error. Never persist provider prose or rejected media."""

    def __init__(self, fields, categories):
        self.review = dict(fields=sorted(fields), categories=sorted(categories))
        super().__init__("服务明确报告内容限制，核对实际画面、声音及引用后再改稿，勿原样重投")


_POLICY_CODES = {"content_policy_violation", "image_content_policy_violation",
                 "content_filter", "responsibleaipolicyviolation"}
_CATEGORIES = {"violence", "sexual", "self-harm", "hate", "harassment", "illicit", "model_moderated"}
_FIELDS = {"prompt", "prompts", "negative_prompt", "text", "input_image", "image",
           "image_url", "image_urls", "end_image_url", "video_url", "video_urls",
           "audio_url", "audio_urls", "images", "inputs"}


def policy_refusal(data):
    """Read error envelopes only. A loc is a review lead, not proof of individual cause."""
    fields, categories = set(), set()
    found = False
    pending = [(data, 0)]
    while pending:
        node, depth = pending.pop()
        if not isinstance(node, dict):
            continue
        if depth < 4:
            for key in ("error", "innererror", "detail", "errors"):
                child = node.get(key)
                pending.extend((v, depth+1) for v in (child if isinstance(child, list) else [child]))
        if not any(isinstance(node.get(k), str) and node[k].lower() in _POLICY_CODES
                   for k in ("type", "code", "error_type")):
            continue
        found = True
        labels = node.get("categories")
        if isinstance(labels, list):
            categories.update(s for s in labels if isinstance(s, str) and s in _CATEGORIES)
        loc = node.get("loc")
        if isinstance(loc, list):
            path = loc[1:] if loc[:1] == ["body"] else loc
            if path and isinstance(path[0], str) and path[0] in _FIELDS:
                index = path[1] if len(path)>1 else None
                suffix = f"[{index}]" if type(index) is int and 0<=index<=9999 else ""
                fields.add(path[0]+suffix)
    return ContentDeclined(fields, categories) if found else None


def request(p, suffix, body=None, nonce=None, *, final_result=False):
    token = os.getenv(p.get("env") or "CINE_TOKEN", "")
    headers = {"Accept":"application/json"}
    if token and not p.get("anonymous"):
        headers["Authorization"] = ("Key " if p["driver"]=="fal" else "Bearer ") + token
    if nonce:
        headers["Idempotency-Key"] = nonce
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
    req = http.Request(p["base"].rstrip("/")+"/"+suffix, data=data, headers=headers)
    try:
        with http.build_opener(NoRedirect()).open(req,timeout=60) as resp:
            return json.loads(resp.read(8_000_000),object_pairs_hook=unique)
    except HTTPError as exc:
        try:
            # Only the submit rejection or a terminal result can settle an order.
            if ((body is not None and exc.code in {400,403,422}) or
                    (final_result and exc.code == 422)):
                try:
                    refusal = policy_refusal(json.loads(exc.read(65536),object_pairs_hook=unique))
                except (ValueError, OSError, RecursionError):
                    refusal = None
                if refusal:
                    raise refusal from None
            if body is not None and exc.code in {400,401,403,404,413,415,422}:
                raise Declined("拒绝提交 HTTP "+str(exc.code)+"，未确认内容原因") from None
            raise OSError("服务 HTTP "+str(exc.code)) from None
        finally:
            exc.close()


def receipt(p, ident):
    require(isinstance(ident,str) and re.fullmatch(r"[\w-]{1,180}",ident),"无有效回执")
    prefix = "/".join(p["model"].split("/")[:2])+"/requests/" if p["driver"]=="fal" else "jobs/"
    return prefix+quote(ident)


def submit(p, body, nonce):
    result = request(p, p["model"] if p["driver"]=="fal" else "jobs", body, nonce)
    ident = result["request_id"]
    receipt(p,ident)
    return ident


def poll(p, ident, kind):
    prefix = receipt(p,ident)
    fal = p["driver"]=="fal"
    result = request(p, prefix+("/status" if fal else ""))
    state = result["status"]
    if state in ("FAILED","CANCELLED","COMPLETED"):
        refusal = policy_refusal(result)
        if refusal:
            raise refusal
        if state != "COMPLETED" or result.get("error") or result.get("error_type"):
            raise Declined("服务报告任务失败，未确认内容原因")
    if state in ("IN_QUEUE","IN_PROGRESS"):
        return None
    require(state == "COMPLETED", "未知状态，请核对回执")
    if not fal:
        return result["url"]
    result = request(p, prefix, final_result=True)
    refusal = policy_refusal(result)
    if refusal:
        raise refusal
    return (result["images"][0] if kind=="image" else result["video" if kind=="video" else "audio"])["url"]


def download(p, url, temp, kind):
    u = urlsplit(url)
    allowed = p.get("hosts",[])
    require((u.scheme=="https" and u.hostname and any(u.hostname==h or u.hostname.endswith("."+h) for h in allowed))
            or (p["driver"]=="queue" and u.scheme=="http" and u.hostname in ("localhost","127.0.0.1")
                and u.netloc==urlsplit(p["base"]).netloc), "结果域名未在可信配置内")
    require(not (u.username or u.password), "禁止内嵌账户")
    size=0
    with http.build_opener(NoRedirect()).open(url,timeout=90) as r, temp.open("xb") as f:
        while chunk:=r.read(1024*1024):
            size+=len(chunk)
            require(size<=p.get("download_bytes",2_000_000_000),"返回文件过大")
            f.write(chunk)
        require(size and size==int(r.headers.get("Content-Length",size)), "返回文件不完整")
        return {"audio/mpeg":".mp3","audio/wav":".wav","audio/x-wav":".wav","audio/mp4":".m4a",
                "image/webp":".webp","image/png":".png","image/jpeg":".jpg","video/mp4":".mp4",
                "video/quicktime":".mov"}.get(r.headers.get_content_type(),
                    {"image":".png","video":".mp4","voice":".wav","music":".mp3"}[kind])
