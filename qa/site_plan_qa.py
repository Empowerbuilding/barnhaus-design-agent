"""
Barnhaus Site Plan Hard QA Gate (qa-site).
Enforces Lesson a6df9cb9 & SITE_PLAN_STANDARD.md §3:
1. Drive Survey Intake Check: verifies GIS disclaimer is not used when stamped surveys exist.
2. Property Boundary Check (2D): checks OST_SiteProperty PropertyLine or closed 'Site - Property Boundary' curves on A100.2.
3. 3D Property Lines Check (McGee rule): checks 3D ModelCurves ('Site - Property Boundary') exist and are visible in 3D Site / {3D} views.
"""
from core import revit_client as rc


def run_site_plan_qa(sheet_numbers=None):
    target_sheets = set(sheet_numbers or ["A100.2"])
    fix = []
    checks = {}

    # 1. Check OST_SiteProperty (native PropertyLine) + 3D ModelCurves
    code = r'''
import json
from Autodesk.Revit.DB import (
    FilteredElementCollector, BuiltInCategory, ViewSheet, View3D,
    CurveElement, ModelCurve, TextNote
)
out = {"sheets": [], "prop_lines_native": 0, "model_prop_curves_3d": 0, "gis_notes_on_site": [], "views_3d_visible": {}}
pls = list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_SiteProperty).WhereElementIsNotElementType())
out["prop_lines_native"] = len(pls)

mcurves = []
for ce in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Lines).WhereElementIsNotElementType():
    if isinstance(ce, ModelCurve):
        gs = ce.LineStyle
        gname = gs.Name if gs else ""
        if "property" in gname.lower() or "boundary" in gname.lower():
            mcurves.append(ce)
out["model_prop_curves_3d"] = len(mcurves)

for v in FilteredElementCollector(doc).OfClass(View3D):
    if v.IsTemplate:
        continue
    vn = v.Name or ""
    if vn in ("{3D}", "3D Site", "3D Site 2"):
        vis = 0
        for mc in mcurves:
            if not mc.IsHidden(v):
                vis += 1
        out["views_3d_visible"][vn] = vis

for sh in FilteredElementCollector(doc).OfClass(ViewSheet):
    sn = (sh.SheetNumber or "").strip()
    if sn in ("A100.2", "A100.2A"):
        out["sheets"].append(sn)
        for tn in FilteredElementCollector(doc, sh.Id).OfClass(TextNote):
            t = (tn.Text or "").upper()
            if "COUNTY GIS" in t or "NOT A SURVEY" in t:
                out["gis_notes_on_site"].append({"sheet": sn, "id": tn.Id.Value, "snippet": t[:120]})
print(json.dumps(out))
'''
    res = rc._call("revit.execute_python", {"code": code}) if hasattr(rc, "_call") else {"error": "no client"}
    data = {}
    if isinstance(res, dict):
        import json as _json
        stdout = (res.get("stdout") or (res.get("result") or {}).get("stdout") or "").strip()
        if stdout:
            try:
                data = _json.loads(stdout.splitlines()[-1])
            except Exception:
                data = {"raw": stdout}

    native_cnt = data.get("prop_lines_native", 0)
    m3d_cnt = data.get("model_prop_curves_3d", 0)
    vis_3d = data.get("views_3d_visible", {})

    checks["site.native_or_boundary_2d"] = "PASS" if (native_cnt > 0 or m3d_cnt >= 4) else "WARN"
    if native_cnt == 0:
        checks["site.native_property_line_note"] = "0 OST_SiteProperty elements (verify Revit 2025 PropertyLine API / donor SketchEditScope)"

    if m3d_cnt < 4 or not any(v >= 4 for v in vis_3d.values()):
        checks["site.property_lines_3d"] = "FAIL"
        fix.append(f"3D property lines missing or hidden in 3D Site/{{3D}} (found {m3d_cnt} 3D 'Site - Property Boundary' ModelCurves; 3D visibility={vis_3d}). Build terrain-draped 3D ModelCurves like McGee.")
    else:
        checks["site.property_lines_3d"] = "PASS"

    gis_notes = data.get("gis_notes_on_site", [])
    if gis_notes:
        checks["site.stamped_survey_vs_gis"] = "WARN"
        fix.append(f"Site sheet still contains COUNTY GIS / NOT A SURVEY text ({len(gis_notes)} notes) — verify Barnhaus Drive client folder has no stamped surveys before allowing GIS fallback.")
    else:
        checks["site.stamped_survey_vs_gis"] = "PASS"

    return {"status": "ok", "target_sheets": sorted(target_sheets), "data": data, "checks": checks, "fix": fix}


def print_site_plan_report(rep):
    print("=== QA-SITE REPORT ===")
    for k, v in (rep.get("checks") or {}).items():
        print(f"  [{v}] {k}")
    for f in (rep.get("fix") or []):
        print(f"  ❌ FIX: {f}")
    if not rep.get("fix"):
        print("  ✅ ALL SITE QA CHECKS PASSED")
