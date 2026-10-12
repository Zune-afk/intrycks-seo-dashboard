"""Picking a business: a saved one, one read from its Google Maps link (free), or one found by name (one Live search).

Used by the Local rank grid and the Business Profile audit, which share the saved businesses.
"""

import streamlit as st

import core
import localgrid as lg
import ui


def label(b):
    return f"{b.get('name')}, {b.get('address')}" if b.get("address") else (b.get("name") or "Unnamed business")


def pick(prefix, m, title, subtitle):
    """The business card. Widget keys start with prefix, so each page keeps its own choice. Returns the business or None."""
    k = lambda name: f"{prefix}_{name}"
    with ui.card(f"{prefix}-business"):
        ui.card_title(title, subtitle)
        saved = {label(b): b for b in lg.list_businesses()}
        if st.session_state.get(k("pick_new")) in saved:
            st.session_state[k("biz")] = st.session_state.pop(k("pick_new"))
        chosen = st.selectbox("Business", list(saved), index=None, key=k("biz"), persist_state="session",
                              placeholder="Pick a saved business" if saved else "No saved businesses yet",
                              label_visibility="collapsed")
        business = saved.get(chosen)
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
                with st.form(k("link"), border=False, enter_to_submit=True):
                    with st.container(horizontal=True, vertical_alignment="bottom"):
                        st.text_input("Google Maps link", key=k("link_url"), placeholder="Paste the Google Maps link",
                                      label_visibility="collapsed")
                        read = st.form_submit_button("Read link", icon=":material/link:", width="content")
                if read:
                    st.session_state.pop(k("link_name"), None)
                    biz, problem = lg.business_from_link(st.session_state.get(k("link_url")))
                    st.session_state[k("link_result")] = biz
                    st.session_state[k("link_problem")] = problem
                if st.session_state.get(k("link_problem")):
                    st.warning(st.session_state[k("link_problem")], icon=":material/link_off:")
                found = st.session_state.get(k("link_result"))
                if found:
                    st.text_input("Business name, as it shows on Google", key=k("link_name"), value=found["name"],
                                  help="Used for display and as a last-resort match. The listing id does the real matching.")
                    ui.hint(f"Pin at {found['lat']}, {found['lng']}. Google listing id {found['cid']}.")
                    if st.button("Use this business", type="primary", key=k("use_link"), icon=":material/check:"):
                        biz = {**found, "name": (st.session_state.get(k("link_name")) or found["name"]).strip()}
                        lg.save_business(biz)
                        st.session_state[k("pick_new")] = label(biz)
                        for name in ("link_result", "link_problem", "link_url", "link_name"):
                            st.session_state.pop(k(name), None)
                        st.rerun()
            with by_name:
                with st.form(k("find"), border=False, enter_to_submit=True):
                    with st.container(horizontal=True, vertical_alignment="bottom"):
                        st.text_input("Business name", key=k("find_name"), placeholder="Business name, like Client Dental")
                        st.text_input("City and state", key=k("find_area"), placeholder="City and state, like Columbus MN")
                        find = st.form_submit_button("Find", icon=":material/search:", width="content")
                ui.hint(f"One Google Maps search, about ${lg.LOOKUP_PRICE:.3f} on Live (free in Sandbox). It can take up to a "
                        "minute. If DataForSEO has a temporary problem it retries once; failed searches aren't charged.")
                if find:
                    name = (st.session_state.get(k("find_name")) or "").strip()
                    if not name:
                        st.session_state[k("find_error")] = "Type the business name first."
                    else:
                        try:
                            with st.spinner("Searching Google Maps. This can take up to a minute..."):
                                st.session_state[k("candidates")], _ = lg.lookup_business(
                                    name, (st.session_state.get(k("find_area")) or "").strip(), m)
                            st.session_state.pop(k("find_error"), None)
                        except core.DataForSEOError as err:
                            st.session_state[k("find_error")] = str(err)
                if st.session_state.get(k("find_error")):
                    st.error(st.session_state[k("find_error")])
                cands = st.session_state.get(k("candidates")) or []
                if cands:
                    labels = {f"{c['name']}, {c.get('address') or 'no address'}"
                              + (f" ({c['rating']:.1f} stars, {core.fmt_int(c.get('reviews'))} reviews)" if c.get("rating") else ""): c
                              for c in cands}
                    choice = st.radio("Which listing is the business?", list(labels), key=k("cand_pick"))
                    if st.button("Use this business", type="primary", key=k("use"), icon=":material/check:"):
                        lg.save_business(labels[choice])
                        st.session_state[k("pick_new")] = label(labels[choice])
                        st.session_state.pop(k("candidates"), None)
                        st.rerun()
                elif find and not st.session_state.get(k("find_error")):
                    st.info("No listings found. Try the name exactly as it shows on Google, plus the city and state, "
                            "or paste the Google Maps link instead.")
    return business
