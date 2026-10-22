"""The form that adds a client: a Rank tracker project with its domain, keywords and fixed search settings. Shared
by the Projects page and the Rank tracker, so a client added on either shows on both."""

import streamlit as st

import clients as cl
import core
import keyword_lists as kl
import rank_tracker as rt
import ui


def picked_location(prefix):
    """(location or None, problem or None) for the city box."""
    city = (st.session_state.get(f"{prefix}_city") or "").strip()
    if not city:
        return None, None
    places = core.saved_locations(core.COUNTRIES[st.session_state[f"{prefix}_country"]]["iso"])
    matches = {core.location_label(p): p for p in core.match_locations(places or [], city)}
    choice = matches.get(st.session_state.get(f"{prefix}_loc"))
    if not choice:
        return None, "Pick the exact location from the list, or clear the city box."
    return {"name": choice["name"], "code": choice["code"]}, None


def create(prefix, keywords_required, on_created):
    s = st.session_state
    location, problem = picked_location(prefix)
    try:
        if problem:
            raise ValueError(problem)
        pid = rt.create_project(s.get(f"{prefix}_name"), s.get(f"{prefix}_domain"), s.get(f"{prefix}_keywords") or "",
                                s[f"{prefix}_country"], s[f"{prefix}_language"], location, s[f"{prefix}_device"],
                                s[f"{prefix}_depth"], s[f"{prefix}_queue"], keywords_required=keywords_required)
        extra = {}
        if s.get(f"{prefix}_folder") is not None:
            extra["folder"] = s.get(f"{prefix}_folder")
        if s.get(f"{prefix}_competitors"):
            extra["competitors"] = s.get(f"{prefix}_competitors")
        if extra:
            try:
                cl.update(pid, **extra)
            except ValueError:
                rt.delete_project(pid)
                raise
    except ValueError as err:
        s[f"{prefix}_error"] = str(err)
        return
    for field in ("name", "domain", "keywords", "city", "loc", "error", "folder", "competitors", "list"):
        s.pop(f"{prefix}_{field}", None)
    on_created(pid)


def add_list(target_key, list_key):
    words = [k["Keyword"] for k in kl.load().get(st.session_state.get(list_key), {}).get("keywords", [])]
    st.session_state[target_key] = "\n".join(rt.clean_keywords((st.session_state.get(target_key) or "") + "\n"
                                                                 + "\n".join(words)))


def download_list(prefix):
    try:
        with st.spinner("Downloading locations..."):
            core.download_locations(core.COUNTRIES[st.session_state[f"{prefix}_country"]]["iso"])
    except core.DataForSEOError as err:
        st.session_state[f"{prefix}_error"] = str(err)


def render(prefix, on_created, keywords_required=True, client_fields=False, button="Create project", create_key=None):
    """The fields, the cost of one check, and the button. client_fields adds the folder and competitors. Defaults are
    given to the widgets themselves (not set in the session first), so the browser always shows them."""
    m = core.market()
    n1, n2 = st.columns(2)
    n1.text_input("Client name" if client_fields else "Project name", key=f"{prefix}_name",
                  placeholder="Like: Client Dental")
    n2.text_input("Client domain", key=f"{prefix}_domain", placeholder="Like: clientdental.com")
    if client_fields:
        f1, f2 = st.columns(2)
        f1.text_input("Folder (optional)", key=f"{prefix}_folder", placeholder="Like: Alaina's Clients",
                      help="Group clients, for example by account manager. Type an existing folder's name to use it.")
        f2.text_input("Competitors (optional)", key=f"{prefix}_competitors",
                      placeholder=f"Up to {cl.MAX_COMPETITORS}, separated by commas",
                      help="Their domain rank, links, traffic and keywords show next to the client's.")
    st.text_area("Keywords" + ("" if keywords_required else " to track (optional)"), key=f"{prefix}_keywords",
                 height=110, placeholder=f"One per line, up to {rt.MAX_KEYWORDS}. Like: dentist st louis park")
    if kl.names():
        l1, l2 = st.columns([3, 1.2], vertical_alignment="bottom")
        l1.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key=f"{prefix}_list",
                     placeholder="Pick a keyword list")
        l2.button("Add them", key=f"{prefix}_fromlist", on_click=add_list, args=(f"{prefix}_keywords", f"{prefix}_list"),
                  disabled=not st.session_state.get(f"{prefix}_list"), icon=":material/playlist_add:", width="stretch")
    s1, s2, s3, s4 = st.columns(4, vertical_alignment="bottom")
    s1.selectbox("Country", list(core.COUNTRIES), key=f"{prefix}_country", index=list(core.COUNTRIES).index(m["country"]))
    s2.selectbox("Language", list(core.LANGUAGES), key=f"{prefix}_language",
                 index=list(core.LANGUAGES).index(m["language"]))
    s3.segmented_control("Device", ["desktop", "mobile"], key=f"{prefix}_device", required=True, default="desktop",
                         format_func=str.capitalize)
    s4.selectbox("Results to look through", rt.DEPTHS, key=f"{prefix}_depth", index=rt.DEPTHS.index(20),
                 format_func=lambda d: f"Top {d}",
                 help="Positions past this count as not ranking. Every 10 results cost the same again.")
    c1, c2 = st.columns([2, 1.4], vertical_alignment="bottom")
    c1.text_input("City or region (optional)", key=f"{prefix}_city", placeholder="Like: Saint Louis Park",
                  help="Search from one city, the way locals see Google. Empty searches the whole country.")
    c2.segmented_control("Queue", list(rt.QUEUES), key=f"{prefix}_queue", required=True, default="Standard",
                         help=" ".join(f"{k}: {v['help']}" for k, v in rt.QUEUES.items()))
    city = (st.session_state.get(f"{prefix}_city") or "").strip()
    if city:
        places = core.saved_locations(core.COUNTRIES[st.session_state[f"{prefix}_country"]]["iso"])
        if places is None:
            d1, d2 = st.columns([4, 1.3], vertical_alignment="center")
            d1.caption(f"To track from a city, download the {st.session_state[f'{prefix}_country']} location list "
                       "first. It's free, happens once per country and is saved on your computer.")
            d2.button("Download list", key=f"{prefix}_locdl", on_click=download_list, args=(prefix,),
                      icon=":material/download:", width="stretch")
        else:
            options = [core.location_label(p) for p in core.match_locations(places, city)]
            if options:
                st.selectbox("Exact location", options, key=f"{prefix}_loc")
            else:
                st.warning(f"No place matches \"{city}\". Try a shorter spelling.", icon=":material/location_off:")
    n = len(rt.clean_keywords(st.session_state.get(f"{prefix}_keywords") or ""))
    one = rt.estimate(n, st.session_state[f"{prefix}_depth"], st.session_state[f"{prefix}_queue"])
    ui.hint(f"{n} keyword{'s' if n != 1 else ''}. Each check would cost about ${one:.4f} on Live"
            + (f", about ${one * 30:.2f} a month checked daily." if client_fields else "."))
    if st.session_state.get(f"{prefix}_error"):
        st.error(st.session_state[f"{prefix}_error"])
    st.button(button, type="primary", key=create_key or f"{prefix}_create", on_click=create,
              args=(prefix, keywords_required, on_created), icon=":material/add:")
