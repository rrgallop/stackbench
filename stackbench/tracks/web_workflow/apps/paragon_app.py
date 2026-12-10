from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Query, Response
from fastapi.responses import HTMLResponse

from stackbench.tracks.web_workflow.dataset import (
    PARAGON_CITIES,
    PARAGON_CLASSES,
    PARAGON_EXPORT_FORMATS,
    PARAGON_MUST_HAVE_FEATURES,
    PARAGON_MUST_NOT_HAVE_FEATURES,
    PARAGON_STATUSES,
    PARAGON_SUBTYPES,
    ParagonListing,
    filter_paragon_listings,
    generate_paragon_listings,
    render_paragon_csv,
)


@dataclass
class ParagonAppState:
    listings: list[ParagonListing] = field(default_factory=lambda: generate_paragon_listings(seed=42))
    exports: list[dict[str, Any]] = field(default_factory=list)
    search_history: list[dict[str, Any]] = field(default_factory=list)


def _split_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def _parse_int(raw: str | None) -> int | None:
    if raw is None or not str(raw).strip():
        return None
    cleaned = str(raw).replace("$", "").replace(",", "").strip()
    try:
        return int(float(cleaned))
    except ValueError:
        return None


def _parse_float(raw: str | None) -> float | None:
    if raw is None or not str(raw).strip():
        return None
    cleaned = str(raw).replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _paragon_html(bootstrap: dict[str, Any]) -> str:
    boot_json = json.dumps(bootstrap, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1440, initial-scale=1.0" />
<title>Paragon MLS — CRMLS Workspace</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    font-family: "Segoe UI", Tahoma, -apple-system, BlinkMacSystemFont, Roboto, Arial, sans-serif;
    font-size: 12px;
    color: #1e293b;
    background: #e6ecf2;
  }}

  /* Top Paragon Dark Navy Bar */
  .top-nav {{
    background: linear-gradient(180deg, #17497d 0%, #0f345c 100%);
    color: #fff;
    height: 54px;
    display: flex;
    align-items: center;
    padding: 0 12px;
    gap: 2px;
    border-bottom: 2px solid #0a223d;
    position: sticky;
    top: 0;
    z-index: 40;
  }}
  .brand {{
    display: flex;
    flex-direction: column;
    padding: 0 14px 0 4px;
    border-right: 1px solid rgba(255,255,255,0.18);
    margin-right: 6px;
  }}
  .brand-main {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.02em;
    color: #fff;
  }}
  .brand-sub {{
    font-size: 10px;
    color: #93c5fd;
    letter-spacing: 0.05em;
  }}
  .nav-item {{
    position: relative;
  }}
  .nav-btn {{
    background: transparent;
    border: 1px solid transparent;
    color: #e2e8f0;
    padding: 6px 11px;
    border-radius: 3px;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    font-size: 11px;
    font-weight: 600;
    min-width: 64px;
  }}
  .nav-btn:hover, .nav-btn.active {{
    background: rgba(255,255,255,0.14);
    border-color: rgba(255,255,255,0.22);
    color: #fff;
  }}
  .nav-ico {{
    font-size: 14px;
    line-height: 1;
  }}
  .dropdown-menu {{
    position: absolute;
    top: 48px;
    left: 0;
    min-width: 220px;
    background: #fff;
    color: #1e293b;
    border: 1px solid #94a3b8;
    box-shadow: 0 8px 24px rgba(15,23,42,0.24);
    border-radius: 3px;
    padding: 4px 0;
    z-index: 90;
    display: none;
  }}
  .dropdown-menu.open {{ display: block; }}
  .dd-section {{
    font-size: 10px;
    font-weight: 700;
    color: #64748b;
    text-transform: uppercase;
    padding: 6px 12px 3px;
    border-top: 1px solid #e2e8f0;
    margin-top: 3px;
  }}
  .dd-section:first-child {{ border-top: none; margin-top: 0; }}
  .dd-item {{
    display: block;
    width: 100%;
    text-align: left;
    background: transparent;
    border: none;
    padding: 6px 14px;
    font-size: 12px;
    color: #1e293b;
    cursor: pointer;
  }}
  .dd-item:hover {{
    background: #dbeafe;
    color: #0f345c;
  }}

  .power-wrap {{
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .power-input {{
    width: 195px;
    height: 28px;
    border-radius: 3px;
    border: 1px solid #64748b;
    padding: 0 8px;
    font-size: 11.5px;
  }}
  .agent-badge {{
    font-size: 11px;
    color: #cbd5e1;
    border-left: 1px solid rgba(255,255,255,0.2);
    padding-left: 10px;
    line-height: 1.25;
  }}

  /* Workspace Tab Strip */
  .tab-strip {{
    background: #cfd9e4;
    border-bottom: 1px solid #94a3b8;
    display: flex;
    align-items: flex-end;
    padding: 4px 10px 0;
    gap: 4px;
    min-height: 31px;
  }}
  .ws-tab {{
    background: #dce4ee;
    border: 1px solid #94a3b8;
    border-bottom: none;
    border-radius: 4px 4px 0 0;
    padding: 5px 11px;
    font-size: 11.5px;
    font-weight: 600;
    color: #334155;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }}
  .ws-tab.active {{
    background: #f8fafc;
    color: #0f345c;
    padding-bottom: 6px;
    margin-bottom: -1px;
  }}
  .ws-close {{
    font-size: 11px;
    color: #64748b;
    border: none;
    background: transparent;
    cursor: pointer;
    padding: 0 2px;
  }}
  .ws-close:hover {{ color: #dc2626; }}

  /* Shared Buttons & Toolbars */
  .ribbon {{
    background: #f1f5f9;
    border-bottom: 1px solid #cbd5e1;
    padding: 7px 12px;
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .pg-btn {{
    background: linear-gradient(180deg, #ffffff 0%, #e2e8f0 100%);
    border: 1px solid #94a3b8;
    border-radius: 3px;
    padding: 5px 11px;
    font-size: 12px;
    font-weight: 600;
    color: #1e293b;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .pg-btn:hover {{ background: #e2e8f0; border-color: #64748b; }}
  .pg-btn.primary {{
    background: linear-gradient(180deg, #2563eb 0%, #1d4ed8 100%);
    color: #fff;
    border-color: #1e40af;
  }}
  .pg-btn.primary:hover {{ background: #1d4ed8; }}
  .pg-btn.green {{
    background: linear-gradient(180deg, #16a34a 0%, #15803d 100%);
    color: #fff;
    border-color: #166534;
  }}
  .count-pill {{
    background: #0f345c;
    color: #fff;
    font-family: Consolas, monospace;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 3px;
    font-size: 12px;
  }}

  /* Home Dashboard */
  .home-wrap {{
    padding: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .bulletin {{
    background: #fef3c7;
    border: 1px solid #f59e0b;
    border-radius: 4px;
    padding: 8px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    color: #78350f;
  }}
  .dash-grid {{
    display: grid;
    grid-template-columns: 1.1fr 1.1fr 0.9fr;
    gap: 12px;
  }}
  .widget {{
    background: #fff;
    border: 1px solid #b6c2d1;
    border-radius: 4px;
    overflow: hidden;
  }}
  .widget-head {{
    background: linear-gradient(180deg, #eef3f9 0%, #dbe4ef 100%);
    border-bottom: 1px solid #b6c2d1;
    padding: 6px 10px;
    font-weight: 700;
    color: #0f345c;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .widget-body {{ padding: 10px; }}
  .mm-table {{
    width: 100%;
    border-collapse: collapse;
  }}
  .mm-table td, .mm-table th {{
    padding: 5px 6px;
    border-bottom: 1px solid #e2e8f0;
    text-align: left;
  }}
  .mm-link {{
    color: #1d4ed8;
    text-decoration: underline;
    cursor: pointer;
    background: none;
    border: none;
    padding: 0;
    font-size: 12px;
  }}

  /* Residential Search Workspace */
  .search-layout {{
    display: grid;
    grid-template-columns: 1fr 270px;
    gap: 10px;
    padding: 10px 12px 24px;
    align-items: start;
  }}
  .criteria-panel {{
    background: #fff;
    border: 1px solid #b6c2d1;
    border-radius: 4px;
  }}
  .subtab-bar {{
    background: #e2e8f0;
    border-bottom: 1px solid #b6c2d1;
    display: flex;
    padding: 4px 8px 0;
    gap: 4px;
  }}
  .subtab-btn {{
    background: #f1f5f9;
    border: 1px solid #b6c2d1;
    border-bottom: none;
    border-radius: 3px 3px 0 0;
    padding: 5px 12px;
    font-size: 11.5px;
    font-weight: 600;
    color: #334155;
    cursor: pointer;
  }}
  .subtab-btn.active {{
    background: #fff;
    color: #0f345c;
    margin-bottom: -1px;
    padding-bottom: 6px;
  }}
  .section-bar {{
    background: #eef3f9;
    border-top: 1px solid #cbd5e1;
    border-bottom: 1px solid #cbd5e1;
    padding: 5px 10px;
    font-weight: 700;
    color: #0f345c;
    font-size: 12px;
    display: flex;
    justify-content: space-between;
  }}
  .criteria-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px 18px;
    padding: 10px 12px;
  }}
  .crit-row {{
    display: grid;
    grid-template-columns: 128px 82px 1fr;
    gap: 5px;
    align-items: center;
  }}
  .crit-row.wide {{
    grid-column: 1 / -1;
    grid-template-columns: 128px 82px 1fr;
    align-items: start;
  }}
  .crit-lbl {{
    font-weight: 600;
    color: #334155;
    text-align: right;
    padding-right: 4px;
    font-size: 11.5px;
  }}
  .op-sel {{
    height: 25px;
    border: 1px solid #94a3b8;
    border-radius: 2px;
    background: #f8fafc;
    font-size: 11px;
    padding: 0 3px;
  }}
  .field-in {{
    height: 25px;
    border: 1px solid #94a3b8;
    border-radius: 2px;
    padding: 2px 6px;
    font-size: 12px;
    width: 100%;
    background: #fff;
  }}
  .range-pair {{
    display: grid;
    grid-template-columns: 1fr 16px 1fr;
    align-items: center;
    gap: 4px;
  }}
  .check-strip {{
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
    padding: 3px 6px;
    border: 1px solid #cbd5e1;
    border-radius: 2px;
    background: #fafcff;
  }}
  .check-lbl {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11.5px;
    cursor: pointer;
    white-space: nowrap;
  }}
  .lookup-pair {{
    display: flex;
    gap: 4px;
    align-items: center;
  }}
  .lookup-btn {{
    height: 25px;
    padding: 0 8px;
    border: 1px solid #64748b;
    border-radius: 2px;
    background: #e2e8f0;
    cursor: pointer;
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .lookup-btn:hover {{ background: #cbd5e1; }}

  .features-split {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    padding: 10px 12px;
  }}
  .feat-box {{
    border: 1px solid #cbd5e1;
    border-radius: 3px;
    padding: 8px 10px;
    background: #fafcff;
  }}
  .feat-title {{
    font-weight: 700;
    font-size: 11.5px;
    margin-bottom: 6px;
    color: #0f345c;
  }}
  .feat-title.excl {{ color: #991b1b; }}
  .feat-checks {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 5px 8px;
  }}

  /* Criteria Summary Sidebar */
  .summary-panel {{
    background: #fff;
    border: 1px solid #b6c2d1;
    border-radius: 4px;
    position: sticky;
    top: 62px;
  }}
  .summary-list {{
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-height: 220px;
  }}
  .sum-item {{
    background: #f1f5f9;
    border-left: 3px solid #1d4ed8;
    padding: 5px 7px;
    font-size: 11.5px;
  }}
  .sum-item strong {{ color: #0f345c; }}

  /* Spreadsheet Results View */
  .results-subbar {{
    background: #e2e8f0;
    border-bottom: 1px solid #b6c2d1;
    padding: 5px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11.5px;
  }}
  .grid-wrap {{
    overflow: auto;
    background: #fff;
    max-height: 675px;
    border-bottom: 1px solid #94a3b8;
  }}
  .mls-grid {{
    width: 100%;
    border-collapse: collapse;
    font-size: 11.5px;
  }}
  .mls-grid th {{
    position: sticky;
    top: 0;
    background: linear-gradient(180deg, #eef3f9 0%, #d5e0ec 100%);
    border-bottom: 1px solid #94a3b8;
    border-right: 1px solid #cbd5e1;
    padding: 6px 7px;
    text-align: left;
    color: #0f345c;
    font-weight: 700;
    white-space: nowrap;
  }}
  .mls-grid th.sortable {{ cursor: pointer; }}
  .mls-grid th.sortable:hover {{ background: #cbd9ea; }}
  .mls-grid td {{
    border-bottom: 1px solid #e2e8f0;
    border-right: 1px solid #eef2f6;
    padding: 5px 7px;
    white-space: nowrap;
  }}
  .mls-grid tr:nth-child(even) td {{ background: #f8fafc; }}
  .mls-grid tr.checked td {{ background: #dbeafe; }}
  .st-badge {{
    display: inline-block;
    padding: 1px 6px;
    border-radius: 3px;
    font-size: 10.5px;
    font-weight: 700;
  }}
  .st-Active {{ background: #dcfce7; color: #166534; }}
  .st-Pending {{ background: #fef9c3; color: #854d0e; }}
  .st-Closed {{ background: #fee2e2; color: #991b1b; }}
  .st-Other {{ background: #e2e8f0; color: #334155; }}

  /* Modals */
  .modal-backdrop {{
    position: fixed;
    inset: 0;
    background: rgba(15,23,42,0.48);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 120;
  }}
  .modal-backdrop.open {{ display: flex; }}
  .modal-box {{
    background: #fff;
    border: 1px solid #64748b;
    border-radius: 4px;
    width: 480px;
    box-shadow: 0 16px 40px rgba(15,23,42,0.35);
    overflow: hidden;
  }}
  .modal-head {{
    background: linear-gradient(180deg, #17497d 0%, #0f345c 100%);
    color: #fff;
    padding: 9px 12px;
    font-weight: 700;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .modal-body {{
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .modal-foot {{
    background: #f1f5f9;
    border-top: 1px solid #cbd5e1;
    padding: 9px 14px;
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }}
  .toast {{
    position: fixed;
    right: 16px;
    bottom: 16px;
    background: #0f345c;
    color: #fff;
    padding: 9px 14px;
    border-radius: 4px;
    font-weight: 600;
    box-shadow: 0 8px 20px rgba(0,0,0,0.28);
    z-index: 150;
    display: none;
  }}
  .toast.open {{ display: block; }}
  .hidden {{ display: none !important; }}
</style>
</head>
<body>

<div class="top-nav">
  <div class="brand">
    <span class="brand-main">PARAGON 5</span>
    <span class="brand-sub">REGIONAL MLS</span>
  </div>

  <div class="nav-item">
    <button class="nav-btn active" id="nav-home" data-track-id="nav-home" onclick="switchTab('home')">
      <span class="nav-ico">&#8962;</span><span>Home</span>
    </button>
  </div>

  <div class="nav-item">
    <button class="nav-btn" id="nav-search" data-track-id="nav-search" onclick="toggleMenu('menu-search', event)">
      <span class="nav-ico">&#128269;</span><span>Search &#9662;</span>
    </button>
    <div class="dropdown-menu" id="menu-search">
      <div class="dd-section">By Property Class</div>
      <button class="dd-item" data-track-id="menu-search-residential" onclick="openSearchTab('Residential')">Residential</button>
      <button class="dd-item" data-track-id="menu-search-income" onclick="openSearchTab('Residential Income')">Residential Income</button>
      <button class="dd-item" data-track-id="menu-search-land" onclick="openSearchTab('Land')">Land</button>
      <button class="dd-item" data-track-id="menu-search-commercial" onclick="openSearchTab('Commercial')">Commercial</button>
      <div class="dd-section">Specialty Searches</div>
      <button class="dd-item" data-track-id="menu-search-hotsheet" onclick="openStubTab('Hot Sheet Search')">Hot Sheet</button>
      <button class="dd-item" data-track-id="menu-search-openhouse" onclick="openStubTab('Open House Search')">Open House</button>
      <button class="dd-item" data-track-id="menu-search-tour" onclick="openStubTab('Broker Tour')">Tour</button>
      <button class="dd-item" data-track-id="menu-search-saved" onclick="openStubTab('Saved Searches')">Saved Searches</button>
    </div>
  </div>

  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-listings" onclick="openStubTab('Listing Input & Maintenance')">
      <span class="nav-ico">&#127968;</span><span>Listings</span>
    </button>
  </div>
  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-contacts" onclick="openStubTab('Contacts & Collab Center')">
      <span class="nav-ico">&#128101;</span><span>Contacts</span>
    </button>
  </div>
  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-cma" onclick="openStubTab('CMA Presentation Builder')">
      <span class="nav-ico">&#128202;</span><span>CMA</span>
    </button>
  </div>
  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-tax" onclick="openStubTab('Tax & Public Records')">
      <span class="nav-ico">&#128196;</span><span>Tax</span>
    </button>
  </div>
  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-resources" onclick="openStubTab('Member Resources')">
      <span class="nav-ico">&#128218;</span><span>Resources</span>
    </button>
  </div>
  <div class="nav-item">
    <button class="nav-btn" data-track-id="nav-preferences" onclick="openStubTab('User Preferences')">
      <span class="nav-ico">&#9881;</span><span>Preferences</span>
    </button>
  </div>

  <div class="power-wrap">
    <input class="power-input" id="powerSearchInput" placeholder="Power Search: MLS#, Address..." />
    <button class="pg-btn" data-track-id="btn-power-search" onclick="runPowerSearch()">Go</button>
    <div class="agent-badge">
      <div><strong>Jordan Hayes</strong></div>
      <div>Summit Valley Realty</div>
    </div>
  </div>
</div>

<!-- Workspace Tab Strip -->
<div class="tab-strip" id="tabStrip"></div>

<!-- TAB: HOME DASHBOARD -->
<div id="view-home" class="home-wrap">
  <div class="bulletin" id="bulletinBanner">
    <div><strong>MLS System Bulletin:</strong> Scheduled nightly maintenance Sunday 1:00 AM - 2:30 AM PT. New RESO Data Dictionary 2.0 fields are live across all property classes.</div>
    <button class="pg-btn" data-track-id="btn-dismiss-bulletin" onclick="document.getElementById('bulletinBanner').classList.add('hidden')">Dismiss</button>
  </div>

  <div class="dash-grid">
    <div class="widget">
      <div class="widget-head"><span>Market Monitor (Last 7 Days)</span><span>All Areas</span></div>
      <div class="widget-body">
        <table class="mm-table">
          <thead><tr><th>Activity Type</th><th>Residential</th><th>Income</th><th>Land</th></tr></thead>
          <tbody>
            <tr><td>New Listings</td><td><strong>24</strong></td><td>3</td><td>4</td></tr>
            <tr><td>Price Changes</td><td><strong>11</strong></td><td>1</td><td>0</td></tr>
            <tr><td>Back On Market</td><td><strong>6</strong></td><td>0</td><td>1</td></tr>
            <tr><td>Pending / Under Contract</td><td><strong>19</strong></td><td>2</td><td>2</td></tr>
            <tr><td>Closed Sales</td><td><strong>31</strong></td><td>4</td><td>3</td></tr>
            <tr><td>Expired / Withdrawn</td><td><strong>9</strong></td><td>1</td><td>2</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="widget">
      <div class="widget-head"><span>Saved Searches &amp; Quick Launch</span><span>3 Saved</span></div>
      <div class="widget-body" style="display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:6px;">
          <div><strong>Harborview Condos Under $700k</strong><div style="color:#64748b;font-size:11px;">Status: Active | SubType: Condominium</div></div>
          <button class="pg-btn" data-track-id="btn-saved-1" onclick="loadPreset('harbor_condos')">Load</button>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:6px;">
          <div><strong>Pinecrest Luxury $1M+</strong><div style="color:#64748b;font-size:11px;">Status: Active, Pending | Min Price: $1,000,000</div></div>
          <button class="pg-btn" data-track-id="btn-saved-2" onclick="loadPreset('pinecrest_lux')">Load</button>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div><strong>Valley 2-Bed Starter Homes</strong><div style="color:#64748b;font-size:11px;">County: Valley | Beds: Max 2</div></div>
          <button class="pg-btn" data-track-id="btn-saved-3" onclick="loadPreset('valley_2bed')">Load</button>
        </div>
      </div>
    </div>

    <div class="widget">
      <div class="widget-head"><span>Quick Links &amp; Tools</span></div>
      <div class="widget-body" style="display:flex;flex-direction:column;gap:7px;">
        <button class="pg-btn primary" data-track-id="quick-search-residential" onclick="openSearchTab('Residential')">Search Residential Listings</button>
        <button class="pg-btn" data-track-id="quick-search-income" onclick="openSearchTab('Residential Income')">Search Residential Income</button>
        <button class="pg-btn" data-track-id="quick-tax" onclick="openStubTab('Tax & Public Records')">Public Tax Records Lookup</button>
        <button class="pg-btn" data-track-id="quick-cma" onclick="openStubTab('CMA Presentation Builder')">Start New CMA Report</button>
        <button class="pg-btn" data-track-id="quick-contacts" onclick="openStubTab('Contacts & Collab Center')">Manage Client Contacts</button>
      </div>
    </div>
  </div>

  <div class="dash-grid">
    <div class="widget">
      <div class="widget-head"><span>My Active Listings</span><span>2 Active</span></div>
      <div class="widget-body">
        <table class="mm-table">
          <thead><tr><th>MLS #</th><th>Address</th><th>Price</th><th>DOM</th></tr></thead>
          <tbody>
            <tr><td>PG-240101</td><td>1017 Cedar St</td><td>$615,000</td><td>2</td></tr>
            <tr><td>PG-240115</td><td>911 Alder Way</td><td>$912,000</td><td>39</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    <div class="widget">
      <div class="widget-head"><span>Collab Center Client Activity</span><span>Last 48h</span></div>
      <div class="widget-body" style="display:flex;flex-direction:column;gap:6px;font-size:11.5px;">
        <div><strong>Taylor &amp; Sam K.</strong> favorited 2 listings in Pinecrest</div>
        <div><strong>D. Morales</strong> left a comment on PG-240112</div>
        <div><strong>R. Patel</strong> viewed 9 auto-email matches (Valley 3+ Bed)</div>
      </div>
    </div>
    <div class="widget">
      <div class="widget-head"><span>MLS Compliance &amp; Training</span><span>Notices</span></div>
      <div class="widget-body" style="display:flex;flex-direction:column;gap:6px;font-size:11.5px;color:#475569;">
        <div>&bull; Clear Cooperation Policy reminder: submit within 1 business day.</div>
        <div>&bull; Webinar: Advanced CMA &amp; Custom Exports (Thu 10:00 AM).</div>
        <div>&bull; Tax Roll 2026 parcel sync completed for Valley &amp; Coastal counties.</div>
      </div>
    </div>
  </div>
</div>

<!-- TAB: RESIDENTIAL SEARCH CRITERIA -->
<div id="view-search" class="hidden">
  <div class="ribbon">
    <button class="pg-btn primary" id="btnRunSearch" data-track-id="btn-run-search" onclick="runSearch()">Search</button>
    <button class="pg-btn" id="btnCount" data-track-id="btn-count" onclick="refreshCount()">Count</button>
    <span class="count-pill" id="liveCountPill">Count: --</span>
    <button class="pg-btn" data-track-id="btn-clear-criteria" onclick="clearCriteria()">Clear</button>
    <button class="pg-btn" data-track-id="btn-save-search-criteria" onclick="showToast('Saved search dialog is for client alerts. Click Search to view and export results.')">Save Search</button>
    <button class="pg-btn" data-track-id="btn-customize-search" onclick="showToast('All Residential fields are already visible on this search form.')">Customize &#9662;</button>
    <span style="margin-left:auto;color:#475569;font-size:11.5px;">Class: <strong id="activeClassLabel">Residential</strong></span>
  </div>

  <div class="search-layout">
    <div class="criteria-panel">
      <div class="subtab-bar">
        <button class="subtab-btn active" data-track-id="subtab-primary" onclick="scrollCriteria('sec-primary', this)">Primary Criteria</button>
        <button class="subtab-btn" data-track-id="subtab-features" onclick="scrollCriteria('sec-features', this)">Features (Must / Must Not Have)</button>
        <button class="subtab-btn" data-track-id="subtab-additional" onclick="scrollCriteria('sec-additional', this)">Additional &amp; Financial</button>
      </div>

      <div id="sec-primary">
        <div class="section-bar"><span>Primary Criteria</span><span>Use Lookup or type comma-separated values</span></div>
        <div class="criteria-grid">
          <div class="crit-row">
            <label class="crit-lbl" for="fClass">Class</label>
            <select class="op-sel" aria-label="Class operator"><option>Equals</option></select>
            <select class="field-in" id="fClass" onchange="onCriteriaChanged()">
              <option value="Residential">Residential</option>
              <option value="Residential Income">Residential Income</option>
              <option value="Land">Land</option>
              <option value="Commercial">Commercial</option>
            </select>
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fCounty">County</label>
            <select class="op-sel" aria-label="County operator"><option>Equals</option></select>
            <select class="field-in" id="fCounty" onchange="onCriteriaChanged()">
              <option value="">Any County</option>
              <option value="Valley">Valley</option>
              <option value="Coastal">Coastal</option>
              <option value="Highland">Highland</option>
              <option value="Bayview">Bayview</option>
            </select>
          </div>

          <div class="crit-row wide">
            <span class="crit-lbl" style="padding-top:4px;">Status</span>
            <select class="op-sel" aria-label="Status operator"><option>In</option><option>Not In</option></select>
            <div class="check-strip" id="statusCheckboxes"></div>
          </div>

          <div class="crit-row wide">
            <span class="crit-lbl" style="padding-top:4px;">Property Sub Type</span>
            <select class="op-sel" aria-label="SubType operator"><option>In</option></select>
            <div class="check-strip" id="subtypeCheckboxes"></div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fCity">City</label>
            <select class="op-sel" aria-label="City operator"><option>In</option></select>
            <div class="lookup-pair">
              <input class="field-in" id="fCity" placeholder="City name(s) or Lookup" oninput="onCriteriaChanged()" />
              <button class="lookup-btn" data-track-id="btn-city-lookup" onclick="openCityLookup()">Lookup</button>
            </div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fZip">Postal Code</label>
            <select class="op-sel" aria-label="ZIP operator"><option>Equals</option></select>
            <input class="field-in" id="fZip" placeholder="e.g. 95361" oninput="onCriteriaChanged()" />
          </div>

          <div class="crit-row">
            <label class="crit-lbl">List / Close Price ($)</label>
            <select class="op-sel" aria-label="Price operator"><option>Between</option></select>
            <div class="range-pair">
              <input class="field-in" id="fPriceMin" placeholder="Min $" oninput="onCriteriaChanged()" />
              <span style="text-align:center;">to</span>
              <input class="field-in" id="fPriceMax" placeholder="Max $" oninput="onCriteriaChanged()" />
            </div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl">Bedrooms</label>
            <select class="op-sel" aria-label="Beds operator"><option>Between</option></select>
            <div class="range-pair">
              <input class="field-in" id="fBedsMin" placeholder="Min" oninput="onCriteriaChanged()" />
              <span style="text-align:center;">to</span>
              <input class="field-in" id="fBedsMax" placeholder="Max" oninput="onCriteriaChanged()" />
            </div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl">Total Baths</label>
            <select class="op-sel" aria-label="Baths operator"><option>&gt;=</option></select>
            <input class="field-in" id="fBathsMin" placeholder="Min Baths" oninput="onCriteriaChanged()" />
          </div>

          <div class="crit-row">
            <label class="crit-lbl">Living Area SqFt</label>
            <select class="op-sel" aria-label="SqFt operator"><option>Between</option></select>
            <div class="range-pair">
              <input class="field-in" id="fSqftMin" placeholder="Min" oninput="onCriteriaChanged()" />
              <span style="text-align:center;">to</span>
              <input class="field-in" id="fSqftMax" placeholder="Max" oninput="onCriteriaChanged()" />
            </div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl">Year Built</label>
            <select class="op-sel" aria-label="Year operator"><option>Between</option></select>
            <div class="range-pair">
              <input class="field-in" id="fYearMin" placeholder="Min" oninput="onCriteriaChanged()" />
              <span style="text-align:center;">to</span>
              <input class="field-in" id="fYearMax" placeholder="Max" oninput="onCriteriaChanged()" />
            </div>
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fDomMax">Max DOM</label>
            <select class="op-sel" aria-label="DOM operator"><option>&lt;=</option></select>
            <input class="field-in" id="fDomMax" placeholder="Days on Market" oninput="onCriteriaChanged()" />
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fStreet">Street Name</label>
            <select class="op-sel" aria-label="Street operator"><option>Contains</option></select>
            <input class="field-in" id="fStreet" placeholder="Street keyword" oninput="onCriteriaChanged()" />
          </div>

          <div class="crit-row">
            <label class="crit-lbl" for="fMls">MLS #</label>
            <select class="op-sel" aria-label="MLS operator"><option>Contains</option></select>
            <input class="field-in" id="fMls" placeholder="e.g. PG-240101" oninput="onCriteriaChanged()" />
          </div>
        </div>
      </div>

      <div id="sec-features">
        <div class="section-bar"><span>Features (Must Have / Must Not Have)</span><span>Strict inclusion &amp; exclusion rules</span></div>
        <div class="features-split">
          <div class="feat-box">
            <div class="feat-title">Must Have (Include)</div>
            <div class="feat-checks" id="mustHaveChecks"></div>
          </div>
          <div class="feat-box">
            <div class="feat-title excl">Must Not Have (Exclude)</div>
            <div class="feat-checks" id="mustNotHaveChecks"></div>
          </div>
        </div>
      </div>

      <div id="sec-additional">
        <div class="section-bar"><span>Additional &amp; Financial Criteria</span><span>Optional filters</span></div>
        <div class="criteria-grid">
          <div class="crit-row">
            <label class="crit-lbl" for="fHoaMax">HOA Fee Max ($)</label>
            <select class="op-sel" aria-label="HOA operator"><option>&lt;=</option></select>
            <input class="field-in" id="fHoaMax" placeholder="Monthly HOA $" oninput="onCriteriaChanged()" />
          </div>
          <div class="crit-row">
            <label class="crit-lbl" for="fDatePreset">Date Range</label>
            <select class="op-sel" aria-label="Date operator"><option>Within</option></select>
            <select class="field-in" id="fDatePreset">
              <option value="">Any Time</option>
              <option value="30">Last 30 Days</option>
              <option value="90">Last 90 Days</option>
              <option value="180">Last 180 Days</option>
            </select>
          </div>
        </div>
      </div>
    </div>

    <div class="summary-panel">
      <div class="widget-head"><span>Criteria Summary</span><span id="summaryCount" style="font-family:Consolas,monospace;">--</span></div>
      <div class="summary-list" id="criteriaSummary"></div>
      <div style="padding:10px;border-top:1px solid #cbd5e1;display:flex;gap:6px;">
        <button class="pg-btn primary" style="flex:1;justify-content:center;" data-track-id="btn-summary-search" onclick="runSearch()">Search</button>
        <button class="pg-btn" data-track-id="btn-summary-clear" onclick="clearCriteria()">Clear</button>
      </div>
    </div>
  </div>
</div>

<!-- TAB: SPREADSHEET RESULTS -->
<div id="view-results" class="hidden">
  <div class="ribbon">
    <div class="nav-item">
      <button class="pg-btn" data-track-id="btn-reports-menu" onclick="toggleMenu('menu-reports', event)">Reports &#9662;</button>
      <div class="dropdown-menu" id="menu-reports" style="top:30px;">
        <button class="dd-item" onclick="showToast('Switched report preview: Agent Full')">Agent Full</button>
        <button class="dd-item" onclick="showToast('Switched report preview: Client Summary')">Client Summary</button>
        <button class="dd-item" onclick="showToast('Switched report preview: Multi-Line Grid')">Multi-Line Grid</button>
      </div>
    </div>
    <div class="nav-item">
      <button class="pg-btn" data-track-id="btn-actions-menu" onclick="toggleMenu('menu-actions', event)">Actions &#9662;</button>
      <div class="dropdown-menu" id="menu-actions" style="top:30px;">
        <button class="dd-item" onclick="showToast('Added checked listings to CMA Cart')">Add to CMA</button>
        <button class="dd-item" onclick="showToast('Driving Directions requires 2+ checked listings')">Driving Directions</button>
        <button class="dd-item" onclick="showToast('Map view opened in secondary panel')">Show on Map</button>
      </div>
    </div>
    <div class="nav-item">
      <button class="pg-btn primary" id="btnExportMenu" data-track-id="btn-export-menu" onclick="toggleMenu('menu-export', event)">Export &#9662;</button>
      <div class="dropdown-menu" id="menu-export" style="top:30px;">
        <button class="dd-item" data-track-id="menu-export-csv" onclick="openExportModal()">Export to CSV</button>
        <button class="dd-item" data-track-id="menu-export-xml" onclick="showToast('Excel XML export is disabled for this office policy. Use Export to CSV.')">Export to Excel XML</button>
        <button class="dd-item" data-track-id="menu-export-labels" onclick="showToast('Mailing labels PDF requires mailing format.')">Export Mailing Labels</button>
      </div>
    </div>
    <button class="pg-btn" data-track-id="btn-email" onclick="showToast('Email composer opened for selected contacts.')">Email</button>
    <button class="pg-btn" data-track-id="btn-print" onclick="showToast('Print preview ready.')">Print</button>
    <button class="pg-btn" data-track-id="btn-save-search-results" onclick="openSavedSearchModal()">Save Search</button>
    <button class="pg-btn" data-track-id="btn-customize-fields" onclick="openCustomizeModal()">Customize &#9662;</button>
    <button class="pg-btn" data-track-id="btn-revise-criteria" onclick="switchTab('search')">Revise Criteria</button>
  </div>

  <div class="results-subbar">
    <div id="resultsMeta">Showing 0 of 0 listings &middot; 0 checked</div>
    <div style="display:flex;align-items:center;gap:10px;">
      <span id="sortIndicator">Sorted by: Price (Desc)</span>
      <label>Rows/Page:
        <select id="pageSizeSel" onchange="renderResultsTable()" style="font-size:11.5px;">
          <option value="25" selected>25</option>
          <option value="50">50</option>
          <option value="100">100</option>
        </select>
      </label>
    </div>
  </div>

  <div class="grid-wrap">
    <table class="mls-grid">
      <thead>
        <tr>
          <th style="width:28px;"><input type="checkbox" id="checkAllBox" onchange="toggleCheckAll(this.checked)" /></th>
          <th class="sortable" data-track-id="sort-mls" onclick="sortResults('mls_number')">MLS # <span id="arr-mls_number"></span></th>
          <th class="sortable" data-track-id="sort-status" onclick="sortResults('status')">Status <span id="arr-status"></span></th>
          <th>Property Sub Type</th>
          <th>Address</th>
          <th class="sortable" data-track-id="sort-city" onclick="sortResults('city')">City <span id="arr-city"></span></th>
          <th class="sortable" data-track-id="sort-price" onclick="sortResults('list_price')">List Price <span id="arr-list_price">&#9660;</span></th>
          <th>Close Price</th>
          <th class="sortable" data-track-id="sort-beds" onclick="sortResults('beds')">Beds <span id="arr-beds"></span></th>
          <th>Baths</th>
          <th class="sortable" data-track-id="sort-sqft" onclick="sortResults('sqft')">SqFt <span id="arr-sqft"></span></th>
          <th class="sortable" data-track-id="sort-year" onclick="sortResults('year_built')">Yr Blt <span id="arr-year_built"></span></th>
          <th class="sortable" data-track-id="sort-dom" onclick="sortResults('dom')">DOM <span id="arr-dom"></span></th>
          <th>HOA</th>
          <th>Features</th>
        </tr>
      </thead>
      <tbody id="resultsTbody"></tbody>
    </table>
  </div>
</div>

<!-- TAB: STUB MODULE -->
<div id="view-stub" class="hidden" style="padding:18px;">
  <div class="widget" style="max-width:640px;">
    <div class="widget-head"><span id="stubTitle">Module</span></div>
    <div class="widget-body">
      <p id="stubBody" style="margin:0 0 12px;">This Paragon module is not required for residential search and CSV export.</p>
      <button class="pg-btn primary" data-track-id="btn-stub-to-search" onclick="openSearchTab('Residential')">Go to Residential Search</button>
    </div>
  </div>
</div>

<!-- MODAL: CITY LOOKUP -->
<div class="modal-backdrop" id="modalCityLookup">
  <div class="modal-box">
    <div class="modal-head">
      <span>Lookup: City</span>
      <button class="ws-close" style="color:#fff;" onclick="closeModal('modalCityLookup')">&times;</button>
    </div>
    <div class="modal-body">
      <div style="font-size:11.5px;color:#475569;">Select one or more cities to include in your search criteria:</div>
      <div id="cityLookupList" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;"></div>
    </div>
    <div class="modal-foot">
      <button class="pg-btn" onclick="closeModal('modalCityLookup')">Cancel</button>
      <button class="pg-btn primary" data-track-id="btn-city-lookup-apply" onclick="applyCityLookup()">Save Selection</button>
    </div>
  </div>
</div>

<!-- MODAL: EXPORT TO CSV -->
<div class="modal-backdrop" id="modalExportCsv">
  <div class="modal-box">
    <div class="modal-head">
      <span>Export to CSV</span>
      <button class="ws-close" style="color:#fff;" onclick="closeModal('modalExportCsv')">&times;</button>
    </div>
    <div class="modal-body">
      <div>
        <div style="font-weight:700;margin-bottom:5px;">1. Listings to Export</div>
        <label class="check-lbl" style="display:flex;margin-bottom:4px;">
          <input type="radio" name="exportScope" id="scopeAll" value="all" checked />
          <span id="scopeAllLabel">All Listings in Search (0)</span>
        </label>
        <label class="check-lbl" style="display:flex;">
          <input type="radio" name="exportScope" id="scopeChecked" value="checked" />
          <span id="scopeCheckedLabel">Checked Listings Only (0)</span>
        </label>
      </div>

      <div>
        <label style="font-weight:700;display:block;margin-bottom:5px;" for="exportFormatSel">2. Export Format / Column Template</label>
        <select class="field-in" id="exportFormatSel" style="height:28px;">
          <option value="agent_full" selected>Agent Full CSV (Default)</option>
          <option value="current_view">Current Spreadsheet View</option>
          <option value="custom_market_analysis">Custom Market Analysis CSV</option>
          <option value="client_summary">Public Client Summary CSV</option>
          <option value="mailing_list">MLS Mailing List CSV</option>
        </select>
      </div>

      <div>
        <div style="font-weight:700;margin-bottom:5px;">3. Field Value Format</div>
        <label class="check-lbl" style="margin-right:16px;">
          <input type="radio" name="valueMode" id="valLong" value="long" checked /> Long Values (e.g. Single Family Residence)
        </label>
        <label class="check-lbl">
          <input type="radio" name="valueMode" id="valShort" value="short" /> Short Values (e.g. SFR, ACT)
        </label>
      </div>

      <div>
        <label class="check-lbl">
          <input type="checkbox" id="exportHeaderChk" checked /> Include Header Row
        </label>
      </div>
      <div id="exportErrMsg" style="color:#dc2626;font-weight:600;display:none;"></div>
    </div>
    <div class="modal-foot">
      <button class="pg-btn" onclick="closeModal('modalExportCsv')">Cancel</button>
      <button class="pg-btn green" id="btnConfirmExport" data-track-id="btn-confirm-export" onclick="executeCsvExport()">Export</button>
    </div>
  </div>
</div>

<!-- MODAL: SAVE SEARCH (distraction dialog) -->
<div class="modal-backdrop" id="modalSaveSearch">
  <div class="modal-box">
    <div class="modal-head">
      <span>Save Search &amp; Auto-Email</span>
      <button class="ws-close" style="color:#fff;" onclick="closeModal('modalSaveSearch')">&times;</button>
    </div>
    <div class="modal-body">
      <div style="color:#475569;">Save this criteria for future reuse or assign to a client contact.</div>
      <input class="field-in" id="saveSearchName" placeholder="Search Name (required)" />
      <input class="field-in" id="saveSearchContact" placeholder="Assign Contact (optional)" />
    </div>
    <div class="modal-foot">
      <button class="pg-btn" onclick="closeModal('modalSaveSearch')">Cancel</button>
      <button class="pg-btn primary" onclick="closeModal('modalSaveSearch'); showToast('Search template saved.');">Save</button>
    </div>
  </div>
</div>

<!-- MODAL: CUSTOMIZE FIELDS (distraction dialog) -->
<div class="modal-backdrop" id="modalCustomize">
  <div class="modal-box">
    <div class="modal-head">
      <span>Customize Spreadsheet Fields</span>
      <button class="ws-close" style="color:#fff;" onclick="closeModal('modalCustomize')">&times;</button>
    </div>
    <div class="modal-body">
      <div style="color:#475569;">Spreadsheet columns control on-screen display. To export specific CSV templates (such as Custom Market Analysis CSV), use <strong>Export &rarr; Export to CSV</strong>.</div>
    </div>
    <div class="modal-foot">
      <button class="pg-btn primary" onclick="closeModal('modalCustomize')">Close</button>
    </div>
  </div>
</div>

<div class="toast" id="toastBox"></div>

<script>
const BOOT = {boot_json};

let openTabs = [{{ id: 'home', label: 'Home', closable: false }}];
let activeTab = 'home';
let currentResults = [];
let checkedMls = new Set();
let sortBy = 'list_price';
let sortDir = 'desc';
let countDebounce = null;

function initForm() {{
  const stWrap = document.getElementById('statusCheckboxes');
  BOOT.statuses.forEach(st => {{
    const checked = st === 'Active' ? 'checked' : '';
    const lbl = document.createElement('label');
    lbl.className = 'check-lbl';
    lbl.innerHTML = `<input type="checkbox" name="statusChk" value="${{st}}" ${{checked}} onchange="onCriteriaChanged()" /> ${{st}}`;
    stWrap.appendChild(lbl);
  }});

  const subWrap = document.getElementById('subtypeCheckboxes');
  BOOT.subtypes.forEach(sub => {{
    const lbl = document.createElement('label');
    lbl.className = 'check-lbl';
    lbl.innerHTML = `<input type="checkbox" name="subtypeChk" value="${{sub}}" onchange="onCriteriaChanged()" /> ${{sub}}`;
    subWrap.appendChild(lbl);
  }});

  const mhWrap = document.getElementById('mustHaveChecks');
  BOOT.must_have.forEach(ft => {{
    const lbl = document.createElement('label');
    lbl.className = 'check-lbl';
    lbl.innerHTML = `<input type="checkbox" name="mustHaveChk" value="${{ft}}" onchange="onCriteriaChanged()" /> ${{ft}}`;
    mhWrap.appendChild(lbl);
  }});

  const mnhWrap = document.getElementById('mustNotHaveChecks');
  BOOT.must_not_have.forEach(ft => {{
    const lbl = document.createElement('label');
    lbl.className = 'check-lbl';
    lbl.innerHTML = `<input type="checkbox" name="mustNotHaveChk" value="${{ft}}" onchange="onCriteriaChanged()" /> ${{ft}}`;
    mnhWrap.appendChild(lbl);
  }});

  renderTabs();
}}

function closeMenus() {{
  document.querySelectorAll('.dropdown-menu.open').forEach(m => m.classList.remove('open'));
}}

document.addEventListener('click', (e) => {{
  if (!e.target.closest('.nav-item')) closeMenus();
}});

function toggleMenu(id, ev) {{
  ev.stopPropagation();
  const el = document.getElementById(id);
  const wasOpen = el.classList.contains('open');
  closeMenus();
  if (!wasOpen) el.classList.add('open');
}}

function ensureTab(id, label, closable = true) {{
  const existing = openTabs.find(t => t.id === id);
  if (existing) {{
    existing.label = label;
  }} else {{
    openTabs.push({{ id, label, closable }});
  }}
  switchTab(id);
}}

function closeTab(id, ev) {{
  ev.stopPropagation();
  openTabs = openTabs.filter(t => t.id !== id);
  if (activeTab === id) activeTab = openTabs[openTabs.length - 1]?.id || 'home';
  renderTabs();
  showActiveView();
}}

function switchTab(id) {{
  activeTab = id;
  closeMenus();
  renderTabs();
  showActiveView();
}}

function renderTabs() {{
  const strip = document.getElementById('tabStrip');
  strip.innerHTML = openTabs.map(t => `
    <div class="ws-tab ${{t.id === activeTab ? 'active' : ''}}" data-interactive="1" onclick="switchTab('${{t.id}}')">
      <span>${{t.label}}</span>
      ${{t.closable ? `<button class="ws-close" onclick="closeTab('${{t.id}}', event)">&times;</button>` : ''}}
    </div>
  `).join('');
  document.getElementById('nav-home').classList.toggle('active', activeTab === 'home');
  document.getElementById('nav-search').classList.toggle('active', activeTab === 'search' || activeTab === 'results');
}}

function showActiveView() {{
  ['home', 'search', 'results', 'stub'].forEach(v => {{
    document.getElementById('view-' + v).classList.toggle('hidden', v !== activeTab);
  }});
}}

function openSearchTab(propClass) {{
  closeMenus();
  document.getElementById('fClass').value = propClass;
  document.getElementById('activeClassLabel').textContent = propClass;
  ensureTab('search', `${{propClass}} Search`, true);
  onCriteriaChanged();
}}

function openStubTab(title) {{
  closeMenus();
  document.getElementById('stubTitle').textContent = title;
  ensureTab('stub', title, true);
}}

function scrollCriteria(secId, btn) {{
  document.querySelectorAll('.subtab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  const el = document.getElementById(secId);
  if (el) el.scrollIntoView({{ behavior: 'instant', block: 'start' }});
}}

function collectCriteria() {{
  const checkedVals = (name) => Array.from(document.querySelectorAll(`input[name="${{name}}"]:checked`)).map(i => i.value);
  return {{
    prop_class: document.getElementById('fClass').value,
    statuses: checkedVals('statusChk'),
    subtypes: checkedVals('subtypeChk'),
    cities: document.getElementById('fCity').value.split(',').map(s => s.trim()).filter(Boolean),
    county: document.getElementById('fCounty').value.trim(),
    postal_code: document.getElementById('fZip').value.trim(),
    price_min: document.getElementById('fPriceMin').value.trim(),
    price_max: document.getElementById('fPriceMax').value.trim(),
    beds_min: document.getElementById('fBedsMin').value.trim(),
    beds_max: document.getElementById('fBedsMax').value.trim(),
    baths_min: document.getElementById('fBathsMin').value.trim(),
    sqft_min: document.getElementById('fSqftMin').value.trim(),
    sqft_max: document.getElementById('fSqftMax').value.trim(),
    year_min: document.getElementById('fYearMin').value.trim(),
    year_max: document.getElementById('fYearMax').value.trim(),
    dom_max: document.getElementById('fDomMax').value.trim(),
    hoa_max: document.getElementById('fHoaMax').value.trim(),
    street_query: document.getElementById('fStreet').value.trim(),
    mls_query: document.getElementById('fMls').value.trim(),
    must_have: checkedVals('mustHaveChk'),
    must_not_have: checkedVals('mustNotHaveChk'),
  }};
}}

function buildQueryParams(c) {{
  const p = new URLSearchParams();
  if (c.prop_class) p.set('prop_class', c.prop_class);
  if (c.statuses.length) p.set('statuses', c.statuses.join(','));
  if (c.subtypes.length) p.set('subtypes', c.subtypes.join(','));
  if (c.cities.length) p.set('cities', c.cities.join(','));
  if (c.county) p.set('county', c.county);
  if (c.postal_code) p.set('postal_code', c.postal_code);
  if (c.price_min) p.set('price_min', c.price_min);
  if (c.price_max) p.set('price_max', c.price_max);
  if (c.beds_min) p.set('beds_min', c.beds_min);
  if (c.beds_max) p.set('beds_max', c.beds_max);
  if (c.baths_min) p.set('baths_min', c.baths_min);
  if (c.sqft_min) p.set('sqft_min', c.sqft_min);
  if (c.sqft_max) p.set('sqft_max', c.sqft_max);
  if (c.year_min) p.set('year_min', c.year_min);
  if (c.year_max) p.set('year_max', c.year_max);
  if (c.dom_max) p.set('dom_max', c.dom_max);
  if (c.hoa_max) p.set('hoa_max', c.hoa_max);
  if (c.street_query) p.set('street_query', c.street_query);
  if (c.mls_query) p.set('mls_query', c.mls_query);
  if (c.must_have.length) p.set('must_have', c.must_have.join(','));
  if (c.must_not_have.length) p.set('must_not_have', c.must_not_have.join(','));
  p.set('sort_by', sortBy);
  p.set('sort_dir', sortDir);
  return p;
}}

function renderCriteriaSummary(c) {{
  const items = [];
  items.push(['Class', c.prop_class]);
  if (c.statuses.length) items.push(['Status', c.statuses.join(', ')]);
  if (c.subtypes.length) items.push(['Sub Type', c.subtypes.join(', ')]);
  if (c.cities.length) items.push(['City', c.cities.join(', ')]);
  if (c.county) items.push(['County', c.county]);
  if (c.price_min || c.price_max) items.push(['Price', `${{c.price_min || '0'}} to ${{c.price_max || 'Any'}}`]);
  if (c.beds_min || c.beds_max) items.push(['Beds', `${{c.beds_min || '0'}} to ${{c.beds_max || 'Any'}}`]);
  if (c.baths_min) items.push(['Min Baths', c.baths_min]);
  if (c.sqft_min || c.sqft_max) items.push(['SqFt', `${{c.sqft_min || '0'}} to ${{c.sqft_max || 'Any'}}`]);
  if (c.dom_max) items.push(['Max DOM', c.dom_max]);
  if (c.must_have.length) items.push(['Must Have', c.must_have.join(', ')]);
  if (c.must_not_have.length) items.push(['Must Not Have', c.must_not_have.join(', ')]);
  document.getElementById('criteriaSummary').innerHTML = items.map(([k, v]) =>
    `<div class="sum-item"><strong>${{k}}:</strong> ${{v}}</div>`
  ).join('');
}}

function onCriteriaChanged() {{
  const c = collectCriteria();
  document.getElementById('activeClassLabel').textContent = c.prop_class;
  renderCriteriaSummary(c);
  if (countDebounce) clearTimeout(countDebounce);
  countDebounce = setTimeout(refreshCount, 80);
}}

async function refreshCount() {{
  const c = collectCriteria();
  const res = await fetch('/api/listings?' + buildQueryParams(c).toString());
  const data = await res.json();
  document.getElementById('liveCountPill').textContent = `Count: ${{data.total}}`;
  document.getElementById('summaryCount').textContent = `${{data.total}} matches`;
}}

function clearCriteria() {{
  document.querySelectorAll('#view-search input[type=text], #view-search input:not([type])').forEach(i => i.value = '');
  document.getElementById('fCounty').value = '';
  document.getElementById('fDatePreset').value = '';
  document.querySelectorAll('input[name="statusChk"]').forEach(c => c.checked = (c.value === 'Active'));
  document.querySelectorAll('input[name="subtypeChk"], input[name="mustHaveChk"], input[name="mustNotHaveChk"]').forEach(c => c.checked = false);
  onCriteriaChanged();
}}

function loadPreset(key) {{
  openSearchTab('Residential');
  clearCriteria();
  if (key === 'harbor_condos') {{
    document.getElementById('fCity').value = 'Harborview';
    document.getElementById('fPriceMax').value = '700000';
    document.querySelectorAll('input[name="subtypeChk"]').forEach(c => c.checked = (c.value === 'Condominium'));
  }} else if (key === 'pinecrest_lux') {{
    document.getElementById('fCity').value = 'Pinecrest';
    document.getElementById('fPriceMin').value = '1000000';
  }} else if (key === 'valley_2bed') {{
    document.getElementById('fCounty').value = 'Valley';
    document.getElementById('fBedsMax').value = '2';
  }}
  onCriteriaChanged();
}}

async function runPowerSearch() {{
  const q = document.getElementById('powerSearchInput').value.trim();
  openSearchTab('Residential');
  clearCriteria();
  document.querySelectorAll('input[name="statusChk"]').forEach(c => c.checked = false);
  if (q.toUpperCase().startsWith('PG-')) document.getElementById('fMls').value = q;
  else document.getElementById('fStreet').value = q;
  await runSearch();
}}

async function runSearch() {{
  const c = collectCriteria();
  const res = await fetch('/api/listings?' + buildQueryParams(c).toString());
  const data = await res.json();
  currentResults = data.rows;
  checkedMls = new Set();
  document.getElementById('checkAllBox').checked = false;
  ensureTab('results', `Spreadsheet (${{data.total}})`, true);
  renderResultsTable();
}}

async function sortResults(col) {{
  if (sortBy === col) {{
    sortDir = sortDir === 'asc' ? 'desc' : 'asc';
  }} else {{
    sortBy = col;
    sortDir = 'asc';
  }}
  await runSearch();
}}

function renderResultsTable() {{
  const pageSize = Number(document.getElementById('pageSizeSel').value || 25);
  const visible = currentResults.slice(0, pageSize);
  document.getElementById('resultsMeta').textContent =
    `Showing ${{visible.length ? 1 : 0}} - ${{visible.length}} of ${{currentResults.length}} listings · ${{checkedMls.size}} checked`;
  document.getElementById('sortIndicator').textContent = `Sorted by: ${{sortBy}} (${{sortDir.toUpperCase()}})`;
  ['mls_number','status','city','list_price','beds','sqft','year_built','dom'].forEach(k => {{
    const el = document.getElementById('arr-' + k);
    if (el) el.innerHTML = k === sortBy ? (sortDir === 'asc' ? '&#9650;' : '&#9660;') : '';
  }});

  const tbody = document.getElementById('resultsTbody');
  if (!visible.length) {{
    tbody.innerHTML = `<tr><td colspan="15" style="text-align:center;padding:24px;color:#64748b;">No listings matched your criteria. Click <strong>Revise Criteria</strong> to adjust filters.</td></tr>`;
    return;
  }}
  tbody.innerHTML = visible.map(r => {{
    const isChk = checkedMls.has(r.mls_number);
    const stCls = ['Active','Pending','Closed'].includes(r.status) ? 'st-' + r.status : 'st-Other';
    return `<tr class="${{isChk ? 'checked' : ''}}">
      <td><input type="checkbox" ${{isChk ? 'checked' : ''}} onchange="toggleRowCheck('${{r.mls_number}}', this.checked)" /></td>
      <td style="font-family:Consolas,monospace;font-weight:700;color:#0f345c;">${{r.mls_number}}</td>
      <td><span class="st-badge ${{stCls}}">${{r.status}}</span></td>
      <td>${{r.subtype}}</td>
      <td>${{r.address}}</td>
      <td>${{r.city}}</td>
      <td style="font-family:Consolas,monospace;">$${{r.list_price.toLocaleString()}}</td>
      <td style="font-family:Consolas,monospace;">${{r.close_price ? '$' + r.close_price.toLocaleString() : '—'}}</td>
      <td>${{r.beds}}</td>
      <td>${{r.total_baths}}</td>
      <td>${{r.sqft.toLocaleString()}}</td>
      <td>${{r.year_built}}</td>
      <td style="font-weight:700;">${{r.dom}}</td>
      <td>$${{r.hoa_fee}}</td>
      <td style="color:#475569;">${{r.features.join(', ')}}</td>
    </tr>`;
  }}).join('');
}}

function toggleRowCheck(mls, val) {{
  if (val) checkedMls.add(mls); else checkedMls.delete(mls);
  renderResultsTable();
}}

function toggleCheckAll(val) {{
  if (val) currentResults.forEach(r => checkedMls.add(r.mls_number));
  else checkedMls.clear();
  renderResultsTable();
}}

function openCityLookup() {{
  const cur = new Set(document.getElementById('fCity').value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean));
  const list = document.getElementById('cityLookupList');
  list.innerHTML = BOOT.cities.map(c => `
    <label class="check-lbl" style="padding:5px 7px;border:1px solid #cbd5e1;border-radius:3px;">
      <input type="checkbox" name="cityLookupChk" value="${{c}}" ${{cur.has(c.toLowerCase()) ? 'checked' : ''}} /> ${{c}}
    </label>
  `).join('');
  document.getElementById('modalCityLookup').classList.add('open');
}}

function applyCityLookup() {{
  const picked = Array.from(document.querySelectorAll('input[name="cityLookupChk"]:checked')).map(i => i.value);
  document.getElementById('fCity').value = picked.join(', ');
  closeModal('modalCityLookup');
  onCriteriaChanged();
}}

function openExportModal() {{
  closeMenus();
  document.getElementById('scopeAllLabel').textContent = `All Listings in Search (${{currentResults.length}})`;
  document.getElementById('scopeCheckedLabel').textContent = `Checked Listings Only (${{checkedMls.size}})`;
  document.getElementById('scopeAll').checked = checkedMls.size === 0;
  document.getElementById('scopeChecked').checked = checkedMls.size > 0;
  document.getElementById('exportErrMsg').style.display = 'none';
  document.getElementById('modalExportCsv').classList.add('open');
}}

function openSavedSearchModal() {{ closeMenus(); document.getElementById('modalSaveSearch').classList.add('open'); }}
function openCustomizeModal() {{ closeMenus(); document.getElementById('modalCustomize').classList.add('open'); }}
function closeModal(id) {{ document.getElementById(id).classList.remove('open'); }}

function executeCsvExport() {{
  const scope = document.querySelector('input[name="exportScope"]:checked').value;
  const errEl = document.getElementById('exportErrMsg');
  if (scope === 'checked' && checkedMls.size === 0) {{
    errEl.textContent = 'No listings are checked. Choose "All Listings in Search" or check rows first.';
    errEl.style.display = 'block';
    return;
  }}
  const fmt = document.getElementById('exportFormatSel').value;
  const valMode = document.querySelector('input[name="valueMode"]:checked').value;
  const incHeader = document.getElementById('exportHeaderChk').checked ? '1' : '0';

  const c = collectCriteria();
  const params = buildQueryParams(c);
  params.set('export_format', fmt);
  params.set('value_mode', valMode);
  params.set('include_header', incHeader);
  params.set('scope', scope);
  if (scope === 'checked') {{
    params.set('checked_mls', Array.from(checkedMls).join(','));
  }}

  const url = '/api/export/csv?' + params.toString();
  const a = document.createElement('a');
  a.href = url;
  a.download = 'paragon_export.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();

  closeModal('modalExportCsv');
  showToast(`Exported CSV (${{fmt}}, ${{valMode}} values)`);
}}

let toastTimer = null;
function showToast(msg) {{
  const el = document.getElementById('toastBox');
  el.textContent = msg;
  el.classList.add('open');
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('open'), 3200);
}}

initForm();
</script>
</body>
</html>
"""


def create_paragon_app(state: ParagonAppState | None = None) -> tuple[FastAPI, ParagonAppState]:
    app_state = state or ParagonAppState()
    app = FastAPI(title="Paragon MLS Mock")

    bootstrap = {
        "cities": [c[0] for c in PARAGON_CITIES],
        "classes": PARAGON_CLASSES,
        "statuses": PARAGON_STATUSES,
        "subtypes": PARAGON_SUBTYPES,
        "must_have": PARAGON_MUST_HAVE_FEATURES,
        "must_not_have": PARAGON_MUST_NOT_HAVE_FEATURES,
        "export_formats": {k: v[0] for k, v in PARAGON_EXPORT_FORMATS.items()},
    }
    index_html = _paragon_html(bootstrap)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=index_html)

    @app.get("/api/listings")
    def api_listings(
        prop_class: str = Query("Residential"),
        statuses: str = Query(""),
        subtypes: str = Query(""),
        cities: str = Query(""),
        county: str = Query(""),
        postal_code: str = Query(""),
        mls_query: str = Query(""),
        street_query: str = Query(""),
        price_min: str = Query(""),
        price_max: str = Query(""),
        beds_min: str = Query(""),
        beds_max: str = Query(""),
        baths_min: str = Query(""),
        sqft_min: str = Query(""),
        sqft_max: str = Query(""),
        year_min: str = Query(""),
        year_max: str = Query(""),
        dom_max: str = Query(""),
        hoa_max: str = Query(""),
        must_have: str = Query(""),
        must_not_have: str = Query(""),
        sort_by: str = Query("list_price"),
        sort_dir: str = Query("desc"),
    ) -> dict[str, Any]:
        rows = filter_paragon_listings(
            app_state.listings,
            prop_class=prop_class,
            statuses=_split_csv(statuses),
            subtypes=_split_csv(subtypes),
            cities=_split_csv(cities),
            county=county or None,
            postal_code=postal_code or None,
            mls_query=mls_query or None,
            street_query=street_query or None,
            price_min=_parse_int(price_min),
            price_max=_parse_int(price_max),
            beds_min=_parse_int(beds_min),
            beds_max=_parse_int(beds_max),
            baths_min=_parse_float(baths_min),
            sqft_min=_parse_int(sqft_min),
            sqft_max=_parse_int(sqft_max),
            year_min=_parse_int(year_min),
            year_max=_parse_int(year_max),
            dom_max=_parse_int(dom_max),
            hoa_max=_parse_int(hoa_max),
            must_have=_split_csv(must_have),
            must_not_have=_split_csv(must_not_have),
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
        return {"total": len(rows), "rows": [r.to_dict() for r in rows]}

    @app.get("/api/export/csv")
    def api_export_csv(
        prop_class: str = Query("Residential"),
        statuses: str = Query(""),
        subtypes: str = Query(""),
        cities: str = Query(""),
        county: str = Query(""),
        postal_code: str = Query(""),
        mls_query: str = Query(""),
        street_query: str = Query(""),
        price_min: str = Query(""),
        price_max: str = Query(""),
        beds_min: str = Query(""),
        beds_max: str = Query(""),
        baths_min: str = Query(""),
        sqft_min: str = Query(""),
        sqft_max: str = Query(""),
        year_min: str = Query(""),
        year_max: str = Query(""),
        dom_max: str = Query(""),
        hoa_max: str = Query(""),
        must_have: str = Query(""),
        must_not_have: str = Query(""),
        sort_by: str = Query("list_price"),
        sort_dir: str = Query("desc"),
        export_format: str = Query("agent_full"),
        value_mode: str = Query("long"),
        include_header: str = Query("1"),
        scope: str = Query("all"),
        checked_mls: str = Query(""),
    ) -> Response:
        rows = filter_paragon_listings(
            app_state.listings,
            prop_class=prop_class,
            statuses=_split_csv(statuses),
            subtypes=_split_csv(subtypes),
            cities=_split_csv(cities),
            county=county or None,
            postal_code=postal_code or None,
            mls_query=mls_query or None,
            street_query=street_query or None,
            price_min=_parse_int(price_min),
            price_max=_parse_int(price_max),
            beds_min=_parse_int(beds_min),
            beds_max=_parse_int(beds_max),
            baths_min=_parse_float(baths_min),
            sqft_min=_parse_int(sqft_min),
            sqft_max=_parse_int(sqft_max),
            year_min=_parse_int(year_min),
            year_max=_parse_int(year_max),
            dom_max=_parse_int(dom_max),
            hoa_max=_parse_int(hoa_max),
            must_have=_split_csv(must_have),
            must_not_have=_split_csv(must_not_have),
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
        if scope == "checked":
            keep = set(_split_csv(checked_mls))
            rows = [r for r in rows if r.mls_number in keep]

        inc_hdr = include_header != "0"
        csv_text = render_paragon_csv(
            rows,
            export_format=export_format,
            value_mode=value_mode,
            include_header=inc_hdr,
        )
        app_state.exports.append(
            {
                "export_format": export_format,
                "value_mode": value_mode,
                "include_header": inc_hdr,
                "scope": scope,
                "sort_by": sort_by,
                "sort_dir": sort_dir,
                "row_count": len(rows),
                "mls_numbers": [r.mls_number for r in rows],
                "csv_text": csv_text,
            }
        )
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="paragon_export.csv"'},
        )

    return app, app_state
