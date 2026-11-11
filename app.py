"""
Intrycks SEO Dashboard
Keyword research, SERP checks, competitors and domain overviews on DataForSEO data.

Start it with run.bat on Windows, or:  python -m streamlit run app.py
"""

import streamlit as st

import core
import ui

st.set_page_config(page_title="Intrycks SEO", page_icon=str(core.APP_DIR / "static" / "favicon.png"),
                   layout="wide", initial_sidebar_state="auto")
ui.inject_css()
# The sidebar is white, so it gets the dark-text logo; the icon shows on the page when the sidebar is closed.
st.logo(str(core.APP_DIR / "static" / "logo.png"), size="large",
        icon_image=str(core.APP_DIR / "static" / "logo-icon.png"))

# First run: no credentials yet --------------------------------------------------
if core.get_credentials() is None:
    st.title("Connect your DataForSEO account", anchor=False)
    st.markdown('<p class="page-sub">The dashboard needs your DataForSEO API login and API password '
                'before it can search anything. This takes about a minute.</p>', unsafe_allow_html=True)
    ui.empty_state(
        "Add your API details",
        "Your details stay in a private file on this computer. They are never shown in the dashboard.",
        steps=[
            ("Copy your details", "Sign in at app.dataforseo.com and open API Access. Copy the API login and API password."),
            ("Paste them in", "In this dashboard's folder open .streamlit, then secrets.toml with Notepad. Replace the two paste lines, keep the quote marks, and save."),
            ("Restart", "Close this browser tab and the black window, then double-click run.bat again."),
        ],
    )
    st.caption("The API password is not the password you sign in with. It's the one on the API Access page.")
    st.stop()

# Session defaults ------------------------------------------------------------------
if "mode" not in st.session_state:  # a new visit: open the way the switches were left
    remembered = core.load_app_state()
    st.session_state.mode = remembered.get("mode") if remembered.get("mode") in (core.SANDBOX, core.LIVE) else core.SANDBOX
    st.session_state.fresh = bool(remembered.get("fresh"))
if core.PRESENTER:  # a client demo stays on free sample data
    st.session_state.mode, st.session_state.fresh = core.SANDBOX, False
st.session_state.setdefault("spent", 0.0)
st.session_state.setdefault("country", "United States")
st.session_state.setdefault("language", "English")

# Navigation ------------------------------------------------------------------------
views = core.APP_DIR / "views"
pages = {
    "Clients": [
        st.Page(str(views / "projects.py"), title="Projects", icon=":material/dashboard:", url_path="projects",
                default=True),
    ],
    "Research": [
        st.Page(str(views / "keywords.py"), title="Keyword explorer", icon=":material/manage_search:",
                url_path="keywords"),
        st.Page(str(views / "serp.py"), title="SERP checker", icon=":material/travel_explore:", url_path="serp"),
        st.Page(str(views / "competitors.py"), title="Competitors and gap", icon=":material/compare_arrows:",
                url_path="competitors"),
        st.Page(str(views / "rank_tracker.py"), title="Rank tracker", icon=":material/trending_up:",
                url_path="rank-tracker"),
    ],
    "Local": [
        st.Page(str(views / "local_grid.py"), title="Local rank grid", icon=":material/grid_on:", url_path="local-grid"),
        st.Page(str(views / "gbp_audit.py"), title="Business Profile audit", icon=":material/storefront:",
                url_path="gbp-audit"),
    ],
    "Audits": [
        st.Page(str(views / "site_audit.py"), title="Site audit", icon=":material/health_and_safety:",
                url_path="site-audit"),
        st.Page(str(views / "technical_audit.py"), title="Technical audit", icon=":material/construction:",
                url_path="technical-audit"),
        st.Page(str(views / "schema_checker.py"), title="Schema checker", icon=":material/data_object:",
                url_path="schema-checker"),
    ],
    "Library": [  # a client demo leaves out Saved reports: every search and what it cost
        *([] if core.PRESENTER else [
            st.Page(str(views / "saved.py"), title="Saved reports", icon=":material/bookmarks:", url_path="saved")]),
        st.Page(str(views / "keyword_lists.py"), title="Keyword lists", icon=":material/playlist_add_check:",
                url_path="keyword-lists"),
    ],
}
page = st.navigation(pages, position="sidebar", expanded=True)

# A button can ask to open another page, for example a ticked keyword in the SERP checker.
goto = st.session_state.pop("goto_page", None)
if goto:
    st.switch_page(goto)

# Account panel in the sidebar ------------------------------------------------------
def account_panel():
    """The Data source switch, Fetch fresh data, the balance and what was spent today."""
    with st.sidebar:
        st.markdown('<p class="side-label">Data source</p>', unsafe_allow_html=True)
        st.segmented_control("Data source", [core.SANDBOX, core.LIVE], key="mode", required=True,
                             label_visibility="collapsed", persist_state="session", width="stretch",
                             on_change=core.remember_switches)
        if core.is_live():
            again = ("Fetch fresh data is on, so every search is fetched and charged again, even ones run before."
                     if st.session_state.get("fresh") else "Each is saved, so opening the same search again is free.")
            st.markdown(f'<div class="side-mode live">Live searches use your DataForSEO credit. {again}</div>',
                        unsafe_allow_html=True)
            st.toggle("Fetch fresh data", key="fresh", persist_state="session", on_change=core.remember_switches,
                      help="Off: reuse a saved copy when you repeat a search. On: always ask DataForSEO again (uses credit).")
        else:
            st.markdown('<div class="side-mode sandbox">Sandbox returns made-up sample data for free. '
                        'Learn the screens here, then switch to Live.</div>', unsafe_allow_html=True)

        balance, balance_text, balance_error = None, "n/a", None
        try:
            balance = core.get_balance()
            balance_text = "n/a" if balance is None else f"${balance:,.2f}"
        except core.DataForSEOError as err:
            if err.auth_problem:
                st.error(str(err))
                st.stop()
            balance_error = str(err)
        low = balance is not None and balance < 1
        with st.container(key="side-balance-card"):
            b1, b2 = st.columns([4, 1], vertical_alignment="center")
            with b1:
                st.markdown('<p class="side-label">DataForSEO balance</p>', unsafe_allow_html=True)
            with b2:
                if st.button("", key="refresh_balance", icon=":material/refresh:", type="tertiary", help="Refresh balance"):
                    st.session_state.pop("balance", None)
                    st.rerun()
            st.markdown(f'<div class="side-balance{" low" if low else ""}">{balance_text}</div>'
                        f'<p class="side-note">Spent today: ${core.spent_on():.4f}</p>'
                        + ('<p class="side-note warn">Low balance. Add funds at app.dataforseo.com.</p>' if low else ""),
                        unsafe_allow_html=True)
        if balance_error:
            st.caption(f"Couldn't load the balance. {balance_error}")


if core.PRESENTER:  # a client demo: no switches, balance or spending
    with st.sidebar:
        st.markdown('<p class="side-label">Client demo</p>', unsafe_allow_html=True)
        st.markdown("<div class=\"side-mode sandbox\">This copy holds one client's data. New searches use free "
                    "sample data, so nothing here costs anything.</div>", unsafe_allow_html=True)
else:
    account_panel()

core.show_queued_toasts()
page.run()

# A live search changes the balance, so refresh the sidebar once it finishes.
if st.session_state.pop("needs_rerun", False):
    st.rerun()
core.show_queued_toasts()
