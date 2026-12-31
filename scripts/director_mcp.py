#!/usr/bin/env python3
"""Local stdio entry. Limit projects to the operator-selected workspace."""
import sys
sys.dont_write_bytecode=True
import os
from pathlib import Path
from typing import Any
from mcp.server.fastmcp import FastMCP
from functools import wraps
from pydantic import StrictBool, StrictInt
import director
import prompt_atlas
from director import public_execute as execute
from production_plan import ID, require

server=FastMCP("cinematic-director")
root=Path(os.getenv("CINE_HOME",Path.home()/"CineProjects")).expanduser().resolve()


def project(name):
    require(ID.fullmatch(name) and (root/name).resolve().parent==root, "请用单层工程名")
    return root/name


@server.tool()
def studio_capabilities() -> dict[str,Any]:
    """Check restart_required, installed_engine_id, startup engine_id, current prompt atlas_id, local runtime, available provider routes and credential presence without sending media."""
    return dict(home=str(root),**execute("doctor"))


def current_tool(fn):
    """Stop a stale process before it can use a mixture of old and new modules."""
    @wraps(fn)
    def checked(*args,**kwargs):
        require(director.ENGINE_ID==director._engine_id(),
                "导演脚本已更新，本进程未执行操作。请使用当前 CLI 或重连 MCP 后核对版本。")
        with prompt_atlas.reading():
            return fn(*args,**kwargs)
    return server.tool()(checked)


@current_tool
def begin_direction(name:str, brief:str, locks:list[str], required:dict,
                    until:str="film", checkpoints:list[str]|None=None, focus:dict|None=None,
                    source_text:str|None=None, mode:str="auto", independent:StrictBool=False,
                    previous:str|None=None, adaptation:str="creative", music_policy:str="existing") -> dict[str,Any]:
    """Start a NEW managed production before planning. Pin minimum assets by ID {role,subject}.
    Pass any user story verbatim in source_text, separate from brief. Register known sensory goals in focus={assets:{id:goal},shots:{id:goal}}.
    mode: auto lets the director choose, sensory for pure spectacle, hybrid for narrative plus visual turns, story for narrative.
    adaptation: creative can condense, reorder and invent shots. Use faithful for strict scripts and factual reconstruction.
    music_policy: existing for trend-led selection from permitted recordings, off for no score, original ONLY when explicitly requested.
    independent=True requires an independent viewer.
    For a direct sequel pass the approved preceding project name in previous.
    until=film or assets. Only reserve requested user checkpoints from scope/story/design/shots."""
    return execute("begin",project(name),brief=brief,locks=locks,required=required,
                   until=until,checkpoints=checkpoints or [],focus=focus if focus is not None else {},mode=mode,independent=independent,
                   adaptation=adaptation,music_policy=music_policy,
                   **({"previous":previous} if previous is not None else {}),
                   **({"source_text":source_text} if source_text is not None else {}))


@current_tool
def next_direction(name:str, guide:str|None=None) -> dict[str,Any]:
    """Resume with decisions, guides and ticket. Optionally pass one current guide name to read just its relevant text. Use the same ticket for submit_direction. No separate model required."""
    return execute("next",project(name),guide=guide)


@current_tool
def submit_direction(name:str,ticket:str,result:dict) -> dict[str,Any]:
    """Return only the current task. preflight checks final prompt and bindings before video dispatch.
    order/claim require actual authorization, render writes media.
    A host_job must use return_host_job with the separate media ticket. Never retry unknown orders."""
    return execute("submit",project(name),ticket=ticket,result=result)


@current_tool
def reopen_direction(name:str,ticket:str,target:str,reason:str,source_text:str|None=None) -> dict[str,Any]:
    """Return to earliest affected step. Supply missing original source_text only at scope/story. Never replace it."""
    return execute("reopen",project(name),ticket=ticket,target=target,reason=reason,
                   **({"source_text":source_text} if source_text is not None else {}))


@current_tool
def confirm_direction(name:str,ticket:str,evidence:str,count:StrictInt=1,keys:list[str]|None=None,
                      retry_reason:str|None=None) -> dict[str,Any]:
    """Record an actual checkpoint or grant. Unchanged rejected inputs need a separate single-job retry_reason."""
    return execute("confirm",project(name),ticket=ticket,evidence=evidence,count=count,
                   retry_reason=retry_reason,
                   **({"keys":keys} if keys is not None else {}))


@current_tool
def drive_direction(name:str,steps:StrictInt) -> dict[str,Any]:
    """Only with authorization for separate Codex text runs. Two calls per task, at most four tasks.
    Stops at media, user decisions, rejection or missing dependencies. Never submits generation."""
    from director_worker import drive
    return drive(execute,project(name),steps=steps)


@current_tool
def prompt_guide(brief:str, model:str="", mode:str="", palette:dict|None=None) -> dict[str,Any]:
    """Offline production design, shot direction, genres, formats, art styles, spells and model-specific writing.
    Use * to list names. Optional palette arrays genre/form/style/fx override brief suggestions.
    Does not infer provider capabilities, generate media or place orders."""
    return prompt_atlas.lookup(brief, model, mode, palette)


@current_tool
def speech_guide(events:list[dict], spoken:bool=False, offscreen:bool=False) -> dict[str,Any]:
    """Plan utterances offline. Each event has kind (dialogue/offscreen/inner/narration),
    speaker and text. Optional short or continuous booleans, sample ID, via auto/native/separate/recording.
    Only mark spoken and offscreen true for verified language/performance and offscreen capability.
    Returns routing advice, never generates audio or video."""
    import speech_direction
    return dict(policy=speech_direction.POLICY,events=speech_direction.route(
        dict(events=events,spoken=spoken,offscreen=offscreen)))


@current_tool
def style_guide(text:str) -> dict[str,Any]:
    """Offline style lookup. Use a style name, brief or * for the index. Separate candidate scopes before writing prompts."""
    import stylebook
    result=stylebook.query(text)
    if text.strip()!="*":
        # Supplement missing profiles from the same cards used by prompt_guide.
        styles=prompt_atlas.find(text).get("style",[])
        extra=[k for k in styles if not stylebook.query(k)["profiles"]]
        if extra:
            result["materials"]=prompt_atlas.rows({"style":extra})["style"]
    return result


@current_tool
def allocate_performance(beats:list[dict], cap:dict, handles:list[float], single:bool=False) -> list[dict]:
    """Partition staged beats at legal boundaries. cap has durations or max_seconds. No generation."""
    return execute("allocate",beats=beats,cap=cap,handles=handles,single=single)


@current_tool
def check_production(plan:dict) -> dict[str,Any]:
    """Compile without submitting. Check wire_prompt when present, else request.prompt. Match labels to refs by slot. For source_audio enable the track on that source video. Review intended meaning, staging, lighting, timing and handoffs separately."""
    return execute("plan",plan=plan)


@current_tool
def save_production(name:str, plan:dict, revision:StrictInt=0, standalone:StrictBool=False) -> dict[str,Any]:
    """Legacy, file import or one standalone generation plus existing inputs only.
    For new film production use begin_direction. Managed saves use submit_direction."""
    return execute("revise" if revision else "create",project(name),plan=plan,revision=revision,standalone=standalone)


@current_tool
def production_status(name:str, full:bool=False) -> dict[str,Any]:
    """Inspect jobs, receipts, ready work and render. full includes plan and version history."""
    return execute("read" if full else "status",project(name))


@current_tool
def advance_production(name:str, submit:StrictInt=0, workers:int=2, wait:int=0) -> dict[str,Any]:
    """Probe local files, resume queued orders and download. Positive submit allows up to N NEW external jobs, possibly paid, only with user authorization."""
    return execute("run",project(name),submit=submit,workers=workers,wait=wait)


@current_tool
def claim_host_job(name:str,key:str) -> dict[str,Any]:
    """Reserve an Agent tool job, returning its precise attachment paths, ticket and request."""
    return execute("claim",project(name),key=key)


@current_tool
def return_host_job(name:str,key:str,ticket:str,file:str,used:dict[str,str]) -> dict[str,Any]:
    """Accept host-generated file and actual input tag-to-path map, all paths relative to this project."""
    return execute("attach",project(name),key=key,ticket=ticket,file=file,used=used)


@current_tool
def review_media(name:str,items:dict) -> dict[str,Any]:
    """Record observed sha256, accept boolean and note by job key after viewing or listening. For a watch_hold, investigate every issue first. Include resolve_watch equal to its current id to accept a verified false alarm. For shared_frames include observed_states by start/end for accepted clips, checked against check_seams."""
    return execute("review",project(name),items=items)


@current_tool
def inspect_media(name:str,key:str,options:dict) -> dict[str,Any]:
    """cast_check:{subject,against,reference_box,samples:[{at?,box}],other?,other_box?} compares aligned regions with approved images without judging identity. Image/video: style_check:{src?,at?,against?,ref_src?,ref_at?} samples style across actual source seconds with an optional approved comparison job, read only. Video: auto_watch:true (optional handoff) proposes local boxes with planned changes for review only. After visual confirmation, confirm_watch:{folder,bind:{state:"R1"}} rescans and PAUSES the source and downstream use on anomalies. For custom guards enforce_watch:true also pauses on anomalies. Otherwise use edges/step, or handoff [src_in,src_out] with optional regions {label:[x,y,w,h]} or tracks {name:{box:[x,y,w,h],anchors:[{n,box,why}]}}. Optional guards {label:{box or track,start,old:{n or job,box},new:{n or job,box}}} compare two reviewed states from source seconds start to end. Use the exact continuity key as label or set guard.state. Failures include repair findings, preview stills when possible and hypothetical branch impact. Previews cannot be adopted. After review, use_frame {folder,file,target,slot,observed,states} drafts a pending frame slot update. For a missing stage replace slot with derive {parent,route,keep,change}. For another view use a planned frame target and include view,landmarks in derive. use_frames accepts a list of use_frame requests for the same source, returning one draft without submission. For shotmap.capture, use_frames can instead be {folder,file,observed,states,targets?} with observed states and optional subset of targets. Music: length, optional hit and shape."""
    return execute("analyze",project(name),key=key,**options)


@current_tool
def reconcile_order(name:str,key:str,evidence:str,request_id:str|None=None,no_order:StrictBool=False,
                    content_declined:StrictBool=False) -> dict[str,Any]:
    """Recover orders. Only use content_declined for explicit host refusal with confirmed no_order."""
    return execute("resolve",project(name),key=key,evidence=evidence,request_id=request_id,
                   no_order=no_order,content_declined=content_declined)


@current_tool
def repair_branch(name:str,key:str,reason:str) -> list[str]:
    """Archive a defective take and invalidate its dependents. No new generation."""
    return execute("reset",project(name),key=key,reason=reason)


@current_tool
def render_edit(name:str,heard:list[dict]|None=None) -> dict[str,Any]:
    """Render the verified timeline, stems and contact sheets. On unchanged media, providing heard rechecks dialogue without rendering. Omission keeps previous findings."""
    return execute("render",project(name),heard=heard)


@current_tool
def finish_film(name:str,sha256:str,note:str,critique:dict|None=None) -> dict[str,Any]:
    """Record actual playback review. For inspection.targets supply critique with sha256 and timed items. Use critique.py --init for conform windows."""
    return execute("finish",project(name),sha256=sha256,note=note,critique=critique)


@current_tool
def assemble_timeline(name:str,edit:dict) -> dict[str,Any]:
    """Fill source intervals, target length and sync cue positions using approved takes. Apply via save_production."""
    return execute("assemble",project(name),edit=edit)


@current_tool
def export_film(name:str,include_sources:StrictBool=False,include_stems:StrictBool=False) -> dict[str,Any]:
    """Export approved film and relative edit records. Include source media or stems only when authorized."""
    return execute("export",project(name),include_sources=include_sources,include_stems=include_stems)


@current_tool
def preview_revision(name:str,plan:dict) -> dict[str,Any]:
    """Read-only comparison against a saved project. No generation, invalidation or save."""
    from impact import compare
    return compare(execute("read",project(name)),plan)


@current_tool
def inspect_storyboard(plan:dict) -> dict[str,Any]:
    """Read-only workflow focus, job dependencies, shot coverage and issue disposition. Includes selected set pieces (review.moments), planned evidence windows, handoff layers, required state versions, active slots and reuse opportunities when tracked. No media approval."""
    from studio import snapshot
    return snapshot(plan)


@current_tool
def music_trends(sources:list[str]|None=None,previous:dict|None=None,imports:list[dict]|None=None) -> dict[str,Any]:
    """Refresh public song chart metadata only. sources=[] for offline revalidation. No audio or uploads."""
    from musictrends import refresh
    return refresh(sources,previous,imports)


@current_tool
def plan_music(edit:dict,brief:dict,library:list[dict],snapshot:dict|None=None) -> dict[str,Any]:
    """Match permitted existing recordings to an edit. Pass music_trends snapshot for brief.trend_mode prefer (default) or only. No audio fetch."""
    from autoscore import propose
    return propose(edit,brief,library,snapshot)


@current_tool
def score_production(source:dict,brief:dict,library:list[dict],snapshot:dict|None=None) -> dict[str,Any]:
    """Propose an edit with existing local music jobs. Use a music_trends snapshot for brief.trend_mode prefer or only. No save, playback or render."""
    from autoscore import project_plan
    return project_plan(source,brief,library,snapshot)


@current_tool
def compare_cuts(study:dict,profiles:dict) -> dict[str,Any]:
    """Compare unapproved edit timelines with mandatory story, timing and seam checks. No media or writes."""
    from cutvariants import compare
    return compare(study,profiles)


if __name__=="__main__":
    server.run(transport="stdio")
