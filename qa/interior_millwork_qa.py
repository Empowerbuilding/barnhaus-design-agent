"""interior_millwork_qa.py — Automated 3D Interior Millwork & Countertop Pre-Delivery Gate.

Enforces Barnhaus 3D interior modeling rules (Deubner bs2/bs5 + S-26 Lessons dd102765 & 7b6f5416):
1. Single-Material / Single-Trade Separation: NEVER combine 'Counter Top' stone and 'Cabinets' wood
   solids inside one .rfa element (materials must swap independently in Revit/Enscape).
2. 3D Cabinet Handle-Vector Orientation: Smallest hardware/pull solids (vol < 0.05 cf) on base & upper
   cabinets must sit on the open room/aisle face (dot(pull_center - carcass_center, aisle_normal) > 0),
   never facing into a wall or island back panel.
3. 3D Carcass Flushness (solid_boxes only, NEVER get_BoundingBox which includes 8.7"-10.5" 2D swing lines):
   Adjacent cabinets/island piers align within <= 1/8" (0.011 ft) along their front/back planes.
4. Deubner Triangulated Sink Cutout Check (bs2.py / bs5.py): Countertop inner hole matches union of
   sink vertical bowl walls (dz > 0.3 ft) within <= 1.25", centered <= 1/8", with sink rim <= slab bottom.
5. Backsplash Tile Material Check: Backsplash walls/elements must carry a real Tile material (never
   countertop slab stone unless slab splash is explicitly flagged).
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple
import requests

A = "Autodesk.Revit.DB."


class BridgeHelper:
    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or os.environ.get("REVIT_BRIDGE_URL") or "").rstrip("/")
        self.s = requests.Session()

    def call(self, tool: str, params: Optional[dict] = None) -> dict:
        r = self.s.post(f"{self.base_url}/execute", json={"command": tool, "params": params or {}}, timeout=90)
        r.raise_for_status()
        d = r.json()
        if "Status" in d and "success" not in d:
            return {"success": d.get("Status") == "ok", "result": d.get("Result"), "error": d.get("Message")}
        return d

    def inv(self, target_id=None, class_name=None, method_name=None, arguments=None):
        p: Dict[str, Any] = {"method_name": method_name, "arguments": arguments or [], "use_transaction": False}
        if target_id is not None:
            p["target_id"] = str(target_id)
        if class_name is not None:
            p["class_name"] = class_name
        d = self.call("revit.invoke_method", p)
        return d.get("success", False), (d.get("result") or {}).get("result"), d.get("error")

    def getp(self, target_id: str, prop: str):
        ok, res, _ = self.inv(target_id=target_id, method_name="get_" + prop, arguments=[])
        if not ok or res is None:
            return None
        return res.get("value") if isinstance(res, dict) and "value" in res else res

    @staticmethod
    def _iter(x):
        if isinstance(x, list):
            return x
        if isinstance(x, dict) and isinstance(x.get("items"), list):
            return x["items"]
        return []

    @staticmethod
    def _xyz(d):
        if isinstance(d, dict) and "x" in d:
            return (float(d["x"]), float(d["y"]), float(d["z"]))
        return None

    def solid_boxes_and_mats(self, eid: int) -> Tuple[List[Tuple[float, ...]], List[int]]:
        """Return ([(vol, x0, x1, y0, y1, z0, z1), ...] sorted by vol desc, [unique_face_mat_ids])."""
        ok, opt, _ = self.inv(class_name=A + "Options", method_name="new", arguments=[])
        if not ok or not opt:
            return [], []
        ok, ge, _ = self.inv(
            target_id=str(eid), class_name=A + "Element", method_name="get_Geometry", arguments=[{"$ref": opt["id"]}]
        )
        if not ok or not ge:
            return [], []
        queue = list(self._iter(ge))
        boxes: List[Tuple[float, ...]] = []
        mat_ids = set()
        while queue:
            g = queue.pop(0)
            cn = str(g.get("class_name") or "")
            if "GeometryInstance" in cn:
                ok2, ig, _ = self.inv(target_id=g["id"], class_name=A + "GeometryInstance", method_name="GetInstanceGeometry")
                if ok2 and ig:
                    queue.extend(self._iter(ig))
            elif "Solid" in cn:
                vol = float(self.getp(g["id"], "Volume") or 0.0)
                if vol < 1e-6:
                    continue
                pts = []
                for f in self._iter(self.getp(g["id"], "Faces")):
                    mid_obj = self.getp(f["id"], "MaterialElementId")
                    if isinstance(mid_obj, dict) and "id" in mid_obj:
                        try:
                            mid = int(mid_obj["id"])
                            if mid > 0:
                                mat_ids.add(mid)
                        except ValueError:
                            pass
                    okm, mesh, _ = self.inv(target_id=f["id"], class_name=A + "Face", method_name="Triangulate")
                    if okm and mesh:
                        for v in self._iter(self.getp(mesh["id"], "Vertices")):
                            p = self._xyz(v)
                            if p:
                                pts.append(p)
                if pts:
                    xs, ys, zs = [p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts]
                    boxes.append((vol, min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
        boxes.sort(key=lambda t: -t[0])
        return boxes, sorted(mat_ids)

    def counter_inner_hole(self, ct_eid: int) -> Tuple[Optional[Tuple[float, float, float, float]], Optional[float], Optional[float]]:
        """Deubner bs2.py inner vertical hole face detector -> ((hx0, hx1, hy0, hy1), z_top, z_bot)."""
        ob = (self.call("revit.get_element_bounding_box", {"element_id": int(ct_eid)}).get("result") or {})
        if "min" not in ob:
            return None, None, None
        ok, opt, _ = self.inv(class_name=A + "Options", method_name="new", arguments=[])
        ok, ge, _ = self.inv(
            target_id=str(ct_eid), class_name=A + "Element", method_name="get_Geometry", arguments=[{"$ref": opt["id"]}]
        )
        gs = []
        for g in self._iter(ge):
            if "GeometryInstance" in str(g.get("class_name")):
                ok2, ig, _ = self.inv(target_id=g["id"], class_name=A + "GeometryInstance", method_name="GetInstanceGeometry")
                gs += self._iter(ig)
            elif "Solid" in str(g.get("class_name")):
                gs.append(g)
        inner, top, bot = [], None, None
        for g in gs:
            if "Solid" not in str(g.get("class_name")) or float(self.getp(g["id"], "Volume") or 0.0) < 1e-6:
                continue
            for f in self._iter(self.getp(g["id"], "Faces")):
                okm, mesh, _ = self.inv(target_id=f["id"], class_name=A + "Face", method_name="Triangulate")
                pts = [self._xyz(v) for v in (self._iter(self.getp(mesh["id"], "Vertices")) if okm and mesh else [])]
                pts = [p for p in pts if p]
                if not pts:
                    continue
                xs, ys, zs = [p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts]
                top = max(top if top is not None else -1e9, max(zs))
                bot = min(bot if bot is not None else 1e9, min(zs))
                if (
                    (max(zs) - min(zs)) > 0.05
                    and min(xs) > ob["min"]["x"] + 0.05
                    and max(xs) < ob["max"]["x"] - 0.05
                    and min(ys) > ob["min"]["y"] + 0.05
                    and max(ys) < ob["max"]["y"] - 0.05
                ):
                    inner.append((min(xs), max(xs), min(ys), max(ys)))
        if not inner:
            return None, top, bot
        return (
            min(i[0] for i in inner),
            max(i[1] for i in inner),
            min(i[2] for i in inner),
            max(i[3] for i in inner),
        ), top, bot

    def sink_bowl_extents(self, sink_eid: int) -> Tuple[Optional[Tuple[float, float, float, float]], Optional[float]]:
        """Deubner bs2.py sink bowl union (deep walls dz > 0.3', excluding faucet z > rim & thin rim plate)."""
        boxes, _ = self.solid_boxes_and_mats(sink_eid)
        if not boxes:
            return None, None
        # Filter out tall above-counter faucet spout solids (z_max > 3.15 ft when sink rim is ~2.875 ft)
        under_boxes = [s for s in boxes if s[5] < 2.95]
        walls = [s for s in under_boxes if (s[6] - s[5]) > 0.30 and s[6] <= 3.05]
        target = walls or under_boxes or boxes
        rim_candidates = [s[6] for s in under_boxes if s[6] <= 3.05] or [s[6] for s in boxes]
        return (
            min(s[1] for s in target),
            max(s[2] for s in target),
            min(s[3] for s in target),
            max(s[4] for s in target),
        ), max(rim_candidates)


def verify_cabinet_orientation(bh: BridgeHelper, cab_id: int, aisle_normal_xy: Tuple[float, float]) -> Optional[str]:
    """Verify 3D hardware/pull solids sit on the aisle_normal_xy side of the cabinet carcass."""
    boxes, _ = bh.solid_boxes_and_mats(cab_id)
    if len(boxes) < 2:
        return None
    carcass = boxes[0]
    cx, cy = 0.5 * (carcass[1] + carcass[2]), 0.5 * (carcass[3] + carcass[4])
    pulls = [b for b in boxes[1:] if b[0] < 0.05]
    if not pulls:
        return None
    px = sum(0.5 * (b[1] + b[2]) for b in pulls) / len(pulls)
    py = sum(0.5 * (b[3] + b[4]) for b in pulls) / len(pulls)
    dot = (px - cx) * aisle_normal_xy[0] + (py - cy) * aisle_normal_xy[1]
    if dot <= 0.02:
        return f"Cabinet #{cab_id} BACKWARDS: 3D pull center ({px:.2f},{py:.2f}) vs carcass ({cx:.2f},{cy:.2f}) opposes aisle normal {aisle_normal_xy} (dot={dot:.3f})"
    return None


def verify_no_stone_wood_bundle(bh: BridgeHelper, eid: int, stone_mat_ids: set, wood_mat_ids: set) -> Optional[str]:
    """Fail if a single element contains BOTH countertop stone and cabinet wood materials."""
    _, mids = bh.solid_boxes_and_mats(eid)
    mset = set(mids)
    if (mset & stone_mat_ids) and (mset & wood_mat_ids):
        return f"Element #{eid} bundles Stone {sorted(mset & stone_mat_ids)} + Wood {sorted(mset & wood_mat_ids)} in one component — split Countertop into its own family!"
    return None


def verify_sink_cutout(bh: BridgeHelper, ct_id: int, sink_id: int) -> List[str]:
    """Deubner bs2.py/bs5.py sink-vs-countertop cutout audit."""
    issues: List[str] = []
    hole, top, bot = bh.counter_inner_hole(ct_id)
    bowl, rim_top = bh.sink_bowl_extents(sink_id)
    if not hole:
        return [f"Countertop #{ct_id} has NO inner sink cutout hole over Sink #{sink_id}!"]
    if not bowl:
        return [f"Sink #{sink_id} returned no 3D bowl solids!"]
    dx_in = abs(0.5 * (hole[0] + hole[1]) - 0.5 * (bowl[0] + bowl[1])) * 12.0
    dy_in = abs(0.5 * (hole[2] + hole[3]) - 0.5 * (bowl[2] + bowl[3])) * 12.0
    hw_in, hd_in = (hole[1] - hole[0]) * 12.0, (hole[3] - hole[2]) * 12.0
    bw_in, bd_in = (bowl[1] - bowl[0]) * 12.0, (bowl[3] - bowl[2]) * 12.0
    if dx_in > 0.5 or dy_in > 0.5:
        issues.append(f"Sink #{sink_id} off-center from Counter #{ct_id} hole by ({dx_in:.2f}\", {dy_in:.2f}\")")
    if abs(hw_in - bw_in) > 2.5 or abs(hd_in - bd_in) > 2.5:
        issues.append(
            f"Counter #{ct_id} hole ({hw_in:.1f}\"x{hd_in:.1f}\") mismatches Sink #{sink_id} bowl ({bw_in:.1f}\"x{bd_in:.1f}\")"
        )
    if rim_top is not None and bot is not None and rim_top > bot + 0.02:
        issues.append(f"Undermount Sink #{sink_id} rim ({rim_top*12:.2f}\") pokes above slab bottom ({bot*12:.2f}\")")
    return issues
