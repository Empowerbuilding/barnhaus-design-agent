# Rules Backlog — Teach Blueprint What to Check

Dump checks here in plain English whenever they occur to you. No format required — just write what Blueprint should catch. Tony/Mitch/Michael convert these into executable rules (standards.yaml or run.py) as standing dev work.

**Rule of thumb: every mistake a drafter makes becomes an entry here the same week it's caught.**

---

## Pending (plain English — not yet executable)

- (Dunn lesson) Compare room/space list against the intent checklist — flag any *whole space* present in intent but absent from the model (missed garage class of error)
- Sheet order must follow Barnhaus standard sheet sequence (Michael: document the canonical order in standards.yaml)
- Closet corners (Michael 2026-11-15): shelves in a corner are optional; a corner may be boxed closed when it looks and feels better; nothing stands out past the runs.
- Closets (Michael 2026-11-15): neighbouring units share shelf, drawer and counter lines; even shelf spacing, never tight at the bottom with bigger openings above; a makeup vanity is a cut-in between drawer stacks with hanging above and a cove on top.
- Moving a building (Michael 2026-11-16): select everything associated with the building first (wiring, notes, roof, soffits, grids, markers, tags, dimensions), then move it once; counts per category equal before and after, every element shifted by the same vector. Recipe: workspace standards/MOVE_BUILDING.md.
- Repositioning a building on its lot (Michael 2026-11-16): usually keep the building and move the site around it (topography, property lines, site notes), adjusting the topo; move the building itself only when a pool, set property lines or another building pin the site.
- Lights (Michael 2026-11-16): a mirrored or copied hosted light must be given its new ceiling as host; no lighting fixture may read not associated.
- Materials (Michael 2026-11-19): all interior wood (cabinets, vanities, closets, kitchens, shelves, panels, hood) uses the one material \`Cabinets\`, so it is set once for the house ("for now"). Replaces Cabinets - White Oak.
- Kitchens (Michael 2026-11-19): never a microwave in the range hood; island aisle 3 ft 6 in absolute minimum, 4 ft or more preferred; trash pull-out beside the sink, away from the range; a beam over the kitchen opening by default, lined up with the end walls, in its own material. Full answers: workspace standards/rooms/ section 1a.
- Mudrooms (Michael 2026-11-20, not locked in until our own designs are read): default is a full-run bench with hooks, shelves and storage, not individual lockers (clients have us take lockers out); one row of hooks; cabinets 18 to 24 in deep; a drop spot; fill the space; one tall cabinet is enough. Workspace standards/rooms/MUDROOMS.md section 2a.
- Mudrooms (Michael 2026-11-20 00:46Z): the top of a built-in gets a crown; back panel behind the hooks and shelves; seat 18 in as the standard, higher when more room is wanted below; hooks in one clean line; counters, top storage, a hanging rod above the laundry when it is in the room; fill the space.
- Laundry (Michael 2026-11-20 01:22Z): washer and dryer visible, front-loaders preferred, top-load washer when the client needs one; utility sink; rods under shelves; sometimes a fridge (laundry or mud); pet pieces when the client has pets. Workspace standards/rooms/LAUNDRY.md section 2a.
- Laundry (Michael 2026-11-20 02:07Z): base cabinets + sink + washer and dryer, sometimes other appliances or a closet cabinet; rod and cabinets above follow the machine height (and the stack); waterproof floor (tile); a floor drain by the washer is common; cabinet heights and cubbies may vary.
- Pantry (Michael 2026-11-20 02:38Z): a pantry can be any shape; under the counter drawers, open cabinets, or the hybrid (open with pull-out trays, probably the most popular); which one is asked of the client in the meeting.
- Mud bench wall (Michael 2026-11-20 03:44Z): open cubbies over the hooks at least a foot higher than a shelf right over the rail (shelf line 18 in above the hook rail); a stacked washer and dryer may sit on a 12 in base; one cabinet colour (Cabinets), never the colour of an inspiration picture.
- Laundry in a mudroom (Michael 2026-11-20 03:57Z): the stack stands on the floor; hanging rod runs to the wall and sits up with the uppers; a floor drain in front of the washer; dryer vent up in the wall, through the attic, out at the side high; tile floor; storage stops at 10 ft under a 12 ft ceiling.
- Mudroom build review (Michael 2026-11-20 05:48Z, full words MUDROOMS.md 2f): cabinets and shelves between end pieces flush with them; real hook families, never blocks; no gap between bench and cabinets, tie with end pieces; cushion on the bench and trim on the locker back; pulls set so doors open toward the centre; open cubby where a run meets the bench; storage tied to the ceiling with the kitchen band (ceiling lowered to suit); thick end pieces; toe kick under every base, end ones too; open pantry shelves not too high; floor drain must show.
- Mudroom, built room second review (Michael 2026-11-20 07:12Z, MUDROOMS.md 2g): no end panel on a counter end beside the locker (blocks the corner; he deleted them); locker back = framed trim in bays with the hook rail and real hooks on it (approved look). Speed bar from him the same night: one room of casework = 15 to 20 min, a review rework = 10 min.
- Sheets (Michael 2026-11-20 07:23Z): interior elevations stay at 1/2 in; when a room does not fit one row use two rows, never a smaller scale ("you can do 2 rows yo").
- Garage workbench (Michael 2026-11-20 08:35Z, standards/rooms/WORKSHOPS.md): must not read as a kitchenette; wood tops, a tool backer (pegs or clean holders), metal or dark or wood cabinets, a mix of black and the house cabinet colour; top version = one composed wall with tall ends, wood frame and shelf, pegboard, tool-chest drawers.
- Garage workbench (Michael 2026-11-20 09:16Z, WORKSHOPS.md 2a): generous size (bigger, wider, taller) and storage above the bench too.

## Converted → executable
_(move entries here with a commit reference when they become real rules)_
- 2026-11-20 22:13Z Michael (blueprint-michael): bathrooms of one house share their parts; the master has the most, a guest bath less, a half bath is minimal. Sort as master / guest / half. Detail: standards/rooms/BATHROOMS.md sections 1c, 12b.
- 2026-11-22 (Michael, blueprint-michael 10:02Z): eave heights land on round numbers: nearest inch, best 0 or an even inch; low and high eave both a whole number if possible, else the low eave whole and the high eave on a round inch. Check candidate: every plate height on its grid against a 1 in grid, low eave against whole feet. Detail: standards/EXTERIOR_ELEVATIONS_CUTS_DETAILS.md section 1b.
- 2026-11-22 (Michael, blueprint-michael 20:39Z): no grids on any window; casements stay casements but clear. Check candidate: any window type whose lights wide / high read above 1, or a grille switch on.

### 2026-11-24 — Site Utility & Equipment Pads = 2D Filled Regions (Preferred), Never 3D Floor Slabs (Michael, `blueprint-michael` 20:41Z)
- Do NOT place 3D `Floor` / `Foundation Slab` elements on the site for `HVAC`, `Propane`, `Water Storage Tank`, `Septic`, `Solar`, or equipment pads. Draw them as **2D `FilledRegion`s (preferred)** or `DetailCurve`s on the Site Plan view (`Lesson 99dec543`).

### 2026-11-24 — Schwan Site Plan Execution Discipline (Michael, `blueprint-michael` 21:05Z, Lesson `078705ca`)
- NEVER draw arrows with `DetailCurve` lines or stack rainbow perimeter callouts; place black `TextNote`s right beside each feature with real `TextNote.AddLeader` arrowheads. Use `Toposolid` subdivision w/ contours disabled for driveway/turnaround (`FilledRegion`s kept for snow storage, behind-wall swale/cut, and 2D utility pads), true `[start,end]` world roof eave dashes, and hide all interior fixtures/tile under an opaque masking Schwan slate House Pad.

### 2026-11-24 — Preserve `-8"` Graded Pad `Toposolid` Cut & Hide Site Retaining Walls on Building Elevations (Michael, `blueprint-michael` 22:32Z, Lesson `7f76aaa8`)
- Keep the `-8"` (`-0.6667'`) graded house pad `Toposolid` cut covering the entire building footprint (from uphill retaining wall face through court) so exterior elevations stay `8"` below top of slab, and hide 3D site retaining walls in all pre-existing Architectural Exterior Elevation views.

### 2026-11-25 — `Toposolid.ExcavateBy` for True 3D Cuts & Unobstructed 3D Grading Views (Michael, `blueprint-michael` 00:58Z, Lesson `e8dd4050`)
- Use `Toposolid.ExcavateBy` (never `SolidSolidCutUtils`) so earth above the pad vertically excavates to daylight; on 3D Grading/Excavation views hide the building superstructure and show ONLY the excavated terrain cut, 3D retaining wall, driveway/court outlines, and house slab outline.

### 2026-11-25 — True `Arc.Create` / Trimmed Circles in `Toposolid` & `FilledRegion` Sketches (Michael, `blueprint-michael` 03:32Z)
- Never tessellate curved `Toposolid`/court/driveway/hatch loops into short `Line` chords; solve analytical circle/arc tangencies and pass true `Arc.Create(start, end, mid)` curves into `CurveLoop` (`0` vertical facet seams, `20x–60x` fewer API calls).

### 2026-11-25 — 3D Enscape Grading Blend, `5'`/`1'` Contours & Schwan 2D Site Standard (Michael, `blueprint-michael` 04:01Z, Lesson `b705c465`)
- Taper wall ends smoothly to grade; add `2:1` 3D downhill fill apron around elevated courts/patios; match driveway `SubDivision` Gravel material & thin height flush to pad; style `5'` primary contours darker than `1'` secondary + `ContourLabeling`; True North straight up (`0°`); normal Arial print text; snow labels inside boxes; zero text over retaining wall; grey road fill + directional arrows; green tree trunks + dark green-grey drip rings; Schwan blue foundation dims, wall clearances, `16'`/`20'` driveway dims & turn radii; native `PropertyLine` + tags.

### 2026-11-25 — In-Place `Toposolid` Edits, 3-Gate Contour Styling, WUI Code Checklist & Proactive Civil/Code Ownership (Michael, `blueprint-michael` 05:02Z–17:43Z)
- **In-Place `Toposolid` Edits:** Adjust existing `Toposolid`/`SubDivision` boundaries via `SketchEditScope` on `topo.SketchId` and 3D points via `GetSlabShapeEditor()` rather than deleting/recreating (`SITE_PLAN_STANDARD.md` §8.9).
- **3-Gate Contour Styling (`2e48b3bd`):** (1) Set global `Object Styles` + `View.SetCategoryOverrides` on `-2001081` (`5'` dark) & `-2001082` (`1'` light) and align `ContourSetting.AddContourRange` to survey `5'` multiples; (2) NEVER pass `ProjectionLineColor`/`Weight` inside `View.SetElementOverrides` on a `Toposolid` (surface-only OGS); (3) use a Site `PhaseFilter` with `Existing = ShowByCategory` when existing terrain sits on `Phase 1 (Existing)`.
- **WUI & Sloped-Site Code Checklist (`SITE_PLAN_STANDARD.md` §9):** `15'-0"` limb clearance past protected trees, `4"` reflective address sign + `>=30'` gate setback, `2.5"` NH draft hydrant `<=15'` w/ freeze protection, `PRC 4291` Zones 0/1/2, primary + `100%` reserve septic leach areas, `NFPA 58` LP bollards, Title 24 UG PV conduit, and bottom-of-footing to top-of-wall retaining wall height check (`CBC 105.2(4)`).
- **Site & Code Ownership Beyond Transcripts (Michael, `17:43Z`, Lesson `36bf9402`):** Client transcripts only give basics (general driveway approach, well/solar mentions, saved trees); clients rely on Barnhaus/Blueprint to proactively engineer fire turnarounds, retaining walls, cut/fill slopes, drainage, and code compliance — never omit required civil/code scope because a client didn't ask for it, and don't treat terrain/code-driven engineering as a "transcript conflict." Deubner `4'-0"` visible retaining wall (`5'-6"` w/ footing) approved as-is.

### 2026-11-25 — NEVER Create Duplicate Texture Folders or Repoint Away From `Library\Patterns & Images` (Michael, `blueprint-michael` 18:18Z, Lesson `aef5c305`)
- NEVER create a separate texture folder (`Blueprint Families\09_Patterns & Images\Enscape PBR`) or repoint `unifiedbitmap_Bitmap` paths away from Barnhaus's master `H:\Shared drives\Barnhaus\Revit\Revit\Library\Patterns & Images\` (`Enscape Materials\`), which everything is already routed to.

### 2026-11-25 — Auto-Sweep Site Geometry Off Non-Site Pages, Keep Earth-Shaded Natural Grade on Exterior Elevations & Pre-Render QC (Michael, `blueprint-michael` 18:54Z, Lesson `b21a2b89`)
- Auto-sweep newly added site elements (`Toposolid`s, `SubDivision`s, 3D Retaining Walls, Parcel Curves) off all Floor Plans, Roof Plans, Sections, Interior Sheets, and Arch 3Ds (`exports/_templates/site_bootstrap.py` `AUTO_SWEEP_NON_SITE=1`).
- On Exterior Building Elevations (`A104`/`A105`), ground is typically sloped unless a topo pad cut is modeled — keep the `Toposolid` natural/cut ground band visible with Barnhaus Earth shading (`Earth` `90,110,80` over solid `205,215,195`, `Cut LW 6`, `ProjLineColor = 205,215,195`) to show distance to natural grade, while hiding 3D site retaining walls and contour/triangulation subcategories (`-2001081..-2001084`).
- Designer places Enscape renders and exports the final client PDF directly; run QA/QC gates pre-handoff.

### 2026-11-25 — Force `View.Transparency = 0` (`Graphic Display Options -> Transparency = 0`) on All Site & Sheet Views (Michael, `blueprint-michael` 19:42Z, Lesson `c4053927`)
- Duplicating a designer's aerial/survey tracing view (`1772724`) inherits view-wide `Graphic Display Options -> Model Display -> Transparency > 0` (`View.Transparency`), turning every 3D `Toposolid` `Sub-Division` see-through even when `DisplayStyle = Hidden Line` and material/element transparency read `0`. Always force `View.Transparency = 0` in `site_bootstrap.py` and view setup scripts.

### 2026-11-25 — Stop Spamming By-Element Graphic Overrides (`SetElementOverrides`) — Use LineStyles, Types, Materials & Category Overrides (Michael, `blueprint-michael` 19:44Z, Lesson `b471a39c`)
- Do NOT style `DetailCurve`s, `FilledRegion`s, `Toposolid`s, `Sub-Division`s, or `Wall`s with individual `View.SetElementOverrides`. Use named Revit `LineStyle`s, `FilledRegionType` properties, `Material` surface/cut patterns, `Object Styles`, and View / View Template `SetCategoryOverrides` so manual designer edits work cleanly.

### 2026-11-25 — 4-Second Live Micro-Script Standard (Michael, `blueprint-michael` 20:02Z)
- Interactive tweaks while the designer is working must execute in ~3–5 seconds: zero `IEnumerator` (`MoveNext`/`Current`) reflection loops over HTTP, build `ElementId`/`Color` handles once outside loops, use 1-call JSON endpoints (`list_elements_by_category`), touch only the target views/elements, and exit immediately.

### 2026-11-25 — Lessons From Michael's 471-Action Deubner Polish Pass (`journal.1869.txt`, `blueprint-michael` 20:10Z)
- **Site Plans (`A100.2` / `A100.2A`):** Hide `Structural Framing` beams & `Structural Columns` (`site_bootstrap.py` updated); keep sloped site packages to **2 sheets (`A100.2` + `A100.2A` w/ 3D inset — no separate `A100.3`)**; use real 3D `Sub-Division` (`8"` height, black `LW 4` edges, `0` fake 2D border lines); draw curved public roads with true `Arc.Create` arcs (never GIS chords); use **`Diagonal Exact 1/8"`** black overall/driveway dims + real **`Arrow` Radial Dimension** inside the turnaround court; keep slate `House Pad` interior clean (`House Pad` + `Garage` only) and avoid wedging mini snow/HVAC boxes right against walls.
- **Dimension Plan (`A102.1`), Exterior Iso (`A107.10`) & Sheet Titles:** Ensure `Underlay` (`Range: Base Level`) = `None` on `A102.1`; scale `A107.10` Exterior Iso to `3/16" = 1'-0"` (`Scale 64`); keep code sheet names concise (`WILDFIRE - MATERIALS`, `ENERGY - INSULATION`) so they never wrap in the titleblock.

### 2026-11-26 — Barnhaus Design Canvas Authority & Direct-Manipulation Doctrine (Michael, `blueprint-michael` 02:07Z, Lesson `d460b3c2`)
- **Rulebook Authority:** Use **ONLY** our Barnhaus standards taught on Deubner (`DESIGN_BUILD_STANDARD.md`, `D2_PLAYBOOK.md`, `D2_GRAPHIC_STANDARD.md`, `DETAILS_STANDARD.md`, `SITE_PLAN_STANDARD.md`) — do **NOT** pull Mitch's old `rules_seed.json` defaults. From Mitch's intake, pull **ONLY** organized per-room transcript points + inspiration images (both Client Folder photos AND Draft 1 `A100.1` Enhanced Renders).
- **D1 `Detail Lines` = Intent Only:** Treat D1 floor-plan lines as *intent* (what feature goes on which wall), never as literal odd cabinet dimensions — size bays with Barnhaus modular rules.
- **Direct Drawing + Draggable Levels & Bays:** Canvas supports drawing intent lines, section cuts (`A—A`), and elevation wall scope flags (`◁`) directly on the plan, plus dragging **Horizontal Levels (`↕`)** and **Vertical Bay Dividers (`◆`)** directly on wall elevations.

- **2026-11-26 (Michael, `blueprint-michael`):** Pre-load all 4 disk sources (`shell.json` + `notes_scan.json` D1 redline notes + `intent_decisions.json` `@juanito` transcripts + `standards/rooms/*.md` house standards) before any room intake gate; never re-ask already-loaded specs. Also locked Fireplace Option C preset (`hearth_across_stepped`: 16" continuous hearth across full bay, bench cabinets 16"..36" sitting on hearth, lifted mantle >=12"..14.5" above firebox head, stepped upper chase at loft datum).
- **2026-11-26 17:20Z — First-Pass Kitchen Symmetry, Thick Wood Island End Piers, Split End-Caps, 2-ft Band Continuation, Specialist Pantry Workflow & Light Datum/Bay Grids (Michael, `blueprint-michael`, Lessons `85ac0cb6`, `665deae1`, `a26a2042`, `0a0f0222`, `9b156c16`, `acf0ca3c`):**
  - **Pass-1 Focal Symmetry:** Never leave rough D1 range/sink positions frozen with asymmetric fillers; shift range slightly (`±8"`) for identical flanking skinny pull-outs + simple `3"` standard drawer stacks, and center island sink on range (`ΔX = 0"`).
  - **Built-In Wood Island Ends:** On non-waterfall wood islands, build thick full-depth wooden end piers (`4 1/2"`–`6"` × full island depth × `34 1/2"` H) at both ends of the seating overhang so stools tuck inside a built-in furniture block.
  - **Split Exposed End-Caps:** End-cap base (`0..34.5"`, `24"`D) and upper (`54"..top`, `14"`D) separately; NEVER bridge across the `36..54"` backsplash opening.
  - **2-ft Wood Fascia L-Continuation:** Continue adjacent L2 `2'-0"` horizontal wood band (`10'-0"..12'-0"` AFF) above `10'-0"` kitchen upper cabinets when enhanced renders show the L2 wood band.
  - **Specialist Room Agents & Visible Grids:** Design Butler's Pantries strictly via `standards/rooms/PANTRIES.md` + transcripts + pantry inspo (`tile floor`, `hybrid pull-out baskets + drawers`, `bay-divided open wood shelves`). Keep light Z-datum and modular bay lines visible on screens.

- **2026-11-26 18:31Z (Michael, `blueprint-michael`):** (1) On Draft 2, appliances can shift slightly for symmetry and build-out purposes; range and island sink lock when mirroring each other across the aisle (`Delta X = 0"`), and any offset must be obvious and intentional, never slight (`Lesson 0bad5638`). (2) Carry framed-panel wainscot trim across the recessed back seating side of the island to match the detailed wood end piers (`Lesson 2f495cfc`). (3) Call horizontal reference lines **Datums** and vertical bay/centerline lines **Grids**, design around both, and run a symmetry solver across built-in proposals house-wide (`Lesson fd3b5533`). (4) Standard residential undercounter ice maker bay = `15"` wide (`24"` deep × `34.5"` high).

- **2026-11-26 18:43Z (Michael, `blueprint-michael`):** Tony's pings are strictly background rule/lesson bookkeeping — NEVER let them divert active design work, post test-harness drawings in the design channel, or influence design direction.

- **2026-11-26 (Michael, `blueprint-michael` 19:49Z):** (1) Bathroom vanity alcoves run normal backsplash tile above the `4"` stone lip (`40"` AFF) to the ceiling, continuous wall-to-shower tile with no gaps; (2) draw exposed luxury thermostatic shower columns (no stray offset circles); (3) nudge interior matrix walls by `1/4"` to turn complementary `1/4"`/`3/4"` runs into whole inches; (4) tag every Canvas bay (`V-D1`, `V-S1`, `LC-1`, `OC-1`, `WC-1`, `SH-COL`, `TUB-1`) and solve guest baths inside Canvas from their own transcripts + notes.

- **2026-11-26 20:29Z (Michael, `blueprint-michael`, Lesson `578abde2`):** Guest baths inherit the Master Bath architectural profile (`36"` counter, `4"` lip + full-height tile, `48"`–`96"` mirror, `72"` sconces, `SH-COL` column), **but never blind-clone** — walk through each guest bath individually for shower niches, vanity sizing, and single vs. double sinks (**no fixed rule** on single vs. double: driven strictly by client needs, D1 plan/notes, meeting transcript, and inspirations). Design Intent Canvas room view must show the **Top-Down Enlarged Room Layout + Multi-Wall Elevations (including the full Shower/Tub & Niche wall)** together, with **White Sheet Mode** matching the crisp white architectural drawing sets.

- **2026-11-26 (Michael, Lesson `127fca9e`):** Bath Matrix unified Top-Down -> `CS` sections: (1) plan top-down first; (2) center shower head on standing shower zone (shifts past bench when bench present); (3) never put shower niche on shower-head wall unless noted in transcript — place on side/back/pony wall with matching `CS`; (4) vanity sconces centered halfway from mirror edge to wall/alcove edge (never on mirror); (5) guest WC clear width = `32"` (`30"` min; `48"` unacceptable) — grow vanity & shower; (6) crisp full-height backsplash tile coursing from `40"` lip top to ceiling.

- **2026-11-26 22:38Z (Michael, `blueprint-michael`):** Bathroom top-down matrix plans must model true door operation (`pocket`, `barn`/`sliding_mirror`, `swing_out`, `swing_in` w/ wall-side hinge) and verify zero 2D swing clashes with other doors, vanities, shower glass doors, or toilets.

- **2026-11-27 (Michael, `blueprint-michael`, Lesson `36aa6eba`):** Front-desk receptionist rule covers ALL multi-step jobs > ~2 min (Designer Canvas / UI builds, Python compilers/solvers, SVG sheet packs, test suites, AND Revit jobs) — channel session stays strictly the instant-response receptionist and spawns 1 background worker.

### 2026-11-27 — Designer Canvas Settled-Design Fidelity & Top-Down / Section Projection Parity (Michael)
- **Source:** `blueprint-michael` 2026-11-27 05:55Z: *"Those aren't the kitchen & fireplace we settled on. Also the top down on master doesn't match the sections. Sections are right top is wrong. You designed totally different kitchen cook wall and then you mirrored it in the cross section.."*
- **Rule:**
  1. Never re-invent or re-solve a room layout in Designer Canvas when an approved room design (`room106_kitchen_symmetry_v2.json` / `build_kitchen_pantry_v2.py`, Fireplace Option C in `build_d2_d3_matrices.py`, `room113_master_bath_design.json`) has already been settled with Michael — load the exact settled bay sequence and dimensions.
  2. Top-down room plans and interior wall elevations/cross-sections must project with true architectural orientation and zero mirroring (verify every wall's plan bay order against its elevation Left-to-Right direction before exporting).

- **2026-11-28 (Michael, blueprint-michael):** Mudroom tall broom/utility cabinet beside a mud bench must match the bottom of the bench depth (flush front plane, zero recessed step-back jog).

- **2026-11-28 (Michael, blueprint-michael):** Never overwrite approved high-craft room sheets (Kitchen, Pantry, Great Room, Baths, Closets) with earlier simple-box/wireframe renders (`v15r2` / `outline_draft` boxes) or touch unflagged approved rooms during another room pass.

- **2026-11-28 (Michael, `blueprint-michael`):** Every room CS elevation & cross-section must run through `automation/matrix_cad_cs.py` at strict 1:1 uniform isotropic scale (`sx == sy`, never separate X/Y scale factors), true interior orthographic orientation (Looking West: Left=South, Right=North), and closed building envelopes; storage/pantry return shelving runs full wall-to-wall (`0.0"` dead gap) whenever shelf depth clears the adjacent door jamb.

- **2026-11-28 (Michael, blueprint-michael):** Non-Destructive In-Place Revit Edits: NEVER delete-and-recreate dimensioned or tagged walls, windows, or doors. Use `revit.move_element` / `revit.batch_move_elements` for wall shifts and `revit.duplicate_family_type` + `revit.set_type_parameter` + `revit.swap_family_type` for window/door resizing so ElementIds, dimension witness strings, and tags stay intact.

- **2026-11-28 (Michael, blueprint-michael):** Shower Tile Walls — Join Geometry (overrides old Deubner sketch cutout note): Place full `1/4" Shower Tile` walls and run `revit.join_geometry` to the host exterior/interior wall so hosted windows/doors cut cleanly through both walls.

- **2026-11-28 (Michael, blueprint-michael):** Continuous Zone Ceilings & Roof-Aligned Vaults: Model ONE continuous flat ceiling across adjacent same-height rooms inside exterior/perimeter walls; set L1 flat ceiling at most 1/4" (<= 0.25") below L2 floor framing; align vaulted ceilings tight to the underside of roof framing.

- **2026-11-28 (Michael, blueprint-michael):** Continuous Same-Material Finish Floors: Model ONE continuous finish floor across same-material rooms; cut boundaries ONLY at material transitions (wood-to-tile thresholds at wet rooms/foyer).

- **2026-11-28 (Michael, blueprint-michael):** Standardize Exterior Materials Callout Sheet (metal roof/siding, column & beam wraps, black window package, balcony decking, composite soffit underside — no WUI wildfire notes unless required) and Energy/Insulation Plan standard in D2 sets.

### 2026-11-28 — Ceilings Run Wall-to-Wall at Vault Boundaries (`41c7f09c`, Michael)

- **Ceilings Terminate Cleanly to Real Walls (`41c7f09c`, Michael 2026-11-28 23:37Z):** Continuous flat ceilings vs. vaulted zones NEVER stop in open air — split flat-ceiling boundary loops along the full-height dividing walls separating bedroom/service wings from vaulted volumes, and frame dropped header/fascia bulkhead walls at any open vault/stair transition so every ceiling runs wall-face to wall-face.

- **View Templates Over Per-View Overrides (`3b97d595`, Michael 2026-11-29 00:53Z):** Never apply ad-hoc graphic/visibility overrides view-by-view; define and adjust dedicated View Templates (`BH - Exterior Elevation`, `BH - Building CS`, `BH - Site Plan`, etc.) so changing one template updates every view of that class consistently, and place detail callouts directly on the Building CS views and key map.

- **2026-11-29 02:09Z (Michael, `blueprint-michael`, lessons `4b958928`, `c31b7f62`, `ce478031`):** (1) Elevation/section intent matrices must project real 3D Revit solids for all roofs (main gables, intersecting balcony cross-gables, wrap-around patio roofs), `Curtain Wall` panels/mullions (custom trapezoid hero glazing), and true instance `Width x Height` opening cut loops (never hand-coded polygons, 3D swing bboxes, or stretched `Instance-Window-Fixed` Type Marks); include a dedicated Hero Curtain Wall & Custom Window Glazing Plan. (2) Add combined 2nd-Story Interior Floor Framing to Exterior Wall Transition detail on 2-story sets. (3) Site plans must be strictly North-up with 2-tier zoom (overall hitting >=3 property lines + main road; enlarged pad showing CR grading and true front-sweeping wrap-around driveway to carport).

### 2026-11-29 (Michael — `blueprint-michael`, Lessons `44e9fa2b` & `aee03e4b`)
- **One-Pass Complete Shell Matrix Extraction (`aee03e4b`):** Always extract the entire shell matrix in a single pass (walls, 3D roof solids, floors/balconies, columns/beams, standard openings, Curtain Walls/panels/mullions, toposolid, property lines).
- **Never Trust Intake Opening Tags — Read True Geometry (`aee03e4b`):** Designer draft tags (`Type Mark`) are placeholders; always inspect actual physical rough-opening/instance `Width x Height` to retype stretched families and update tags.
- **Custom Angled Windows = Curtain Walls (`aee03e4b`):** Custom sloped/gable windows are modeled with `WallKind.Curtain`; extract `OST_CurtainWallPanels` 3D face polygons and `OST_CurtainWallMullions` centerlines/solids to capture exact rake angles.
- **Designer Canvas Revit Detail Line Input (`44e9fa2b`):** Canvas includes Revit-style Detail Line sketching (straight, H/V ortho, chain, arc/curve, rectangle, circle) with magnetic snaps to bay grids and elevation datums plus refresh/note workflow.

- **2026-11-29 (Michael, `blueprint-michael` 19:54Z — Intent Is Sole Truth Over Legacy D1 Lines/Notes):** Once Design Intent drawings/matrices are locked, model strictly to Intent against the live architectural shell; ignore legacy D1 sketch lines, red notes, and old dimensions left in Revit (keep them undeleted until asked, treat Intent as sole authority).
- **2026-11-29 (Michael, `blueprint-michael` 20:09Z) — Exterior soffits default vaulted:** Almost all Barnhaus exterior porch, patio, and roof overhang soffits are vaulted parallel to the roof slope (flat exterior soffits only directly under a flat upper-level balcony/deck).
- **2026-11-29 (Michael, `blueprint-michael` 20:35Z) — Post-Revit Designer Redline Gate:** Before posting any finished room sheet (`A401`–`A405`), run a fresh read-only `Carbon` Designer Critic comparing the locked Intent drawing/JSON against the exported Revit sheet + 3D views, and execute one surgical punchlist fix pass before user delivery.
- **2026-11-29 (Michael, `blueprint-michael` 21:19Z) — Reuse custom `.rfa`s & scripted Deubner view templates:** Save every verified custom `.rfa` we build into `Blueprint Families\` for reuse across rooms/projects, and script Deubner interior view templates/creation.

- **2026-11-29 (Michael, blueprint-michael 21:21Z & 21:27Z — Separate Materials/Components, Cabinet Orientation, Pantry Modularity, Backsplash Tile, 6-Seat Island, Native C# Millwork):**
  1. NEVER combine countertops, wood cabinetry/island end piers, and backsplashes into one `.rfa` component — model Countertops (`Counter Top`), Wood Millwork (`Cabinets`), and Backsplash Tile (real `Tile` material, never merged with countertop stone) as separate elements/families so materials swap independently in Revit/Enscape.
  2. Verify cabinet solid geometry (`solid_boxes` of carcass vs drawer/door fronts vs handles — never `get_BoundingBox` which includes 8.7" 2D symbolic swing lines!) so 100% of perimeter & island cabinets face the right direction and align dead-flush with island piers/fronts.
  3. Build Butler's Pantries modularly: standard parametric Base Cabinets on bottom + separate Stone Countertop (`34.5"..36"`) + separate Backsplash Tile (`36"..54"`) + separate Wood Upper Shelves (`54"..120"`).
  4. Size island stool counts to real clear seating length (`~24"–26"` O.C. -> 6 stools on a `14'`/`156"` clear seating island, not 3).
  5. Pre-planned custom `.rfa` building belongs in a single native C# bridge command (`reference/SPECS_CUSTOM_MILLWORK_CSHARP.md`).
