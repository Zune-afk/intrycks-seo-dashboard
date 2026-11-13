from datetime import datetime

import pandas as pd
import streamlit as st

import business_picker
import core
import lg_editor
import lg_report
import localgrid as lg
import ui

m = core.market()
st.session_state.setdefault("lg_size", 5)
st.session_state.setdefault("lg_unit", lg.default_unit(m["country"]))
st.session_state.setdefault("lg_spacing", 1.0 if st.session_state.lg_unit == "mi" else 1.5)
st.session_state.setdefault("lg_zoom", 13)
st.session_state.setdefault("lg_device", "desktop")
st.session_state.setdefault("lg_queue", "Standard")

ui.page_header("Local rank grid", section="Local",
               subtitle="See where a business ranks in Google Maps across a grid of points around it, like Local Falcon.")

record = st.session_state.get("record_lg")
running = bool(record and record.get("status") == "running")


# 1. Business -------------------------------------------------------------------
business = business_picker.pick("lg", m, "1. Business",
                                "Pick a saved business, or find one on Google Maps. Saved businesses are reused for free.")


# 2. Scan settings ---------------------------------------------------------------
with st.container(key="hero-lg"):
    ui.card_title("2. Scan", "One Google Maps search runs at every point of the grid, for each keyword.")
    st.text_area("Keywords", key="lg_keywords", persist_state="session", height=80,
                 placeholder="One per line, up to 5. Like: dentist near me", label_visibility="collapsed")
    c1, c2, c3 = st.columns([1.4, 1.2, 1], vertical_alignment="bottom")
    c1.segmented_control("Grid size", lg.GRID_SIZES, key="lg_size", required=True, persist_state="session",
                         format_func=lambda n: f"{n}x{n}")
    with c2:
        s1, s2 = st.columns([1.3, 1], vertical_alignment="bottom")
        s1.number_input("Distance between points", min_value=0.1, max_value=10.0, step=0.1, format="%.1f",
                        key="lg_spacing", persist_state="session")
        s2.segmented_control("Unit", ["mi", "km"], key="lg_unit", required=True, persist_state="session",
                             label_visibility="hidden")
    c3.selectbox("Map zoom", list(lg.ZOOMS), format_func=lambda z: lg.ZOOMS[z], key="lg_zoom", persist_state="session",
                 help="How much of the map Google shows around each point. Results stay inside that area. 13z suits most towns.")
    d1, d2 = st.columns([1.4, 2.2], vertical_alignment="bottom")
    d1.segmented_control("Device", ["desktop", "mobile"], key="lg_device", required=True, persist_state="session",
                         format_func=str.capitalize)
    d2.segmented_control("Queue", list(lg.QUEUES), key="lg_queue", required=True, persist_state="session",
                         help="Standard is cheapest. Priority returns results faster for twice the price.")

    keywords = []
    for line in (st.session_state.get("lg_keywords") or "").replace(",", "\n").splitlines():
        kw = " ".join(line.split())
        if kw and kw.lower() not in [x.lower() for x in keywords]:
            keywords.append(kw)
    too_many = len(keywords) > 5
    keywords = keywords[:5]
    size = int(st.session_state.lg_size)
    radius = (size - 1) / 2 * float(st.session_state.lg_spacing)
    settings = {"size": size, "spacing": float(st.session_state.lg_spacing), "unit": st.session_state.lg_unit,
                "zoom": int(st.session_state.lg_zoom), "device": st.session_state.lg_device,
                "queue": st.session_state.lg_queue}
    # The grid's points, as moved or left out on the map below (the square grid until then)
    layout = lg_editor.layout(business, settings) if business else []
    points = lg.active_points(layout) if business else None
    n_grid = len(points) if business else size * size
    est = lg.estimate_points(n_grid, len(keywords), st.session_state.lg_queue)

    # Same scan already done today? Reopen it for free instead of paying again.
    repeat = None
    if business and keywords and core.is_live():
        for r in core.list_saved():
            ex = r.get("extra") or {}
            if (r.get("module") == "localgrid" and r.get("status") == "finished"
                    and lg.business_key(ex.get("business") or {}) == lg.business_key(business)
                    and ex.get("keywords") == keywords and ex.get("settings") == settings
                    and [(q["row"], q["col"], q["lat"], q["lng"]) for q in ex.get("points") or []]
                    == [(q["row"], q["col"], q["lat"], q["lng"]) for q in points or []]
                    and (r.get("created") or "")[:10] == datetime.now().date().isoformat()):
                repeat = r
                break

    n_points = n_grid * max(len(keywords), 1)
    shape = (f"{size}x{size} grid" if n_grid == size * size and not lg.layout_counts(layout)[0]
             else f"{n_grid} points of a {size}x{size} grid")
    cost_text = (f"{n_points} map searches ({shape} x {max(len(keywords), 1)} keyword"
                 f"{'s' if len(keywords) > 1 else ''}), {radius:g} {settings['unit']} radius. ")
    cost_text += (f"Estimated cost: about ${est:.4f} on the {settings['queue']} queue."
                  if core.is_live() else f"Free in Sandbox. On Live it would cost about ${est:.4f}.")
    st.markdown(f"<div class='estimate'>{cost_text}</div>", unsafe_allow_html=True)
    if too_many:
        st.caption("Only the first 5 keywords are used.")
    again = True
    if repeat:
        st.info("You already ran this exact scan today. Open it below under Your scans for free, or tick the box to "
                "scan again.", icon=":material/bookmark:")
        again = st.checkbox("Scan again anyway", key="lg_again")
    go = st.button("Run grid scan", type="primary", key="lg_go", icon=":material/grid_on:",
                   disabled=running or not business or not keywords or not again or not n_grid)

    if business:
        # A fixed label: a new label would make a new expander, and the map would be drawn again after every edit
        with st.expander("Preview and adjust the grid on the map (free)"):
            lg_editor.show(business, settings, layout)

if go:
    try:
        with st.spinner("Sending the scan to DataForSEO..." if core.is_live() else "Running the sandbox scan..."):
            record = lg.start_scan(business, keywords, settings, m, points=points)
        st.session_state.record_lg = record
        if record["status"] == "failed":
            st.session_state.error_lg = "DataForSEO didn't accept the scan. " + "; ".join(record["errors"][:3])
        else:
            st.session_state.pop("error_lg", None)
            core.queue_toast("Scan sent. Results arrive over the next few minutes." if record["status"] == "running"
                             else "Sandbox scan finished.", ":material/grid_on:")
        st.rerun()
    except core.DataForSEOError as err:
        st.session_state.error_lg = str(err)

ui.show_error("lg")


# 3. Progress and results -----------------------------------------------------------
@st.fragment(run_every=6)
def scan_progress():
    rec = st.session_state.get("record_lg")
    if not rec or rec.get("status") != "running":
        return
    try:
        lg.poll(rec)
    except core.DataForSEOError as err:
        st.warning(f"Couldn't check the scan. {err}")
        return
    done, total = len(rec["results"]), len(rec["tasks"])
    with ui.card("lg-progress"):
        ui.card_title(f"Scanning {rec['extra']['business']['name']}",
                      "Results are collected for free as they arrive. You can use other pages meanwhile; "
                      "the scan keeps going and you can reopen it under Your scans.")
        st.progress(done / total if total else 0.0, text=f"{done} of {total} points back")
        st.markdown(lg_report.grid_html(rec, 0, cell=36), unsafe_allow_html=True)
    if rec["status"] == "finished":
        st.session_state.record_lg = rec
        core.queue_toast("Grid scan finished.", ":material/task_alt:")
        st.rerun()


if running:
    scan_progress()
elif record and record.get("status") == "finished":
    ui.status_line(record, "sandbox" if record.get("mode") == "sandbox" else "live", extra_text=record.get("label", ""))
    with ui.card("lg-results"):
        lg_report.render_scan(record, "lg")
elif not record:
    ui.empty_state(
        icon="grid_on", title="Map-pack rankings across your client's area",
        text="Pick the business, add a keyword, choose the grid and press Run grid scan. Each dot shows the business's "
             "Google Maps position when someone searches from that spot.",
        steps=[("Exact matching", "The business is matched by its Google listing id, not just its name."),
               ("Local Falcon metrics", "SoLV, ATRP and ARP, plus every competitor's share of the map."),
               ("Low cost", "A 5x5 grid costs about 1.5 cents on the Standard queue. Results are saved for free.")])

# Your scans ----------------------------------------------------------------------
scans = [r for r in core.list_saved() if r.get("module") == "localgrid"]
if scans:
    st.markdown("")
    st.subheader("Your scans", anchor=False)
    table = pd.DataFrame([{
        "Date": core.format_date(r.get("created")), "Business": (r.get("extra") or {}).get("business", {}).get("name"),
        "Keywords": ", ".join((r.get("extra") or {}).get("keywords") or []),
        "Grid": f"{(r.get('extra') or {}).get('settings', {}).get('size')}x{(r.get('extra') or {}).get('settings', {}).get('size')}",
        "Status": "Finished" if r.get("status") == "finished" else "Collecting results",
        "SoLV": (lambda mm: None if mm["solv"] is None else round(mm["solv"]))(lg.metrics(r, 0)),
        "Cost": float(r.get("cost") or 0)} for r in scans])
    table = ui.without_costs(table)
    with ui.card("lg-scans"):
        st.caption("Tick a row to open that scan. Opening a scan is free.")
        event = st.dataframe(table, hide_index=True, width="stretch", key="lg-scans-table", on_select="rerun",
                             selection_mode="single-row", height=ui.table_height(len(table), 320),
                             column_config={"SoLV": st.column_config.NumberColumn("SoLV", format="%d%%"),
                                            "Cost": st.column_config.NumberColumn(format="$%.4f")})
    rows = event.selection.rows if event and event.selection else []
    if rows and scans[rows[0]].get("key") != (st.session_state.get("record_lg") or {}).get("key"):
        st.session_state.record_lg = scans[rows[0]]
        st.rerun()
