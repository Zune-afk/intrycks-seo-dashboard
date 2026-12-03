"""Prospecting: find businesses with their own website for the sales team (step 1: a Google Maps search by category
and place, or a CSV of domains), then each site's monthly traffic and a lead range (step 2: 5 domains first, the
cost shown and approved before every paid request), then the decision maker's name and email (step 3: the site's own
pages, free, with Hunter.io as an option)."""

import pandas as pd
import streamlit as st

import core
import prospect as pr
import ui

ui.page_header("Prospecting", section="Sales",
               subtitle="Find businesses with their own website, by category and place, or from a list of domains. "
                        "Traffic, leads, contacts and email drafts come next.")
st.session_state.setdefault("pr_source", "Search Google Maps")
st.session_state.setdefault("pr_depth", 100)


def search():
    category = (st.session_state.get("pr_category") or "").strip()
    place = (st.session_state.get("pr_place") or "").strip()
    if not category:
        st.session_state.error_pr = "Type the kind of business first, like dentist or plumber."
        return
    m = core.market()
    payload = pr.search_payload(category, place, m, int(st.session_state.get("pr_depth") or 100))
    label = f"Prospects: {payload[0]['keyword']} ({m['country']})"
    if core.execute("pr", pr.MODULE, label, pr.PATH_MAPS, payload,
                    extra={"category": category, "place": place, "country": m["country"]},
                    estimate=pr.MAPS_PRICE, runner=pr.runner()):
        record = st.session_state["record_pr"]
        rows, skipped = pr.businesses(record)
        st.session_state.pr_list = pr.prospect_list(rows, skipped, "search", label, record)


def upload():
    file = st.session_state.get("pr_csv")
    if file is None:
        st.session_state.error_pr = "Choose a CSV file first."
        return
    rows, skipped = pr.read_csv(file.getvalue())
    extra = max(len(rows) - pr.MAX_DOMAINS, 0)
    st.session_state.pop("error_pr", None)
    st.session_state.pr_list = pr.prospect_list(rows[:pr.MAX_DOMAINS], skipped, "csv", f"Prospects: {file.name}")
    st.session_state.pr_list["extra"] = extra


with ui.card("pr-find"):
    ui.card_title("1. Find businesses", "Search Google Maps for a kind of business in a place, or bring your own "
                                        "list of domains.")
    source = st.segmented_control("Source", ["Search Google Maps", "Upload a CSV"], key="pr_source", required=True,
                                  label_visibility="collapsed")
    if source == "Search Google Maps":
        a, b, c = st.columns([2, 2, 1.1])
        a.text_input("Kind of business", key="pr_category", placeholder="Like: dentist")
        b.text_input("Place", key="pr_place", placeholder="Like: Austin, Texas",
                     help="A city, area or neighbourhood. The country is the one at the top right of the page.")
        c.selectbox("Up to", pr.DEPTHS, key="pr_depth", format_func=lambda n: f"{n} businesses")
        if core.is_live():
            note = (f"Live: one Google Maps search, ${pr.MAPS_PRICE:.3f} (up to 100 businesses cost the same). "
                    f"Saved for {pr.KEEP_DAYS} days, so the same search again is free.")
        else:
            note = "Sandbox: free made-up businesses, to learn the screen. Switch to Live in the sidebar for real ones."
        st.markdown(f"<div class='estimate'>{note}</div>", unsafe_allow_html=True)
        st.button("Find businesses", key="pr_go", type="primary", icon=":material/search:", on_click=search)
    else:
        st.file_uploader("CSV of domains", type=["csv", "txt"], key="pr_csv",
                         help="One domain per line, or a column headed Domain, Website or URL. Name and Phone "
                              "columns are kept too.")
        st.markdown("<div class='estimate'>Free: the file is read on your computer.</div>", unsafe_allow_html=True)
        st.button("Use these domains", key="pr_use", type="primary", icon=":material/upload_file:", on_click=upload)
    ui.show_error("pr")

plist = st.session_state.get("pr_list")
if plist:
    rows = plist["rows"]
    with ui.card("pr-list"):
        ui.card_title(plist["label"].replace("Prospects: ", ""),
                      f"{len(rows)} business{'es' if len(rows) != 1 else ''} with their own website. "
                      + pr.skipped_text(plist["skipped"], plist.get("extra", 0)))
        if not rows:
            st.caption("No business with its own website came back. Try a wider place or another wording.")
        else:
            df = pd.DataFrame(rows)
            if plist["source"] == "csv":
                df = df[[c for c in ("Name", "Domain", "Phone") if c == "Domain" or df[c].astype(bool).any()]]
            st.dataframe(df, key="pr_table", hide_index=True, width="stretch",
                         height=ui.table_height(len(df), 520),
                         column_config={"Domain": st.column_config.TextColumn(width="medium"),
                                        "Rating": st.column_config.NumberColumn(format="%.1f"),
                                        "Reviews": st.column_config.NumberColumn(format="localized"),
                                        "Branches": st.column_config.NumberColumn(
                                            help="Listings on Google Maps that share this website")})
            st.download_button("Download CSV", core.csv_bytes(df), file_name=f"{core.slug(plist['label'])}.csv",
                               mime="text/csv", key="pr_dl", on_click="ignore", icon=":material/download:")


# Step 2: traffic and leads ------------------------------------------------------------------------


def traffic_now(rows):
    """The traffic known for these domains: kept for 30 days on Live, this visit's samples in Sandbox."""
    domains = [r["Domain"] for r in rows]
    if core.is_live():
        return pr.known_traffic(domains, core.market()["loc_code"])
    kept = st.session_state.get("pr_sb_traffic") or {}
    return {d: kept[d] for d in domains if d in kept}


def ask(domains):
    st.session_state.pop("error_pr2", None)
    st.session_state.pr_confirm = {"domains": domains, "cost": pr.traffic_estimate(len(domains)),
                                   "country": core.market()["country"]}


def cancel():
    st.session_state.pop("pr_confirm", None)


def run_check():
    c = st.session_state.pop("pr_confirm", None)
    if not c:
        return
    m = core.market()
    try:
        with st.spinner(f"Getting the traffic for {len(c['domains'])} sites..."):
            if core.is_live():
                found, cost = pr.check_traffic(c["domains"], m)
                st.session_state.spent = st.session_state.get("spent", 0.0) + cost
                st.session_state.pop("balance", None)
                core.queue_toast(f"Traffic for {len(found)} sites. Cost ${cost:.4f}.", ":material/check_circle:")
            else:
                st.session_state.setdefault("pr_sb_traffic", {}).update(pr.sample_traffic(c["domains"], m))
                core.queue_toast("Sandbox traffic loaded (made-up numbers).", ":material/science:")
    except core.DataForSEOError as err:
        st.session_state.error_pr2 = str(err)


if plist and plist["rows"]:
    rows = plist["rows"]
    traffic = traffic_now(rows)
    todo = [r["Domain"] for r in rows if r["Domain"] not in traffic]
    live = core.is_live()
    with ui.card("pr-traffic"):
        ui.card_title("2. Traffic and leads", "Each site's estimated monthly visits from Google search, and the "
                                              "leads those visits might bring.")
        st.caption(f"{len(rows) - len(todo)} of {len(rows)} sites checked"
                   + (f" (kept for {pr.KEEP_DAYS} days, so they aren't paid for again)." if live else "."))
        confirm = st.session_state.get("pr_confirm")
        if confirm and not live:
            run_check()
            st.rerun()
        if confirm:
            st.markdown(f"<div class='estimate'>About to check the traffic of {len(confirm['domains'])} sites in "
                        f"{confirm['country']}: one request to DataForSEO, at most "
                        f"${confirm['cost']:.4f}. Sites DataForSEO has no data for cost less.</div>",
                        unsafe_allow_html=True)
            a, b = st.columns([1.3, 3], vertical_alignment="center")
            a.button(f"Yes, spend ${confirm['cost']:.4f}", key="pr_yes", type="primary", icon=":material/check:",
                     on_click=run_check)
            b.button("Cancel", key="pr_no", type="tertiary", on_click=cancel)
        elif todo:
            first = len(todo) == len(rows) and len(todo) > pr.TEST_SIZE
            batch = todo[:pr.TEST_SIZE] if first else todo[:pr.MAX_DOMAINS]
            cost = pr.traffic_estimate(len(batch))
            label = (f"Check {len(batch)} first" if first else f"Check {'the other ' if len(todo) < len(rows) else ''}"
                     f"{len(batch)}")
            st.markdown("<div class='estimate'>" + (
                f"Live: about ${cost:.4f} for {len(batch)} sites. You'll be asked before anything is sent."
                + (f" Trying {pr.TEST_SIZE} first, so you can see the numbers before checking the rest." if first
                   else "") if live else "Sandbox: free made-up traffic numbers.") + "</div>",
                unsafe_allow_html=True)
            st.button(label, key="pr_check", icon=":material/query_stats:", on_click=ask, args=(batch,))
        ui.show_error("pr2")
        if traffic:
            a, b, _ = st.columns([1, 1, 2])
            a.number_input("Leads from visits (%)", min_value=0.1, max_value=100.0, step=0.1, format="%.1f",
                           key="pr_rate", value=pr.LEAD_RATE,
                           help="The share of monthly visits that become a lead. The range shown is 60% to 100% of "
                                "that number.")
            b.number_input("Minimum monthly traffic", min_value=0, step=100, key="pr_min", value=pr.MIN_TRAFFIC)
            rate = float(st.session_state.get("pr_rate") or pr.LEAD_RATE)
            lines, unchecked, no_data = pr.table(rows, traffic, rate, int(st.session_state.get("pr_min") or 0))
            notes = [f"{len(lines)} site{'s' if len(lines) != 1 else ''} with at least "
                     f"{core.fmt_int(st.session_state.get('pr_min') or 0)} visits a month, highest first."]
            if no_data:
                notes.append(f"{no_data} DataForSEO has no traffic data for (usually very small sites).")
            if unchecked:
                notes.append(f"{unchecked} not checked yet.")
            notes.append(f"Leads a month: visits x {rate:g}%, shown from 60% to 100% of that. A rough guide only.")
            st.caption(" ".join(notes))
            if lines:
                df = pd.DataFrame(lines)
                st.dataframe(df.drop(columns=["Leads low", "Leads high"]), key="pr_traffic_table", hide_index=True,
                             width="stretch", height=ui.table_height(len(df), 520),
                             column_config={"Monthly traffic": st.column_config.NumberColumn(format="localized")})
                st.download_button("Download CSV", core.csv_bytes(df), key="pr_dl2", on_click="ignore",
                                   file_name=f"{core.slug(plist['label'])}-traffic.csv", mime="text/csv",
                                   icon=":material/download:")


# Step 3: the decision maker -------------------------------------------------------------------------


def ask_hunter(domains):
    st.session_state.pr_hunter = domains


def cancel_hunter():
    st.session_state.pop("pr_hunter", None)


def leads_lines():
    """The step 2 table's sites, as filtered there."""
    if not (plist and plist["rows"]):
        return []
    traffic = traffic_now(plist["rows"])
    lines, _, _ = pr.table(plist["rows"], traffic, float(st.session_state.get("pr_rate") or pr.LEAD_RATE),
                           int(st.session_state.get("pr_min") if st.session_state.get("pr_min") is not None
                               else pr.MIN_TRAFFIC))
    return lines


lines = leads_lines()
if lines:
    domains = [x["Domain"] for x in lines]
    contacts = pr.known_contacts(domains)
    todo = [d for d in domains if d not in contacts]
    with ui.card("pr-contacts"):
        ui.card_title("3. Decision makers", "The owner's or manager's name and email, from each site's own contact, "
                                            "about and team pages.")
        st.caption(f"{len(domains) - len(todo)} of the {len(domains)} sites in the table looked at (kept for "
                   f"{pr.KEEP_DAYS} days).")
        if todo:
            first = len(todo) == len(domains) and len(todo) > pr.TEST_CONTACTS
            batch = todo[:pr.TEST_CONTACTS] if first else todo
            label = (f"Find contacts for {len(batch)} first" if first
                     else f"Find contacts for {'the other ' if len(todo) < len(domains) else ''}{len(batch)}")
            st.markdown(f"<div class='estimate'>Free: your computer reads each site's home page, its contact "
                        f"page and its about or team pages (up to {pr.MAX_PAGES + pr.MAX_EXTRA} pages), about 3 "
                        "seconds a site"
                        + (f" (about {max(1, round(len(batch) * 3 / 60))} minutes)" if len(batch) > 20 else "")
                        + ".</div>", unsafe_allow_html=True)
            if st.button(label, key="pr_find", icon=":material/contact_mail:"):
                bar = st.progress(0.0, text="Reading the first site...")
                found = {}
                for n, d in enumerate(batch):
                    bar.progress(n / len(batch), text=f"Reading {d} ({n + 1} of {len(batch)})...")
                    found[d] = pr.find_contact(d)
                    pr.save_contacts({d: found[d]})
                bar.empty()
                named = len([c for c in found.values() if c["name"]])
                mailed = len([c for c in found.values() if c["email"]])
                core.queue_toast(f"{named} names and {mailed} emails found on {len(batch)} sites.",
                                 ":material/contact_mail:")
                st.rerun()
        key = pr.hunter_key()
        unnamed = [d for d in domains if d in contacts and not contacts[d]["name"]
                   and contacts[d].get("via") != "hunter"]
        asked = st.session_state.get("pr_hunter")
        if key and asked:
            st.markdown(f"<div class='estimate'>About to ask Hunter.io about {len(asked)} sites. That uses "
                        f"{len(asked)} searches from your Hunter plan (its free plan has 25 a month). No "
                        "DataForSEO credit.</div>", unsafe_allow_html=True)
            a, b = st.columns([1.5, 3], vertical_alignment="center")
            if a.button(f"Yes, use {len(asked)} Hunter searches", key="pr_hunter_yes", type="primary",
                        icon=":material/check:"):
                st.session_state.pop("pr_hunter", None)
                for d in asked:
                    got = pr.hunter_contact(d, key)
                    before = contacts.get(d) or {}
                    if got["name"] or got["email"]:
                        pr.save_contacts({d: got})
                    else:
                        pr.save_contacts({d: {**before, "problem": (before.get("problem") or "") + " "
                                              + got["problem"], "via": "hunter"}})
                core.queue_toast("Hunter.io answered.", ":material/person_search:")
                st.rerun()
            b.button("Cancel", key="pr_hunter_no", type="tertiary", on_click=cancel_hunter)
        elif key and unnamed:
            st.button(f"Ask Hunter.io about the {len(unnamed)} with no name found", key="pr_hunter_ask",
                      icon=":material/person_search:", on_click=ask_hunter, args=(unnamed,))
        elif not key:
            st.caption("Optional: Hunter.io can find names a site doesn't show (its free plan has 25 searches a "
                       "month). To use it, add these two lines at the end of secrets.toml in the .streamlit folder "
                       "and restart the dashboard:  [hunter]  and  api_key = \"your Hunter API key\".")
        if contacts:
            df = pd.DataFrame(pr.contact_rows(lines, contacts))
            st.dataframe(df, key="pr_contacts_table", hide_index=True, width="stretch",
                         height=ui.table_height(len(df), 520),
                         column_config={"Monthly traffic": st.column_config.NumberColumn(format="localized"),
                                        "Found on": st.column_config.LinkColumn(width="small")})
            st.caption("Personal: an email that names the person. Shared inbox: info@, office@ and the like. Other "
                       "emails: the rest found on the site. Names come from the site's own words, so check them "
                       "before writing. A site that turns automated visits away needs a look in your browser.")
            st.markdown("**Lead list for the sales team**: every site in the table with its phone, traffic, leads, "
                        "decision maker and emails, as a CSV file that opens in Excel or Google Sheets.")
            st.download_button("Download lead list", core.csv_bytes(df), key="pr_dl3", on_click="ignore",
                               file_name=f"{core.slug(plist['label'])}-lead-list.csv", mime="text/csv",
                               type="primary", icon=":material/download:")
