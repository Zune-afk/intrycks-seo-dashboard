import streamlit as st

import core
import site_audit as sa
import ui

for _mod in sa.MODULES:
    st.session_state.setdefault(f"sa_mod_{_mod}", _mod in sa.PRESETS["Standard"])

ui.page_header("Site audit", section="Audits",
               subtitle="An SEO health check of a whole domain. Pick the sections you need and pay only for those.")
m = core.market()


def apply_preset(name):
    for mod in sa.MODULES:
        st.session_state[f"sa_mod_{mod}"] = mod in sa.PRESETS[name]


job = st.session_state.get("sa_job")  # an audit being fetched: the button stays off until it's done

with st.container(key="hero-sa"):
    with st.form("sa_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Domain", key="sa_domain", persist_state="session",
                         placeholder="Enter a domain, like yourclient.com", label_visibility="collapsed")
            run = st.form_submit_button("Running..." if job else "Run audit", type="primary",
                                        icon=":material/health_and_safety:", width="content", disabled=bool(job))

    has_result = bool(st.session_state.get("record_sa"))
    ticked = {}
    with st.expander("Sections to include", expanded=not has_result):
        with st.container(horizontal=True, vertical_alignment="center", key="sa-presets"):
            st.markdown('<span class="hint">Start from</span>', unsafe_allow_html=True, width="content")
            for name in sa.PRESETS:
                st.button(name, key=f"sa_preset_{name}", on_click=apply_preset, args=(name,), type="secondary",
                          width="content")
        groups = {}
        for mod, cfg in sa.MODULES.items():
            groups.setdefault(cfg["group"], []).append(mod)
        cols = st.columns(len(groups), gap="medium")
        for col, (group, mods) in zip(cols, groups.items()):
            with col:
                st.markdown(f"**{group}**")
                for mod in mods:
                    cfg = sa.MODULES[mod]
                    ticked[mod] = st.checkbox(f"{cfg['label']}, about ${cfg['est']:.3f}",
                                              key=f"sa_mod_{mod}", persist_state="session", help=cfg["help"],
                                              disabled=cfg.get("required", False))
    # The count, the estimate and the run all come from the boxes as drawn just now, so they always agree
    chosen = ["overview"] + [mod for mod in sa.MODULES if ticked.get(mod) and mod != "overview"]
    est = sa.estimate(chosen)
    typed = core.clean_domain(st.session_state.get("sa_domain"))
    fresh = bool(st.session_state.get("fresh"))
    if core.is_live() and typed and core.valid_domain(typed):
        # Only what's still to fetch: sections saved for this domain reopen free, unless Fetch fresh data is on
        saved = sa.saved_sections(typed, chosen, m)
        cost_text = f"Estimated cost for {typed}: about ${sa.unfetched_estimate(typed, chosen, m):.2f}."
        if fresh:
            cost_text += " Fetch fresh data is on, so every section is fetched and charged again, even ones saved earlier."
        elif saved:
            cost_text += (f" {len(saved)} of the {len(chosen)} are saved from earlier and reopen free; turn on Fetch "
                          "fresh data in the sidebar to update them.")
    elif core.is_live() and fresh:
        cost_text = (f"Estimated cost: about ${est:.2f}. Fetch fresh data is on, so sections saved earlier are "
                     "fetched and charged again.")
    elif core.is_live():
        cost_text = f"Estimated cost: about ${est:.2f}, less any sections already saved for the domain."
    else:
        cost_text = f"Free in Sandbox, which returns sample data. On Live this would cost about ${est:.2f}."
    ui.hint(f"{len(chosen)} of {len(sa.MODULES)} sections selected. {cost_text}")

domain = core.clean_domain(st.session_state.get("sa_domain"))
if run and not job:
    st.session_state.pop("error_sa", None)
    if not domain:
        st.session_state.error_sa = "Type a domain first."
        st.session_state.pop("record_sa", None)
    elif not core.valid_domain(domain):
        st.session_state.error_sa = core.DOMAIN_HINT  # checked before anything is sent, so nothing is charged
        st.session_state.pop("record_sa", None)
    else:
        st.session_state.sa_job = {"domain": domain, "modules": chosen, "market": m, "done": {}}
        st.rerun()  # draws the button switched off, then runs the audit
if job:
    try:
        out = sa.run_site_audit(job["domain"], job["modules"], job["market"], job=job)
    except Exception:
        st.session_state.pop("sa_job", None)
        raise
    st.session_state.pop("sa_job", None)
    if out:
        st.session_state.record_sa, st.session_state.how_sa = out
    st.rerun()

ui.show_error("sa")
record = st.session_state.get("record_sa")
if not record:
    st.markdown("")
    ui.empty_state(
        icon="health_and_safety", title="Audit a client's or prospect's domain", text=
        "Type the domain, choose sections, and press Run audit. Every section is saved on its own, "
        + ("but Fetch fresh data is on, so running it again fetches and charges every section."
           if core.is_live() and st.session_state.get("fresh") else "so adding a section later only pays for the new one."),
        steps=[
            ("What stands out", "Plain statements of strengths, risks and opportunities found in the data."),
            ("Traffic and keywords", "Twelve-month trend, top pages, top keywords, branded share and near-misses."),
            ("Links and technology", "Backlink profile, link growth, top linking sites, CMS and domain dates."),
        ],
    )
    st.caption("Need a crawl of the site itself (broken pages, titles, redirects, speed)? That's the Technical audit, "
               "kept separate so it only costs money when you run it.")
else:
    how = st.session_state.get("how_sa", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    sa.render_site_audit(record, "sa", how=how)
