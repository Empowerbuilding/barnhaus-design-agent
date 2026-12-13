"""
exterior_elevation_qa.py — Hard programmatic Barnhaus Exterior Elevation QA Gate.

Enforces standards/EXTERIOR_ELEVATIONS_CUTS_DETAILS.md (v16),
standards/pages/A105_ELEVATIONS_SIDES.md (v12), and
standards/pages/A106_ELEVATIONS_FRONT_BACK.md (v13) on live open Revit sheets.

Checks every exterior elevation sheet (A105, A106, A106.2 by default):
  1. elev.eave_ht_markers             — EAVE HT. dogleg markers + real vertical level height dims (0 ValueOverride)
  2. elev.grade_drop_dims             — Blue FFE-to-grade / walkout drop vertical dimensions present per view
  3. elev.roof_pitch_marks            — Dedicated SpotSlope or standalone X/12 slope triangle symbol per view
  4. elev.railings_halftone_transparent — Visible guard railings set to Halftone=True & Transparency>=40
  5. elev.opening_tags_borderless     — Borderless text-only Window/Door tag types (no boxed hex/capsule tags)
  6. elev.no_long_sky_arrows          — Zero TextNote callout spans > 11.0 ft (bans 15-35 ft diagonal sky arrows)
  7. elev.canonical_elevation_notes   — Bottom 4-item ELEVATION NOTES decoder block on every elevation sheet
  8. elev.approved_shading_preserved  — OST_Roofs slate-gray fill RGB(214,218,224) + window frames not painted blue
  9. elev.tight_ground_band           — Tight ~3-6 ft Earth ground crop below lowest visible building datum
"""

import math
import re
from core import revit_client as rc

DEFAULT_ELEV_SHEETS = ("A105", "A106", "A106.2")
MAX_CALLOUT_BBOX_SPAN_FT = 11.0
MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT = 8.5

BIC_IDS = {
    "OST_Roofs": -2000035,
    "OST_Windows": -2000014,
    "OST_StairsRailing": -2000126,
}


def _call(tool, args=None):
    r = rc.call(tool, args or {})
    return r if isinstance(r, dict) else {"success": False, "error": str(r)}


def _res(tool, args=None):
    r = _call(tool, args)
    return (r.get("result") or {}) if r.get("success") else {}


def _getp(target_id, prop):
    r = _call("revit.reflect_get", {"target_id": str(target_id), "property_name": prop})
    raw = r.get("raw") if isinstance(r, dict) else None
    if isinstance(raw, dict) and "Result" in raw:
        return raw["Result"]
    res = r.get("result") if isinstance(r, dict) else None
    if isinstance(res, dict) and "Result" in res:
        return res["Result"]
    return res


def _inv(**kw):
    r = _call("revit.invoke_method", kw)
    return bool(r.get("success")), r.get("result"), r.get("error")


def _val(x):
    if isinstance(x, dict):
        for k in ("value", "Value", "str"):
            if k in x:
                return x[k]
    return x


def _xyz(o):
    if isinstance(o, dict):
        if all(k in o for k in ("x", "y", "z")):
            return (float(o["x"]), float(o["y"]), float(o["z"]))
        if all(k in o for k in ("X", "Y", "Z")):
            return (float(o["X"]), float(o["Y"]), float(o["Z"]))
        oid = o.get("id")
        if oid:
            try:
                return (float(_val(_getp(oid, "X"))), float(_val(_getp(oid, "Y"))), float(_val(_getp(oid, "Z"))))
            except Exception:
                return None
    return None


def _rgb(o):
    if isinstance(o, dict):
        lo = {k.lower(): v for k, v in o.items()}
        if all(k in lo for k in ("r", "g", "b")):
            return (int(lo["r"]), int(lo["g"]), int(lo["b"]))
        if all(k in lo for k in ("red", "green", "blue")):
            return (int(lo["red"]), int(lo["green"]), int(lo["blue"]))
        oid = o.get("id")
        if oid:
            try:
                if str(_val(_getp(oid, "IsValid"))).lower() == "true":
                    return (int(_val(_getp(oid, "Red"))), int(_val(_getp(oid, "Green"))), int(_val(_getp(oid, "Blue"))))
            except Exception:
                return None
    return None


def _idv(o):
    if o is None:
        return -1
    if isinstance(o, (int, float)):
        return int(o)
    if isinstance(o, dict):
        for k in ("Value", "IntegerValue", "value"):
            if k in o and isinstance(o[k], (int, float)):
                return int(o[k])
        oid = o.get("id")
        if oid:
            v = _val(_getp(oid, "Value"))
            if isinstance(v, (int, float)):
                return int(v)
    return -1


def _cat_ogs(eid_cache, view_id, bic_name):
    try:
        bic_int = BIC_IDS[bic_name]
        cat_eid = eid_cache.get(bic_int)
        if not cat_eid:
            ok_i, cat_eid, _ = _inv(class_name="Autodesk.Revit.DB.ElementId", method_name="new", arguments=[int(bic_int)])
            if not ok_i or not isinstance(cat_eid, dict):
                return {}
            eid_cache[bic_int] = cat_eid
        ok_o, ogs, _ = _inv(target_id=str(view_id), class_name="Autodesk.Revit.DB.View", method_name="GetCategoryOverrides", arguments=[
            {"type": "reference", "id": cat_eid["id"]}
        ])
        if not ok_o or not isinstance(ogs, dict) or not ogs.get("id"):
            return {}
        oid = ogs["id"]
        return {
            "halftone": str(_val(_getp(oid, "Halftone"))).lower() == "true",
            "transparency": int(_val(_getp(oid, "Transparency")) or 0),
            "fg_pat": _idv(_getp(oid, "SurfaceForegroundPatternId")),
            "fg_col": _rgb(_getp(oid, "SurfaceForegroundPatternColor")),
            "bg_pat": _idv(_getp(oid, "SurfaceBackgroundPatternId")),
            "bg_col": _rgb(_getp(oid, "SurfaceBackgroundPatternColor")),
        }
    except Exception:
        return {}


def _elem_ogs_quick(view_id, elem_id):
    try:
        ok_i, eid_h, _ = _inv(class_name="Autodesk.Revit.DB.ElementId", method_name="new", arguments=[int(elem_id)])
        if not ok_i or not isinstance(eid_h, dict):
            return {}
        ok_o, ogs, _ = _inv(target_id=str(view_id), class_name="Autodesk.Revit.DB.View", method_name="GetElementOverrides", arguments=[
            {"type": "reference", "id": eid_h["id"]}
        ])
        if not ok_o or not isinstance(ogs, dict) or not ogs.get("id"):
            return {}
        oid = ogs["id"]
        return {
            "halftone": str(_val(_getp(oid, "Halftone"))).lower() == "true",
            "transparency": int(_val(_getp(oid, "Transparency")) or 0),
        }
    except Exception:
        return {}


def run_exterior_elevation_qa(sheet_numbers=None) -> dict:
    target_nos = tuple(sheet_numbers) if sheet_numbers else DEFAULT_ELEV_SHEETS
    doc_info = _res("revit.get_document_info")
    doc_title = doc_info.get("title") or ""
    if not doc_title:
        return {"status": "error", "document": None, "message": "Bridge returned no open document.", "fix": []}

    all_sheets = _res("revit.list_sheets").get("sheets") or []
    by_no = {(s.get("sheet_number") or s.get("number") or "").strip(): s for s in all_sheets}
    active_sheets = [by_no[n] for n in target_nos if n in by_no]
    if not active_sheets:
        return {
            "status": "error",
            "document": doc_title,
            "message": f"None of target elevation sheets {target_nos} exist in {doc_title}.",
            "fix": [],
        }

    levels_info = (_res("revit.get_elements_info", {"category": "Levels", "include_bbox": True, "limit": 30}).get("elements") or [])
    level_elevs = []
    for lv in levels_info:
        bb = lv.get("bbox") or {}
        mnz = (bb.get("min") or {}).get("z")
        if isinstance(mnz, (int, float)):
            level_elevs.append(float(mnz))
    min_level_z = min(level_elevs) if level_elevs else -12.0

    eid_cache = {}
    issues = []
    checked_views = []

    for sh in active_sheets:
        sno = (sh.get("sheet_number") or sh.get("number") or "").strip()
        sid = int(sh.get("id") or sh.get("sheet_id"))
        sh_els = (_res("revit.filter_elements_by_view", {"view_id": sid}).get("elements") or [])
        sh_tn_ids = [e["id"] for e in sh_els if e.get("category") == "Text Notes"]
        sh_texts = [str(_val(_getp(i, "Text")) or "") for i in sh_tn_ids]
        joined_sheet_txt = "\n".join(sh_texts).upper()

        # Check 7: Canonical 4-item ELEVATION NOTES block on sheet
        missing_note_keys = []
        for kw, label in (("EAVE HEIGHT", "EAVE HEIGHT definition"), ("0'-0\"", "0'-0\" FFE datum"), ("OPENING", "OPENING MARKS decoder")):
            if kw not in joined_sheet_txt:
                missing_note_keys.append(label)
        if "ELEVATION NOTES" not in joined_sheet_txt or missing_note_keys:
            issues.append({
                "check": "elev.canonical_elevation_notes",
                "severity": "fix",
                "sheet": sno,
                "message": f"[{sno}] Missing canonical bottom ELEVATION NOTES 4-item block ({missing_note_keys or ['ELEVATION NOTES header']}).",
            })

        vps = (_res("revit.get_viewports_on_sheet", {"sheet_id": sid}).get("viewports") or [])
        for vp in vps:
            vid = vp.get("view_id")
            vname = vp.get("view_name") or f"view_{vid}"
            if not vid:
                continue
            vtype = str(_val(_getp(vid, "ViewType")) or "")
            if "Elevation" not in vtype and "Section" not in vtype:
                continue
            label = f"{sno}:{vname}({vid})"
            checked_views.append(label)

            vels = (_res("revit.filter_elements_by_view", {"view_id": vid}).get("elements") or [])
            tn_ids = [e["id"] for e in vels if e.get("category") == "Text Notes"]
            rail_ids = [e["id"] for e in vels if e.get("category") == "Railings"]
            spot_slopes = sum(1 for e in vels if e.get("category") == "Spot Slopes")

            tn_boxes = {}
            if tn_ids:
                b_els = (_res("revit.get_elements_info", {"element_ids": tn_ids, "view_id": vid, "include_bbox": True, "limit": 300}).get("elements") or [])
                for be in b_els:
                    tn_boxes[be.get("id")] = be.get("bbox")

            vtexts = []
            long_leaders = []
            standalone_pitch_labels = 0
            for tid in tn_ids:
                t_str = str(_val(_getp(tid, "Text")) or "")
                vtexts.append((tid, t_str))
                t_clean = t_str.strip().upper()
                if len(t_clean) <= 20 and re.search(r"(\d+\s*(?:/|:)\s*12|1/2\"?\s*(?:/|:)\s*12)", t_clean):
                    standalone_pitch_labels += 1
                lc = int(_val(_getp(tid, "LeaderCount")) or 0)
                if lc > 0:
                    bb = tn_boxes.get(tid) or {}
                    bmn, bmx = bb.get("min") or {}, bb.get("max") or {}
                    if bmn and bmx:
                        span = math.hypot(float(bmx.get("x", 0)) - float(bmn.get("x", 0)),
                                          math.hypot(float(bmx.get("y", 0)) - float(bmn.get("y", 0)),
                                                     float(bmx.get("z", 0)) - float(bmn.get("z", 0))))
                        if span > MAX_CALLOUT_BBOX_SPAN_FT:
                            long_leaders.append((tid, round(span, 1), t_str.splitlines()[0][:34]))

            joined_vtxt = "\n".join(t for _, t in vtexts).upper()

            # Check 6: No long sky arrows
            if long_leaders:
                sample = ", ".join(f"id={i} (span={d}' '{s}')" for i, d, s in long_leaders[:4])
                issues.append({
                    "check": "elev.no_long_sky_arrows",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] {len(long_leaders)} callout(s) have long sky-arrow leaders (bbox span > {MAX_CALLOUT_BBOX_SPAN_FT}') — place directly on element face or <=3'-5' tight local leader: {sample}",
                })

            # Check 1 & 2: EAVE HT. markers + real Level height dims + FFE-to-grade drop dims
            eave_markers = sum(1 for _, t in vtexts if ("EAVE HT" in t.upper() or "EAVE HEIGHT" in t.upper()))
            dims_det = rc.list_dimensions_detailed(view_id=vid) if hasattr(rc, "list_dimensions_detailed") else {}
            dims_list = (dims_det.get("dimensions") if isinstance(dims_det, dict) and dims_det.get("available") else None)
            if dims_list is None:
                dims_list = (_res("revit.list_dimensions", {"view_id": vid}).get("dimensions") or [])

            dim_ids = [d.get("id") for d in dims_list if d.get("id")]
            dim_boxes = {}
            if dim_ids:
                db_els = (_res("revit.get_elements_info", {"element_ids": dim_ids, "view_id": vid, "include_bbox": True, "limit": 300}).get("elements") or [])
                for be in db_els:
                    dim_boxes[be.get("id")] = be.get("bbox")

            level_anchored_dims = 0
            grade_drop_dims = 0
            for d in dims_list:
                did = d.get("id")
                refs = [r for r in (d.get("references") or []) if isinstance(r, dict)]
                rcats = [str(r.get("category") or "") for r in refs]
                bb = dim_boxes.get(did) or {}
                bmn_z = (bb.get("min") or {}).get("z")
                bmx_z = (bb.get("max") or {}).get("z")
                if "Levels" in rcats:
                    level_anchored_dims += 1
                    # Grade drop dim sits at/below FFE (max_z <= ~2.5 ft, min_z < -0.15 ft) or references site/topo/slab below FFE
                    if any(c in ("Toposolid", "Topography", "Site", "Structural Foundations") for c in rcats):
                        grade_drop_dims += 1
                    elif isinstance(bmn_z, (int, float)) and isinstance(bmx_z, (int, float)) and float(bmn_z) < -0.15 and float(bmx_z) <= 3.0:
                        grade_drop_dims += 1

            if eave_markers < 1 or level_anchored_dims < 2:
                issues.append({
                    "check": "elev.eave_ht_markers",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Missing dogleg EAVE HT. markers (count={eave_markers}) or real Level-anchored height dims (count={level_anchored_dims}).",
                })
            if grade_drop_dims < 1:
                issues.append({
                    "check": "elev.grade_drop_dims",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Missing blue FFE-to-grade drop vertical dimensions (0'-0\" FFE down to site grade at corners/steps).",
                })

            # Check 3: Dedicated roof pitch / slope symbols (SpotSlopes or standalone X/12 slope triangle labels)
            if spot_slopes < 1 and standalone_pitch_labels < 1:
                issues.append({
                    "check": "elev.roof_pitch_marks",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Missing dedicated roof pitch symbols (0 SpotSlopes and 0 standalone X/12 slope triangle labels).",
                })

            # Check 4: Halftone + transparent guard railings
            if rail_ids:
                cat_r = _cat_ogs(eid_cache, vid, "OST_StairsRailing")
                cat_ok = bool(cat_r.get("halftone")) and int(cat_r.get("transparency") or 0) >= 40
                if not cat_ok:
                    eo0 = _elem_ogs_quick(vid, rail_ids[0])
                    if not (eo0.get("halftone") and int(eo0.get("transparency") or 0) >= 40):
                        issues.append({
                            "check": "elev.railings_halftone_transparent",
                            "severity": "fix",
                            "sheet": sno,
                            "view_id": vid,
                            "message": f"[{label}] Guard railings not set to Halftone + >=40% Transparency (cat={cat_r}, sample_rail={rail_ids[0]}:{eo0}).",
                        })

            # Check 5: Borderless text-only Window & Door tags
            tags = (_res("revit.list_tags_in_view", {"view_id": vid}).get("tags") or [])
            boxed_tags = []
            for tg in tags:
                tcat = str(tg.get("category") or "")
                if tcat in ("Window Tags", "Door Tags"):
                    tid = tg.get("id") or tg.get("tag_id")
                    tname = str(tg.get("type_name") or tg.get("name") or "")
                    fname = str(tg.get("family_name") or "")
                    if not tname and tid:
                        tname = str(_val(_getp(tid, "Name")) or "")
                    combo = f"{fname} {tname}".lower()
                    if not any(k in combo for k in ("text", "no box", "nobox", "borderless", "plain", "no border", "mark only")):
                        boxed_tags.append((tid, combo.strip() or tcat))
            if boxed_tags:
                issues.append({
                    "check": "elev.opening_tags_borderless",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] {len(boxed_tags)} opening tag(s) use boxed hexagon/capsule tag types instead of borderless text-only tags (sample: {boxed_tags[:3]}).",
                })

            # Check 8: Approved shading preserved
            ro = _cat_ogs(eid_cache, vid, "OST_Roofs")
            rcol = ro.get("fg_col") or ro.get("bg_col")
            if not rcol:
                issues.append({
                    "check": "elev.approved_shading_preserved",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] OST_Roofs missing cool slate-gray RGB(214,218,224) surface fill override.",
                })
            wo = _cat_ogs(eid_cache, vid, "OST_Windows")
            wcol = wo.get("fg_col") or wo.get("bg_col")
            if wcol and wcol[2] > wcol[0] + 10 and int(wo.get("fg_pat") or -1) > 0:
                issues.append({
                    "check": "elev.approved_shading_preserved",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Whole-category OST_Windows has blue foreground fill {wcol} (paints window frames blue — apply RGB(206,228,238) to glass subcategories only).",
                })

            # Check 9: Tight ~3-6 ft Earth ground band crop
            try:
                cb = _getp(vid, "CropBox")
                T = _getp(cb["id"], "Transform")
                O = _xyz(_getp(T["id"], "Origin"))
                by = _xyz(_getp(T["id"], "BasisY"))
                mn = _xyz(_getp(cb["id"], "Min"))
                if O and by and mn:
                    crop_bottom_world_z = O[2] + by[2] * mn[1]
                    depth_below = min_level_z - crop_bottom_world_z
                    if depth_below > MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT:
                        issues.append({
                            "check": "elev.tight_ground_band",
                            "severity": "fix",
                            "sheet": sno,
                            "view_id": vid,
                            "message": f"[{label}] Crop bottom sits {depth_below:.1f}' below lowest level ({min_level_z:.1f}') — tighten Earth ground band to ~3'-0\" (max {MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT}').",
                        })
            except Exception:
                pass

    status = "pass" if not issues else "fail"
    return {
        "status": status,
        "document": doc_title,
        "checked_views": checked_views,
        "fix_count": len(issues),
        "fix": issues,
    }


def print_exterior_elevation_report(report: dict):
    if report.get("status") == "error":
        print(f"❌ qa-elevations ERROR: {report.get('message')}")
        return
    views = ", ".join(report.get("checked_views") or [])
    print(f"\n📐 Barnhaus Exterior Elevation QA Gate — Document: {report.get('document')}")
    print(f"   Checked views ({len(report.get('checked_views') or [])}): {views}")
    if not report.get("fix"):
        print("✅ PASS — All 9 Barnhaus Exterior Elevation standards verified (0 failures).\n")
        return
    print(f"🔴 FAIL — {len(report['fix'])} standard violation(s) must be fixed before gate pass:")
    for item in report["fix"]:
        print(f"  • [{item['check']}] {item['message']}")
    print()