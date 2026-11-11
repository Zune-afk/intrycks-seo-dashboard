import pandas as pd
import streamlit as st

import business_picker
import core
import gbp_audit as gbp
import gbp_report
import nap_check
import ui

st.session_state.setdefault("gbp_depth", 50)
st.session_state.setdefault("gbp_nap", True)

ui.page_header("Business Profile audit", section="Local",
               subtitle="Check a client's Google Business Profile for gaps, read its newest reviews and posts, and compare "
                        "it with the competitors around it.")
m = core.market()
record = st.session_state.get("record_gbp")
collecting = bool(record and record.get("status") == "collecting")

business = business_picker.pick("gbp", m, "1. Business",
                                "Pick a saved business, or find one on Google Maps. Businesses are shared with the "
                                "Local rank grid.")

with st.container(key="hero-gbp"):
    ui.card_title("2. Audit", "The profile, the newest reviews, the latest posts, the top Maps results for its main "
                              "keyword, and its name, address and phone across the web.")
    c1, c2 = st.columns([2, 1.3], vertical_alignment="bottom")
    c1.text_input("Main keyword", key="gbp_keyword", persist_state="session",
                  placeholder="Optional, like dentist. Empty uses the profile's main category.",
                  help="Competitors are the businesses Google Maps shows for this keyword at the client's location.")
    c2.segmented_control("Newest reviews to read", gbp.REVIEW_DEPTHS, key="gbp_depth", required=True,
                         persist_state="session")
    st.toggle("Check name, address and phone on the website and directory listings", key="gbp_nap",
              persist_state="session",
              help="One Google search for the business name and city, then its website and up to "
                   f"{nap_check.MAX_LISTINGS} directory listings are read and compared with the profile.")
    depth = int(st.session_state.gbp_depth)
    check_nap = bool(st.session_state.gbp_nap)
    est = gbp.estimate(depth, check_nap)
    st.markdown("<div class='estimate'>" + (
        f"Estimated cost: about <b>${est:.4f}</b> for the profile, one Maps search, {depth} reviews and the latest posts"
        + (", and the name, address and phone check" if check_nap else "") + ". "
        "Reviews and posts arrive in about a minute, and collecting them is free."
        if core.is_live() else f"Free in Sandbox, which returns sample data. On Live this audit would cost about ${est:.4f}.")
        + "</div>", unsafe_allow_html=True)
    go = st.button("Run audit", type="primary", key="gbp_go", icon=":material/storefront:",
                   disabled=collecting or not business)

if go:
    st.session_state.pop("error_gbp", None)
    try:
        with st.spinner("Reading the Business Profile" + (", the website and directory listings..." if check_nap else "...")):
            record = gbp.start_audit(business, st.session_state.get("gbp_keyword"), depth, m, check_nap)
        st.session_state.record_gbp = record
        core.queue_toast("Profile read. Reviews and posts arrive in about a minute." if record["status"] == "collecting"
                         else "Audit ready.", ":material/storefront:")
        st.rerun()
    except core.DataForSEOError as err:
        st.session_state.error_gbp = str(err)

ui.show_error("gbp")


@st.fragment(run_every=5)
def collecting_progress():
    rec = st.session_state.get("record_gbp")
    if not rec or rec.get("status") != "collecting":
        return
    gbp.poll(rec)
    waiting = [name for name in rec.get("tasks") or {} if rec["parts"].get(name) is None]
    with ui.card("gbp-progress"):
        ui.card_title(f"Auditing {rec['parts']['profile'].get('title') or 'the business'}",
                      "The profile is in. Waiting for DataForSEO to collect the " + " and ".join(waiting) + ". "
                      "This checks every few seconds, and you can use other pages meanwhile.")
        st.progress((2 - len(waiting)) / 2, text=f"{2 - len(waiting)} of 2 parts back")
    if rec["status"] == "finished":
        st.session_state.record_gbp = rec
        core.queue_toast("Business Profile audit ready.", ":material/task_alt:")
        st.rerun()


if collecting:
    collecting_progress()
elif record and record.get("status") == "finished":
    ui.status_line(record, "sandbox" if record.get("mode") == "sandbox" else "live", extra_text=record.get("label", ""))
    gbp_report.render_report(record, "gbp")
else:
    ui.empty_state(
        icon="storefront", title="Audit a client's Google Business Profile",
        text="Pick the business, optionally type its main keyword, and press Run audit.",
        steps=[("Profile gaps", "Claimed, website, phone, hours, description, categories, photos and logo."),
               ("Reviews and posts", "Rating, reply rate, unanswered low ratings, whether reviews name the city and "
                                     "the service, how recent reviews and posts are."),
               ("Competition and NAP", "Its Maps position and the top competitors' categories, and whether the website "
                                       "and directory listings show the same name, address and phone.")])

# Past audits ----------------------------------------------------------------------
audits = [r for r in core.list_saved() if r.get("module") == "gbp"]
if audits:
    st.markdown("")
    st.subheader("Your Business Profile audits", anchor=False)
    table = pd.DataFrame([{
        "Date": core.format_date(r.get("created")), "Business": (r.get("parts") or {}).get("profile", {}).get("title"),
        "Keyword": (r.get("extra") or {}).get("keyword"),
        "Status": "Finished" if r.get("status") == "finished" else "Collecting",
        "Cost": float(r.get("cost") or 0)} for r in audits])
    table = ui.without_costs(table)
    with ui.card("gbp-audits"):
        st.caption("Tick a row to open that audit. Opening one is free.")
        event = st.dataframe(table, hide_index=True, width="stretch", key="gbp-audits-table", on_select="rerun",
                             selection_mode="single-row", height=ui.table_height(len(table), 320),
                             column_config={"Cost": st.column_config.NumberColumn(format="$%.4f")})
    rows = event.selection.rows if event and event.selection else []
    if rows and audits[rows[0]].get("key") != (st.session_state.get("record_gbp") or {}).get("key"):
        st.session_state.record_gbp = audits[rows[0]]
        st.rerun()
