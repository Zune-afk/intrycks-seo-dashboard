from datetime import datetime

import pandas as pd
import streamlit as st

import core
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


def biz_label(b):
    return f"{b.get('name')}, {b.get('address')}" if b.get("address") else (b.get("name") or "Unnamed business")


# 1. Business -------------------------------------------------------------------
with ui.card("lg-business"):
    ui.card_title("1. Business", "Pick a saved business, or find one on Google Maps. Saved businesses are reused for free.")
    saved = {biz_label(b): b for b in lg.list_businesses()}
    if st.session_state.get("lg_pick_new") in saved:
        st.session_state.lg_biz = st.session_state.pop("lg_pick_new")
    chosen_label = st.selectbox("Business", list(saved), index=None, key="lg_biz", persist_state="session",
                                placeholder="Pick a saved business" if saved else "No saved businesses yet",
                                label_visibility="collapsed")
    business = saved.get(chosen_label)
    if business:
        bits = [business.get("category") or "Business"]
        if business.get("rating"):
            bits.append(f"{business['rating']:.1f} stars from {core.fmt_int(business.get('reviews'))} reviews")
        if business.get("address"):
            bits.append(business["address"])
        if business.get("source") == "Google Maps link":
            bits = [f"Added from its Google Maps link, pin at {business['lat']}, {business['lng']}"]
        ui.hint(". ".join(bits) + ". " + ("Matched in results by its Google listing id." if business.get("cid")
                                          else "No Google listing id, so it's matched by website or exact name."))
    with st.expander("Add a business", expanded=not saved):
        by_link, by_name = st.tabs(["Paste its Google Maps link (free)", "Search by name"])
        with by_link:
            ui.hint("Open the business in Google Maps on a computer, click its name so its panel opens, and copy the "
                    "address from the browser bar. Share links (maps.app.goo.gl) work too. The link holds the "
                    "listing's exact Google id and pin position, so there's no search and no cost.")
            with st.form("lg_link", border=False, enter_to_submit=True):
                with st.container(horizontal=True, vertical_alignment="bottom"):
                    st.text_input("Google Maps link", key="lg_link_url", placeholder="Paste the Google Maps link",
                                  label_visibility="collapsed")
                    read = st.form_submit_button("Read link", icon=":material/link:", width="content")
            if read:
                st.session_state.pop("lg_link_name", None)
                biz, problem = lg.business_from_link(st.session_state.get("lg_link_url"))
                st.session_state.lg_link_result = biz
                st.session_state.lg_link_problem = problem
            if st.session_state.get("lg_link_problem"):
                st.warning(st.session_state.lg_link_problem, icon=":material/link_off:")
            found = st.session_state.get("lg_link_result")
            if found:
                st.text_input("Business name, as it shows on Google", key="lg_link_name", value=found["name"],
                              help="Used for display and as a last-resort match. The listing id does the real matching.")
                ui.hint(f"Pin at {found['lat']}, {found['lng']}. Google listing id {found['cid']}.")
                if st.button("Use this business", type="primary", key="lg_use_link", icon=":material/check:"):
                    biz = {**found, "name": (st.session_state.get("lg_link_name") or found["name"]).strip()}
                    lg.save_business(biz)
                    st.session_state.lg_pick_new = biz_label(biz)
                    for k in ("lg_link_result", "lg_link_problem", "lg_link_url", "lg_link_name"):
                        st.session_state.pop(k, None)
                    st.rerun()
        with by_name:
            with st.form("lg_find", border=False, enter_to_submit=True):
                with st.container(horizontal=True, vertical_alignment="bottom"):
                    st.text_input("Business name", key="lg_find_name", placeholder="Business name, like Client Dental")
                    st.text_input("City and state", key="lg_find_area", placeholder="City and state, like Columbus MN")
                    find = st.form_submit_button("Find", icon=":material/search:", width="content")
            ui.hint(f"One Google Maps search, about ${lg.LOOKUP_PRICE:.3f} on Live (free in Sandbox). It can take up to a "
                    "minute. If DataForSEO has a temporary problem it retries once; failed searches aren't charged.")
            if find:
                name = (st.session_state.get("lg_find_name") or "").strip()
                if not name:
                    st.session_state.lg_find_error = "Type the business name first."
                else:
                    try:
                        with st.spinner("Searching Google Maps. This can take up to a minute..."):
                            st.session_state.lg_candidates, _ = lg.lookup_business(
                                name, (st.session_state.get("lg_find_area") or "").strip(), m)
                        st.session_state.pop("lg_find_error", None)
                    except core.DataForSEOError as err:
                        st.session_state.lg_find_error = str(err)
            if st.session_state.get("lg_find_error"):
                st.error(st.session_state.lg_find_error)
            cands = st.session_state.get("lg_candidates") or []
            if cands:
                labels = {f"{c['name']}, {c.get('address') or 'no address'}"
                          + (f" ({c['rating']:.1f} stars, {core.fmt_int(c.get('reviews'))} reviews)" if c.get("rating") else ""): c
                          for c in cands}
                pick = st.radio("Which listing is the business?", list(labels), key="lg_cand_pick")
                if st.button("Use this business", type="primary", key="lg_use", icon=":material/check:"):
                    lg.save_business(labels[pick])
                    st.session_state.lg_pick_new = biz_label(labels[pick])
                    st.session_state.pop("lg_candidates", None)
                    st.rerun()
            elif find and not st.session_state.get("lg_find_error"):
                st.info("No listings found. Try the name exactly as it shows on Google, plus the city and state, "
                        "or paste the Google Maps link instead.")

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
    est = lg.estimate(size, len(keywords), st.session_state.lg_queue)
    radius = (size - 1) / 2 * float(st.session_state.lg_spacing)
    settings = {"size": size, "spacing": float(st.session_state.lg_spacing), "unit": st.session_state.lg_unit,
                "zoom": int(st.session_state.lg_zoom), "device": st.session_state.lg_device,
                "queue": st.session_state.lg_queue}

    # Same scan already done today? Reopen it for free instead of paying again.
    repeat = None
    if business and keywords and core.is_live():
        for r in core.list_saved():
            ex = r.get("extra") or {}
            if (r.get("module") == "localgrid" and r.get("status") == "finished"
                    and lg.business_key(ex.get("business") or {}) == lg.business_key(business)
                    and ex.get("keywords") == keywords and ex.get("settings") == settings
                    and (r.get("created") or "")[:10] == datetime.now().date().isoformat()):
                repeat = r
                break

    n_points = size * size * max(len(keywords), 1)
    cost_text = (f"{n_points} map searches ({size}x{size} grid x {max(len(keywords), 1)} keyword"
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
                   disabled=running or not business or not keywords or not again)

    if business:
        with st.expander("Preview the grid on the map (free)"):
            preview = {"key": "preview", "scan_id": "preview", "results": {},
                       "extra": {"business": business, "keywords": ["preview"], "settings": settings,
                                 "spacing_km": lg.to_km(settings["spacing"], settings["unit"]),
                                 "points": lg.grid_points(business["lat"], business["lng"], size,
                                                          lg.to_km(settings["spacing"], settings["unit"]))}}
            lg_report.show_map(preview, 0, height=380, card=False)

if go:
    try:
        with st.spinner("Sending the scan to DataForSEO..." if core.is_live() else "Running the sandbox scan..."):
            record = lg.start_scan(business, keywords, settings, m)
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
    with ui.card("lg-scans"):
        st.caption("Tick a row to open that scan. Opening a scan is free.")
        event = st.dataframe(table, hide_index=True, width="stretch", key="lg-scans-table", on_select="rerun",
                             selection_mode="single-row", height=min(42 + 35 * len(table), 320),
                             column_config={"SoLV": st.column_config.NumberColumn("SoLV", format="%d%%"),
                                            "Cost": st.column_config.NumberColumn(format="$%.4f")})
    rows = event.selection.rows if event and event.selection else []
    if rows and scans[rows[0]].get("key") != (st.session_state.get("record_lg") or {}).get("key"):
        st.session_state.record_lg = scans[rows[0]]
        st.rerun()
