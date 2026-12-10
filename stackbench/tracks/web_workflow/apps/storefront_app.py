from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from stackbench.tracks.web_workflow.dataset import (
    STOREFRONT_ADDRESSES,
    STOREFRONT_DEPARTMENTS,
    STOREFRONT_PROMOS,
    STOREFRONT_SHIPPING_OPTIONS,
    StoreProduct,
    compute_storefront_totals,
    generate_storefront_catalog,
)


@dataclass
class StorefrontAppState:
    catalog: list[StoreProduct] = field(default_factory=generate_storefront_catalog)
    orders: list[dict[str, Any]] = field(default_factory=list)


class OrderItemPayload(BaseModel):
    product_id: str
    sku: str
    quantity: int
    purchase_mode: str = "one_time"
    protection_plan: bool = False


class PlaceOrderPayload(BaseModel):
    items: list[OrderItemPayload]
    shipping_address_id: str
    shipping_speed: str
    promo_code: str | None = None
    payment_method: str = "visa_4242"


def _catalog_to_json(catalog: list[StoreProduct]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in catalog:
        out.append(
            {
                "product_id": p.product_id,
                "title": p.title,
                "brand": p.brand,
                "department": p.department,
                "rating": p.rating,
                "review_count": p.review_count,
                "prime": p.prime,
                "sponsored": p.sponsored,
                "seller": p.seller,
                "condition": p.condition,
                "delivery_label": p.delivery_label,
                "subscribe_eligible": p.subscribe_eligible,
                "protection_plan_cents": p.protection_plan_cents,
                "default_sku": p.default_sku,
                "bullets": list(p.bullets),
                "specs": dict(p.specs),
                "variants": [
                    {
                        "sku": v.sku,
                        "color": v.color,
                        "color_hex": v.color_hex,
                        "edition": v.edition,
                        "price_cents": v.price_cents,
                        "msrp_cents": v.msrp_cents,
                        "in_stock": v.in_stock,
                    }
                    for v in p.variants
                ],
            }
        )
    return out


def _storefront_html(bootstrap: dict[str, Any]) -> str:
    boot_json = json.dumps(bootstrap, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1440, initial-scale=1.0" />
<title>RiverMart — Online Shopping for Electronics, Office &amp; Home</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    font-size: 13px;
    color: #0f1111;
    background: #eaeded;
  }}

  /* Top Amazon-style Dark Header */
  .nav-main {{
    background: #131921;
    color: #fff;
    height: 60px;
    display: flex;
    align-items: center;
    padding: 0 14px;
    gap: 12px;
    position: sticky;
    top: 0;
    z-index: 50;
  }}
  .logo-btn {{
    background: transparent;
    border: 1px solid transparent;
    color: #fff;
    cursor: pointer;
    padding: 4px 8px;
    text-align: left;
  }}
  .logo-btn:hover {{ border-color: #fff; border-radius: 2px; }}
  .logo-word {{
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.02em;
  }}
  .logo-word span {{ color: #ff9900; }}
  .deliver-box {{
    font-size: 11px;
    line-height: 1.2;
    color: #ccc;
    padding: 4px 6px;
    white-space: nowrap;
  }}
  .deliver-box strong {{ color: #fff; font-size: 12.5px; display: block; }}

  .search-bar {{
    flex: 1;
    display: flex;
    height: 40px;
    border-radius: 4px;
    overflow: hidden;
    background: #fff;
  }}
  .dept-sel {{
    background: #e6e6e6;
    border: none;
    border-right: 1px solid #cdcdcd;
    padding: 0 8px;
    font-size: 12px;
    color: #333;
    max-width: 155px;
    cursor: pointer;
  }}
  .search-in {{
    flex: 1;
    border: none;
    padding: 0 12px;
    font-size: 14px;
    outline: none;
  }}
  .search-go {{
    background: #febd69;
    border: none;
    width: 48px;
    cursor: pointer;
    font-size: 16px;
    font-weight: 700;
    color: #131921;
  }}
  .search-go:hover {{ background: #f3a847; }}

  .nav-link {{
    background: transparent;
    border: 1px solid transparent;
    color: #fff;
    cursor: pointer;
    padding: 5px 8px;
    text-align: left;
    font-size: 11.5px;
    line-height: 1.2;
    white-space: nowrap;
  }}
  .nav-link:hover {{ border-color: #fff; border-radius: 2px; }}
  .nav-link strong {{ display: block; font-size: 13px; }}
  .cart-btn {{
    display: flex;
    align-items: center;
    gap: 6px;
    background: transparent;
    border: 1px solid transparent;
    color: #fff;
    cursor: pointer;
    padding: 6px 10px;
    font-weight: 700;
    font-size: 14px;
  }}
  .cart-btn:hover {{ border-color: #fff; border-radius: 2px; }}
  .cart-count {{
    background: #ff9900;
    color: #131921;
    border-radius: 999px;
    padding: 1px 7px;
    font-size: 13px;
    font-weight: 800;
  }}

  /* Sub Navigation */
  .nav-sub {{
    background: #232f3e;
    color: #fff;
    height: 38px;
    display: flex;
    align-items: center;
    padding: 0 14px;
    gap: 4px;
    overflow-x: auto;
  }}
  .sub-btn {{
    background: transparent;
    border: 1px solid transparent;
    color: #fff;
    padding: 5px 10px;
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
  }}
  .sub-btn:hover {{ border-color: #fff; border-radius: 2px; }}

  /* Shared Buttons */
  .amz-btn {{
    border-radius: 20px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    border: 1px solid #d5d9d9;
    background: #fff;
    color: #0f1111;
  }}
  .amz-btn:hover {{ background: #f7fafa; }}
  .amz-btn.yellow {{
    background: #ffd814;
    border-color: #fcd200;
  }}
  .amz-btn.yellow:hover {{ background: #f7ca00; }}
  .amz-btn.orange {{
    background: #ffa41c;
    border-color: #ff8f00;
  }}
  .amz-btn.orange:hover {{ background: #fa8900; }}

  /* Home Page */
  .home-wrap {{
    max-width: 1420px;
    margin: 0 auto;
    padding: 16px;
  }}
  .hero {{
    background: linear-gradient(120deg, #1e3a5f 0%, #232f3e 60%, #37475a 100%);
    color: #fff;
    border-radius: 4px;
    padding: 24px 32px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;
  }}
  .hero h1 {{ margin: 0 0 6px; font-size: 24px; }}
  .hero p {{ margin: 0; color: #cbd5e1; font-size: 14px; }}
  .home-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
  }}
  .home-card {{
    background: #fff;
    padding: 16px;
    border-radius: 4px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .home-card h3 {{ margin: 0; font-size: 16px; }}
  .mini-item {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 7px 0;
    border-bottom: 1px solid #eee;
    cursor: pointer;
  }}
  .mini-item:hover {{ color: #c7511f; }}

  /* Search Results Layout */
  .results-bar {{
    background: #fff;
    border-bottom: 1px solid #d5d9d9;
    padding: 8px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .results-layout {{
    max-width: 1440px;
    margin: 0 auto;
    display: grid;
    grid-template-columns: 252px 1fr;
    background: #fff;
    min-height: 760px;
  }}
  .filter-rail {{
    border-right: 1px solid #ddd;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}
  .filter-sec h4 {{
    margin: 0 0 6px;
    font-size: 13px;
    font-weight: 700;
  }}
  .filter-lbl {{
    display: flex;
    align-items: center;
    gap: 7px;
    margin-bottom: 5px;
    cursor: pointer;
    font-size: 12.5px;
  }}
  .prime-tag {{
    color: #007185;
    font-weight: 800;
    font-style: italic;
    font-size: 12px;
  }}
  .results-list {{
    padding: 14px 20px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .prod-row {{
    border: 1px solid #e3e6e6;
    border-radius: 4px;
    padding: 14px;
    display: grid;
    grid-template-columns: 180px 1fr 185px;
    gap: 16px;
    background: #fff;
  }}
  .prod-row.sponsored {{ background: #fcfcfd; }}
  .prod-thumb {{
    background: #f7f8f8;
    border-radius: 4px;
    height: 148px;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
  }}
  .prod-title-link {{
    background: none;
    border: none;
    padding: 0;
    text-align: left;
    font-size: 16px;
    font-weight: 500;
    color: #0f1111;
    cursor: pointer;
    line-height: 1.3;
  }}
  .prod-title-link:hover {{ color: #c7511f; text-decoration: underline; }}
  .stars {{ color: #de7921; font-weight: 700; }}
  .price-big {{ font-size: 22px; font-weight: 700; }}
  .msrp {{ text-decoration: line-through; color: #565959; font-size: 12px; margin-left: 6px; }}
  .sponsored-tag {{
    display: block;
    font-size: 11px;
    color: #565959;
    margin-bottom: 3px;
  }}

  /* Product Detail Page */
  .pdp-wrap {{
    background: #fff;
    max-width: 1440px;
    margin: 0 auto;
    padding: 14px 22px 32px;
  }}
  .crumb {{
    font-size: 12px;
    color: #565959;
    margin-bottom: 12px;
  }}
  .pdp-grid {{
    display: grid;
    grid-template-columns: 360px 1fr 295px;
    gap: 24px;
    align-items: start;
  }}
  .pdp-img-box {{
    background: #f7f8f8;
    border: 1px solid #e3e6e6;
    border-radius: 6px;
    height: 340px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 10px;
  }}
  .variant-group {{
    margin: 12px 0;
  }}
  .variant-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 6px;
  }}
  .var-btn {{
    border: 1px solid #a2a6ac;
    background: #fff;
    border-radius: 6px;
    padding: 7px 12px;
    cursor: pointer;
    font-size: 12.5px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}
  .var-btn.active {{
    border: 2px solid #e77600;
    background: #fef8f2;
    font-weight: 700;
  }}
  .swatch-dot {{
    width: 14px;
    height: 14px;
    border-radius: 50%;
    border: 1px solid rgba(0,0,0,0.25);
  }}
  .buy-box {{
    border: 1px solid #d5d9d9;
    border-radius: 8px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .radio-card {{
    border: 1px solid #d5d9d9;
    border-radius: 6px;
    padding: 9px 10px;
    cursor: pointer;
    display: flex;
    gap: 8px;
    align-items: flex-start;
  }}
  .radio-card.active {{
    border-color: #007185;
    background: #f0f9fb;
  }}

  /* Cart & Checkout */
  .two-col {{
    max-width: 1280px;
    margin: 16px auto;
    display: grid;
    grid-template-columns: 1fr 330px;
    gap: 18px;
    padding: 0 16px;
    align-items: start;
  }}
  .panel {{
    background: #fff;
    border: 1px solid #d5d9d9;
    border-radius: 6px;
    padding: 18px 20px;
  }}
  .chk-section {{
    border-bottom: 1px solid #e3e6e6;
    padding: 14px 0;
  }}
  .chk-section:last-child {{ border-bottom: none; }}
  .chk-title {{
    font-size: 16px;
    font-weight: 700;
    margin-bottom: 10px;
    color: #0f1111;
  }}
  .summary-row {{
    display: flex;
    justify-content: space-between;
    margin-bottom: 6px;
    font-size: 13px;
  }}
  .summary-total {{
    border-top: 1px solid #d5d9d9;
    padding-top: 10px;
    margin-top: 8px;
    font-size: 17px;
    font-weight: 700;
    color: #b12704;
    display: flex;
    justify-content: space-between;
  }}

  /* Modal */
  .modal-bg {{
    position: fixed;
    inset: 0;
    background: rgba(15,17,17,0.58);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 120;
  }}
  .modal-bg.open {{ display: flex; }}
  .modal-card {{
    background: #fff;
    border-radius: 8px;
    width: 470px;
    overflow: hidden;
    box-shadow: 0 16px 40px rgba(0,0,0,0.35);
  }}
  .modal-top {{
    background: #f0f2f2;
    border-bottom: 1px solid #d5d9d9;
    padding: 12px 16px;
    font-weight: 700;
    font-size: 15px;
    display: flex;
    justify-content: space-between;
  }}
  .modal-body {{ padding: 16px; }}
  .modal-foot {{
    background: #f0f2f2;
    border-top: 1px solid #d5d9d9;
    padding: 12px 16px;
    display: flex;
    justify-content: flex-end;
    gap: 10px;
  }}
  .hidden {{ display: none !important; }}
</style>
</head>
<body>

<div class="nav-main">
  <button class="logo-btn" data-track-id="nav-logo" onclick="goHome()">
    <div class="logo-word">River<span>Mart</span></div>
  </button>
  <div class="deliver-box">
    Deliver to Alex
    <strong id="headerDeliverCity">Riverton 92501</strong>
  </div>
  <div class="search-bar">
    <select class="dept-sel" id="navDeptSel" aria-label="Search department"></select>
    <input class="search-in" id="navSearchInput" placeholder="Search RiverMart" onkeydown="if(event.key==='Enter') runSearch()" />
    <button class="search-go" id="navSearchGo" data-track-id="nav-search-go" onclick="runSearch()">&#128269;</button>
  </div>
  <button class="nav-link" data-track-id="nav-account" onclick="goCheckout()">
    Hello, Alex
    <strong>Account &amp; Lists</strong>
  </button>
  <button class="nav-link" data-track-id="nav-orders" onclick="showOrdersBanner()">
    Returns
    <strong>&amp; Orders</strong>
  </button>
  <button class="cart-btn" id="navCartBtn" data-track-id="nav-cart" onclick="goCart()">
    <span>Cart</span>
    <span class="cart-count" id="navCartCount">0</span>
  </button>
</div>

<div class="nav-sub" id="navSubBar"></div>

<!-- VIEW: HOME -->
<div id="view-home" class="home-wrap">
  <div class="hero">
    <div>
      <h1>Seasonal Tech, Office &amp; Home Deals</h1>
      <p>Fast RiverPrime delivery, member deals, and verified ratings across thousands of workstation essentials.</p>
    </div>
    <button class="amz-btn yellow" data-track-id="hero-browse-deals" onclick="browseDept('Office Products')">Explore Office Deals</button>
  </div>
  <div class="home-grid" id="homeCards"></div>
  <div class="home-grid" style="margin-top:16px;" id="homeRow2"></div>
</div>

<!-- VIEW: SEARCH RESULTS -->
<div id="view-search" class="hidden">
  <div class="results-bar">
    <div id="resultsSummary">Showing 0 results</div>
    <div>
      <label for="sortSel" style="font-size:12px;margin-right:4px;">Sort by:</label>
      <select id="sortSel" onchange="renderSearchResults()" style="padding:4px 8px;border-radius:6px;border:1px solid #d5d9d9;">
        <option value="featured">Featured</option>
        <option value="price_asc">Price: Low to High</option>
        <option value="price_desc">Price: High to Low</option>
        <option value="rating_desc">Avg. Customer Review</option>
      </select>
    </div>
  </div>

  <div class="results-layout">
    <aside class="filter-rail">
      <div class="filter-sec">
        <h4>RiverPrime</h4>
        <label class="filter-lbl">
          <input type="checkbox" id="fltPrime" onchange="renderSearchResults()" />
          <span class="prime-tag">RiverPrime</span> Eligible
        </label>
      </div>
      <div class="filter-sec">
        <h4>Customer Reviews</h4>
        <label class="filter-lbl"><input type="radio" name="fltRating" value="0" checked onchange="renderSearchResults()" /> All Ratings</label>
        <label class="filter-lbl"><input type="radio" name="fltRating" value="4" onchange="renderSearchResults()" /> <span class="stars">&#9733;&#9733;&#9733;&#9733;&#9734;</span> &amp; Up (4+)</label>
        <label class="filter-lbl"><input type="radio" name="fltRating" value="3" onchange="renderSearchResults()" /> <span class="stars">&#9733;&#9733;&#9733;&#9734;&#9734;</span> &amp; Up (3+)</label>
      </div>
      <div class="filter-sec">
        <h4>Brand</h4>
        <div id="fltBrands"></div>
      </div>
      <div class="filter-sec">
        <h4>Price</h4>
        <div style="display:flex;gap:5px;align-items:center;">
          <input id="fltMinPrice" placeholder="$ Min" style="width:70px;padding:4px;border:1px solid #a2a6ac;border-radius:4px;" />
          <span>-</span>
          <input id="fltMaxPrice" placeholder="$ Max" style="width:70px;padding:4px;border:1px solid #a2a6ac;border-radius:4px;" />
          <button class="amz-btn" style="padding:4px 9px;border-radius:6px;" onclick="renderSearchResults()">Go</button>
        </div>
      </div>
      <div class="filter-sec">
        <h4>Condition</h4>
        <label class="filter-lbl"><input type="checkbox" id="fltNewOnly" onchange="renderSearchResults()" /> New Only</label>
      </div>
      <div class="filter-sec">
        <h4>Seller</h4>
        <label class="filter-lbl"><input type="checkbox" id="fltDirectOnly" onchange="renderSearchResults()" /> RiverMart Direct</label>
      </div>
      <button class="amz-btn" style="border-radius:6px;" onclick="clearSearchFilters()">Clear All Filters</button>
    </aside>
    <div class="results-list" id="resultsList"></div>
  </div>
</div>

<!-- VIEW: PRODUCT DETAIL PAGE -->
<div id="view-pdp" class="pdp-wrap hidden">
  <div class="crumb" id="pdpCrumb"></div>
  <div class="pdp-grid" id="pdpContent"></div>
</div>

<!-- VIEW: CART -->
<div id="view-cart" class="two-col hidden">
  <div class="panel">
    <h2 style="margin:0 0 12px;border-bottom:1px solid #e3e6e6;padding-bottom:8px;">Shopping Cart</h2>
    <div id="cartItems"></div>
  </div>
  <div class="panel" id="cartSidebar"></div>
</div>

<!-- VIEW: CHECKOUT -->
<div id="view-checkout" class="two-col hidden">
  <div class="panel">
    <h2 style="margin:0 0 4px;">Checkout</h2>
    <div style="color:#565959;margin-bottom:10px;font-size:12px;">Review shipping address, payment, promo code, and delivery speed before placing your order.</div>

    <div class="chk-section">
      <div class="chk-title">1. Choose a shipping address</div>
      <div id="chkAddresses" style="display:flex;flex-direction:column;gap:8px;"></div>
    </div>

    <div class="chk-section">
      <div class="chk-title">2. Payment method &amp; promotional codes</div>
      <div style="margin-bottom:10px;">
        <label class="filter-lbl"><input type="radio" name="payMethod" value="visa_4242" checked /> <strong>Visa</strong> ending in 4242 (Default)</label>
        <label class="filter-lbl"><input type="radio" name="payMethod" value="mc_8819" /> <strong>Mastercard</strong> ending in 8819</label>
      </div>
      <div style="font-weight:600;margin-bottom:5px;">Add a gift card or promotion code</div>
      <div style="display:flex;gap:8px;align-items:center;">
        <input id="promoInput" placeholder="Enter promo code" style="width:220px;padding:6px 8px;border:1px solid #888c8c;border-radius:4px;" />
        <button class="amz-btn" style="border-radius:6px;padding:6px 14px;" id="btnApplyPromo" data-track-id="btn-apply-promo" onclick="applyPromo()">Apply</button>
        <span id="promoStatus" style="font-size:12px;"></span>
      </div>
    </div>

    <div class="chk-section">
      <div class="chk-title">3. Review items and shipping speed</div>
      <div id="chkItemsReview" style="margin-bottom:12px;"></div>
      <div style="font-weight:700;margin-bottom:6px;">Choose your delivery option:</div>
      <div id="chkShippingOpts" style="display:flex;flex-direction:column;gap:7px;"></div>
    </div>
  </div>

  <div class="panel" id="checkoutSummaryBox"></div>
</div>

<!-- VIEW: ORDER CONFIRMATION -->
<div id="view-confirm" class="home-wrap hidden">
  <div class="panel" style="max-width:760px;margin:24px auto;border-left:5px solid #067d62;">
    <h2 style="color:#067d62;margin:0 0 8px;">Order placed, thank you!</h2>
    <div id="confirmDetails" style="font-size:14px;line-height:1.6;"></div>
  </div>
</div>

<!-- MODAL: PROTECTION PLAN UPSELL -->
<div class="modal-bg" id="upsellModal">
  <div class="modal-card">
    <div class="modal-top">
      <span>Add to your order: 2-Year Accident Protection?</span>
      <button style="border:none;background:none;font-size:18px;cursor:pointer;" onclick="declineUpsell()">&times;</button>
    </div>
    <div class="modal-body">
      <p style="margin:0 0 8px;">Protect <strong id="upsellProdName"></strong> against drops, spills, and electrical surges for 2 full years.</p>
      <div style="font-weight:700;font-size:16px;color:#b12704;" id="upsellPrice"></div>
    </div>
    <div class="modal-foot">
      <button class="amz-btn" id="btnUpsellNo" data-track-id="btn-upsell-no" onclick="declineUpsell()">No Thanks</button>
      <button class="amz-btn yellow" id="btnUpsellYes" data-track-id="btn-upsell-yes" onclick="acceptUpsell()">Add Protection</button>
    </div>
  </div>
</div>

<script>
const BOOT = {boot_json};

let cart = [];
let activeProduct = null;
let pdpColor = null;
let pdpEdition = null;
let pdpPurchaseMode = 'subscribe';
let pdpQty = 1;
let pendingAdd = null;

let chkAddressId = 'home';
let chkShippingId = 'prime_free';
let appliedPromo = null;

const fmtMoney = (cents) => '$' + (cents / 100).toFixed(2);

function productSvg(colorHex, label) {{
  return `<svg width="160" height="105" viewBox="0 0 160 105" xmlns="http://www.w3.org/2000/svg">
    <rect x="14" y="26" width="132" height="52" rx="10" fill="${{colorHex}}" stroke="#334155" stroke-width="2"/>
    <rect x="26" y="45" width="18" height="10" rx="2" fill="#0f172a"/>
    <rect x="52" y="45" width="18" height="10" rx="2" fill="#0f172a"/>
    <rect x="78" y="45" width="24" height="10" rx="2" fill="#0f172a"/>
    <circle cx="122" cy="50" r="6" fill="#0f172a"/>
    <circle cx="135" cy="50" r="3" fill="#22c55e"/>
    <text x="80" y="96" text-anchor="middle" font-size="10" fill="#475569" font-family="sans-serif">${{label}}</text>
  </svg>`;
}}

function init() {{
  const deptSel = document.getElementById('navDeptSel');
  BOOT.departments.forEach(d => {{
    const opt = document.createElement('option');
    opt.value = d;
    opt.textContent = d;
    deptSel.appendChild(opt);
  }});

  const subBar = document.getElementById('navSubBar');
  ['All Departments', "Today's Deals", 'Computer Accessories', 'Electronics', 'Office Products', 'Audio', 'Home & Kitchen', 'Lighting', 'Tools & Home Improvement'].forEach(d => {{
    const btn = document.createElement('button');
    btn.className = 'sub-btn';
    btn.textContent = d;
    btn.onclick = () => browseDept(d === "Today's Deals" ? 'All Departments' : d);
    subBar.appendChild(btn);
  }});

  // Populate brands filter
  const brands = Array.from(new Set(BOOT.catalog.map(p => p.brand))).sort();
  document.getElementById('fltBrands').innerHTML = brands.map(b =>
    `<label class="filter-lbl"><input type="checkbox" name="fltBrand" value="${{b}}" onchange="renderSearchResults()" /> ${{b}}</label>`
  ).join('');

  renderHome();
  updateCartBadge();
}}

function showView(id) {{
  ['home','search','pdp','cart','checkout','confirm'].forEach(v => {{
    document.getElementById('view-' + v).classList.toggle('hidden', v !== id);
  }});
  window.scrollTo(0, 0);
}}

function goHome() {{ showView('home'); }}
function showOrdersBanner() {{ alert('No recent orders yet. Complete checkout to place an order.'); }}

function renderHome() {{
  const nonTarget = BOOT.catalog.filter(p => p.product_id !== 'apexlink-hub12-pro');
  const groups = [
    ['Office & Ergonomics', nonTarget.filter(p => ['Office Products','Lighting'].includes(p.department)).slice(0, 3)],
    ['Audio & Charging', nonTarget.filter(p => ['Audio','Electronics'].includes(p.department)).slice(0, 3)],
    ['Home & Workshop', nonTarget.filter(p => ['Home & Kitchen','Tools & Home Improvement'].includes(p.department)).slice(0, 3)],
    ['Popular Accessories', nonTarget.filter(p => p.department === 'Computer Accessories' && !p.title.includes('12-in-1')).slice(0, 3)],
  ];
  document.getElementById('homeCards').innerHTML = groups.map(([title, items]) => `
    <div class="home-card">
      <h3>${{title}}</h3>
      ${{items.map(p => {{
        const dv = p.variants.find(v => v.sku === p.default_sku) || p.variants[0];
        return `<div class="mini-item" data-interactive="1" onclick="openProduct('${{p.product_id}}')">
          <span style="font-size:12.5px;">${{p.title.slice(0, 44)}}</span>
          <strong>${{fmtMoney(dv.price_cents)}}</strong>
        </div>`;
      }}).join('')}}
    </div>
  `).join('');

  document.getElementById('homeRow2').innerHTML = `
    <div class="home-card"><h3>RiverPrime Member Benefits</h3><div style="color:#565959;font-size:12.5px;">Free 3-5 day shipping on eligible items, plus discounted Two-Day Express upgrades at checkout.</div><button class="amz-btn" onclick="browseDept('Electronics')">Browse Electronics</button></div>
    <div class="home-card"><h3>Top Rated Lighting</h3><div style="color:#565959;font-size:12.5px;">Desk light bars, bias lighting, and high-CRI studio lamps for eye comfort.</div><button class="amz-btn" onclick="browseDept('Lighting')">Shop Lighting</button></div>
    <div class="home-card"><h3>Audio &amp; Studio Gear</h3><div style="color:#565959;font-size:12.5px;">Active noise-canceling headphones and desktop interfaces.</div><button class="amz-btn" onclick="browseDept('Audio')">Shop Audio</button></div>
    <div class="home-card"><h3>Tools &amp; Precision Kits</h3><div style="color:#565959;font-size:12.5px;">Precision driver sets, cable organizers, and workbench upgrades.</div><button class="amz-btn" onclick="browseDept('Tools & Home Improvement')">Shop Tools</button></div>
  `;
}}

function browseDept(dept) {{
  document.getElementById('navDeptSel').value = dept;
  document.getElementById('navSearchInput').value = '';
  runSearch();
}}

function runSearch() {{
  showView('search');
  renderSearchResults();
}}

function clearSearchFilters() {{
  document.getElementById('fltPrime').checked = false;
  document.querySelector('input[name="fltRating"][value="0"]').checked = true;
  document.querySelectorAll('input[name="fltBrand"]').forEach(c => c.checked = false);
  document.getElementById('fltMinPrice').value = '';
  document.getElementById('fltMaxPrice').value = '';
  document.getElementById('fltNewOnly').checked = false;
  document.getElementById('fltDirectOnly').checked = false;
  renderSearchResults();
}}

function renderSearchResults() {{
  const q = document.getElementById('navSearchInput').value.trim().toLowerCase();
  const dept = document.getElementById('navDeptSel').value;
  const primeOnly = document.getElementById('fltPrime').checked;
  const minRating = Number(document.querySelector('input[name="fltRating"]:checked').value || 0);
  const pickedBrands = new Set(Array.from(document.querySelectorAll('input[name="fltBrand"]:checked')).map(i => i.value));
  const minP = Number(document.getElementById('fltMinPrice').value || 0) * 100;
  const maxP = Number(document.getElementById('fltMaxPrice').value || 0) * 100;
  const newOnly = document.getElementById('fltNewOnly').checked;
  const directOnly = document.getElementById('fltDirectOnly').checked;
  const sortMode = document.getElementById('sortSel').value;

  const tokens = q.split(/\\s+/).filter(Boolean);
  let matches = BOOT.catalog.filter(p => {{
    if (dept && dept !== 'All Departments' && p.department !== dept) return false;
    if (primeOnly && !p.prime) return false;
    if (p.rating < minRating) return false;
    if (pickedBrands.size && !pickedBrands.has(p.brand)) return false;
    const dv = p.variants.find(v => v.sku === p.default_sku) || p.variants[0];
    if (minP > 0 && dv.price_cents < minP) return false;
    if (maxP > 0 && dv.price_cents > maxP) return false;
    if (newOnly && p.condition !== 'New') return false;
    if (directOnly && p.seller !== 'RiverMart Direct') return false;
    if (tokens.length) {{
      const hay = `${{p.title}} ${{p.brand}} ${{p.department}} ${{p.bullets.join(' ')}}`.toLowerCase();
      return tokens.every(t => hay.includes(t));
    }}
    return true;
  }});

  if (sortMode === 'price_asc') matches.sort((a,b) => a.variants[0].price_cents - b.variants[0].price_cents);
  else if (sortMode === 'price_desc') matches.sort((a,b) => b.variants[0].price_cents - a.variants[0].price_cents);
  else if (sortMode === 'rating_desc') matches.sort((a,b) => b.rating - a.rating);
  else matches.sort((a,b) => (b.sponsored ? 1 : 0) - (a.sponsored ? 1 : 0));

  document.getElementById('resultsSummary').innerHTML =
    `<strong>${{matches.length}} results</strong>${{q ? ` for <span style="color:#c45500;">"${{q}}"</span>` : ''}}`;

  const list = document.getElementById('resultsList');
  if (!matches.length) {{
    list.innerHTML = `<div style="padding:28px;color:#565959;">No products matched those filters. Try clearing one or more filters on the left.</div>`;
    return;
  }}
  list.innerHTML = matches.map(p => {{
    const dv = p.variants.find(v => v.sku === p.default_sku) || p.variants[0];
    const stars = '&#9733;'.repeat(Math.round(p.rating)) + '&#9734;'.repeat(5 - Math.round(p.rating));
    return `<div class="prod-row ${{p.sponsored ? 'sponsored' : ''}}">
      <div class="prod-thumb" data-interactive="1" onclick="openProduct('${{p.product_id}}')">${{productSvg(dv.color_hex, p.brand)}}</div>
      <div>
        ${{p.sponsored ? '<div class="sponsored-tag">Sponsored</div>' : ''}}
        <button class="prod-title-link" data-track-id="open-${{p.product_id}}" onclick="openProduct('${{p.product_id}}')">${{p.title}}</button>
        <div style="margin:5px 0;"><span class="stars">${{stars}}</span> <strong>${{p.rating}}</strong> <span style="color:#007185;">(${{p.review_count.toLocaleString()}})</span></div>
        <div><span class="price-big">${{fmtMoney(dv.price_cents)}}</span><span class="msrp">${{fmtMoney(dv.msrp_cents)}}</span></div>
        <div style="margin-top:5px;">${{p.prime ? '<span class="prime-tag">RiverPrime</span> &middot; ' : ''}}<span>${{p.delivery_label}}</span></div>
        <div style="color:#565959;font-size:11.5px;margin-top:4px;">${{p.variants.length}} option(s) &middot; Condition: ${{p.condition}} &middot; Seller: ${{p.seller}}</div>
      </div>
      <div style="display:flex;flex-direction:column;justify-content:center;gap:8px;">
        <button class="amz-btn" data-track-id="details-${{p.product_id}}" onclick="openProduct('${{p.product_id}}')">See Options</button>
        <button class="amz-btn yellow" data-track-id="quickadd-${{p.product_id}}" onclick="quickAddDefault('${{p.product_id}}')">Add Default to Cart</button>
      </div>
    </div>`;
  }}).join('');
}}

function quickAddDefault(productId) {{
  const p = BOOT.catalog.find(x => x.product_id === productId);
  if (!p) return;
  const dv = p.variants.find(v => v.sku === p.default_sku) || p.variants[0];
  addToCartImmediate(p, dv, 1, 'one_time', false);
  goCart();
}}

function openProduct(productId) {{
  activeProduct = BOOT.catalog.find(x => x.product_id === productId);
  if (!activeProduct) return;
  const dv = activeProduct.variants.find(v => v.sku === activeProduct.default_sku) || activeProduct.variants[0];
  pdpColor = dv.color;
  pdpEdition = dv.edition;
  pdpPurchaseMode = activeProduct.subscribe_eligible ? 'subscribe' : 'one_time';
  pdpQty = 1;
  showView('pdp');
  renderPdp();
}}

function currentVariant() {{
  return activeProduct.variants.find(v => v.color === pdpColor && v.edition === pdpEdition)
    || activeProduct.variants.find(v => v.color === pdpColor)
    || activeProduct.variants[0];
}}

function renderPdp() {{
  const p = activeProduct;
  const v = currentVariant();
  const colors = Array.from(new Map(p.variants.map(x => [x.color, x.color_hex])).entries());
  const editions = Array.from(new Set(p.variants.map(x => x.edition)));

  document.getElementById('pdpCrumb').innerHTML =
    `<button style="background:none;border:none;color:#007185;cursor:pointer;padding:0;" onclick="goHome()">Home</button> &rsaquo; ` +
    `<button style="background:none;border:none;color:#007185;cursor:pointer;padding:0;" onclick="browseDept('${{p.department}}')">${{p.department}}</button> &rsaquo; ` +
    `<span>${{p.brand}}</span>`;

  const effectivePrice = pdpPurchaseMode === 'subscribe' ? Math.round(v.price_cents * 0.95) : v.price_cents;

  document.getElementById('pdpContent').innerHTML = `
    <div class="pdp-img-box">
      ${{productSvg(v.color_hex, `${{v.color}} · ${{v.edition}}`)}}
      <div style="font-size:12px;color:#565959;font-family:monospace;">SKU: ${{v.sku}}</div>
    </div>

    <div>
      <h1 style="margin:0 0 6px;font-size:21px;line-height:1.25;">${{p.title}}</h1>
      <div style="color:#007185;font-size:12.5px;margin-bottom:6px;">Visit the ${{p.brand}} Store</div>
      <div style="margin-bottom:10px;"><span class="stars">&#9733;&#9733;&#9733;&#9733;&#9733;</span> <strong>${{p.rating}}</strong> (${{p.review_count.toLocaleString()}} ratings) &middot; ${{p.prime ? '<span class="prime-tag">RiverPrime</span>' : 'Standard Fulfillment'}}</div>
      <div style="border-top:1px solid #e3e6e6;border-bottom:1px solid #e3e6e6;padding:10px 0;margin-bottom:12px;">
        <span class="price-big">${{fmtMoney(v.price_cents)}}</span>
        <span class="msrp">List Price: ${{fmtMoney(v.msrp_cents)}}</span>
      </div>

      <div class="variant-group">
        <div>Color: <strong>${{pdpColor}}</strong></div>
        <div class="variant-pills">
          ${{colors.map(([c, hex]) => `
            <button class="var-btn ${{c === pdpColor ? 'active' : ''}}" data-track-id="color-${{c}}" onclick="pickColor('${{c}}')">
              <span class="swatch-dot" style="background:${{hex}}"></span>${{c}}
            </button>
          `).join('')}}
        </div>
      </div>

      <div class="variant-group">
        <div>Edition / Power: <strong>${{pdpEdition}}</strong></div>
        <div class="variant-pills">
          ${{editions.map(ed => `
            <button class="var-btn ${{ed === pdpEdition ? 'active' : ''}}" data-track-id="edition-${{ed}}" onclick="pickEdition('${{ed}}')">${{ed}}</button>
          `).join('')}}
        </div>
      </div>

      <div style="margin-top:14px;">
        <strong>About this item</strong>
        <ul style="padding-left:18px;margin:6px 0;line-height:1.5;">
          ${{p.bullets.map(b => `<li>${{b}}</li>`).join('')}}
        </ul>
      </div>

      <div style="margin-top:16px;border-top:1px solid #e3e6e6;padding-top:12px;">
        <strong>Technical Details</strong>
        <table style="width:100%;border-collapse:collapse;margin-top:6px;font-size:12px;">
          ${{Object.entries(p.specs || {{}}).map(([k, val]) => `
            <tr><td style="padding:4px 8px;background:#f3f4f6;border:1px solid #e5e7eb;width:140px;font-weight:600;">${{k}}</td><td style="padding:4px 8px;border:1px solid #e5e7eb;">${{val}}</td></tr>
          `).join('')}}
        </table>
      </div>

      <div style="margin-top:16px;border-top:1px solid #e3e6e6;padding-top:12px;">
        <strong>Top Customer Reviews</strong>
        <div style="margin-top:6px;font-size:12px;color:#334155;">
          <div style="margin-bottom:6px;"><span class="stars">&#9733;&#9733;&#9733;&#9733;&#9733;</span> <strong>Solid build &amp; reliable 4K output</strong> &mdash; Runs dual monitors and 2.5GbE without dropouts.</div>
          <div><span class="stars">&#9733;&#9733;&#9733;&#9733;&#9734;</span> <strong>Good hub, watch the power edition</strong> &mdash; Make sure to pick the 100W edition if powering a larger laptop.</div>
        </div>
      </div>
    </div>

    <div class="buy-box">
      ${{p.subscribe_eligible ? `
        <label class="radio-card ${{pdpPurchaseMode === 'subscribe' ? 'active' : ''}}" data-track-id="mode-subscribe">
          <input type="radio" name="pMode" value="subscribe" ${{pdpPurchaseMode === 'subscribe' ? 'checked' : ''}} onchange="setPurchaseMode('subscribe')" />
          <div>
            <strong>Subscribe &amp; Save (5% off)</strong>
            <div style="color:#b12704;font-weight:700;">${{fmtMoney(Math.round(v.price_cents * 0.95))}}</div>
            <div style="font-size:11px;color:#565959;">Auto-delivers every 30 days</div>
          </div>
        </label>
        <label class="radio-card ${{pdpPurchaseMode === 'one_time' ? 'active' : ''}}" data-track-id="mode-onetime">
          <input type="radio" name="pMode" value="one_time" ${{pdpPurchaseMode === 'one_time' ? 'checked' : ''}} onchange="setPurchaseMode('one_time')" />
          <div>
            <strong>One-Time Purchase</strong>
            <div style="font-weight:700;">${{fmtMoney(v.price_cents)}}</div>
          </div>
        </label>
      ` : `<div class="price-big">${{fmtMoney(effectivePrice)}}</div>`}}

      <div style="color:#007600;font-size:15px;font-weight:600;">In Stock</div>
      <div style="font-size:12px;">${{p.delivery_label}}</div>
      <div style="display:flex;align-items:center;gap:8px;">
        <label for="pdpQtySel" style="font-weight:600;">Qty:</label>
        <select id="pdpQtySel" style="padding:5px 10px;border-radius:6px;border:1px solid #a2a6ac;" onchange="pdpQty = Number(this.value)">
          ${{[1,2,3,4,5,6,7,8,9,10].map(n => `<option value="${{n}}" ${{n === pdpQty ? 'selected' : ''}}>${{n}}</option>`).join('')}}
        </select>
      </div>
      <button class="amz-btn yellow" id="btnAddToCart" data-track-id="btn-add-to-cart" onclick="handleAddToCart()">Add to Cart</button>
      <button class="amz-btn orange" data-track-id="btn-buy-now" onclick="handleBuyNow()">Buy Now</button>
      <div style="font-size:11.5px;color:#565959;border-top:1px solid #eee;padding-top:8px;">
        Ships from: RiverMart<br/>Sold by: ${{p.seller}}
      </div>
    </div>
  `;
}}

function pickColor(c) {{ pdpColor = c; renderPdp(); }}
function pickEdition(ed) {{ pdpEdition = ed; renderPdp(); }}
function setPurchaseMode(m) {{ pdpPurchaseMode = m; renderPdp(); }}

function handleAddToCart() {{
  const v = currentVariant();
  if (activeProduct.protection_plan_cents > 0) {{
    pendingAdd = {{ product: activeProduct, variant: v, qty: pdpQty, mode: pdpPurchaseMode, goCheckoutAfter: false }};
    document.getElementById('upsellProdName').textContent = `${{activeProduct.title}} (${{v.color}}, ${{v.edition}})`;
    document.getElementById('upsellPrice').textContent = `+${{fmtMoney(activeProduct.protection_plan_cents)}} (2-Year Protection)`;
    document.getElementById('upsellModal').classList.add('open');
  }} else {{
    addToCartImmediate(activeProduct, v, pdpQty, pdpPurchaseMode, false);
    goCart();
  }}
}}

function handleBuyNow() {{
  const v = currentVariant();
  if (activeProduct.protection_plan_cents > 0) {{
    pendingAdd = {{ product: activeProduct, variant: v, qty: pdpQty, mode: pdpPurchaseMode, goCheckoutAfter: true }};
    document.getElementById('upsellProdName').textContent = `${{activeProduct.title}} (${{v.color}}, ${{v.edition}})`;
    document.getElementById('upsellPrice').textContent = `+${{fmtMoney(activeProduct.protection_plan_cents)}} (2-Year Protection)`;
    document.getElementById('upsellModal').classList.add('open');
  }} else {{
    addToCartImmediate(activeProduct, v, pdpQty, pdpPurchaseMode, false);
    goCheckout();
  }}
}}

function acceptUpsell() {{
  document.getElementById('upsellModal').classList.remove('open');
  if (!pendingAdd) return;
  addToCartImmediate(pendingAdd.product, pendingAdd.variant, pendingAdd.qty, pendingAdd.mode, true);
  const goChk = pendingAdd.goCheckoutAfter;
  pendingAdd = null;
  if (goChk) goCheckout(); else goCart();
}}

function declineUpsell() {{
  document.getElementById('upsellModal').classList.remove('open');
  if (!pendingAdd) return;
  addToCartImmediate(pendingAdd.product, pendingAdd.variant, pendingAdd.qty, pendingAdd.mode, false);
  const goChk = pendingAdd.goCheckoutAfter;
  pendingAdd = null;
  if (goChk) goCheckout(); else goCart();
}}

function addToCartImmediate(product, variant, qty, mode, protection) {{
  const existing = cart.find(i => i.sku === variant.sku && i.purchase_mode === mode && i.protection_plan === protection);
  if (existing) {{
    existing.quantity += qty;
  }} else {{
    cart.push({{
      product_id: product.product_id,
      title: product.title,
      sku: variant.sku,
      color: variant.color,
      edition: variant.edition,
      unit_price_cents: mode === 'subscribe' ? Math.round(variant.price_cents * 0.95) : variant.price_cents,
      protection_plan_cents: protection ? product.protection_plan_cents : 0,
      protection_plan: protection,
      purchase_mode: mode,
      quantity: qty,
    }});
  }}
  updateCartBadge();
}}

function updateCartBadge() {{
  const totalQty = cart.reduce((acc, i) => acc + i.quantity, 0);
  document.getElementById('navCartCount').textContent = String(totalQty);
}}

function cartSubtotalCents() {{
  return cart.reduce((acc, i) => acc + (i.unit_price_cents + i.protection_plan_cents) * i.quantity, 0);
}}

function removeCartItem(idx) {{
  cart.splice(idx, 1);
  updateCartBadge();
  renderCart();
}}

function goCart() {{
  showView('cart');
  renderCart();
}}

function renderCart() {{
  const itemsEl = document.getElementById('cartItems');
  if (!cart.length) {{
    itemsEl.innerHTML = `<div style="padding:20px 0;color:#565959;">Your RiverMart cart is empty.</div>`;
    document.getElementById('cartSidebar').innerHTML = `<div style="color:#565959;">Add items to proceed to checkout.</div>`;
    return;
  }}
  itemsEl.innerHTML = cart.map((i, idx) => `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid #e3e6e6;padding:12px 0;">
      <div>
        <div style="font-size:15px;font-weight:600;">${{i.title}}</div>
        <div style="font-size:12px;color:#565959;">Variant: ${{i.color}} &middot; ${{i.edition}} &middot; SKU: ${{i.sku}}</div>
        <div style="font-size:12px;color:#565959;">Mode: <strong>${{i.purchase_mode === 'subscribe' ? 'Subscribe & Save (Auto-deliver)' : 'One-Time Purchase'}}</strong>${{i.protection_plan ? ' &middot; +2-Year Protection Plan' : ''}}</div>
        <div style="margin-top:6px;display:flex;gap:10px;align-items:center;">
          <span>Qty: <strong>${{i.quantity}}</strong></span>
          <button style="background:none;border:none;color:#007185;cursor:pointer;" onclick="removeCartItem(${{idx}})">Delete</button>
        </div>
      </div>
      <div style="font-size:16px;font-weight:700;">${{fmtMoney((i.unit_price_cents + i.protection_plan_cents) * i.quantity)}}</div>
    </div>
  `).join('');

  const sub = cartSubtotalCents();
  const qty = cart.reduce((a, i) => a + i.quantity, 0);
  document.getElementById('cartSidebar').innerHTML = `
    <div style="font-size:16px;margin-bottom:12px;">Subtotal (${{qty}} item${{qty===1?'':'s'}}): <strong>${{fmtMoney(sub)}}</strong></div>
    <button class="amz-btn yellow" style="width:100%;" id="btnProceedCheckout" data-track-id="btn-proceed-checkout" onclick="goCheckout()">Proceed to Checkout</button>
  `;
}}

function goCheckout() {{
  showView('checkout');
  renderCheckout();
}}

function selectAddress(id) {{
  chkAddressId = id;
  const addr = BOOT.addresses.find(a => a.id === id);
  if (addr) document.getElementById('headerDeliverCity').textContent = addr.city_state_zip;
  renderCheckout();
}}

function selectShipping(id) {{
  chkShippingId = id;
  renderCheckout();
}}

function applyPromo() {{
  const code = document.getElementById('promoInput').value.trim().toUpperCase();
  const statusEl = document.getElementById('promoStatus');
  const p = BOOT.promos[code];
  if (!code) {{
    appliedPromo = null;
    statusEl.textContent = '';
  }} else if (p && p.valid) {{
    appliedPromo = code;
    statusEl.style.color = '#067d62';
    statusEl.textContent = `Applied ${{code}} (${{p.percent_off}}% off)`;
  }} else {{
    appliedPromo = null;
    statusEl.style.color = '#b12704';
    statusEl.textContent = p ? p.label : `Code "${{code}}" is not valid.`;
  }}
  renderCheckoutSummary();
}}

function renderCheckout() {{
  document.getElementById('chkAddresses').innerHTML = BOOT.addresses.map(a => `
    <label class="radio-card ${{a.id === chkAddressId ? 'active' : ''}}" data-track-id="addr-${{a.id}}">
      <input type="radio" name="chkAddr" value="${{a.id}}" ${{a.id === chkAddressId ? 'checked' : ''}} onchange="selectAddress('${{a.id}}')" />
      <div>
        <strong>${{a.label}}</strong> &mdash; ${{a.name}}, ${{a.line1}}, ${{a.city_state_zip}}
      </div>
    </label>
  `).join('');

  document.getElementById('chkItemsReview').innerHTML = cart.length
    ? cart.map(i => `<div style="font-size:12.5px;padding:4px 0;"><strong>${{i.quantity}}x</strong> ${{i.title}} (${{i.color}}, ${{i.edition}}) &mdash; ${{i.purchase_mode === 'subscribe' ? 'Subscribe & Save' : 'One-Time'}}${{i.protection_plan ? ' + Protection' : ''}}</div>`).join('')
    : '<div style="color:#b12704;">Cart is empty.</div>';

  document.getElementById('chkShippingOpts').innerHTML = BOOT.shipping_options.map(s => `
    <label class="radio-card ${{s.id === chkShippingId ? 'active' : ''}}" data-track-id="ship-${{s.id}}">
      <input type="radio" name="chkShip" value="${{s.id}}" ${{s.id === chkShippingId ? 'checked' : ''}} onchange="selectShipping('${{s.id}}')" />
      <div>
        <strong>${{s.label}}</strong> (${{s.cost_cents === 0 ? 'FREE' : fmtMoney(s.cost_cents)}})
        <div style="font-size:11.5px;color:#565959;">${{s.eta}}</div>
      </div>
    </label>
  `).join('');

  renderCheckoutSummary();
}}

function renderCheckoutSummary() {{
  const sub = cartSubtotalCents();
  const ship = (BOOT.shipping_options.find(s => s.id === chkShippingId) || BOOT.shipping_options[0]).cost_cents;
  const promoObj = appliedPromo ? BOOT.promos[appliedPromo] : null;
  const disc = (promoObj && promoObj.valid) ? Math.round(sub * promoObj.percent_off / 100) : 0;
  const tax = Math.round(Math.max(0, sub - disc) * BOOT.tax_rate);
  const total = Math.max(0, sub - disc) + ship + tax;

  document.getElementById('checkoutSummaryBox').innerHTML = `
    <button class="amz-btn yellow" style="width:100%;margin-bottom:14px;" id="btnPlaceOrder" data-track-id="btn-place-order" onclick="placeOrder()">Place your order</button>
    <h3 style="margin:0 0 10px;font-size:15px;">Order Summary</h3>
    <div class="summary-row"><span>Items:</span><span>${{fmtMoney(sub)}}</span></div>
    <div class="summary-row"><span>Shipping &amp; handling:</span><span>${{fmtMoney(ship)}}</span></div>
    ${{disc > 0 ? `<div class="summary-row" style="color:#067d62;"><span>Promo (${{appliedPromo}}):</span><span>-${{fmtMoney(disc)}}</span></div>` : ''}}
    <div class="summary-row"><span>Estimated tax (8.25%):</span><span>${{fmtMoney(tax)}}</span></div>
    <div class="summary-total"><span>Order total:</span><span>${{fmtMoney(total)}}</span></div>
  `;
}}

async function placeOrder() {{
  if (!cart.length) return;
  const pay = document.querySelector('input[name="payMethod"]:checked').value;
  const res = await fetch('/api/orders', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{
      items: cart.map(i => ({{
        product_id: i.product_id,
        sku: i.sku,
        quantity: i.quantity,
        purchase_mode: i.purchase_mode,
        protection_plan: i.protection_plan,
      }})),
      shipping_address_id: chkAddressId,
      shipping_speed: chkShippingId,
      promo_code: appliedPromo,
      payment_method: pay,
    }}),
  }});
  const data = await res.json();
  cart = [];
  updateCartBadge();
  const addr = BOOT.addresses.find(a => a.id === data.shipping_address_id);
  document.getElementById('confirmDetails').innerHTML = `
    <div>Order ID: <strong>${{data.order_id}}</strong></div>
    <div>Shipping to: <strong>${{addr ? addr.label + ' — ' + addr.line1 + ', ' + addr.city_state_zip : data.shipping_address_id}}</strong></div>
    <div>Delivery speed: <strong>${{data.shipping_speed}}</strong></div>
    <div>Promo applied: <strong>${{data.promo_code || 'None'}}</strong></div>
    <div>Order total: <strong>${{fmtMoney(data.totals.total_cents)}}</strong></div>
  `;
  showView('confirm');
}}

init();
</script>
</body>
</html>
"""


def create_storefront_app(
    state: StorefrontAppState | None = None,
) -> tuple[FastAPI, StorefrontAppState]:
    app_state = state or StorefrontAppState()
    app = FastAPI(title="RiverMart Storefront Mock")

    sku_index: dict[str, tuple[StoreProduct, Any]] = {}
    for prod in app_state.catalog:
        for var in prod.variants:
            sku_index[var.sku] = (prod, var)

    bootstrap = {
        "departments": STOREFRONT_DEPARTMENTS,
        "addresses": STOREFRONT_ADDRESSES,
        "shipping_options": STOREFRONT_SHIPPING_OPTIONS,
        "promos": STOREFRONT_PROMOS,
        "tax_rate": 0.0825,
        "catalog": _catalog_to_json(app_state.catalog),
    }
    index_html = _storefront_html(bootstrap)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(content=index_html)

    @app.post("/api/orders")
    def place_order(payload: PlaceOrderPayload) -> dict[str, Any]:
        if not payload.items:
            raise HTTPException(status_code=400, detail="empty_cart")
        subtotal_cents = 0
        normalized_items: list[dict[str, Any]] = []
        for item in payload.items:
            found = sku_index.get(item.sku)
            if not found:
                raise HTTPException(status_code=400, detail=f"unknown_sku:{item.sku}")
            prod, var = found
            unit_cents = (
                round(var.price_cents * 0.95)
                if item.purchase_mode == "subscribe" and prod.subscribe_eligible
                else var.price_cents
            )
            prot_cents = prod.protection_plan_cents if item.protection_plan else 0
            subtotal_cents += (unit_cents + prot_cents) * item.quantity
            normalized_items.append(
                {
                    "product_id": prod.product_id,
                    "sku": var.sku,
                    "color": var.color,
                    "edition": var.edition,
                    "quantity": item.quantity,
                    "purchase_mode": item.purchase_mode,
                    "protection_plan": item.protection_plan,
                    "unit_price_cents": unit_cents,
                    "protection_plan_cents": prot_cents,
                }
            )
        ship_opt = next(
            (s for s in STOREFRONT_SHIPPING_OPTIONS if s["id"] == payload.shipping_speed),
            STOREFRONT_SHIPPING_OPTIONS[0],
        )
        promo_clean = payload.promo_code.strip().upper() if payload.promo_code else None
        if promo_clean and not (STOREFRONT_PROMOS.get(promo_clean) or {}).get("valid"):
            promo_clean = None
        totals = compute_storefront_totals(
            subtotal_cents=subtotal_cents,
            shipping_cents=int(ship_opt["cost_cents"]),
            promo_code=promo_clean,
        )
        order_rec = {
            "order_id": f"RM-{1001 + len(app_state.orders)}",
            "items": normalized_items,
            "shipping_address_id": payload.shipping_address_id,
            "shipping_speed": ship_opt["id"],
            "promo_code": promo_clean,
            "payment_method": payload.payment_method,
            "totals": totals,
        }
        app_state.orders.append(order_rec)
        return order_rec

    return app, app_state
