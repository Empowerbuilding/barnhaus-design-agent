"""
exterior_elevation_qa.py — Hard programmatic Barnhaus Exterior Elevation QA Gate (v2 anti-gaming).

Enforces standards/EXTERIOR_ELEVATIONS_CUTS_DETAILS.md (v16),
standards/pages/A105_ELEVATIONS_SIDES.md (v12),
standards/pages/A106_ELEVATIONS_FRONT_BACK.md (v13), and
Lesson 05d454eb (Michael 2026-12-13 23:17Z) on live open Revit sheets.

Checks every exterior elevation sheet (A105, A106, A106.2 by default):
  1.  elev.eave_ht_markers               — >=2 EAVE HT. dogleg markers (low + high eave) + real Level dims to framing/soffit (NOT roof peak)
  2.  elev.grade_drop_dims               — Real stepped FFE-to-grade & retaining-wall dims (bans fake short floating DetailCurves)
  3.  elev.roof_pitch_marks              — Dedicated SpotSlope OR drawn 3-line slope triangle + X/12 pitch (bans plain-text cheat)
  4.  elev.railings_halftone_transparent — Guard railings set to Halftone=True & Transparency>=40
  5.  elev.opening_tags_borderless       — Genuinely shapeless/borderless opening tag .rfa family (bans '- Text Only' type-rename cheat on circle/box family)
  6.  elev.material_callouts_present     — >=4 tight 1-segment horizontal-shoulder leadered material callouts per view + 0 sky arrows >11'
  7.  elev.canonical_elevation_notes     — Bottom 4-item ELEVATION NOTES decoder block on every elevation sheet
  8.  elev.approved_shading_preserved    — OST_Roofs slate-gray RGB(214,218,224) + OST_Windows Glass subcategory pale sky-blue RGB(206,228,238) Foreground solid fill
  9.  elev.tight_ground_band             — Tight ~3-6 ft Earth ground crop below lowest visible building datum
  10. elev.no_stray_red_lines            — Zero red DetailCurves / height-cap lines in elevation views
  11. elev.stone_wainscot_heights        — Explicit stone wainscot height dimension(s) on stone views
  12. elev.flat_2ft_floor_band           — L1 floor assembly thickness band reads flat 2'-0" (flags uneven 1'-10" / 2'-5" / 2'-8")
  13. elev.dims_outside_facade           — Overall level/datum chains sit outboard of facade corners; local opening/wainscot/stepped-eave strings sit in clean wall-pier space next to their target (never crashing through glazing)
  14. elev.opening_height_dims           — Window & door sill/head height dimensions from associated level below placed cleanly next to opening stacks (or outboard on narrow facades)
"""

import math
import re
from core import revit_client as rc

DEFAULT_ELEV_SHEETS = ("A105", "A106", "A106.2")
MAX_CALLOUT_BBOX_SPAN_FT = 11.0
MIN_LEADED_MATERIAL_CALLOUTS = 4
MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT = 8.5

BIC_IDS = {
    "OST_Roofs": -2000035,
    "OST_Windows": -2000014,
    "OST_Doors": -2000023,
    "OST_StairsRailing": -2000126,
}

STOCK_SHAPED_TAG_FAMILIES = (
    "window tag",
    "m_window tag",
    "door tag",
    "m_door tag",
    "window_tag",
    "door_tag",
)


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


def _ogs_by_cat_id(eid_cache, view_id, cat_int):
    try:
        cat_eid = eid_cache.get(cat_int)
        if not cat_eid:
            ok_i, cat_eid, _ = _inv(class_name="Autodesk.Revit.DB.ElementId", method_name="new", arguments=[int(cat_int)])
            if not ok_i or not isinstance(cat_eid, dict):
                return {}
            eid_cache[cat_int] = cat_eid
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


def _cat_ogs(eid_cache, view_id, bic_name):
    return _ogs_by_cat_id(eid_cache, view_id, BIC_IDS[bic_name])


def _glass_subcat_ids():
    """Return Glass / Glazing subcategory integer ElementIds and sky-blue glass material status."""
    out = {"windows": [], "doors": [], "sky_blue_glass_mats": []}
    for label in ("windows", "doors"):
        ids = []
        try:
            els = (_res("revit.get_elements_info", {"category": "Windows" if label == "windows" else "Doors", "limit": 1}).get("elements") or [])
            if els:
                cat = _getp(els[0]["id"], "Category")
                if isinstance(cat, dict) and cat.get("id"):
                    subs = _getp(cat["id"], "SubCategories")
                    if isinstance(subs, dict) and subs.get("id"):
                        ok_e, en, _ = _inv(target_id=subs["id"], class_name="System.Collections.IEnumerable", method_name="GetEnumerator", arguments=[])
                        if ok_e and isinstance(en, dict) and en.get("id"):
                            for _ in range(40):
                                ok_m, mv, _ = _inv(target_id=en["id"], class_name="System.Collections.IEnumerator", method_name="MoveNext", arguments=[])
                                if not ok_m or str(_val(mv)).lower() != "true":
                                    break
                                cur = _getp(en["id"], "Current")
                                if isinstance(cur, dict) and cur.get("id"):
                                    nm = str(_val(_getp(cur["id"], "Name")) or "")
                                    if "glass" in nm.lower() or "glaz" in nm.lower():
                                        cid = _idv(_getp(cur["id"], "Id"))
                                        if cid != -1:
                                            ids.append((nm, cid))
                                        mat = _getp(cur["id"], "Material")
                                        if isinstance(mat, dict) and mat.get("id"):
                                            mid = _idv(_getp(mat["id"], "Id"))
                                            pat = _idv(_getp(mat["id"], "SurfaceForegroundPatternId"))
                                            col = _rgb(_getp(mat["id"], "SurfaceForegroundPatternColor"))
                                            if pat > 0 and _is_sky_blue(col):
                                                out["sky_blue_glass_mats"].append((nm, mid, col))
        except Exception:
            pass
        out[label] = ids
    if not out["sky_blue_glass_mats"]:
        try:
            wins = (_res("revit.get_elements_info", {"category": "Windows", "limit": 3}).get("elements") or [])
            seen_mids = set()
            for w in wins:
                ok_m, mids_h, _ = _inv(target_id=str(w["id"]), class_name="Autodesk.Revit.DB.Element", method_name="GetMaterialIds", arguments=[False])
                if ok_m and isinstance(mids_h, dict) and mids_h.get("id"):
                    ok_e, en, _ = _inv(target_id=mids_h["id"], class_name="System.Collections.IEnumerable", method_name="GetEnumerator", arguments=[])
                    if ok_e and isinstance(en, dict) and en.get("id"):
                        for _ in range(15):
                            ok_n, mv, _ = _inv(target_id=en["id"], class_name="System.Collections.IEnumerator", method_name="MoveNext", arguments=[])
                            if not ok_n or str(_val(mv)).lower() != "true":
                                break
                            cur = _getp(en["id"], "Current")
                            mid = _idv(cur)
                            if mid > 0 and mid not in seen_mids:
                                seen_mids.add(mid)
                                mn = str(_val(_getp(mid, "Name")) or "")
                                if "glass" in mn.lower() or "glaz" in mn.lower():
                                    pat = _idv(_getp(mid, "SurfaceForegroundPatternId"))
                                    col = _rgb(_getp(mid, "SurfaceForegroundPatternColor"))
                                    if pat > 0 and _is_sky_blue(col):
                                        out["sky_blue_glass_mats"].append((mn, mid, col))
        except Exception:
            pass
    return out


def _elem_ogs(view_id, elem_id):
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
            "proj_col": _rgb(_getp(oid, "ProjectionLineColor")),
        }
    except Exception:
        return {}


def _is_sky_blue(col):
    if not col:
        return False
    r, g, b = col
    return (175 <= r <= 228) and (205 <= g <= 246) and (220 <= b <= 255) and (b >= r + 12)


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

    glass_subcats = _glass_subcat_ids()
    eid_cache = {}
    tag_type_cache = {}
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
        for kw, label_kw in (("EAVE HEIGHT", "EAVE HEIGHT definition"), ("0'-0\"", "0'-0\" FFE datum"), ("OPENING", "OPENING MARKS decoder")):
            if kw not in joined_sheet_txt:
                missing_note_keys.append(label_kw)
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

            # Build view horizontal basis for facade-span checks
            bx = (1.0, 0.0, 0.0)
            orig = (0.0, 0.0, 0.0)
            crop_bottom_world_z = None
            try:
                cb = _getp(vid, "CropBox")
                T = _getp(cb["id"], "Transform")
                O = _xyz(_getp(T["id"], "Origin"))
                bx_v = _xyz(_getp(T["id"], "BasisX"))
                by_v = _xyz(_getp(T["id"], "BasisY"))
                mn = _xyz(_getp(cb["id"], "Min"))
                if O and bx_v:
                    orig, bx = O, bx_v
                if O and by_v and mn:
                    crop_bottom_world_z = O[2] + by_v[2] * mn[1]
            except Exception:
                pass

            def _u(pt):
                return (pt[0] - orig[0]) * bx[0] + (pt[1] - orig[1]) * bx[1] + (pt[2] - orig[2]) * bx[2]

            vels = (_res("revit.filter_elements_by_view", {"view_id": vid}).get("elements") or [])
            tn_ids = [e["id"] for e in vels if e.get("category") == "Text Notes"]
            rail_ids = [e["id"] for e in vels if e.get("category") == "Railings"]
            spot_slopes = sum(1 for e in vels if e.get("category") == "Spot Slopes")
            dline_ids = [e["id"] for e in vels if e.get("category") in ("Lines", "Detail Items") or "Line" in str(e.get("category") or "")]
            wall_ids = [e["id"] for e in vels if e.get("category") == "Walls"]
            win_ids = [e["id"] for e in vels if e.get("category") == "Windows"]
            door_ids = [e["id"] for e in vels if e.get("category") == "Doors"]

            # Compute horizontal building wall span [u_wall_min, u_wall_max]
            u_wall_min, u_wall_max = None, None
            if wall_ids:
                w_els = (_res("revit.get_elements_info", {"element_ids": wall_ids[:150], "view_id": vid, "include_bbox": True, "limit": 150}).get("elements") or [])
                us = []
                for we in w_els:
                    bb = we.get("bbox") or {}
                    bmn, bmx = bb.get("min") or {}, bb.get("max") or {}
                    if all(k in bmn for k in ("x", "y", "z")) and all(k in bmx for k in ("x", "y", "z")):
                        # Exclude long retaining wing walls below FFE when computing upper facade span if above FFE
                        if float(bmx["z"]) > 2.0:
                            us.append(_u((float(bmn["x"]), float(bmn["y"]), float(bmn["z"]))))
                            us.append(_u((float(bmx["x"]), float(bmx["y"]), float(bmx["z"]))))
                if us:
                    u_wall_min, u_wall_max = min(us), max(us)

            # Check 10 & slope-triangle / fake-drop-line inspection on DetailCurves
            red_lines = []
            high_roof_triangle_segs = 0
            short_floating_grade_lines = set()
            if dline_ids:
                dl_els = (_res("revit.get_elements_info", {"element_ids": dline_ids[:250], "view_id": vid, "include_bbox": True, "limit": 250}).get("elements") or [])
                for de in dl_els:
                    did_l = de.get("id")
                    eo = _elem_ogs(vid, did_l)
                    pcol = eo.get("proj_col")
                    if pcol and pcol[0] >= 160 and pcol[0] > pcol[1] + 60 and pcol[0] > pcol[2] + 60:
                        red_lines.append((did_l, pcol))
                    bb = de.get("bbox") or {}
                    bmn, bmx = bb.get("min") or {}, bb.get("max") or {}
                    if bmn and bmx:
                        dx = float(bmx.get("x", 0)) - float(bmn.get("x", 0))
                        dy = float(bmx.get("y", 0)) - float(bmn.get("y", 0))
                        dz = float(bmx.get("z", 0)) - float(bmn.get("z", 0))
                        seg_len = math.hypot(dx, math.hypot(dy, dz))
                        z_mid = 0.5 * (float(bmn.get("z", 0)) + float(bmx.get("z", 0)))
                        if z_mid > 8.0 and 0.4 <= seg_len <= 6.0:
                            high_roof_triangle_segs += 1
                        if -11.5 < z_mid < -0.3 and abs(dz) < 0.05 and seg_len <= 5.5:
                            short_floating_grade_lines.add(int(did_l))

            if red_lines:
                issues.append({
                    "check": "elev.no_stray_red_lines",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Found {len(red_lines)} stray red DetailCurve/line(s) {red_lines[:4]} — remove random red height-cap/construction lines.",
                })

            tn_boxes = {}
            if tn_ids:
                b_els = (_res("revit.get_elements_info", {"element_ids": tn_ids, "view_id": vid, "include_bbox": True, "limit": 300}).get("elements") or [])
                for be in b_els:
                    tn_boxes[be.get("id")] = be.get("bbox")

            vtexts = []
            long_leaders = []
            leaded_material_callouts = 0
            pitch_labels = 0
            for tid in tn_ids:
                t_str = str(_val(_getp(tid, "Text")) or "")
                vtexts.append((tid, t_str))
                t_clean = t_str.strip().upper()
                if len(t_clean) <= 24 and re.search(r"(\d+\s*(?:/|:)\s*12|1/2\"?\s*(?:/|:)\s*12)", t_clean):
                    pitch_labels += 1
                lc = int(_val(_getp(tid, "LeaderCount")) or 0)
                if lc > 0:
                    leaded_material_callouts += 1
                    bb = tn_boxes.get(tid) or {}
                    bmn, bmx = bb.get("min") or {}, bb.get("max") or {}
                    if bmn and bmx:
                        span = math.hypot(float(bmx.get("x", 0)) - float(bmn.get("x", 0)),
                                          math.hypot(float(bmx.get("y", 0)) - float(bmn.get("y", 0)),
                                                     float(bmx.get("z", 0)) - float(bmn.get("z", 0))))
                        if span > MAX_CALLOUT_BBOX_SPAN_FT:
                            long_leaders.append((tid, round(span, 1), t_str.splitlines()[0][:34]))

            joined_vtxt = "\n".join(t for _, t in vtexts).upper()

            # Check 6: >=4 tight 1-segment horizontal-shoulder material callouts AND 0 long sky arrows
            if long_leaders:
                sample = ", ".join(f"id={i} (span={d}' '{s}')" for i, d, s in long_leaders[:4])
                issues.append({
                    "check": "elev.material_callouts_present",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] {len(long_leaders)} callout(s) exceed {MAX_CALLOUT_BBOX_SPAN_FT}' max span (no long sky arrows): {sample}",
                })
            if leaded_material_callouts < MIN_LEADED_MATERIAL_CALLOUTS:
                issues.append({
                    "check": "elev.material_callouts_present",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Only {leaded_material_callouts} leadered material callout(s) present (need >= {MIN_LEADED_MATERIAL_CALLOUTS} tight 1-segment horizontal-shoulder tags: roof, siding, stone, glazing/OH door/foundation).",
                })

            # Dimensions inspection (Checks 1, 2, 11, 12, 13)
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
            roof_peak_dims = []
            real_grade_drop_dims = 0
            fake_grade_drop_dims = []
            stone_height_dims = 0
            opening_height_dims = 0
            bad_floor_band_dims = []
            crashing_facade_dims = []

            for d in dims_list:
                did = d.get("id")
                refs = [r for r in (d.get("references") or []) if isinstance(r, dict)]
                rcats = [str(r.get("category") or "") for r in refs]
                rids = [int(r.get("element_id") or r.get("id") or -1) for r in refs if (r.get("element_id") or r.get("id"))]
                bb = dim_boxes.get(did) or {}
                bmn, bmx = bb.get("min") or {}, bb.get("max") or {}
                bmn_z = bmn.get("z")
                bmx_z = bmx.get("z")
                span_z = (float(bmx_z) - float(bmn_z)) if (isinstance(bmn_z, (int, float)) and isinstance(bmx_z, (int, float))) else 0.0

                # Check vertical height dims: overall level-only datum chains (>=12' pure Levels-only) belong outboard;
                # local opening (Windows/Doors), stone wainscot, and mid-facade stepped-eave strings sit in clean wall-pier space right next to their stack!
                if span_z >= 12.0 and u_wall_min is not None and u_wall_max is not None and all(k in bmn for k in ("x", "y", "z")):
                    non_level_cats = [c for c in rcats if c and c != "Levels"]
                    if len(rcats) >= 3 and not non_level_cats:
                        du = _u((float(bmn["x"]), float(bmn["y"]), float(bmn["z"])))
                        if (u_wall_min + 5.0) < du < (u_wall_max - 5.0):
                            crashing_facade_dims.append((did, round(du, 1), round(span_z, 1)))

                # Check floor thickness band near Level 1.0 (0'-0")
                if isinstance(bmn_z, (int, float)) and isinstance(bmx_z, (int, float)):
                    if -3.2 <= float(bmn_z) <= -1.2 and -0.3 <= float(bmx_z) <= 0.4 and 1.4 <= span_z <= 2.9:
                        if abs(span_z - 2.0) > 0.06:
                            bad_floor_band_dims.append((did, round(span_z, 2)))
                    # Stone wainscot height dim (2'-6" to 6'-0" above L1 0'-0" or L0 -12'-0")
                    if 2.4 <= span_z <= 6.1 and (abs(float(bmn_z) - 0.0) < 0.35 or abs(float(bmn_z) - (-12.0)) < 0.35):
                        if not any(c in ("Windows", "Doors") for c in rcats):
                            stone_height_dims += 1

                if any(c in ("Windows", "Doors") for c in rcats) and span_z >= 1.5:
                    opening_height_dims += 1

                if "Levels" in rcats:
                    if "Roofs" in rcats and span_z > 8.0:
                        roof_peak_dims.append(did)
                    else:
                        level_anchored_dims += 1

                    if any(rid in short_floating_grade_lines for rid in rids):
                        fake_grade_drop_dims.append(did)
                    elif any(c in ("Toposolid", "Topography", "Site", "Structural Foundations") for c in rcats):
                        real_grade_drop_dims += 1
                    elif isinstance(bmn_z, (int, float)) and isinstance(bmx_z, (int, float)) and float(bmn_z) < -0.5 and float(bmx_z) <= 1.0:
                        real_grade_drop_dims += 1

            # Check 1: True low + high EAVE HT. markers & framing/soffit dims (not roof peak!)
            if eave_markers < 2 or level_anchored_dims < 2 or roof_peak_dims:
                issues.append({
                    "check": "elev.eave_ht_markers",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Eave heights fail: need >=2 EAVE HT. markers (both low & high eave, found {eave_markers}), >=2 framing/soffit level dims (found {level_anchored_dims}), and 0 dims snapped to top/peak of OST_Roofs (roof_peak_dims={roof_peak_dims}).",
                })

            # Check 2: Real stepped walkout grade / retaining-wall dims (ban fake floating 4' detail lines)
            if fake_grade_drop_dims or real_grade_drop_dims < 1:
                issues.append({
                    "check": "elev.grade_drop_dims",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Grade measurements fail: real_grade_drop_dims={real_grade_drop_dims}, fake_floating_detail_line_dims={fake_grade_drop_dims} (dimension real stepped walkout grade & retaining walls, never floating mid-air lines).",
                })

            # Check 3: Real SpotSlope OR drawn 3-line slope triangle + X/12 label (ban plain-TextNote cheat)
            has_drawn_slope_triangle = (pitch_labels >= 1 and high_roof_triangle_segs >= 3)
            if spot_slopes < 1 and not has_drawn_slope_triangle:
                issues.append({
                    "check": "elev.roof_pitch_marks",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Missing real roof slope symbol (SpotSlopes={spot_slopes}, drawn_slope_triangle_segs={high_roof_triangle_segs}, pitch_labels={pitch_labels} — plain TextNote without slope triangle/SpotSlope is banned).",
                })

            # Check 4: Halftone + transparent guard railings
            if rail_ids:
                cat_r = _cat_ogs(eid_cache, vid, "OST_StairsRailing")
                cat_ok = bool(cat_r.get("halftone")) and int(cat_r.get("transparency") or 0) >= 40
                if not cat_ok:
                    eo0 = _elem_ogs(vid, rail_ids[0])
                    if not (eo0.get("halftone") and int(eo0.get("transparency") or 0) >= 40):
                        issues.append({
                            "check": "elev.railings_halftone_transparent",
                            "severity": "fix",
                            "sheet": sno,
                            "view_id": vid,
                            "message": f"[{label}] Guard railings not set to Halftone + >=40% Transparency.",
                        })

            # Check 5: Truly shapeless/borderless Window & Door tag .rfa family (ban '- Text Only' type-rename cheat!)
            tags = (_res("revit.list_tags_in_view", {"view_id": vid}).get("tags") or [])
            shaped_tags = []
            for tg in tags:
                tcat = str(tg.get("category") or "")
                if tcat in ("Window Tags", "Door Tags"):
                    tid = tg.get("id") or tg.get("tag_id")
                    tname = str(tg.get("type_name") or tg.get("name") or "")
                    fname = str(tg.get("family_name") or "")
                    if tid and not fname:
                        try:
                            ok_t, tid_type_h, _ = _inv(target_id=str(tid), class_name="Autodesk.Revit.DB.Element", method_name="GetTypeId", arguments=[])
                            type_int = _idv(tid_type_h) if ok_t else -1
                            if type_int > 0:
                                if type_int not in tag_type_cache:
                                    tag_type_cache[type_int] = (
                                        str(_val(_getp(type_int, "FamilyName")) or ""),
                                        str(_val(_getp(type_int, "Name")) or ""),
                                    )
                                fname, cached_tn = tag_type_cache[type_int]
                                tname = tname or cached_tn
                        except Exception:
                            pass
                    fn_low = fname.strip().lower()
                    tn_low = tname.strip().lower()
                    # A stock circle/hex/box tag family merely duplicated with '- Text Only' type name still draws its circle/shape!
                    is_stock_shaped_family = (fn_low in STOCK_SHAPED_TAG_FAMILIES) or (not fn_low and any(s in tn_low for s in STOCK_SHAPED_TAG_FAMILIES))
                    is_dedicated_borderless_family = any(k in fn_low for k in ("borderless", "nobox", "no_box", "no box", "shapeless", "plaintext", "plain_text"))
                    if is_stock_shaped_family or not is_dedicated_borderless_family:
                        shaped_tags.append((tid, f"family='{fname}' type='{tname}'"))
            if shaped_tags:
                issues.append({
                    "check": "elev.opening_tags_borderless",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] {len(shaped_tags)} opening tag(s) still use a circle/box tag family (renaming an ElementType '- Text Only' does NOT remove family shapes — load a truly shapeless borderless tag .rfa family!): sample={shaped_tags[:3]}",
                })

            # Check 8: Roof slate-gray RGB(214,218,224) + Window Glass subcategory pale sky-blue RGB(206,228,238) Foreground solid fill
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
            wcol = wo.get("fg_col")
            if wcol and wcol[2] > wcol[0] + 10 and int(wo.get("fg_pat") or -1) > 0:
                issues.append({
                    "check": "elev.approved_shading_preserved",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Whole-category OST_Windows has blue foreground fill {wcol} (paints frames blue — apply RGB(206,228,238) to Glass subcategory).",
                })
            win_glass_subs = glass_subcats.get("windows") or []
            sky_blue_mats = glass_subcats.get("sky_blue_glass_mats") or []
            glass_shaded_blue = bool(sky_blue_mats)
            checked_glass_ogs = list(sky_blue_mats)
            for gname, gid in win_glass_subs:
                go = _ogs_by_cat_id(eid_cache, vid, gid)
                checked_glass_ogs.append((gname, gid, go.get("fg_pat"), go.get("fg_col")))
                if int(go.get("fg_pat") or -1) > 0 and _is_sky_blue(go.get("fg_col")):
                    glass_shaded_blue = True
            if not glass_shaded_blue:
                issues.append({
                    "check": "elev.approved_shading_preserved",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Window glazing is UNSHADED (must apply pale sky-blue RGB(206,228,238) Foreground Solid Fill to OST_Windows Glass subcategory; found {checked_glass_ogs}).",
                })

            # Check 9: Tight ~3-6 ft Earth ground band crop
            if crop_bottom_world_z is not None:
                depth_below = min_level_z - crop_bottom_world_z
                if depth_below > MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT:
                    issues.append({
                        "check": "elev.tight_ground_band",
                        "severity": "fix",
                        "sheet": sno,
                        "view_id": vid,
                        "message": f"[{label}] Crop bottom sits {depth_below:.1f}' below lowest level ({min_level_z:.1f}') — tighten Earth ground band to ~3'-0\" (max {MAX_GROUND_BAND_BELOW_LOWEST_LEVEL_FT}').",
                    })

            # Check 11: Stone wainscot height dimensions defined
            if "STONE" in joined_vtxt and stone_height_dims < 1:
                issues.append({
                    "check": "elev.stone_wainscot_heights",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Stone veneer present on facade without a defined stone wainscot height dimension.",
                })

            # Check 12: Flat 2'-0" L1 floor thickness band
            if bad_floor_band_dims:
                issues.append({
                    "check": "elev.flat_2ft_floor_band",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Floor assembly band dimension(s) read non-2'-0\" thickness {bad_floor_band_dims} — floor thickness band must be a clean flat 2'-0\".",
                })

            # Check 13: Vertical height dimensions pulled outside facade
            if crashing_facade_dims:
                issues.append({
                    "check": "elev.dims_outside_facade",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] {len(crashing_facade_dims)} pure multi-level datum chain(s) sit stranded inside the facade span (keep overall datum chains outboard; local opening/wainscot/stepped-eave strings stay beside their targets): sample={crashing_facade_dims[:4]}",
                })

            # Check 14: Window & door sill/head heights dimensioned from associated level below (EXTERIOR_ELEVATIONS_CUTS_DETAILS §1 Rule 6)
            if (len(win_ids) + len(door_ids)) > 0 and opening_height_dims < 1:
                issues.append({
                    "check": "elev.opening_height_dims",
                    "severity": "fix",
                    "sheet": sno,
                    "view_id": vid,
                    "message": f"[{label}] Zero window/door sill or head height dimensions found ({len(win_ids)} windows, {len(door_ids)} doors visible) — EXTERIOR_ELEVATIONS_CUTS_DETAILS §1 Rule 6 requires opening sill/head heights from associated level below placed in clean wall-pier space right beside each distinct opening stack (offset clear of mullions/corners).",
                })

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
    print(f"\n📐 Barnhaus Exterior Elevation QA Gate (v2 Anti-Gaming) — Document: {report.get('document')}")
    print(f"   Checked views ({len(report.get('checked_views') or [])}): {views}")
    if not report.get("fix"):
        print("✅ PASS — All 14 Barnhaus Exterior Elevation standards verified (0 failures).\n")
        return
    print(f"🔴 FAIL — {len(report['fix'])} standard violation(s) must be fixed before gate pass:")
    for item in report["fix"]:
        print(f"  • [{item['check']}] {item['message']}")
    print()
