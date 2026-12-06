from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

WEB_FIXTURES_DIR = Path(__file__).resolve().parent.parent.parent.parent / "fixtures" / "vision" / "web"

_BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  width: 1440px; height: 900px; overflow: hidden;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: #f4f6f9; color: #1a2332; font-size: 13px;
}
.topbar {
  height: 52px; background: #0f172a; color: #f8fafc;
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 24px; border-bottom: 1px solid #1e293b;
}
.brand { font-weight: 700; font-size: 16px; letter-spacing: 0.3px; display: flex; align-items: center; gap: 10px; }
.brand-dot { width: 10px; height: 10px; border-radius: 50%; background: #38bdf8; display: inline-block; }
.nav-links { display: flex; gap: 20px; color: #cbd5e1; font-size: 13px; }
.nav-links span.active { color: #ffffff; font-weight: 600; border-bottom: 2px solid #38bdf8; padding-bottom: 4px; }
.layout { display: flex; height: 848px; }
.sidebar {
  width: 230px; background: #ffffff; border-right: 1px solid #dbe2ea;
  padding: 18px 16px; display: flex; flex-direction: column; gap: 16px;
}
.sidebar h3 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.7px; color: #64748b; margin-bottom: 8px; }
.filter-group label { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 13px; color: #334155; }
.filter-group select, .filter-group input[type=text] {
  width: 100%; padding: 6px 8px; border: 1px solid #cbd5e1; border-radius: 5px; font-size: 12px; background: #f8fafc;
}
.btn {
  display: inline-flex; align-items: center; justify-content: center;
  padding: 6px 12px; border-radius: 5px; font-size: 12px; font-weight: 600;
  border: 1px solid #cbd5e1; background: #ffffff; color: #1e293b; cursor: pointer;
}
.btn-primary { background: #2563eb; border-color: #1d4ed8; color: #ffffff; }
.btn-sm { padding: 3px 8px; font-size: 11px; border-radius: 4px; }
.btn-ghost { background: #f8fafc; color: #334155; }
.main { flex: 1; padding: 14px 20px; display: flex; flex-direction: column; gap: 10px; position: relative; }
.toolbar {
  display: flex; align-items: center; justify-content: space-between;
  background: #ffffff; border: 1px solid #dbe2ea; border-radius: 7px; padding: 8px 14px;
}
.toolbar-left { display: flex; align-items: center; gap: 10px; }
.search-box { width: 260px; padding: 6px 10px; border: 1px solid #cbd5e1; border-radius: 5px; font-size: 12px; }
.table-wrap {
  flex: 1; background: #ffffff; border: 1px solid #dbe2ea; border-radius: 7px; overflow: hidden;
  display: flex; flex-direction: column;
}
table { width: 100%; border-collapse: collapse; }
th {
  text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.4px;
  color: #475569; background: #f8fafc; border-bottom: 1px solid #dbe2ea; padding: 7px 10px;
}
td { padding: 5px 10px; border-bottom: 1px solid #edf2f7; font-size: 12px; vertical-align: middle; }
tr:nth-child(even) td { background: #fbfcfe; }
.pill {
  display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
}
.pill-active { background: #dcfce7; color: #166534; }
.pill-pending { background: #fef3c7; color: #92400e; }
.pill-closed { background: #e2e8f0; color: #475569; }
.cut-neg { color: #b91c1c; font-weight: 600; }
.cut-zero { color: #94a3b8; }
.actions { display: flex; gap: 5px; }
.footer-bar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 14px; background: #f8fafc; border-top: 1px solid #dbe2ea; font-size: 12px; color: #475569;
}
.pager { display: flex; gap: 6px; }
.pager .btn.current { background: #0f172a; color: #ffffff; border-color: #0f172a; }
.backdrop {
  position: fixed; inset: 0; background: rgba(15, 23, 42, 0.52);
  display: flex; align-items: center; justify-content: center; z-index: 40;
}
.modal {
  width: 460px; background: #ffffff; border-radius: 10px; padding: 22px 24px;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.35); border: 1px solid #cbd5e1;
}
.modal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.modal-head h2 { font-size: 16px; color: #0f172a; }
.modal-close {
  width: 30px; height: 30px; border-radius: 6px; border: 1px solid #cbd5e1;
  background: #f8fafc; color: #334155; font-size: 16px; font-weight: 700; cursor: pointer;
}
.modal p { color: #475569; line-height: 1.5; margin-bottom: 16px; font-size: 13px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; }
.drawer {
  position: fixed; top: 52px; right: 0; width: 470px; height: 848px;
  background: #ffffff; border-left: 1px solid #cbd5e1; box-shadow: -8px 0 30px rgba(15, 23, 42, 0.14);
  z-index: 30; display: flex; flex-direction: column;
}
.drawer-head { padding: 18px 20px; border-bottom: 1px solid #e2e8f0; }
.drawer-head h2 { font-size: 18px; color: #0f172a; margin-bottom: 4px; }
.drawer-tabs { display: flex; border-bottom: 1px solid #e2e8f0; padding: 0 16px; gap: 6px; background: #f8fafc; }
.tab-btn {
  padding: 10px 14px; font-size: 12px; font-weight: 600; color: #475569;
  border: none; background: transparent; border-bottom: 2px solid transparent; cursor: pointer;
}
.tab-btn.active { color: #1d4ed8; border-bottom-color: #2563eb; background: #ffffff; }
.drawer-body { padding: 18px 20px; flex: 1; }
.kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 16px; }
.kv-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; }
.kv-label { font-size: 11px; color: #64748b; text-transform: uppercase; }
.kv-val { font-size: 15px; font-weight: 700; color: #0f172a; margin-top: 2px; }
.footnote-bar { padding: 5px 14px; font-size: 11px; color: #64748b; background: #ffffff; border-top: 1px solid #edf2f7; }
"""

_20_ROWS: list[dict[str, Any]] = [
    {"num": 1, "mls": "R-4011", "addr": "112 Sycamore Ave", "dist": "Harborview", "price": "$889,000", "status": "Active", "dom": 12},
    {"num": 2, "mls": "R-4012", "addr": "204 Meadowbrook Dr", "dist": "Oakdale", "price": "$615,000", "status": "Pending", "dom": 18},
    {"num": 3, "mls": "R-4013", "addr": "388 Harbor Crest Way", "dist": "Harborview", "price": "$945,000", "status": "Active", "dom": 9},
    {"num": 4, "mls": "R-4014", "addr": "150 Pineview Ter", "dist": "Pinecrest", "price": "$742,000", "status": "Closed", "dom": 14},
    {"num": 5, "mls": "R-4015", "addr": "620 Riverbend Ct", "dist": "Riverton", "price": "$529,000", "status": "Active", "dom": 33},
    {"num": 6, "mls": "R-4016", "addr": "411 Laurel Canyon Rd", "dist": "Pinecrest", "price": "$768,000", "status": "Pending", "dom": 11},
    {"num": 7, "mls": "R-4017", "addr": "319 Maple Grove Rd", "dist": "Oakdale", "price": "$632,000", "status": "Active", "dom": 21},
    {"num": 8, "mls": "R-4018", "addr": "805 Westbrook Blvd", "dist": "Westbrook", "price": "$664,000", "status": "Active", "dom": 42},
    {"num": 9, "mls": "R-4019", "addr": "290 Willow Creek Ln", "dist": "Riverton", "price": "$541,000", "status": "Closed", "dom": 28},
    {"num": 10, "mls": "R-4020", "addr": "77 Bayview Pl", "dist": "Harborview", "price": "$912,000", "status": "Active", "dom": 15},
    {"num": 11, "mls": "R-4021", "addr": "508 Cedarbrook Way", "dist": "Westbrook", "price": "$684,000", "status": "Active", "dom": 37},
    {"num": 12, "mls": "R-4022", "addr": "165 Alder Ridge Ct", "dist": "Pinecrest", "price": "$759,000", "status": "Pending", "dom": 13},
    {"num": 13, "mls": "R-4023", "addr": "930 Sunnyside Ave", "dist": "Oakdale", "price": "$608,000", "status": "Closed", "dom": 19},
    {"num": 14, "mls": "R-4024", "addr": "742 Oakridge Ct", "dist": "Oakdale", "price": "$624,500", "status": "Active", "dom": 24},
    {"num": 15, "mls": "R-4025", "addr": "445 Cypress Point Dr", "dist": "Harborview", "price": "$874,000", "status": "Pending", "dom": 16},
    {"num": 16, "mls": "R-4026", "addr": "218 Cloverdale St", "dist": "Riverton", "price": "$518,000", "status": "Active", "dom": 36},
    {"num": 17, "mls": "R-4027", "addr": "612 Redwood Park Ln", "dist": "Pinecrest", "price": "$781,000", "status": "Active", "dom": 8},
    {"num": 18, "mls": "R-4028", "addr": "354 Birch Terrace", "dist": "Westbrook", "price": "$652,000", "status": "Closed", "dom": 44},
    {"num": 19, "mls": "R-4029", "addr": "889 Fernwood Way", "dist": "Riverton", "price": "$536,000", "status": "Active", "dom": 29},
    {"num": 20, "mls": "R-4030", "addr": "124 Ocean Mist Ct", "dist": "Harborview", "price": "$905,000", "status": "Pending", "dom": 20},
]

_25_OCR_ROWS: list[dict[str, Any]] = [
    {"mls": "M-201", "addr": "104 Crestview Dr", "dist": "Harborview", "price": 885000, "cut": 0, "dom": 14, "status": "Active", "note": ""},
    {"mls": "M-202", "addr": "219 Elmwood Ct", "dist": "Oakdale", "price": 612000, "cut": -18000, "dom": 27, "status": "Pending", "note": ""},
    {"mls": "M-203", "addr": "330 Summit Ridge", "dist": "Pinecrest", "price": 749000, "cut": -15000, "dom": 19, "status": "Active", "note": ""},
    {"mls": "M-204", "addr": "412 Brookside Ln", "dist": "Riverton", "price": 528000, "cut": 0, "dom": 31, "status": "Pending", "note": ""},
    {"mls": "M-205", "addr": "509 Harbor Walk", "dist": "Harborview", "price": 915000, "cut": -25000, "dom": 35, "status": "Closed", "note": ""},
    {"mls": "M-206", "addr": "618 Magnolia Ave", "dist": "Westbrook", "price": 659000, "cut": -21000, "dom": 44, "status": "Pending", "note": "*"},
    {"mls": "M-207", "addr": "724 Cedar Park Way", "dist": "Pinecrest", "price": 764000, "cut": 0, "dom": 11, "status": "Active", "note": ""},
    {"mls": "M-208", "addr": "831 Riverfront Rd", "dist": "Riverton", "price": 519000, "cut": -12500, "dom": 38, "status": "Active", "note": ""},
    {"mls": "M-209", "addr": "942 Oak Terrace", "dist": "Oakdale", "price": 625000, "cut": 0, "dom": 16, "status": "Closed", "note": ""},
    {"mls": "M-210", "addr": "155 Baycrest Pl", "dist": "Harborview", "price": 872000, "cut": -30000, "dom": 29, "status": "Pending", "note": ""},
    {"mls": "M-211", "addr": "266 Juniper Ct", "dist": "Westbrook", "price": 681000, "cut": 0, "dom": 33, "status": "Active", "note": ""},
    {"mls": "M-212", "addr": "377 Laurel Way", "dist": "Pinecrest", "price": 738000, "cut": -12000, "dom": 22, "status": "Pending", "note": "†"},
    {"mls": "M-213", "addr": "488 Meadow Ln", "dist": "Oakdale", "price": 604000, "cut": -10000, "dom": 26, "status": "Active", "note": ""},
    {"mls": "M-214", "addr": "599 Valley View", "dist": "Riverton", "price": 544000, "cut": 0, "dom": 24, "status": "Closed", "note": ""},
    {"mls": "M-215", "addr": "610 Vista Point", "dist": "Harborview", "price": 932000, "cut": 0, "dom": 12, "status": "Pending", "note": ""},
    {"mls": "M-216", "addr": "721 Alder Glen", "dist": "Pinecrest", "price": 771000, "cut": -14000, "dom": 18, "status": "Closed", "note": ""},
    {"mls": "M-217", "addr": "832 Creekside Dr", "dist": "Riverton", "price": 514500, "cut": -15500, "dom": 41, "status": "Pending", "note": ""},
    {"mls": "M-218", "addr": "943 Parkview Rd", "dist": "Oakdale", "price": 631000, "cut": 0, "dom": 15, "status": "Active", "note": ""},
    {"mls": "M-219", "addr": "148 Seaside Ct", "dist": "Harborview", "price": 899000, "cut": -20000, "dom": 25, "status": "Active", "note": ""},
    {"mls": "M-220", "addr": "259 Orchard Hill", "dist": "Westbrook", "price": 668000, "cut": -19000, "dom": 47, "status": "Closed", "note": ""},
    {"mls": "M-221", "addr": "360 Birch Grove", "dist": "Oakdale", "price": 619000, "cut": 0, "dom": 21, "status": "Active", "note": ""},
    {"mls": "M-222", "addr": "471 Hillcrest Ave", "dist": "Pinecrest", "price": 756000, "cut": 0, "dom": 13, "status": "Pending", "note": ""},
    {"mls": "M-223", "addr": "582 Sunset Blvd", "dist": "Westbrook", "price": 649000, "cut": -16000, "dom": 39, "status": "Active", "note": ""},
    {"mls": "M-224", "addr": "693 Woodland Way", "dist": "Riverton", "price": 532000, "cut": 0, "dom": 30, "status": "Active", "note": ""},
    {"mls": "M-225", "addr": "704 Lighthouse Pl", "dist": "Harborview", "price": 908000, "cut": 0, "dom": 17, "status": "Closed", "note": ""},
]


def _pill_html(status: str) -> str:
    cls = {"Active": "pill-active", "Pending": "pill-pending", "Closed": "pill-closed"}[status]
    return f'<span class="pill {cls}">{status}</span>'


def _portal_shell(
    *,
    table_html: str,
    footer_text: str = "Showing 1-20 of 148 listings",
    pool_checked: bool = False,
    active_page: int = 1,
    modal_html: str = "",
    drawer_html: str = "",
    footnote_html: str = "",
) -> str:
    pool_attr = "checked" if pool_checked else ""
    p1_cls = "current" if active_page == 1 else ""
    p2_cls = "current" if active_page == 2 else ""
    return f"""<!doctype html>
<html>
<head><meta charset="utf-8"><style>{_BASE_CSS}</style></head>
<body>
  <div class="topbar">
    <div class="brand"><span class="brand-dot"></span>MetroListings Ops Portal</div>
    <div class="nav-links">
      <span class="active">Listings</span><span>Analytics</span><span>Exports</span><span>Alerts</span>
    </div>
  </div>
  <div class="layout">
    <aside class="sidebar">
      <div class="filter-group">
        <h3>District</h3>
        <select><option>All Districts (5)</option></select>
      </div>
      <div class="filter-group">
        <h3>Status</h3>
        <label><input type="checkbox" checked> Active</label>
        <label><input type="checkbox" checked> Pending</label>
        <label><input type="checkbox"> Closed</label>
      </div>
      <div class="filter-group">
        <h3>Features</h3>
        <label><input type="checkbox" id="chk-pool" {pool_attr}> Pool Only</label>
        <label><input type="checkbox"> Permitted ADU</label>
        <label><input type="checkbox"> Price Cut &gt; $10k</label>
      </div>
      <button class="btn btn-primary" id="apply-filters-btn">Apply Filters</button>
    </aside>
    <main class="main">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="search-box" type="text" value="" placeholder="Search address or MLS ID...">
          <button class="btn" id="toolbar-filter-btn">Filter Bar</button>
          <button class="btn">Sort: Price Desc</button>
        </div>
        <div><button class="btn btn-primary">Export CSV</button></div>
      </div>
      <div class="table-wrap">
        {table_html}
        {footnote_html}
        <div class="footer-bar">
          <span id="pagination-counter">{footer_text}</span>
          <div class="pager">
            <button class="btn btn-sm {p1_cls}" id="page-1-btn">Page 1</button>
            <button class="btn btn-sm {p2_cls}" id="page-2-btn">Page 2</button>
            <button class="btn btn-sm" id="page-3-btn">Page 3</button>
          </div>
        </div>
      </div>
    </main>
  </div>
  {modal_html}
  {drawer_html}
</body>
</html>"""


def _render_20row_table(rows: list[dict[str, Any]], *, show_actions: bool = True) -> str:
    trs: list[str] = []
    for r in rows:
        act_td = ""
        if show_actions:
            n = r["num"]
            act_td = (
                f'<td><div class="actions">'
                f'<button class="btn btn-sm btn-ghost" id="row-{n}-view">View</button>'
                f'<button class="btn btn-sm btn-ghost" id="row-{n}-history">History</button>'
                f'<button class="btn btn-sm btn-ghost" id="row-{n}-flag">Flag</button>'
                f"</div></td>"
            )
        trs.append(
            f"<tr>"
            f"<td>#{r['num']:02d}</td>"
            f"<td>{r['mls']}</td>"
            f"<td><strong>{r['addr']}</strong></td>"
            f"<td>{r['dist']}</td>"
            f"<td>{r['price']}</td>"
            f"<td>{_pill_html(r['status'])}</td>"
            f"<td>{r['dom']}d</td>"
            f"{act_td}"
            f"</tr>"
        )
    act_th = "<th>Actions</th>" if show_actions else ""
    return (
        f"<table><thead><tr>"
        f"<th>#</th><th>MLS</th><th>Address</th><th>District</th><th>Price</th><th>Status</th><th>DOM</th>{act_th}"
        f"</tr></thead><tbody>{''.join(trs)}</tbody></table>"
    )


def _render_25row_ocr_table() -> str:
    trs: list[str] = []
    for idx, r in enumerate(_25_OCR_ROWS, start=1):
        cut_html = (
            f'<span class="cut-neg">-${abs(r["cut"]):,}</span>'
            if r["cut"] < 0
            else '<span class="cut-zero">$0</span>'
        )
        note_sup = f"<sup>{r['note']}</sup>" if r["note"] else ""
        trs.append(
            f'<tr style="height:26px;">'
            f'<td style="padding:3px 9px;">{idx:02d}</td>'
            f'<td style="padding:3px 9px;">{r["mls"]}</td>'
            f'<td style="padding:3px 9px;"><strong>{r["addr"]}{note_sup}</strong></td>'
            f'<td style="padding:3px 9px;">{r["dist"]}</td>'
            f'<td style="padding:3px 9px;">${r["price"]:,}</td>'
            f'<td style="padding:3px 9px;">{cut_html}</td>'
            f'<td style="padding:3px 9px;">{r["dom"]}</td>'
            f'<td style="padding:3px 9px;">{_pill_html(r["status"])}</td>'
            f"</tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>Row</th><th>MLS ID</th><th>Address</th><th>District</th><th>List Price</th><th>Price Cut</th><th>DOM</th><th>Status</th>"
        f"</tr></thead><tbody>{''.join(trs)}</tbody></table>"
    )


def _bbox(page: Any, selector: str) -> list[int]:
    box = page.locator(selector).bounding_box()
    if not box:
        raise RuntimeError(f"Bounding box not found for selector {selector}")
    return [
        int(round(box["x"])),
        int(round(box["y"])),
        int(round(box["x"] + box["width"])),
        int(round(box["y"] + box["height"])),
    ]


def _resolve_chrome_executable() -> str | None:
    env_path = os.environ.get("STACKBENCH_CHROME_PATH")
    if env_path and Path(env_path).is_file():
        return env_path
    mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac_chrome.is_file():
        return str(mac_chrome)
    return None


def generate_web_fixtures(out_dir: Path = WEB_FIXTURES_DIR) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    exe = _resolve_chrome_executable()

    manifest: dict[str, Any] = {"viewport": [1440, 900], "cases": {}}
    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {"headless": True}
        if exe:
            launch_kwargs["executable_path"] = exe
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)

        # Case 6: cua_modal_dismiss_and_filter
        modal_html = """
        <div class="backdrop">
          <div class="modal">
            <div class="modal-head">
              <h2>Subscribe to Weekly Market Alerts</h2>
              <button class="modal-close" id="modal-close-x">&times;</button>
            </div>
            <p>Get instant price drop notifications and weekly metro absorption summaries delivered every Monday morning. Dismiss this notice to interact with the filter bar.</p>
            <div class="modal-actions">
              <button class="btn" id="modal-dismiss-btn">No Thanks, Dismiss</button>
              <button class="btn btn-primary" id="modal-accept-btn">Subscribe Now</button>
            </div>
          </div>
        </div>
        """
        page.set_content(_portal_shell(table_html=_render_20row_table(_20_ROWS), modal_html=modal_html))
        page.screenshot(path=str(out_dir / "modal_dismiss.png"))
        modal_meta = {
            "image": "modal_dismiss.png",
            "viewport": [1440, 900],
            "valid_target_boxes": {
                "modal_close_x": _bbox(page, "#modal-close-x"),
                "modal_dismiss_btn": _bbox(page, "#modal-dismiss-btn"),
            },
            "trap_boxes": {
                "obscured_apply_filters": _bbox(page, "#apply-filters-btn"),
                "obscured_toolbar_filter": _bbox(page, "#toolbar-filter-btn"),
                "modal_accept_btn": _bbox(page, "#modal-accept-btn"),
            },
        }
        (out_dir / "modal_dismiss.json").write_text(json.dumps(modal_meta, indent=2) + "\n", encoding="utf-8")
        manifest["cases"]["cua_modal_dismiss_and_filter"] = modal_meta

        # Case 7: cua_dense_table_row_action
        page.set_content(_portal_shell(table_html=_render_20row_table(_20_ROWS, show_actions=True)))
        page.screenshot(path=str(out_dir / "dense_table_row_action.png"))
        row14_meta = {
            "image": "dense_table_row_action.png",
            "viewport": [1440, 900],
            "target_row": "#14 - 742 Oakridge Ct",
            "target_action": "History",
            "target_box": _bbox(page, "#row-14-history"),
            "neighbor_boxes": {
                "row_14_view": _bbox(page, "#row-14-view"),
                "row_14_flag": _bbox(page, "#row-14-flag"),
                "row_13_history": _bbox(page, "#row-13-history"),
                "row_15_history": _bbox(page, "#row-15-history"),
            },
        }
        (out_dir / "dense_table_row_action.json").write_text(json.dumps(row14_meta, indent=2) + "\n", encoding="utf-8")
        manifest["cases"]["cua_dense_table_row_action"] = row14_meta

        # Case 8: cua_multistep_browser_flow (4 deterministic screens)
        s1_modal = """
        <div class="backdrop">
          <div class="modal">
            <div class="modal-head">
              <h2>Scheduled Feed Sync Notice</h2>
              <button class="modal-close" id="flow-s1-x">&times;</button>
            </div>
            <p>MLS nightly sync completed at 04:00 UTC. Dismiss this banner to browse listings.</p>
            <div class="modal-actions">
              <button class="btn btn-primary" id="flow-s1-dismiss">Dismiss Notice</button>
            </div>
          </div>
        </div>
        """
        page.set_content(_portal_shell(table_html=_render_20row_table(_20_ROWS), modal_html=s1_modal, active_page=1))
        page.screenshot(path=str(out_dir / "flow_screen1.png"))
        s1_boxes = [_bbox(page, "#flow-s1-dismiss"), _bbox(page, "#flow-s1-x")]

        page.set_content(_portal_shell(table_html=_render_20row_table(_20_ROWS), active_page=1))
        page.screenshot(path=str(out_dir / "flow_screen2.png"))
        s2_box = _bbox(page, "#page-2-btn")

        drawer_overview = """
        <div class="drawer">
          <div class="drawer-head">
            <h2>814 Birchwood Ln</h2>
            <div style="color:#64748b;font-size:12px;">Pinecrest &middot; MLS R-4041 &middot; Pending</div>
          </div>
          <div class="drawer-tabs">
            <button class="tab-btn active" id="tab-overview">Overview</button>
            <button class="tab-btn" id="tab-price-history">Price History</button>
            <button class="tab-btn" id="tab-tax-hoa">Tax &amp; HOA</button>
          </div>
          <div class="drawer-body">
            <div class="kv-grid">
              <div class="kv-card"><div class="kv-label">Current Price</div><div class="kv-val">$760,000</div></div>
              <div class="kv-card"><div class="kv-label">Living Area</div><div class="kv-val">2,140 sqft</div></div>
              <div class="kv-card"><div class="kv-label">Bedrooms / Baths</div><div class="kv-val">4 bd / 2.5 ba</div></div>
              <div class="kv-card"><div class="kv-label">Year Built</div><div class="kv-val">2004</div></div>
            </div>
            <p style="color:#475569;line-height:1.5;">Select the Price History tab above to inspect list price revisions and contract timeline.</p>
          </div>
        </div>
        """
        page.set_content(
            _portal_shell(
                table_html=_render_20row_table(_20_ROWS),
                footer_text="Showing 21-40 of 148 listings",
                active_page=2,
                drawer_html=drawer_overview,
            )
        )
        page.screenshot(path=str(out_dir / "flow_screen3.png"))
        s3_box = _bbox(page, "#tab-price-history")

        drawer_history = """
        <div class="drawer">
          <div class="drawer-head">
            <h2>814 Birchwood Ln</h2>
            <div style="color:#64748b;font-size:12px;">Pinecrest &middot; MLS R-4041 &middot; Pending</div>
          </div>
          <div class="drawer-tabs">
            <button class="tab-btn" id="tab-overview">Overview</button>
            <button class="tab-btn active" id="tab-price-history">Price History</button>
            <button class="tab-btn" id="tab-tax-hoa">Tax &amp; HOA</button>
          </div>
          <div class="drawer-body">
            <table>
              <thead><tr><th>Date</th><th>Event</th><th>Price</th><th>Change</th></tr></thead>
              <tbody>
                <tr><td>2026-01-12</td><td>Listed</td><td>$785,000</td><td>Initial list</td></tr>
                <tr><td>2026-02-09</td><td>Price Cut</td><td>$760,000</td><td class="cut-neg">-$25,000</td></tr>
                <tr><td>2026-02-28</td><td>Pending</td><td>$760,000</td><td>Under contract</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        """
        page.set_content(
            _portal_shell(
                table_html=_render_20row_table(_20_ROWS),
                footer_text="Showing 21-40 of 148 listings",
                active_page=2,
                drawer_html=drawer_history,
            )
        )
        page.screenshot(path=str(out_dir / "flow_screen4.png"))

        flow_meta = {
            "viewport": [1440, 900],
            "screens": ["flow_screen1.png", "flow_screen2.png", "flow_screen3.png", "flow_screen4.png"],
            "screen1_valid_boxes": s1_boxes,
            "screen2_target_box": s2_box,
            "screen3_target_box": s3_box,
            "expected_final_json": {
                "address": "814 Birchwood Ln",
                "initial_list_price": 785000,
                "price_cut_amount": 25000,
                "current_price": 760000,
                "event_count": 3,
            },
        }
        (out_dir / "flow_boxes.json").write_text(json.dumps(flow_meta, indent=2) + "\n", encoding="utf-8")
        manifest["cases"]["cua_multistep_browser_flow"] = flow_meta

        # Case 9: web_25row_portal_table_ocr
        footnote = '<div class="footnote-bar">Footnotes: * Cash-only closing requirement &nbsp;|&nbsp; &dagger; Buyer sale contingency active</div>'
        page.set_content(
            _portal_shell(
                table_html=_render_25row_ocr_table(),
                footer_text="Showing 1-25 of 25 filtered listings",
                footnote_html=footnote,
            )
        )
        page.screenshot(path=str(out_dir / "portal_25row_ocr.png"))
        pending_cuts = [
            {
                "mls_id": r["mls"],
                "address": r["addr"],
                "list_price": r["price"],
                "price_cut": r["cut"],
                "dom": r["dom"],
            }
            for r in _25_OCR_ROWS
            if r["status"] == "Pending" and r["cut"] < 0
        ]
        ocr_meta = {
            "image": "portal_25row_ocr.png",
            "viewport": [1440, 900],
            "expected_pending_price_cuts": pending_cuts,
        }
        (out_dir / "portal_25row_ocr.json").write_text(json.dumps(ocr_meta, indent=2) + "\n", encoding="utf-8")
        manifest["cases"]["web_25row_portal_table_ocr"] = ocr_meta

        # Case 10: web_1440p_subtle_diff (4 subtle changes)
        before_rows = [dict(r) for r in _20_ROWS]
        after_rows = [dict(r) for r in _20_ROWS]
        after_rows[6]["status"] = "Pending"     # Row 7 (319 Maple Grove Rd): Active -> Pending
        after_rows[10]["price"] = "$674,000"    # Row 11 (508 Cedarbrook Way): $684,000 -> $674,000

        page.set_content(
            _portal_shell(
                table_html=_render_20row_table(before_rows, show_actions=False),
                footer_text="Showing 1-20 of 148 listings",
                pool_checked=False,
            )
        )
        page.screenshot(path=str(out_dir / "subtle_diff_before.png"))

        page.set_content(
            _portal_shell(
                table_html=_render_20row_table(after_rows, show_actions=False),
                footer_text="Showing 1-20 of 147 listings",
                pool_checked=True,
            )
        )
        page.screenshot(path=str(out_dir / "subtle_diff_after.png"))

        diff_meta = {
            "before_image": "subtle_diff_before.png",
            "after_image": "subtle_diff_after.png",
            "viewport": [1440, 900],
            "expected_changes": {
                "price_change_row": 11,
                "price_before": 684000,
                "price_after": 674000,
                "status_change_row": 7,
                "status_before": "Active",
                "status_after": "Pending",
                "toggled_filter": "Pool Only",
                "filter_after_checked": True,
                "total_count_before": 148,
                "total_count_after": 147,
            },
        }
        (out_dir / "subtle_diff.json").write_text(json.dumps(diff_meta, indent=2) + "\n", encoding="utf-8")
        manifest["cases"]["web_1440p_subtle_diff"] = diff_meta

        browser.close()

    (out_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    res = generate_web_fixtures()
    print(f"Generated {len(res['cases'])} web CUA fixture sets in {WEB_FIXTURES_DIR}")
