"""
revit_client.py — Low-level MCP bridge communication layer.
All Revit API calls go through here.

Bridge URL: http://localhost:3000/execute
Health:     http://localhost:3000/health
"""

import calendar
import requests
import json
import time
import os
import re
import stat
import uuid
from core.constants import WALL, LEVEL, FACE_TO_ROT, WALL_FACE_TO_FRONT

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BRIDGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

_CONFIGURED_ENV_URL = os.environ.get("REVIT_BRIDGE_URL")
_BASE_URL     = (_CONFIGURED_ENV_URL or "http://localhost:3000").rstrip("/")
BRIDGE_URL    = _BASE_URL + "/execute"
HEALTH_URL    = _BASE_URL + "/health"
TOOLS_URL     = _BASE_URL + "/tools"
# MUST be >= the bridge's CommandQueue timeout (90 s). If the client gives up
# first, the command STILL RUNS in Revit and a retry duplicates the element.
REQUEST_TIMEOUT = 95  # seconds

# Keep-alive session: ~130 ms -> ~70 ms per call through the Cloudflare tunnel.
_SESSION = requests.Session()

DRY_RUN = False  # Set True to preview without touching Revit

# Commands from revit-bridge/tools.json (commit 3fb41fe) verified in the add-in
# C# source to open no Revit Transaction and make no model or document change.
# Any command not listed here (including invoke_method, try_delete, export_image,
# filter_elements_by_parameter, raycast_debug, batch_execute, and unknown tools)
# is treated as able to change a model.
READ_ONLY_TOOLS = frozenset({
    "revit.export_view_image_base64",
    "revit.get_active_view",
    "revit.get_all_elements_of_type",
    "revit.get_categories",
    "revit.get_central_path",
    "revit.get_compound_structure",
    "revit.get_dependencies",
    "revit.get_dependent_elements",
    "revit.get_design_options",
    "revit.get_dialog_log",
    "revit.get_document_info",
    "revit.get_element_boundary",
    "revit.get_element_bounding_box",
    "revit.get_element_bounding_boxes",
    "revit.get_element_edges",
    "revit.get_element_faces",
    "revit.get_element_geometry",
    "revit.get_element_parameters",
    "revit.get_element_statistics",
    "revit.get_element_type",
    "revit.get_element_workset",
    "revit.get_elements_by_unique_id",
    "revit.get_elements_geometry_batch",
    "revit.get_elements_info",
    "revit.get_family_category",
    "revit.get_file_base64",
    "revit.get_group_members",
    "revit.get_hosted_elements",
    "revit.get_journal_tail",
    "revit.get_link_elements_advanced",
    "revit.get_link_instances",
    "revit.get_link_transform",
    "revit.get_linked_elements",
    "revit.get_materials_appearance_audit",
    "revit.get_nested_families",
    "revit.get_open_dialogs",
    "revit.get_parameter_value",
    "revit.get_phase_filters",
    "revit.get_phases",
    "revit.get_project_location",
    "revit.get_recent_changes",
    "revit.get_request_status",
    "revit.get_revision_sequences",
    "revit.get_room_boundary",
    "revit.get_rvt_links",
    "revit.get_schedule_data",
    "revit.get_selection",
    "revit.get_sheet_info",
    "revit.get_sheets_audit",
    "revit.get_type_parameters",
    "revit.get_view_info",
    "revit.get_view_templates",
    "revit.get_viewports_on_sheet",
    "revit.get_wall_doors",
    "revit.get_wall_orientation",
    "revit.get_warnings",
    "revit.get_workset_owner",
    "revit.get_workset_visibility",
    "revit.get_worksets",
    "revit.health",
    "revit.inspect_element",
    "revit.inspect_roof_sketch",
    "revit.list_color_schemes",
    "revit.list_dimensions",
    "revit.list_elements_by_category",
    "revit.list_families",
    "revit.list_family_instances",
    "revit.list_levels",
    "revit.list_local_families",
    "revit.list_project_parameters",
    "revit.list_shared_parameters",
    "revit.list_sheets",
    "revit.list_tags_in_view",
    "revit.list_titleblocks",
    "revit.list_types",
    "revit.list_views",
    "revit.reflect_get",
})


def _normalize_tool(tool: str) -> str:
    t = (tool or "").strip()
    if t and not t.startswith("revit."):
        return "revit." + t
    return t


def is_read_only_tool(tool: str) -> bool:
    """True only for commands verified not to open a Transaction or change a model."""
    return _normalize_tool(tool) in READ_ONLY_TOOLS


def set_bridge_url(base_url: str) -> None:
    """Point the client (and REVIT_BRIDGE_URL) at base_url and clear health cache."""
    global _CONFIGURED_ENV_URL, _BASE_URL, BRIDGE_URL, HEALTH_URL, TOOLS_URL
    clean = (base_url or "http://localhost:3000").strip().rstrip("/")
    os.environ["REVIT_BRIDGE_URL"] = clean
    _CONFIGURED_ENV_URL = clean
    _BASE_URL = clean
    BRIDGE_URL = clean + "/execute"
    HEALTH_URL = clean + "/health"
    TOOLS_URL = clean + "/tools"
    _HEALTH_CACHE.update(t=0.0, ok=False)


def _sync_urls_from_env() -> None:
    """Refresh endpoint URLs when REVIT_BRIDGE_URL changed after module import."""
    global _CONFIGURED_ENV_URL, _BASE_URL, BRIDGE_URL, HEALTH_URL, TOOLS_URL
    cur = os.environ.get("REVIT_BRIDGE_URL")
    if cur != _CONFIGURED_ENV_URL:
        _CONFIGURED_ENV_URL = cur
        _BASE_URL = (cur or "http://localhost:3000").strip().rstrip("/")
        BRIDGE_URL = _BASE_URL + "/execute"
        HEALTH_URL = _BASE_URL + "/health"
        TOOLS_URL = _BASE_URL + "/tools"
        _HEALTH_CACHE.update(t=0.0, ok=False)


def _is_doc_title(value) -> bool:
    """True for a non-empty document title string (excluding compiler '<SET:...>' placeholders)."""
    return isinstance(value, str) and bool(value.strip()) and not value.strip().startswith("<")


def _norm_doc_title(value) -> str:
    """Normalize a document title: trim outer spaces, forgive a final .rvt, ignore case."""
    if not _is_doc_title(value):
        return ""
    return re.sub(r"\.rvt$", "", value.strip(), flags=re.I).lower()


def _apply_call_guards(tool: str, payload: dict) -> tuple[dict | None, str | None]:
    """Attach expect_document and run_tag on model-changing calls, or return refusal reason."""
    pl = dict(payload) if isinstance(payload, dict) else {}
    raw_env_doc = os.environ.get("REVIT_EXPECT_DOCUMENT") or ""
    env_doc = raw_env_doc.strip() if _is_doc_title(raw_env_doc) else ""
    env_run = (os.environ.get("BP_RUN") or "").strip()

    has_given_doc = False
    if "expect_document" in pl and pl["expect_document"] is not None:
        raw_given = pl["expect_document"]
        given = raw_given.strip() if isinstance(raw_given, str) else str(raw_given).strip()
        if given:
            has_given_doc = True
            if env_doc and not _same_doc(given, env_doc):
                return None, (
                    f"Refused {tool}: call carries expect_document '{given}' "
                    f"but REVIT_EXPECT_DOCUMENT is '{env_doc}'."
                )

    if not is_read_only_tool(tool):
        # Preserve a caller-supplied spelling when it already names the same document.
        if env_doc and not has_given_doc:
            pl["expect_document"] = env_doc
        if env_run:
            pl["run_tag"] = env_run

    if tool == "revit.batch_execute" and isinstance(pl.get("commands"), list):
        guarded_cmds = []
        for idx, item in enumerate(pl["commands"]):
            if not isinstance(item, dict):
                guarded_cmds.append(item)
                continue
            sub = dict(item)
            sub_tool = _normalize_tool(sub.get("tool") or "")
            sub_pl, err = _apply_call_guards(sub_tool or "revit.batch_execute", sub.get("payload"))
            if err:
                return None, f"Refused revit.batch_execute at step {idx}: {err}"
            sub["payload"] = sub_pl
            guarded_cmds.append(sub)
        pl["commands"] = guarded_cmds

    return pl, None


def _read_plain_json(path: str) -> dict | None:
    """Read a JSON dict without following symbolic links (matching bridge_lock.py)."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        return None
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as fh:
            raw = fh.read(1 << 20)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def _plain_folder(name) -> bool:
    return (
        isinstance(name, str)
        and bool(name.strip())
        and name not in (".", "..")
        and not any(c in name for c in "/\\\x00")
    )


def _same_doc(a: str, b: str) -> bool:
    """True when two titles name the same document (outer spaces and final .rvt forgiven, case ignored)."""
    na, nb = _norm_doc_title(a), _norm_doc_title(b)
    return bool(na and nb and na == nb)


def _lock_roots() -> list[str]:
    phase_root = (os.environ.get("PHASE_ROOT") or "").strip()
    if phase_root:
        return [os.path.abspath(phase_root)]
    seen, roots = set(), []
    for cand in (os.getcwd(), os.path.dirname(_REPO_ROOT), _REPO_ROOT):
        ap = os.path.abspath(cand)
        if ap not in seen:
            seen.add(ap)
            roots.append(ap)
    return roots


def _lock_doc_and_stage(root: str, cur: dict) -> tuple[str | None, str | None]:
    direct_doc = None
    for key in ("doc", "document", "expect_document"):
        val = cur.get(key)
        if isinstance(val, str) and val.strip() and not val.strip().startswith("<SET:"):
            direct_doc = val.strip()
            break
    wo_doc, wo_stage = None, None
    project = cur.get("project")
    if _plain_folder(project):
        wo = _read_plain_json(os.path.join(root, "projects", project, "work_order.json"))
        if wo:
            raw_doc = wo.get("doc")
            if isinstance(raw_doc, str) and raw_doc.strip() and not raw_doc.strip().startswith("<SET:"):
                wo_doc = raw_doc.strip()
            raw_stage = wo.get("stage")
            if isinstance(raw_stage, str) and raw_stage.strip():
                wo_stage = raw_stage.strip()
    return direct_doc or wo_doc, wo_stage


_RUN_FIELDS = ("project", "stage", "seal", "phase", "dispatch")


def _clean_run_part(value, max_len: int | None = None) -> str:
    """Sanitize one field of a run tag as park_flag.run_tag does ('-' when unknown)."""
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", str(value).strip())
    else:
        cleaned = ""
    if max_len is not None:
        cleaned = cleaned[:max_len]
    return cleaned or "-"


def _format_run_tag(project=None, stage=None, seal=None, phase=None, dispatch=None) -> str:
    """Format 'project=<p>;stage=<s>;seal=<12>;phase=<ph>;dispatch=<d>' as park_flag.run_tag does."""
    return (
        f"project={_clean_run_part(project)};"
        f"stage={_clean_run_part(stage)};"
        f"seal={_clean_run_part(seal, 12)};"
        f"phase={_clean_run_part(phase)};"
        f"dispatch={_clean_run_part(dispatch)}"
    )


def _parse_run_tag(tag) -> dict[str, str | None] | None:
    """Parse a BP_RUN tag part by part as park_flag.parse_run does ('-' -> None)."""
    if not isinstance(tag, str):
        return None
    s = tag.strip()
    if not s:
        return None
    out: dict[str, str | None] = {}
    for part in s.split(";"):
        k, sep, v = part.partition("=")
        if sep and k in _RUN_FIELDS and k not in out:
            out[k] = None if v in ("", "-") else v
    if len(out) == len(_RUN_FIELDS):
        return out
    # Keep positional support for legacy 5-part 'project:stage:seal:phase:dispatch' tags.
    if "=" not in s and ";" not in s and s.count(":") == len(_RUN_FIELDS) - 1:
        vals = [p.strip() for p in s.split(":")]
        return {
            k: (None if v in ("", "-") else v)
            for k, v in zip(_RUN_FIELDS, vals)
        }
    return None


def _run_parts_differ(field: str, lock_val: str | None, call_val: str | None) -> bool:
    """True only when a part is known on both sides and differs."""
    if lock_val is None or call_val is None:
        return False
    if field == "seal":
        return lock_val[:12] != call_val[:12]
    if field == "stage":
        return lock_val.lower() != call_val.lower()
    return lock_val != call_val


def _lock_matches_bp_run(cur: dict, wo_stage: str | None, env_run: str) -> tuple[bool, str]:
    """Compare lock record and BP_RUN part by part; refuse only when a part known on both sides differs."""
    explicit = None
    for key in ("run_tag", "run"):
        val = cur.get(key)
        if isinstance(val, str) and val.strip():
            explicit = val.strip()
            break

    if explicit:
        lock_tag = explicit
        lock_parts = _parse_run_tag(explicit)
    else:
        lock_tag = _format_run_tag(
            project=cur.get("project"),
            stage=cur.get("stage") or wo_stage,
            seal=cur.get("order_seal"),
            phase=cur.get("phase"),
            dispatch=cur.get("dispatch_id"),
        )
        lock_parts = _parse_run_tag(lock_tag)

    call_parts = _parse_run_tag(env_run)
    if lock_parts is None or call_parts is None:
        if explicit and env_run and lock_parts is None and call_parts is None:
            return env_run == explicit, lock_tag
        # When either side lacks parseable run parts (including BP_RUN unset),
        # no part is known on both sides, so the client cannot show another run.
        return True, lock_tag

    for field in _RUN_FIELDS:
        if _run_parts_differ(field, lock_parts[field], call_parts[field]):
            return False, lock_tag
    return True, lock_tag


def _lock_epoch(value) -> int | None:
    """Parse bridge_lock.py's UTC timestamp (YYYY-MM-DDTHH:MM:SSZ) to epoch seconds."""
    if not isinstance(value, str):
        return None
    try:
        return calendar.timegm(time.strptime(value[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def _check_bridge_lock(tool: str, payload: dict) -> str | None:
    """Refuse model-changing calls only when an active lock on the same bridge shows another run holds the same document."""
    if is_read_only_tool(tool):
        return None

    env_run = (os.environ.get("BP_RUN") or "").strip()
    raw_doc = payload.get("expect_document") if isinstance(payload, dict) else None
    call_doc = (raw_doc.strip() if isinstance(raw_doc, str) else "") or (
        os.environ.get("REVIT_EXPECT_DOCUMENT") or ""
    ).strip()
    cur_base = BRIDGE_URL[:-8].rstrip("/") if BRIDGE_URL.endswith("/execute") else _BASE_URL
    now = time.time()

    for root in _lock_roots():
        pdir = os.path.join(root, "projects")
        if not os.path.isdir(pdir):
            continue

        # A lock belongs to one bridge (bridge_lock__<bridge>.json). Only check
        # the lock of the bridge this call targets; when cur_base is not mapped
        # in bridge_sessions.json, we cannot tie any lock file to this bridge
        # without risking cross-bridge false refusals.
        target_bridge = None
        sess = _read_plain_json(os.path.join(root, "bridge_sessions.json"))
        ch = sess.get("channels") if isinstance(sess, dict) else None
        if isinstance(ch, dict):
            matching = sorted(
                k for k, v in ch.items()
                if isinstance(k, str)
                and _BRIDGE_NAME_RE.match(k)
                and isinstance(v, str)
                and v.strip().rstrip("/") == cur_base
            )
            if matching:
                target_bridge = matching[0]

        if not target_bridge or ".broken-" in target_bridge:
            continue

        cur = _read_plain_json(os.path.join(pdir, f"bridge_lock__{target_bridge}.json"))
        if not cur:
            continue
        if cur.get("bridge") is not None and cur.get("bridge") != target_bridge:
            continue

        # A lock past its expires_at is cleared on the next start in bridge_lock.py
        # and must not keep refusing calls after a cut worker's hold ended.
        exp = _lock_epoch(cur.get("expires_at"))
        if exp is None or now > exp:
            continue

        has_explicit_run = any(
            isinstance(cur.get(k), str) and cur.get(k).strip() for k in ("run_tag", "run")
        )
        has_lock_triple = all(
            isinstance(cur.get(k), str) and cur.get(k).strip()
            for k in ("project", "phase", "dispatch_id")
        )
        if not (has_explicit_run or has_lock_triple):
            continue

        lock_doc, wo_stage = _lock_doc_and_stage(root, cur)
        if lock_doc and call_doc and not _same_doc(lock_doc, call_doc):
            continue

        matched, lock_run = _lock_matches_bp_run(cur, wo_stage, env_run)
        if not matched:
            doc_label = lock_doc or call_doc or target_bridge
            bp_label = env_run or "(unset)"
            return (
                f"Refused {tool}: bridge lock for document '{doc_label}' is held by "
                f"run '{lock_run}', not BP_RUN '{bp_label}'."
            )

    return None


# ─────────────────────────────────────────────
# CORE CALL
# ─────────────────────────────────────────────

def call(tool: str, payload: dict = None) -> dict:
    """
    Send a command to the Revit MCP bridge.
    Returns normalized dict: {success, result, error, raw}
    """
    _sync_urls_from_env()

    # The bridge dispatch keys on "revit."-prefixed names. Auto-prefix so raw
    # call()s can never fail with "Unknown tool" over a missing prefix
    # (this exact bug stalled the 2026-09-14 rebuild kickoff).
    tool = _normalize_tool(tool)

    payload, refusal = _apply_call_guards(tool, payload)
    if refusal:
        return {"success": False, "result": None, "error": refusal, "raw": None}

    lock_refusal = _check_bridge_lock(tool, payload)
    if lock_refusal:
        return {"success": False, "result": None, "error": lock_refusal, "raw": None}

    if DRY_RUN:
        print(f"[DRY RUN] {tool}: {json.dumps(payload, indent=2)}")
        return {"success": True, "dry_run": True}

    # uuid, not ms-timestamp: two same-tool calls in one ms collided in the
    # bridge's pending dict and one silently timed out.
    req_id = f"{tool}_{uuid.uuid4().hex[:12]}"
    body = {
        "request_id": req_id,
        "tool": tool,
        "payload": payload,
    }

    try:
        r = _SESSION.post(BRIDGE_URL, json=body, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        raw = r.json()
        status  = (raw.get("Status") or raw.get("status") or "").lower()
        # Preserve falsy results (0, 0.0, False, [], ""); return None only when
        # the bridge gave no result.
        if "Result" in raw and raw["Result"] is not None:
            result = raw["Result"]
        elif "result" in raw:
            result = raw["result"]
        else:
            result = None
        message = raw.get("Message") or raw.get("message", "")
        return {
            "success": status == "ok",
            "result":  result,
            "error":   message if status != "ok" else None,
            "raw":     raw,
        }
    except requests.exceptions.ConnectionError:
        return {"success": False, "error": "Bridge not reachable — is Revit open with the addin loaded?"}
    except Exception as e:
        return {"success": False, "error": str(e)}


_HEALTH_CACHE = {"t": 0.0, "ok": False}


def health_check(max_age: float = 60.0, quiet_error: bool = False) -> bool:
    """Returns True if bridge is healthy. Cached for max_age seconds (0 = force)."""
    _sync_urls_from_env()
    if max_age and time.time() - _HEALTH_CACHE["t"] < max_age and _HEALTH_CACHE["ok"]:
        return True
    try:
        r = _SESSION.get(HEALTH_URL, timeout=5)
        r.raise_for_status()
        data = r.json()
        if data.get("status") == "healthy":
            build = data.get("build", "pre-catalog build (run UpdateBridge.bat)")
            print(f"✅ Bridge healthy — Revit {data.get('revit_version')}, doc: {data.get('active_document')}, build: {build}")
            _HEALTH_CACHE.update(t=time.time(), ok=True)
            return True
        if not quiet_error:
            print(f"⚠️  Bridge unhealthy: {data}")
        return False
    except Exception as e:
        if not quiet_error:
            print(f"❌ Bridge unreachable: {e}")
        return False


def list_tools() -> dict:
    """
    GET /tools — THE source of truth for what the installed DLL can do.
    Returns {"build": sha, "count": n, "tools": [...]} on new builds;
    older DLLs return only {"tools": [...]} (hand-maintained, unreliable).
    Call this at session start and after any UpdateBridge.bat run. Never
    promise a command exists without seeing it in this list.
    """
    _sync_urls_from_env()
    try:
        r = requests.get(TOOLS_URL, timeout=10)
        data = r.json()
        tools = data.get("tools", [])
        build = data.get("build")
        if build is None:
            print(f"⚠️  Old DLL (pre-catalog): /tools reports {len(tools)} commands "
                  "but the list is hand-maintained and unreliable. "
                  "Run UpdateBridge.bat for a trustworthy catalog.")
        else:
            print(f"🔧 Bridge build {build}: {len(tools)} commands")
        return {"success": True, "build": build, "count": len(tools), "tools": tools}
    except Exception as e:
        return {"success": False, "error": str(e), "tools": []}


def has_tool(name: str) -> bool:
    """Check a single command against the live catalog (auto-prefixes)."""
    if name and not name.startswith("revit."):
        name = "revit." + name
    return name in list_tools()["tools"]


# ─────────────────────────────────────────────
# WALLS
# ─────────────────────────────────────────────

def create_wall(x0: float, y0: float, x1: float, y1: float,
                wall_type: str = WALL["EXT"],
                level: str = LEVEL["L1"],
                height: float = 11.0,
                upper_limit_level: str = None,
                label: str = "") -> dict:
    payload = {
        "start_point": {"x": x0, "y": y0, "z": 0},
        "end_point":   {"x": x1, "y": y1, "z": 0},
        "wall_type": wall_type,
        "level": level,
        "height": height,
        "label": label,
    }
    if upper_limit_level:
        payload["upper_limit_level"] = upper_limit_level
    result = call("revit.create_wall", payload)
    if not result.get("success") and not result.get("dry_run"):
        print(f"❌ Wall failed [{label}]: {result.get('error')}")
    return result


def create_rect_exterior(x0, y0, x1, y1,
                          wall_type=WALL["EXT"],
                          level=LEVEL["L1"],
                          height=11.0,
                          upper_limit_level=None) -> list:
    """4 exterior walls forming a rectangle."""
    walls = [
        (x0, y0, x1, y0, "S wall"),
        (x1, y0, x1, y1, "E wall"),
        (x1, y1, x0, y1, "N wall"),
        (x0, y1, x0, y0, "W wall"),
    ]
    return [create_wall(*w, wall_type, level, height, upper_limit_level) for w in walls]


def get_wall_orientation(wall_id: int) -> dict | None:
    result = call("revit.get_wall_orientation", {"wall_id": wall_id})
    if result.get("success"):
        return result.get("result", {}).get("orientation")
    return None


def flip_wall(wall_id: int) -> bool:
    return call("revit.flip_wall", {"wall_id": wall_id}).get("success", False)


def verify_wall_facing(wall_id: int, expected_nx: float, expected_ny: float, label: str = ""):
    """Check exterior face orientation and flip if wrong."""
    orient = get_wall_orientation(wall_id)
    if orient is None:
        print(f"  [FACING] cannot get orientation for wall {wall_id}")
        return
    ox, oy = orient.get("x", 0), orient.get("y", 0)
    correct = (
        (expected_nx == 0 or (expected_nx > 0 and ox > 0.5) or (expected_nx < 0 and ox < -0.5)) and
        (expected_ny == 0 or (expected_ny > 0 and oy > 0.5) or (expected_ny < 0 and oy < -0.5))
    )
    if not correct:
        print(f"  [FACING] {label} wall {wall_id} wrong ({ox:.1f},{oy:.1f}) → flipping")
        flip_wall(wall_id)
    else:
        print(f"  [FACING] {label} wall {wall_id} ok")


# ─────────────────────────────────────────────
# FLOORS
# ─────────────────────────────────────────────

def create_floor_polygon(boundary_points: list,
                          floor_type: str = "Floor 6\" Concrete",
                          level: str = LEVEL["L1"],
                          label: str = "") -> dict:
    payload = {
        "boundary_points": boundary_points,
        "floor_type": floor_type,
        "level": level,
        "label": label,
    }
    return call("revit.create_floor", payload)


# ─────────────────────────────────────────────
# DOORS & WINDOWS
# ─────────────────────────────────────────────

def place_door(wall_id: int, position_along: float,
               family: str, type_name: str,
               level: str = LEVEL["L1"],
               flip: bool = False,
               label: str = "") -> dict:
    payload = {
        "wall_id": wall_id,
        "position_along_wall": position_along,
        "family_name": family,
        "type_name": type_name,
        "level": level,
        "flip": flip,
        "label": label,
    }
    return call("revit.place_door", payload)


def place_window(wall_id: int, position_along: float,
                 family: str, type_name: str,
                 sill_height: float = 1.0,
                 level: str = LEVEL["L1"],
                 label: str = "") -> dict:
    payload = {
        "wall_id": wall_id,
        "position_along_wall": position_along,
        "family_name": family,
        "type_name": type_name,
        "sill_height": sill_height,
        "level": level,
        "label": label,
    }
    return call("revit.place_window", payload)


# ─────────────────────────────────────────────
# FAMILY INSTANCES (fixtures, cabinets, furniture)
# ─────────────────────────────────────────────

def place_family(family: str, type_name: str,
                 x: float, y: float, z: float = 0,
                 rotation: float = 0,
                 level: str = LEVEL["L1"],
                 label: str = "") -> dict:
    payload = {
        "family_name": family,
        "type_name": type_name,
        "location": {"x": x, "y": y, "z": z},
        "rotation": rotation,
        "level": level,
        "label": label,
    }
    result = call("revit.place_family_instance", payload)
    if not result.get("success") and not result.get("dry_run"):
        print(f"❌ Family failed [{label}]: {result.get('error')}")
    return result


def place_against_wall(family: str, type_name: str,
                        wall_coord: float, wall_face: str,
                        position_along: float, z: float,
                        level: str, fixture_depth: float = 2.0,
                        label: str = "") -> dict:
    """
    Place a fixture against a wall using compass face direction.
    wall_coord: x-coord for N/S walls, y-coord for E/W walls
    wall_face:  which wall face ('N','S','E','W') the fixture is against
    fixture_depth: how far from wall face to center of fixture
    """
    from core.constants import WALL_HALF, WALL_FACE_TO_FRONT, FACE_TO_ROT
    front = WALL_FACE_TO_FRONT[wall_face.upper()]
    rotation = FACE_TO_ROT[front]
    half_wall = WALL_HALF["EXT"]
    offset = half_wall + fixture_depth / 2

    if wall_face.upper() in ("N", "S"):
        # wall runs E-W, coord is y
        y = wall_coord + (offset if wall_face.upper() == "S" else -offset)
        x = position_along
    else:
        # wall runs N-S, coord is x
        x = wall_coord + (offset if wall_face.upper() == "W" else -offset)
        y = position_along

    return place_family(family, type_name, x, y, z, rotation, level, label)


# ─────────────────────────────────────────────
# ROOMS
# ─────────────────────────────────────────────

def get_all_rooms() -> list:
    """Return list of all rooms with name, area, and bounding box."""
    result = call("revit.list_elements_by_category", {"category": "Rooms"})
    if result.get("success"):
        return result.get("result", {}).get("rooms", [])
    return []


def place_room(x: float, y: float, name: str,
               level: str = LEVEL["L1"]) -> dict:
    payload = {"location": {"x": x, "y": y}, "name": name, "level": level}
    return call("revit.place_room", payload)


# ─────────────────────────────────────────────
# VIEWS & SHEETS
# ─────────────────────────────────────────────

def list_views() -> list:
    result = call("revit.list_views", {})
    if result.get("success"):
        return result.get("result", {}).get("views", [])
    return []


def list_sheets() -> list:
    result = call("revit.list_sheets", {})
    if result.get("success"):
        return result.get("result", {}).get("sheets", [])
    return []


def create_sheet(sheet_number: str, sheet_name: str,
                 title_block: str = "Barnhaus Title Block") -> dict:
    payload = {
        "sheet_number": sheet_number,
        "sheet_name": sheet_name,
        "title_block_family": title_block,
    }
    return call("revit.create_sheet", payload)


def place_view_on_sheet(sheet_id: int, view_id: int,
                         x: float = 1.0, y: float = 1.0) -> dict:
    payload = {"sheet_id": sheet_id, "view_id": view_id, "location": {"x": x, "y": y}}
    return call("revit.place_viewport_on_sheet", payload)


def create_elevation(name: str, x: float, y: float,
                      facing: str = "S",
                      level: str = LEVEL["L1"]) -> dict:
    """Create an elevation marker. facing = N/S/E/W."""
    rotation = FACE_TO_ROT.get(facing.upper(), 0)
    payload = {
        "name": name,
        "location": {"x": x, "y": y},
        "rotation": rotation,
        "level": level,
    }
    return call("revit.create_elevation", payload)


# ─────────────────────────────────────────────
# DIMENSIONS
# ─────────────────────────────────────────────

def add_dimension(references: list, line_start: dict,
                   line_end: dict, view_id: int) -> dict:
    """Add a dimension string across a list of element references."""
    payload = {
        "references": references,
        "line_start": line_start,
        "line_end": line_end,
        "view_id": view_id,
    }
    return call("revit.add_dimension", payload)


# ─────────────────────────────────────────────
# TAGS
# ─────────────────────────────────────────────

def tag_element(element_id: int, view_id: int,
                tag_family: str = None, leader: bool = False) -> dict:
    payload = {
        "element_id": element_id,
        "view_id": view_id,
        "leader": leader,
    }
    if tag_family:
        payload["tag_family"] = tag_family
    return call("revit.tag_element", payload)


# ─────────────────────────────────────────────
# MODEL QUERY HELPERS
# ─────────────────────────────────────────────

def get_all_walls() -> list:
    result = call("revit.list_elements_by_category", {"category": "Walls"})
    if result.get("success"):
        return result.get("result", {}).get("elements", [])
    return []


def get_all_doors() -> list:
    result = call("revit.list_elements_by_category", {"category": "Doors"})
    if result.get("success"):
        return result.get("result", {}).get("elements", [])
    return []


def get_all_windows() -> list:
    result = call("revit.list_elements_by_category", {"category": "Windows"})
    if result.get("success"):
        return result.get("result", {}).get("elements", [])
    return []


def get_element_geometry(element_id: int) -> dict:
    result = call("revit.get_element_geometry", {"element_id": element_id, "detail_level": "medium"})
    if result.get("success"):
        return result.get("result", {})
    return {}


def get_element_parameters(element_id: int) -> dict:
    result = call("revit.get_element_parameters", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", {})
    return {}


def get_elements_in_room(room_id: int) -> list:
    result = call("revit.get_elements_in_room", {"room_id": room_id})
    if result.get("success"):
        return result.get("result", {}).get("elements", [])
    return []


# ─────────────────────────────────────────────
# GENERIC QUERIES (wrap existing DLL commands)
# ─────────────────────────────────────────────

def list_elements_by_category(category: str, view_id: int = None) -> list:
    """
    Generic category query. Optional view_id scopes results to elements
    visible in that view (supported by the bridge since Aug 2026 build).
    Returns list of {id, name, category, type, start_x/y, end_x/y,
    length_ft, level, area_sf, dim_value, dim_value_string}.
    """
    payload = {"category": category}
    if view_id is not None:
        payload["view_id"] = view_id
    result = call("revit.list_elements_by_category", payload)
    if result.get("success"):
        return result.get("result", {}).get("elements", [])
    return []


def get_type_parameters(element_id: int) -> dict:
    """All type parameters for an element. Returns {type_name, type_family, parameters: [...]}"""
    result = call("revit.get_type_parameters", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", {})
    return {}


def get_type_param_map(element_id: int) -> dict:
    """Type parameters as a simple {name: value} dict."""
    info = get_type_parameters(element_id)
    return {p.get("name"): p.get("value") for p in info.get("parameters", [])}


def get_parameter_value(element_id: int, parameter_name: str):
    """Read a single instance parameter value (or None)."""
    result = call("revit.get_parameter_value",
                  {"element_id": element_id, "parameter_name": parameter_name})
    if result.get("success"):
        return (result.get("result") or {}).get("value")
    return None


def get_element_bounding_box(element_id: int) -> dict:
    result = call("revit.get_element_bounding_box", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", {})
    return {}


def get_sheet_info(sheet_id: int) -> dict:
    """Sheet detail incl. viewports: [{viewport_id, view_id, view_name}]."""
    result = call("revit.get_sheet_info", {"sheet_id": sheet_id})
    if result.get("success"):
        return result.get("result", {})
    return {}


def get_warnings() -> list:
    result = call("revit.get_warnings", {})
    if result.get("success"):
        return result.get("result", {}).get("warnings", [])
    return []


def export_image(view_id: int, output_path: str,
                 image_format: str = "PNG", resolution: int = 1500) -> dict:
    """
    Export a view/sheet as an image ON THE BRIDGE HOST (Mitch's Windows disk).
    Returns {expected_file_path, file_exists, ...}. NOTE: the file lands on
    the Windows machine — fetching bytes back through the tunnel requires the
    Phase 2 bridge file-serving endpoint.
    """
    result = call("revit.export_image", {
        "view_id": view_id,
        "output_path": output_path,
        "format": image_format,
        "resolution": resolution,
    })
    if result.get("success"):
        return result.get("result", {})
    return {"error": result.get("error", "unknown")}


# ─────────────────────────────────────────────
# DIMENSIONS — READ (existing manually placed)
# ─────────────────────────────────────────────

def list_dimensions(view_id: int = None) -> list:
    """
    Read existing Dimension elements (does NOT modify anything).
    view_id scopes to a single view. Each entry carries:
      dim_value (raw ft), dim_value_string (e.g. 12' - 6\"),
      start/end coords + length_ft of the dimension line.
    For per-reference attachment detail use list_dimensions_detailed().
    """
    return list_elements_by_category("Dimensions", view_id=view_id)


def list_dimensions_detailed(view_id: int = None) -> dict:
    """
    Phase 2 detailed dimension read via revit.list_dimensions:
    values + multi-segment strings + per-reference targets — element,
    category, and for walls WHICH plane the dim grabs (exterior_finish_face,
    core_face_exterior, centerline, ...).
    Returns {available, dimensions, count}. available=False means the
    installed DLL predates Phase 2 — fall back to list_dimensions().
    """
    payload = {}
    if view_id is not None:
        payload["view_id"] = view_id
    result = call("revit.list_dimensions", payload)
    if result.get("success"):
        out = result.get("result", {})
        out["available"] = True
        return out
    err = (result.get("error") or "").lower()
    stale = "unknown" in err or "not supported" in err or "unrecognized" in err
    return {"available": not stale and False, "dimensions": [], "count": 0,
            "error": result.get("error")}


def export_view_image_base64(view_id: int, resolution: int = 1500,
                             image_format: str = "PNG") -> dict:
    """
    Phase 2: export a view/sheet and get the image bytes back through the
    tunnel in one call. Returns {view_name, size_bytes, base64, ...}.
    """
    result = call("revit.export_view_image_base64", {
        "view_id": view_id, "resolution": resolution, "format": image_format,
    })
    if result.get("success"):
        return result.get("result", {})
    return {"error": result.get("error", "unknown")}


def save_view_image(view_id: int, out_path: str, resolution: int = 1500,
                    max_long_edge: int | None = 4000) -> str | None:
    """Export a view/sheet image and save it locally. Returns local path or None.

    By default the saved image is downscaled to fit vision-model input limits
    (see core/fit_image.py) so the `image` tool never rejects it. Pass
    max_long_edge=None to keep native resolution — ONLY for pipelines that
    tile locally afterwards (qa/visual_qa.py does exactly this)."""
    import base64 as _b64
    data = export_view_image_base64(view_id, resolution=resolution)
    if not data.get("base64"):
        print(f"❌ Image export failed: {data.get('error', 'no data')}")
        return None
    with open(out_path, "wb") as f:
        f.write(_b64.b64decode(data["base64"]))
    if max_long_edge is not None:
        try:
            from core.fit_image import fit
            fit(out_path, max_long_edge=max_long_edge)
        except Exception as e:
            print(f"⚠️  fit_image skipped: {e}")
    print(f"🖼️  Saved {data.get('view_name')} → {out_path} ({data.get('size_bytes',0)//1024} KB)")
    return out_path


def get_file_base64(path: str, max_bytes: int = 20 * 1024 * 1024) -> dict:
    """Fetch a file from the bridge host (restricted to RevitMCP/temp dirs)."""
    result = call("revit.get_file_base64", {"path": path, "max_bytes": max_bytes})
    if result.get("success"):
        return result.get("result", {})
    return {"error": result.get("error", "unknown")}


# ─────────────────────────────────────────────
# DIAGNOSTIC TOOLS
# ─────────────────────────────────────────────

def try_delete(element_id: int) -> dict:
    """
    Attempt to delete an element in a transaction that is ALWAYS rolled back.
    Captures every Revit error/warning via IFailuresPreprocessor before
    any popup appears. Returns {can_delete, errors, warnings, summary}.
    """
    result = call("revit.try_delete", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", result)
    return {"can_delete": False, "errors": [result.get("error", "unknown")], "warnings": []}


def get_dependencies(element_id: int) -> dict:
    """
    Call GetDependentElements(null) and return full context per dependent.
    Shows what’s attached — hosted families, sketch lines, constraints, etc.
    Returns {dependent_count, dependents: [{id, category, class_name, name, location}]}
    """
    result = call("revit.get_dependencies", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", result)
    return {"dependent_count": 0, "dependents": [], "error": result.get("error")}


def inspect_roof_sketch(element_id: int) -> dict:
    """
    Walk the element’s dependent ModelCurve sketch lines and check each for
    locked Dimension constraints (alignment locks to wall faces).
    Returns {sketch_curve_count, constrained_curve_count, diagnosis, sketch_curves}
    """
    result = call("revit.inspect_roof_sketch", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", result)
    return {"sketch_curve_count": 0, "constrained_curve_count": 0, "error": result.get("error")}


def inspect_element(element_id: int) -> dict:
    """
    Deep-dive inspection of a single element: class, category, type, level,
    location, bounding box, host, joined walls, all instance + type params,
    and all dependent element IDs.
    """
    result = call("revit.inspect_element", {"element_id": element_id})
    if result.get("success"):
        return result.get("result", result)
    return {"error": result.get("error", "unknown")}


# ─────────────────────────────────────────────
# BULK / ROUND-TRIP KILLERS (bridge build >= 5a34eed, 2026-11-07)
# Each falls back to the per-element path on an old DLL.
# ─────────────────────────────────────────────

def batch_execute(commands: list, stop_on_error: bool = False,
                  transaction_group: bool = False, max_seconds: float = 75) -> dict:
    """Run [{tool, payload}, ...] in ONE bridge call / ONE Revit idle slot.

    Auto-resumes if the bridge truncates at its time budget, so any length of
    list is safe. Returns {ok, failed, results:[{index,tool,status,result|error}]}.
    Do NOT put revit.save_document inside a transaction_group batch.
    """
    all_results, ok, failed, start = [], 0, 0, 0
    while start < len(commands):
        chunk = commands[start:start + 500]
        res = call("revit.batch_execute", {
            "commands": chunk, "stop_on_error": stop_on_error,
            "transaction_group": transaction_group, "max_seconds": max_seconds,
        })
        if not res.get("success"):
            return {"success": False, "error": res.get("error"), "results": all_results,
                    "ok": ok, "failed": failed, "next_index": start}
        r = res["result"]
        for item in r.get("results", []):
            item["index"] += start
        all_results += r.get("results", [])
        ok += r.get("ok", 0); failed += r.get("failed", 0)
        if r.get("aborted"):
            return {"success": False, "error": "stopped on error", "results": all_results,
                    "ok": ok, "failed": failed, "rolled_back": r.get("rolled_back")}
        start += max(1, r.get("next_index", len(chunk))) if r.get("truncated") else len(chunk)
    return {"success": failed == 0, "ok": ok, "failed": failed, "results": all_results}


def get_bboxes(element_ids: list, view_id: int = None) -> dict:
    """{id: bbox_or_None} for many ids in one call (falls back per-element)."""
    ids = [int(i) for i in element_ids]
    out = {}
    payload = {"element_ids": ids}
    if view_id is not None:
        payload["view_id"] = view_id
    res = call("revit.get_element_bounding_boxes", payload)
    if res.get("success"):
        for b in (res.get("result") or {}).get("boxes", []):
            out[b["element_id"]] = b if b.get("has_bbox") else None
        return out
    for i in ids:  # old DLL fallback
        bb = get_element_bounding_box(i)
        out[i] = bb if bb.get("has_bbox") else None
    return out


def get_elements_info(element_ids: list = None, category: str = None,
                      parameters: list = None, include_bbox: bool = True,
                      include_location: bool = True, view_id: int = None,
                      limit: int = 2000) -> list:
    """One call: id/category/family/type/level/location/bbox + named params
    (instance first, then type; each {value, display}) for an id list OR a
    whole category. Returns [] on failure (caller decides on fallback)."""
    payload = {"include_bbox": include_bbox, "include_location": include_location,
               "limit": limit}
    if element_ids:
        payload["element_ids"] = [int(i) for i in element_ids]
    elif category:
        payload["category"] = category
    else:
        return []
    if parameters:
        payload["parameters"] = parameters
    if view_id is not None:
        payload["view_id"] = view_id
    res = call("revit.get_elements_info", payload)
    if res.get("success"):
        return (res.get("result") or {}).get("elements", [])
    return []
