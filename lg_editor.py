"""The Local rank grid's layout editor: the grid on a map, where a point can be dragged somewhere else or clicked to
leave it out of the scan (click again to bring it back). The layout is kept in session state under LAYOUT, starts as
the square grid, and starts again whenever the business, grid size or spacing changes.

Built with Streamlit's two-way components (st.components.v2), so the map can tell Python where the points are. It
loads the Leaflet copy in static/leaflet, the same one the scan maps use.
"""

import streamlit as st

import localgrid as lg
import lg_report
import ui

LAYOUT = "lg_layout"         # {"key": layout_key, "points": [...]} in session state
EDITOR = "lg_layout_editor"  # the map component's key
HEIGHT = 400
STATIC = "/app/static/leaflet/"

JS = """
export default function (component) {
  const { data, parentElement, setStateValue } = component;
  if (!data) { return; }
  let host = parentElement.querySelector('.lge-host');
  if (!host) {
    host = document.createElement('div');
    host.className = 'lge-host';
    host.style.height = data.height + 'px';
    host.style.borderRadius = data.radius;
    host.style.border = '1px solid ' + data.colors.line;
    parentElement.appendChild(host);
  }
  if (!window.__lgeLeaflet) {
    window.__lgeLeaflet = window.L ? Promise.resolve(window.L) : new Promise((done, failed) => {
      const css = document.createElement('link');
      css.rel = 'stylesheet';
      css.href = data.leaflet + 'leaflet.css';
      document.head.appendChild(css);
      const script = document.createElement('script');
      script.src = data.leaflet + 'leaflet.js';
      script.onload = () => done(window.L);
      script.onerror = failed;
      document.head.appendChild(script);
    });
  }
  window.__lgeLeaflet.then((L) => draw(L, host, data, setStateValue));
}

function icon(L, p, c) {
  const size = 22;
  const style = p.removed
    ? 'border:2px dashed ' + c.faint + ';background:' + c.white + ';color:' + c.muted
    : 'border:2px solid ' + c.white + ';background:' + (p.moved ? c.moved : c.accent) + ';color:' + c.white
      + ';box-shadow:0 1px 3px rgba(15, 23, 42, 0.35)';
  const mark = p.removed ? '&times;' : '';
  return L.divIcon({
    className: '', iconSize: [size, size], iconAnchor: [size / 2, size / 2],
    html: '<div style="width:' + size + 'px;height:' + size + 'px;border-radius:50%;box-sizing:border-box;display:flex;'
      + 'align-items:center;justify-content:center;font:600 13px Inter, sans-serif;cursor:pointer;' + style + '">'
      + mark + '</div>'
  });
}

function draw(L, host, data, setStateValue) {
  let ed = host.__lge;
  if (!ed || ed.key !== data.key) {
    if (ed) { ed.map.remove(); }
    const map = L.map(host, { scrollWheelZoom: false, zoomSnap: 0.25 });
    const t = data.tiles[0];
    const opts = { maxZoom: t.maxZoom, attribution: t.attr };
    if (t.subdomains) { opts.subdomains = t.subdomains; }
    L.tileLayer(t.url, opts).addTo(map);
    if (data.biz) {
      L.circleMarker([data.biz.lat, data.biz.lng], { radius: 22, color: data.colors.accent, weight: 3,
        fillColor: data.colors.accent, fillOpacity: 0.12, interactive: false }).addTo(map);
    }
    map.fitBounds(L.latLngBounds(data.points.map((p) => [p.lat, p.lng])), { padding: [36, 36] });
    ed = host.__lge = { key: data.key, map: map, markers: {}, points: [] };
  }
  ed.setState = setStateValue;
  ed.points = data.points.map((p) => Object.assign({}, p));
  ed.send = () => ed.setState('layout', { key: ed.key, points: ed.points });
  const spot = (p) => p.row + ':' + p.col;
  const find = (id) => ed.points.find((q) => spot(q) === id);
  const seen = {};
  ed.points.forEach((p) => {
    const id = spot(p);
    seen[id] = true;
    let m = ed.markers[id];
    if (!m) {
      m = L.marker([p.lat, p.lng], { draggable: true, keyboard: false, autoPan: true }).addTo(ed.map);
      m.on('dragend', () => {
        const q = find(id);
        const ll = m.getLatLng();
        q.lat = Number(ll.lat.toFixed(7));
        q.lng = Number(ll.lng.toFixed(7));
        q.moved = true;
        m.setIcon(icon(L, q, data.colors));
        ed.send();
      });
      m.on('click', () => {
        const q = find(id);
        q.removed = !q.removed;
        m.setIcon(icon(L, q, data.colors));
        if (q.removed) { m.dragging.disable(); } else { m.dragging.enable(); }
        ed.send();
      });
      ed.markers[id] = m;
    }
    m.setLatLng([p.lat, p.lng]);
    m.setIcon(icon(L, p, data.colors));
    if (p.removed) { m.dragging.disable(); } else { m.dragging.enable(); }
    m.unbindTooltip();
    const where = 'Row ' + (p.row + 1) + ', column ' + (p.col + 1);
    const what = p.removed ? ': left out. Click to bring it back.'
      : (p.moved ? ': moved. ' : '. ') + 'Drag to move, click to leave out.';
    m.bindTooltip(where + what, { direction: 'top', offset: [0, -12] });
  });
  Object.keys(ed.markers).forEach((id) => {
    if (!seen[id]) { ed.map.removeLayer(ed.markers[id]); delete ed.markers[id]; }
  });
  window.__lgeEditor = ed;  /* for the checks in tests: the open editor */
}
"""

NAME = "intrycks_grid_editor"
_MOUNT = {}


def editor():
    """The map component, registered with the running app the first time a page needs it (registering at import
    would go to whichever app was running then, like a test's)."""
    from streamlit.runtime import Runtime
    registered = Runtime.exists() and Runtime.instance().bidi_component_registry.get(NAME) is not None
    if not registered or "mount" not in _MOUNT:
        _MOUNT["mount"] = st.components.v2.component(NAME, js=JS, isolate_styles=False)
    return _MOUNT["mount"]


def layout(business, settings):
    """This business and grid's layout: the edited one if the user changed it, else the square grid."""
    key = lg.layout_key(business, settings)
    saved = st.session_state.get(LAYOUT)
    if not saved or saved.get("key") != key:
        saved = {"key": key, "points": lg.default_layout(business, settings), "business": business}
        st.session_state[LAYOUT] = saved
    return saved["points"]


def reset():
    st.session_state.pop(LAYOUT, None)


def toggle_centre():
    saved = st.session_state.get(LAYOUT)
    if saved:
        saved["points"] = lg.leave_out_centre(saved["points"])


def take(saved, sent):
    """Keep the layout the map sent, if it's for the grid shown and passes lg.apply_edit's checks. True if kept."""
    if not sent or not saved or sent.get("key") != saved["key"]:
        return False
    points = lg.apply_edit(saved["points"], sent.get("points"), saved["business"])
    if points is None:
        return False
    saved["points"] = points
    return True


def edited():
    """The map's callback: it sent a new layout."""
    value = st.session_state.get(EDITOR)
    sent = value.get("layout") if hasattr(value, "get") else getattr(value, "layout", None)
    take(st.session_state.get(LAYOUT), sent)


def show(business, settings, points):
    """The editable map, with its buttons and a line saying what changed."""
    key = lg.layout_key(business, settings)
    colors = {"accent": ui.ACCENT, "moved": ui.ACCENT_PRESS, "white": ui.WHITE, "faint": ui.FAINT, "muted": ui.MUTED,
              "line": ui.LINE}
    data = {"key": key, "points": points, "tiles": lg_report.tile_layers(), "colors": colors, "height": HEIGHT,
            "radius": ui.RADIUS_CTRL, "leaflet": STATIC,
            "biz": {"lat": business["lat"], "lng": business["lng"]} if business.get("lat") is not None else None}
    ui.hint("Drag a point to search from somewhere else, or click it to leave it out of the scan (click again to "
            "bring it back). Each point left out is one search fewer.")
    editor()(key=EDITOR, data=data, default={"layout": None}, on_layout_change=edited, height=HEIGHT + 2)
    moved, removed = lg.layout_counts(points)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(lg.layout_text(points) or f"The square grid: {len(points)} points.")
        size = settings["size"]
        mid = int((size - 1) / 2)
        centre_out = any(p.get("removed") and (p["row"], p["col"]) == (mid, mid) for p in points)
        st.button("Bring back the centre point" if centre_out else "Leave out the centre point", key="lg_centre",
                  type="tertiary", on_click=toggle_centre, icon=":material/filter_center_focus:")
        st.button("Back to the square grid", key="lg_layout_reset", type="tertiary", on_click=reset,
                  icon=":material/restart_alt:", disabled=not (moved or removed))
