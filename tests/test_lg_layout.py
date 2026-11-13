"""Local rank grid: moving points and leaving them out on the map, then scanning that layout. Sandbox against the
simulated DataForSEO, so no credit is used. The map itself runs in the browser; here its edits are handed to the
same callback the map uses (lg_editor.edited), and the right answers are worked out by hand.
"""
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
sys.path.insert(0, str(ROOT))
import lg_editor
import lg_report
import localgrid as lg
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


# ---- The layout rules
biz = {"name": "Client Dental", "cid": "1", "lat": 44.9483, "lng": -93.348}
settings = {"size": 3, "spacing": 1.0, "unit": "mi", "zoom": 13, "device": "desktop", "queue": "Standard"}
grid = lg.default_layout(biz, settings)
same("the square grid: 3 x 3 points, row by row", [(p["row"], p["col"]) for p in grid],
     [(r, c) for r in range(3) for c in range(3)])
same("its middle point is the business", (grid[4]["lat"], grid[4]["lng"]), (44.9483, -93.348))
no_centre = lg.leave_out_centre(grid)
same("leaving out the centre leaves the other 8", [(p["row"], p["col"]) for p in lg.active_points(no_centre)],
     [(0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)])
same("and clicking it again brings it back", len(lg.active_points(lg.leave_out_centre(no_centre))), 9)
same("the plain grid has no note", lg.layout_text(grid), "")
same("one left out", lg.layout_text(no_centre), "8 points: 1 left out")
near("8 points x 2 keywords x $0.0006 on the Standard queue", lg.estimate_points(8, 2, "Standard"), 0.0096, 1e-12)
near("the square grid costs as before: 9 x 2 x $0.0006", lg.estimate(3, 2, "Standard"), 0.0108, 1e-12)

# An edit from the map: the top-left point dragged about 100 m north
sent = [dict(p) for p in no_centre]
sent[0] = {**sent[0], "lat": sent[0]["lat"] + 0.0009, "moved": True}
edited = lg.apply_edit(no_centre, sent, biz)
same("a dragged point keeps its row and column, and is marked as moved",
     (edited[0]["row"], edited[0]["col"], edited[0]["lat"], edited[0].get("moved")),
     (0, 0, round(grid[0]["lat"] + 0.0009, 7), True))
same("the rest are as they were", [p for p in edited[1:]], no_centre[1:])
same("the note counts both", lg.layout_text(edited), "8 points: 1 moved, 1 left out")
far = [dict(p) for p in no_centre]
far[0] = {**far[0], "lat": biz["lat"] + 1.0}  # about 111 km north: a slip of the mouse
same("a point dragged more than 50 km away is refused", lg.apply_edit(no_centre, far, biz), None)
same("an edit for another grid is refused", lg.apply_edit(no_centre, sent[:5], biz), None)
same("so is a point that isn't on this grid", lg.apply_edit(no_centre, [{**sent[0], "row": 7}] + sent[1:], biz), None)

# A finished scan of that layout: the grid view leaves a gap where the centre was, and the report says so
record = {"scan_id": "s1", "results": {lg.tag_for("s1", 0, p["row"], p["col"]): {"rank": 2, "items": []}
                                       for p in lg.active_points(edited)},
          "extra": {"business": biz, "keywords": ["dentist"], "settings": settings,
                    "points": lg.active_points(edited)}}
grid_view = lg_report.grid_html(record, 0)
same("8 cells and one gap, in their places", (grid_view.count('class="lg-cell"') + grid_view.count('class="lg-cell lg-home"'),
                                              grid_view.count("lg-gap")), (8, 1))
same("the gap is the centre (the fifth spot)", re.findall(r'class="lg-cell( lg-gap| lg-home)?"', grid_view)[4], " lg-gap")
same("the scan says how it was searched", lg.scan_layout_text(record),
     "Searched from 8 of the 3x3 grid's 9 points, as adjusted on the map: 1 moved, 1 left out.")
same("SoLV and the rest count only the points searched", lg.metrics(record, 0)["points"], 8)
print("Layout rules: OK")

# ---- On the page: leave out the centre of the sample 5 x 5 grid, then scan
at = AppTest.from_file(APP, default_timeout=180)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/local_grid.py"); at.run(); ok(at, "page")
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run()
at.button(key="lg_use").click().run()
at.text_area(key="lg_keywords").input("dentist near me").run(); ok(at, "keyword")
same("the layout starts as the 5 x 5 grid", len(at.session_state["lg_layout"]["points"]), 25)
at.button(key="lg_centre").click().run(); ok(at, "centre out")
estimate = [m.value for m in at.markdown if "map searches" in m.value][0]
has("24 searches at $0.0006 each", estimate, "24 map searches (24 points of a 5x5 grid x 1 keyword), 2 mi radius. "
                                             "Free in Sandbox. On Live it would cost about $0.0144.")
has("the editor says what changed", " ".join(c.value for c in at.caption), "24 points: 1 left out")

# The map sends a drag: the top-left point moved about 100 m east, through the map's own check (lg_editor.take)
layout_now = at.session_state["lg_layout"]
points = layout_now["points"]
moved = [dict(p) for p in points]
moved[0] = {**moved[0], "lng": moved[0]["lng"] + 0.0013, "moved": True}
saved = {**layout_now, "points": [dict(p) for p in points]}
same("a drag for another grid is ignored", lg_editor.take(saved, {"key": "another grid", "points": moved}), False)
same("the drag is kept", (lg_editor.take(saved, {"key": layout_now["key"], "points": moved}),
                          saved["points"][0]["lng"], saved["points"][0].get("moved")),
     (True, round(points[0]["lng"] + 0.0013, 7), True))
at.session_state["lg_layout"] = saved  # what the callback leaves in the page's session state
at.run(); ok(at, "after the drag")
sent_before = len([c for c in harness.CALLS if "google/maps" in c[0]])
at.button(key="lg_go").click().run(); ok(at, "scan")
rec = at.session_state["record_lg"]
same("24 points searched, the centre left out",
     (len(rec["extra"]["points"]), len([c for c in harness.CALLS if "google/maps" in c[0]]) - sent_before,
      (2, 2) in [(p["row"], p["col"]) for p in rec["extra"]["points"]]), (24, 24, False))
same("the dragged point was searched where it was put", rec["extra"]["points"][0]["lng"], round(points[0]["lng"] + 0.0013, 7))
has("the report says how it was searched", " ".join(c.value for c in at.caption),
    "Searched from 24 of the 5x5 grid's 25 points, as adjusted on the map: 1 moved, 1 left out.")
at.button(key="lg_layout_reset").click().run(); ok(at, "reset")
same("back to the square grid", lg.layout_text(at.session_state["lg_layout"]["points"]), "")
print("Layout on the page: OK")
