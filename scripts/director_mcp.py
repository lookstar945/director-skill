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
from director import execute
from production_plan import ID, require

server=FastMCP("cinematic-director")
root=Path(os.getenv("CINE_HOME",Path.home()/"CineProjects")).expanduser().resolve()


def project(name):
    require(ID.fullmatch(name) and (root/name).resolve().parent==root, "请用单层工程名")
    return root/name


@server.tool()
def studio_capabilities() -> dict[str,Any]:
    """Check restart_required, installed_engine_id, startup engine_id, local runtime, available provider routes and credential presence without sending media."""
    return dict(home=str(root),**execute("doctor"))


def current_tool(fn):
    """Stop a stale process before it can use a mixture of old and new modules."""
    @wraps(fn)
    def checked(*args,**kwargs):
        require(director.ENGINE_ID==director._engine_id(),
                "导演脚本已更新，本进程未执行操作。请使用当前 CLI 或重连 MCP 后核对版本。")
        return fn(*args,**kwargs)
    return server.tool()(checked)


@current_tool
def style_guide(text:str) -> dict[str,Any]:
    """Offline style lookup. Use a style name, brief or * for the index. Separate candidate scopes before writing prompts."""
    import stylebook
    return stylebook.query(text)


@current_tool
def allocate_performance(beats:list[dict], cap:dict, handles:list[float], single:bool=False) -> list[dict]:
    """Partition staged beats at legal boundaries. cap has durations or max_seconds. No generation."""
    return execute("allocate",beats=beats,cap=cap,handles=handles,single=single)


@current_tool
def check_production(plan:dict) -> dict[str,Any]:
    """Compile without submitting. Video checks include empty shots and placeholders. Review intended meaning, staging, lighting, timing and handoffs separately."""
    return execute("plan",plan=plan)


@current_tool
def save_production(name:str, plan:dict, revision:StrictInt=0) -> dict[str,Any]:
    """Create with revision 0, or revise only the observed revision. Changed jobs invalidate descendants."""
    return execute("revise" if revision else "create",project(name),plan=plan,revision=revision)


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
    """Image/video: style_check:{src?,at?,against?,ref_src?,ref_at?} samples style across actual source seconds with an optional approved comparison job, read only. Video: auto_watch:true (optional handoff) proposes local boxes with planned changes for review only. After visual confirmation, confirm_watch:{folder,bind:{state:"R1"}} rescans and PAUSES the source and downstream use on anomalies. For custom guards enforce_watch:true also pauses on anomalies. Otherwise use edges/step, or handoff [src_in,src_out] with optional regions {label:[x,y,w,h]} or tracks {name:{box:[x,y,w,h],anchors:[{n,box,why}]}}. Optional guards {label:{box or track,start,old:{n or job,box},new:{n or job,box}}} compare two reviewed states from source seconds start to end. Use the exact continuity key as label or set guard.state. Failures include repair findings, preview stills when possible and hypothetical branch impact. Previews cannot be adopted. After review, use_frame {folder,file,target,slot,observed,states} drafts a pending frame slot update. For a missing stage replace slot with derive {parent,route,keep,change}. For another view use a planned frame target and include view,landmarks in derive. use_frames accepts a list of use_frame requests for the same source, returning one draft without submission. For shotmap.capture, use_frames can instead be {folder,file,observed,states,targets?} with observed states and optional subset of targets. Music: length, optional hit and shape."""
    return execute("analyze",project(name),key=key,**options)


@current_tool
def reconcile_order(name:str,key:str,evidence:str,request_id:str|None=None,no_order:StrictBool=False) -> dict[str,Any]:
    """Recover a lost order ID, or document a confirmed absence/cancellation. Never resubmit here."""
    return execute("resolve",project(name),key=key,evidence=evidence,request_id=request_id,no_order=no_order)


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
    """Draft an unverified local roughcut from supplied track metadata and an optional chart snapshot."""
    from autoscore import propose
    return propose(edit,brief,library,snapshot)


@current_tool
def score_production(source:dict,brief:dict,library:list[dict],snapshot:dict|None=None) -> dict[str,Any]:
    """Check an existing production plan and propose its edit with local music jobs. No save, playback or render."""
    from autoscore import project_plan
    return project_plan(source,brief,library,snapshot)


@current_tool
def compare_cuts(study:dict,profiles:dict) -> dict[str,Any]:
    """Compare unapproved edit timelines with mandatory story, timing and seam checks. No media or writes."""
    from cutvariants import compare
    return compare(study,profiles)


if __name__=="__main__":
    server.run(transport="stdio")
