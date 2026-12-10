from __future__ import annotations

import csv
import io
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

PARAGON_CITIES: list[tuple[str, str, list[str]]] = [
    ("Oakdale", "Valley", ["95361", "95362"]),
    ("Riverton", "Valley", ["92501", "92502"]),
    ("Pinecrest", "Highland", ["95364", "95365"]),
    ("Westbrook", "Coastal", ["93101", "93102"]),
    ("Harborview", "Coastal", ["92660", "92661"]),
    ("Meadowbrook", "Bayview", ["94550", "94551"]),
]

PARAGON_STATUSES: list[str] = [
    "Active",
    "Coming Soon",
    "Active Under Contract",
    "Pending",
    "Closed",
    "Expired",
    "Withdrawn",
    "Hold",
]

PARAGON_STATUS_CODES: dict[str, str] = {
    "Active": "ACT",
    "Coming Soon": "CSN",
    "Active Under Contract": "AUC",
    "Pending": "PND",
    "Closed": "CLD",
    "Expired": "EXP",
    "Withdrawn": "WDN",
    "Hold": "HLD",
}

PARAGON_CLASSES: list[str] = [
    "Residential",
    "Residential Income",
    "Land",
    "Commercial",
]

PARAGON_SUBTYPES: list[str] = [
    "Single Family Residence",
    "Condominium",
    "Townhouse",
    "Manufactured Home",
    "Duplex",
]

PARAGON_SUBTYPE_CODES: dict[str, str] = {
    "Single Family Residence": "SFR",
    "Condominium": "CONDO",
    "Townhouse": "TWNHS",
    "Manufactured Home": "MANUF",
    "Duplex": "DUPLX",
}

PARAGON_MUST_HAVE_FEATURES: list[str] = [
    "Pool",
    "View",
    "Waterfront",
    "Single Story",
    "Fireplace",
    "Solar Owned",
    "Central Air",
    "Corner Lot",
]

PARAGON_MUST_NOT_HAVE_FEATURES: list[str] = [
    "Age Restricted (55+)",
    "Fixer / TLC",
    "Probate",
    "Short Sale",
    "Leased Land",
]

PARAGON_EXPORT_FORMATS: dict[str, tuple[str, list[str]]] = {
    "agent_full": (
        "Agent Full CSV (Default)",
        [
            "MLS #",
            "Class",
            "Status",
            "Property Sub Type",
            "Address",
            "City",
            "Postal Code",
            "List Price",
            "Close Price",
            "Beds",
            "Total Baths",
            "SqFt",
            "DOM",
            "Listing Office",
        ],
    ),
    "custom_market_analysis": (
        "Custom Market Analysis CSV",
        [
            "MLS #",
            "Status",
            "Property Sub Type",
            "Address",
            "City",
            "Postal Code",
            "County",
            "List Price",
            "Close Price",
            "Beds",
            "Total Baths",
            "SqFt",
            "Lot SqFt",
            "Year Built",
            "DOM",
            "Features",
        ],
    ),
    "current_view": (
        "Current Spreadsheet View",
        [
            "MLS #",
            "Status",
            "Property Sub Type",
            "Address",
            "City",
            "List Price",
            "Close Price",
            "Beds",
            "Total Baths",
            "SqFt",
            "Year Built",
            "DOM",
        ],
    ),
    "client_summary": (
        "Public Client Summary CSV",
        [
            "MLS #",
            "Status",
            "Address",
            "City",
            "List Price",
            "Beds",
            "Total Baths",
            "SqFt",
            "Year Built",
        ],
    ),
    "mailing_list": (
        "MLS Mailing List CSV",
        [
            "MLS #",
            "Address",
            "City",
            "Postal Code",
            "County",
            "Listing Agent",
            "Listing Office",
        ],
    ),
}

_STREETS = [
    "Cedar St",
    "Alder Way",
    "Maple Ct",
    "Birch Ln",
    "Sycamore Ave",
    "Walnut Dr",
    "Juniper Rd",
    "Cypress Blvd",
    "Magnolia Pl",
    "Laurel Cir",
    "Redwood Ter",
    "Sequoia Way",
    "Acacia St",
    "Willowbrook Dr",
    "Hawthorn Ave",
    "Spruce Ct",
]

_OFFICES = [
    "Summit Valley Realty",
    "Pacific Crest Homes",
    "Meridian Property Group",
    "Oakridge Brokerage",
    "Harborline Real Estate",
    "Clearview Residential",
]

_AGENTS = [
    "Jordan Hayes",
    "Morgan Ellis",
    "Taylor Brooks",
    "Casey Patel",
    "Riley Morales",
    "Avery Chen",
    "Quinn Foster",
    "Parker Nguyen",
]


@dataclass(frozen=True)
class ParagonListing:
    mls_number: str
    prop_class: str
    status: str
    subtype: str
    address: str
    city: str
    county: str
    postal_code: str
    area: str
    list_price: int
    close_price: int | None
    beds: int
    full_baths: int
    half_baths: int
    sqft: int
    lot_sqft: int
    year_built: int
    dom: int
    cdom: int
    garage_spaces: int
    hoa_fee: int
    stories: int
    list_date: str
    close_date: str | None
    features: tuple[str, ...]
    listing_office: str
    listing_agent: str
    public_remarks: str

    @property
    def total_baths(self) -> float:
        return self.full_baths + (0.5 * self.half_baths)

    @property
    def search_price(self) -> int:
        if self.status == "Closed" and self.close_price is not None:
            return self.close_price
        return self.list_price

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["total_baths"] = self.total_baths
        d["search_price"] = self.search_price
        d["features"] = list(self.features)
        return d


def generate_paragon_listings(seed: int = 42) -> list[ParagonListing]:
    rng = random.Random(seed)
    base_day = date(2026, 11, 15)
    listings: list[ParagonListing] = []
    next_id = 240101

    def _make(
        *,
        prop_class: str = "Residential",
        status: str = "Active",
        subtype: str = "Single Family Residence",
        city: str = "Oakdale",
        price: int = 750_000,
        beds: int = 3,
        dom: int = 12,
        features: tuple[str, ...] = ("Central Air",),
    ) -> ParagonListing:
        nonlocal next_id
        mls_num = f"PG-{next_id}"
        next_id += 1
        county = "Valley"
        zips = ["95361"]
        for c_name, c_cnty, c_zips in PARAGON_CITIES:
            if c_name == city:
                county = c_cnty
                zips = c_zips
                break
        street_no = rng.randint(105, 4890)
        street = rng.choice(_STREETS)
        postal = rng.choice(zips)
        full_baths = max(1, min(4, beds - rng.choice([0, 1])))
        half_baths = rng.choice([0, 0, 1])
        sqft = 1150 + beds * 340 + rng.randint(-120, 420)
        lot_sqft = sqft * 3 + rng.randint(400, 3800) if subtype == "Single Family Residence" else rng.randint(1200, 3200)
        year_built = rng.randint(1968, 2024)
        list_dt = base_day - timedelta(days=dom + rng.randint(0, 20))
        close_price = None
        close_dt = None
        list_price = price
        if status == "Closed":
            close_price = price
            # Keep list_price within +-2% and strictly same side of 600k/950k boundary.
            delta = rng.choice([-10_000, -5_000, 0, 5_000, 10_000])
            cand = price + delta
            if 600_000 <= price <= 950_000:
                list_price = max(600_000, min(950_000, cand))
            else:
                list_price = max(250_000, cand)
            close_dt = (list_dt + timedelta(days=max(7, dom))).isoformat()
        hoa = 0 if subtype == "Single Family Residence" else rng.choice([240, 315, 390, 445])
        if "Age Restricted (55+)" in features and hoa == 0:
            hoa = 195
        stories = 1 if "Single Story" in features else rng.choice([1, 2])
        office = rng.choice(_OFFICES)
        agent = rng.choice(_AGENTS)
        remarks = (
            f"Well-kept {beds} bed {subtype.lower()} in {city}. "
            f"Features include {', '.join(features) if features else 'updated kitchen and patio'}."
        )
        return ParagonListing(
            mls_number=mls_num,
            prop_class=prop_class,
            status=status,
            subtype=subtype,
            address=f"{street_no} {street}",
            city=city,
            county=county,
            postal_code=postal,
            area=f"{city[:3].upper()}-{rng.randint(10, 49)}",
            list_price=list_price,
            close_price=close_price,
            beds=beds,
            full_baths=full_baths,
            half_baths=half_baths,
            sqft=sqft,
            lot_sqft=lot_sqft,
            year_built=year_built,
            dom=dom,
            cdom=dom + rng.choice([0, 0, 5, 14]),
            garage_spaces=rng.choice([1, 2, 2, 3]),
            hoa_fee=hoa,
            stories=stories,
            list_date=list_dt.isoformat(),
            close_date=close_dt,
            features=features,
            listing_office=office,
            listing_agent=agent,
            public_remarks=remarks,
        )

    # 1) Curated matching set for paragon_mls_export:
    # Residential, Active/Pending/Closed, Single Family Residence, Oakdale/Riverton,
    # $600k-$950k, >=3 beds, NOT Age Restricted (55+).
    # 18 exact matches with varied DOMs (including one tie to verify deterministic MLS# tiebreak).
    target_specs = [
        ("Active", "Oakdale", 615_000, 3, 2, ("Central Air", "Single Story")),
        ("Pending", "Riverton", 649_000, 3, 4, ("Central Air", "Fireplace")),
        ("Closed", "Oakdale", 685_000, 4, 6, ("Pool", "Central Air")),
        ("Active", "Riverton", 710_000, 3, 6, ("View", "Solar Owned")),
        ("Closed", "Oakdale", 725_000, 4, 9, ("Corner Lot", "Central Air")),
        ("Pending", "Oakdale", 742_000, 3, 11, ("Single Story", "Fireplace")),
        ("Active", "Riverton", 765_000, 4, 14, ("Pool", "Solar Owned")),
        ("Closed", "Riverton", 789_000, 4, 16, ("Central Air", "View")),
        ("Active", "Oakdale", 805_000, 3, 19, ("Fireplace", "Corner Lot")),
        ("Pending", "Riverton", 820_000, 5, 22, ("Pool", "Central Air")),
        ("Closed", "Oakdale", 838_000, 4, 25, ("Solar Owned", "Single Story")),
        ("Active", "Riverton", 859_000, 3, 28, ("Central Air",)),
        ("Closed", "Riverton", 875_000, 4, 31, ("Pool", "Fireplace")),
        ("Pending", "Oakdale", 895_000, 4, 35, ("View", "Central Air")),
        ("Active", "Oakdale", 912_000, 5, 39, ("Pool", "Corner Lot")),
        ("Closed", "Oakdale", 928_000, 4, 44, ("Single Story", "Solar Owned")),
        ("Active", "Riverton", 945_000, 4, 51, ("Fireplace", "Central Air")),
        ("Closed", "Riverton", 600_000, 3, 58, ("Central Air",)),
    ]
    for st, ct, pr, bd, dm, ft in target_specs:
        listings.append(_make(status=st, city=ct, price=pr, beds=bd, dom=dm, features=ft))

    # 2) Single-criterion distractors (each fails exactly one filter condition):
    # Fail ONLY Must Not Have: Age Restricted (55+)
    for st, ct, pr, dm in [
        ("Active", "Oakdale", 675_000, 5),
        ("Pending", "Riverton", 735_000, 12),
        ("Closed", "Oakdale", 790_000, 18),
    ]:
        listings.append(
            _make(status=st, city=ct, price=pr, beds=3, dom=dm, features=("Single Story", "Age Restricted (55+)"))
        )

    # Fail ONLY Beds (< 3)
    for st, ct, pr, dm in [
        ("Active", "Oakdale", 640_000, 7),
        ("Pending", "Riverton", 695_000, 15),
        ("Closed", "Oakdale", 715_000, 21),
    ]:
        listings.append(_make(status=st, city=ct, price=pr, beds=2, dom=dm))

    # Fail ONLY Property Sub Type (not SFR)
    for st, ct, sub, pr, dm in [
        ("Active", "Oakdale", "Townhouse", 660_000, 8),
        ("Pending", "Riverton", "Condominium", 720_000, 13),
        ("Closed", "Oakdale", "Manufactured Home", 630_000, 24),
    ]:
        listings.append(_make(status=st, city=ct, subtype=sub, price=pr, beds=3, dom=dm))

    # Fail ONLY Status (Expired, Withdrawn, Coming Soon, Active Under Contract, Hold)
    for st, ct, pr, dm in [
        ("Expired", "Oakdale", 755_000, 62),
        ("Withdrawn", "Riverton", 775_000, 47),
        ("Coming Soon", "Oakdale", 705_000, 1),
        ("Active Under Contract", "Riverton", 815_000, 17),
        ("Hold", "Oakdale", 690_000, 33),
    ]:
        listings.append(_make(status=st, city=ct, price=pr, beds=4, dom=dm))

    # Fail ONLY Price (just below 600k or just above 950k)
    for st, ct, pr, dm in [
        ("Active", "Oakdale", 589_000, 10),
        ("Closed", "Riverton", 595_000, 20),
        ("Active", "Riverton", 965_000, 12),
        ("Pending", "Oakdale", 985_000, 26),
    ]:
        listings.append(_make(status=st, city=ct, price=pr, beds=4, dom=dm))

    # Fail ONLY City
    for st, ct, pr, dm in [
        ("Active", "Pinecrest", 730_000, 8),
        ("Pending", "Westbrook", 810_000, 14),
        ("Closed", "Harborview", 865_000, 23),
        ("Active", "Meadowbrook", 745_000, 19),
    ]:
        listings.append(_make(status=st, city=ct, price=pr, beds=4, dom=dm))

    # 3) Dense realistic background inventory (125 additional listings across classes/cities/statuses)
    other_cities = ["Pinecrest", "Westbrook", "Harborview", "Meadowbrook"]
    for _ in range(95):
        city = rng.choice(other_cities)
        status = rng.choice(PARAGON_STATUSES)
        subtype = rng.choice(PARAGON_SUBTYPES)
        beds = rng.randint(1, 5)
        price = rng.randrange(360_000, 1_650_000, 5_000)
        dom = rng.randint(1, 140)
        feats = tuple(
            sorted(
                rng.sample(PARAGON_MUST_HAVE_FEATURES, k=rng.randint(1, 3))
                + (rng.sample(PARAGON_MUST_NOT_HAVE_FEATURES, k=1) if rng.random() < 0.25 else [])
            )
        )
        listings.append(
            _make(prop_class="Residential", status=status, subtype=subtype, city=city, price=price, beds=beds, dom=dom, features=feats)
        )

    for _ in range(30):
        prop_class = rng.choice(["Residential Income", "Land", "Commercial"])
        city = rng.choice([c[0] for c in PARAGON_CITIES])
        status = rng.choice(["Active", "Pending", "Closed", "Expired"])
        subtype = "Duplex" if prop_class == "Residential Income" else "Single Family Residence"
        beds = 0 if prop_class in ("Land", "Commercial") else rng.randint(4, 8)
        price = rng.randrange(420_000, 2_200_000, 10_000)
        dom = rng.randint(5, 160)
        listings.append(
            _make(prop_class=prop_class, status=status, subtype=subtype, city=city, price=price, beds=beds, dom=dom, features=("Corner Lot",))
        )

    # Shuffle deterministically so target rows are scattered across the MLS database.
    rng.shuffle(listings)
    return listings


def filter_paragon_listings(
    listings: list[ParagonListing],
    *,
    prop_class: str = "Residential",
    statuses: list[str] | None = None,
    subtypes: list[str] | None = None,
    cities: list[str] | None = None,
    county: str | None = None,
    postal_code: str | None = None,
    mls_query: str | None = None,
    street_query: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    beds_min: int | None = None,
    beds_max: int | None = None,
    baths_min: float | None = None,
    sqft_min: int | None = None,
    sqft_max: int | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    dom_max: int | None = None,
    hoa_max: int | None = None,
    must_have: list[str] | None = None,
    must_not_have: list[str] | None = None,
    sort_by: str = "list_price",
    sort_dir: str = "desc",
) -> list[ParagonListing]:
    out: list[ParagonListing] = []
    st_set = {s.strip() for s in (statuses or []) if s.strip()}
    sub_set = {s.strip() for s in (subtypes or []) if s.strip()}
    city_set = {c.strip().lower() for c in (cities or []) if c.strip()}
    mh_set = {f.strip() for f in (must_have or []) if f.strip()}
    mnh_set = {f.strip() for f in (must_not_have or []) if f.strip()}

    for row in listings:
        if prop_class and row.prop_class != prop_class:
            continue
        if st_set and row.status not in st_set:
            continue
        if sub_set and row.subtype not in sub_set:
            continue
        if city_set and row.city.lower() not in city_set:
            continue
        if county and row.county.lower() != county.strip().lower():
            continue
        if postal_code and row.postal_code != postal_code.strip():
            continue
        if mls_query and mls_query.strip().lower() not in row.mls_number.lower():
            continue
        if street_query and street_query.strip().lower() not in row.address.lower():
            continue
        if price_min is not None and row.search_price < price_min:
            continue
        if price_max is not None and row.search_price > price_max:
            continue
        if beds_min is not None and row.beds < beds_min:
            continue
        if beds_max is not None and row.beds > beds_max:
            continue
        if baths_min is not None and row.total_baths < baths_min:
            continue
        if sqft_min is not None and row.sqft < sqft_min:
            continue
        if sqft_max is not None and row.sqft > sqft_max:
            continue
        if year_min is not None and row.year_built < year_min:
            continue
        if year_max is not None and row.year_built > year_max:
            continue
        if dom_max is not None and row.dom > dom_max:
            continue
        if hoa_max is not None and row.hoa_fee > hoa_max:
            continue
        row_feats = set(row.features)
        if mh_set and not mh_set.issubset(row_feats):
            continue
        if mnh_set and (row_feats & mnh_set):
            continue
        out.append(row)

    reverse = sort_dir.lower() == "desc"

    def _sort_key(r: ParagonListing) -> tuple[Any, str]:
        if sort_by == "dom":
            return (r.dom, r.mls_number)
        if sort_by == "city":
            return (r.city, r.mls_number)
        if sort_by == "status":
            return (r.status, r.mls_number)
        if sort_by == "beds":
            return (r.beds, r.mls_number)
        if sort_by == "sqft":
            return (r.sqft, r.mls_number)
        if sort_by == "year_built":
            return (r.year_built, r.mls_number)
        if sort_by == "mls_number":
            return (r.mls_number, r.mls_number)
        return (r.search_price, r.mls_number)

    if reverse:
        out.sort(key=lambda r: r.mls_number)
        out.sort(key=lambda r: _sort_key(r)[0], reverse=True)
    else:
        out.sort(key=_sort_key)
    return out


def render_paragon_csv(
    rows: list[ParagonListing],
    *,
    export_format: str = "custom_market_analysis",
    value_mode: str = "long",
    include_header: bool = True,
) -> str:
    _, columns = PARAGON_EXPORT_FORMATS.get(
        export_format, PARAGON_EXPORT_FORMATS["agent_full"]
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    if include_header:
        writer.writerow(columns)

    use_short = value_mode.lower() == "short"
    for r in rows:
        status_val = PARAGON_STATUS_CODES.get(r.status, r.status) if use_short else r.status
        sub_val = PARAGON_SUBTYPE_CODES.get(r.subtype, r.subtype) if use_short else r.subtype
        mapping: dict[str, Any] = {
            "MLS #": r.mls_number,
            "Class": r.prop_class,
            "Status": status_val,
            "Property Sub Type": sub_val,
            "Address": r.address,
            "City": r.city,
            "Postal Code": r.postal_code,
            "County": r.county,
            "List Price": r.list_price,
            "Close Price": "" if r.close_price is None else r.close_price,
            "Beds": r.beds,
            "Total Baths": r.total_baths,
            "SqFt": r.sqft,
            "Lot SqFt": r.lot_sqft,
            "Year Built": r.year_built,
            "DOM": r.dom,
            "Features": "; ".join(r.features),
            "Listing Office": r.listing_office,
            "Listing Agent": r.listing_agent,
        }
        writer.writerow([mapping.get(col, "") for col in columns])
    return buf.getvalue()


def expected_paragon_export_rows(seed: int = 42) -> list[ParagonListing]:
    all_rows = generate_paragon_listings(seed=seed)
    return filter_paragon_listings(
        all_rows,
        prop_class="Residential",
        statuses=["Active", "Pending", "Closed"],
        subtypes=["Single Family Residence"],
        cities=["Oakdale", "Riverton"],
        price_min=600_000,
        price_max=950_000,
        beds_min=3,
        must_not_have=["Age Restricted (55+)"],
        sort_by="dom",
        sort_dir="asc",
    )


# ---------------------------------------------------------------------------
# Storefront ("RiverMart") synthetic dataset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProductVariant:
    sku: str
    color: str
    color_hex: str
    edition: str
    price_cents: int
    msrp_cents: int
    in_stock: bool = True


@dataclass(frozen=True)
class StoreProduct:
    product_id: str
    title: str
    brand: str
    department: str
    rating: float
    review_count: int
    prime: bool
    sponsored: bool
    seller: str
    condition: str
    delivery_label: str
    subscribe_eligible: bool
    protection_plan_cents: int
    default_sku: str
    bullets: tuple[str, ...]
    specs: dict[str, str]
    variants: tuple[ProductVariant, ...] = field(default_factory=tuple)

    @property
    def default_variant(self) -> ProductVariant:
        for v in self.variants:
            if v.sku == self.default_sku:
                return v
        return self.variants[0]


STOREFRONT_DEPARTMENTS: list[str] = [
    "All Departments",
    "Electronics",
    "Computer Accessories",
    "Office Products",
    "Home & Kitchen",
    "Audio",
    "Tools & Home Improvement",
    "Lighting",
]

STOREFRONT_ADDRESSES: list[dict[str, str]] = [
    {
        "id": "home",
        "label": "Home (Default)",
        "name": "Alex Rivera",
        "line1": "410 Oak Ave",
        "city_state_zip": "Riverton, CA 92501",
    },
    {
        "id": "office",
        "label": "Office",
        "name": "Alex Rivera",
        "line1": "880 Commerce Pkwy Suite 210",
        "city_state_zip": "Oakdale, CA 92504",
    },
]

STOREFRONT_SHIPPING_OPTIONS: list[dict[str, Any]] = [
    {
        "id": "prime_free",
        "label": "FREE RiverPrime Delivery",
        "eta": "Arrives in 3-5 business days",
        "cost_cents": 0,
    },
    {
        "id": "standard",
        "label": "Standard Shipping",
        "eta": "Arrives in 4-6 business days",
        "cost_cents": 599,
    },
    {
        "id": "two_day",
        "label": "Two-Day Express",
        "eta": "Arrives in 2 business days",
        "cost_cents": 1299,
    },
    {
        "id": "same_day",
        "label": "Same-Day Rush",
        "eta": "Arrives today by 9 PM",
        "cost_cents": 1999,
    },
]

STOREFRONT_PROMOS: dict[str, dict[str, Any]] = {
    "OFFICE15": {"percent_off": 15, "valid": True, "label": "15% off office & tech gear"},
    "WELCOME10": {"percent_off": 10, "valid": True, "label": "10% welcome discount"},
    "EXPIRED20": {"percent_off": 20, "valid": False, "label": "Promo code EXPIRED20 has expired."},
}

STOREFRONT_TAX_RATE = 0.0825


def generate_storefront_catalog() -> list[StoreProduct]:
    products: list[StoreProduct] = [
        # --- Sponsored distractors for USB-C Docking Station search ---
        StoreProduct(
            product_id="voltpeak-dock14-sp",
            title="VoltPeak 14-in-1 USB-C Docking Station Dual HDMI 4K with Ethernet",
            brand="VoltPeak",
            department="Computer Accessories",
            rating=3.8,
            review_count=412,
            prime=True,
            sponsored=True,
            seller="VoltPeak Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=1699,
            default_sku="VP-DOCK14-BLK-85W",
            bullets=(
                "14 ports including dual HDMI, VGA, and Gigabit Ethernet.",
                "Supports up to 85W host pass-through charging.",
                "Compact plastic enclosure with 12-inch captive cable.",
            ),
            specs={"Brand": "VoltPeak", "Ports": "14", "Max PD": "85W", "Weight": "8.4 oz"},
            variants=(
                ProductVariant("VP-DOCK14-BLK-85W", "Matte Black", "#1f2937", "85W Standard", 11999, 14999),
                ProductVariant("VP-DOCK14-SLV-85W", "Silver", "#cbd5e1", "85W Standard", 11999, 14999),
            ),
        ),
        StoreProduct(
            product_id="apexlink-hub7-mini",
            title="ApexLink 7-in-1 Compact USB-C Docking Station Travel Adapter",
            brand="ApexLink",
            department="Computer Accessories",
            rating=4.5,
            review_count=920,
            prime=True,
            sponsored=True,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=False,
            protection_plan_cents=999,
            default_sku="APEX-HUB7-GRAY-65W",
            bullets=(
                "Slim travel adapter with 1x HDMI, 2x USB-A, SD/TF card reader.",
                "65W USB-C Power Delivery pass-through.",
                "Aluminum unibody housing built for briefcases.",
            ),
            specs={"Brand": "ApexLink", "Ports": "7", "Max PD": "65W", "Weight": "3.1 oz"},
            variants=(
                ProductVariant("APEX-HUB7-GRAY-65W", "Space Gray", "#475569", "65W Travel", 3999, 4999),
                ProductVariant("APEX-HUB7-SLV-65W", "Silver", "#cbd5e1", "65W Travel", 3999, 4999),
            ),
        ),
        # --- Organic USB-C Docking Station results (including target product) ---
        StoreProduct(
            product_id="dockforge-station-pro",
            title="DockForge 11-in-1 USB-C Docking Station with 4K DisplayPort",
            brand="DockForge",
            department="Computer Accessories",
            rating=4.3,
            review_count=615,
            prime=False,
            sponsored=False,
            seller="TechBridge Supply",
            condition="New",
            delivery_label="$6.99 delivery Dec 16 - 19",
            subscribe_eligible=False,
            protection_plan_cents=1499,
            default_sku="DF-ST11-SLV-100W",
            bullets=(
                "11-port workstation dock with DisplayPort 1.4 and HDMI 2.0.",
                "Requires separate 100W USB-C charger.",
                "Non-Prime third-party fulfillment.",
            ),
            specs={"Brand": "DockForge", "Ports": "11", "Max PD": "100W", "Weight": "9.2 oz"},
            variants=(
                ProductVariant("DF-ST11-SLV-100W", "Silver", "#cbd5e1", "100W Standard", 8999, 10999),
                ProductVariant("DF-ST11-BLK-100W", "Black", "#111827", "100W Standard", 8999, 10999),
            ),
        ),
        StoreProduct(
            product_id="apexlink-hub12-pro",
            title="ApexLink 12-in-1 USB-C Hub Pro Docking Station",
            brand="ApexLink",
            department="Computer Accessories",
            rating=4.7,
            review_count=1482,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=True,
            protection_plan_cents=1499,
            default_sku="APEX-HUB12-SLV-65W",
            bullets=(
                "12-in-1 aluminum USB-C docking station with dual 4K@60Hz HDMI, 2.5GbE Ethernet, 3x USB-A 10Gbps, SD/microSD 4.0, and 3.5mm audio.",
                "Available in 65W Standard, 100W Power Delivery, and 140W Dual-4K workstation editions.",
                "Machined CNC aluminum shell with detachable 1m braided host cable.",
                "Plug-and-play on macOS, Windows 11, and Linux without proprietary drivers.",
            ),
            specs={
                "Brand": "ApexLink",
                "Model": "Hub 12 Pro",
                "Ports": "12",
                "Ethernet": "2.5GbE",
                "Chassis": "CNC Aluminum",
                "Warranty": "2 Years",
            },
            variants=(
                ProductVariant("APEX-HUB12-SLV-65W", "Silver", "#cbd5e1", "65W Standard", 7999, 9499),
                ProductVariant("APEX-HUB12-SLV-100W", "Silver", "#cbd5e1", "100W Power Delivery", 9999, 11999),
                ProductVariant("APEX-HUB12-SLV-140W", "Silver", "#cbd5e1", "140W Dual-4K", 13999, 15999),
                ProductVariant("APEX-HUB12-GRAY-65W", "Space Gray", "#475569", "65W Standard", 7999, 9499),
                ProductVariant("APEX-HUB12-GRAY-100W", "Space Gray", "#475569", "100W Power Delivery", 9999, 11999),
                ProductVariant("APEX-HUB12-GRAY-140W", "Space Gray", "#475569", "140W Dual-4K", 13999, 15999),
                ProductVariant("APEX-HUB12-BLK-65W", "Midnight Black", "#0f172a", "65W Standard", 7999, 9499),
                ProductVariant("APEX-HUB12-BLK-100W", "Midnight Black", "#0f172a", "100W Power Delivery", 9999, 11999),
                ProductVariant("APEX-HUB12-BLK-140W", "Midnight Black", "#0f172a", "140W Dual-4K", 13999, 15999),
            ),
        ),
        StoreProduct(
            product_id="portnova-usb4-dock",
            title="PortNova Thunderbolt / USB-C Docking Station 15-Port Studio",
            brand="PortNova",
            department="Computer Accessories",
            rating=4.6,
            review_count=830,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=2499,
            default_sku="PN-ST15-GRAY-130W",
            bullets=(
                "15-port desktop docking station with external 180W power brick.",
                "Supports triple display on Windows and dual 4K on macOS.",
            ),
            specs={"Brand": "PortNova", "Ports": "15", "Max PD": "130W", "Weight": "19.5 oz"},
            variants=(
                ProductVariant("PN-ST15-GRAY-130W", "Space Gray", "#475569", "130W Studio", 21999, 25999),
                ProductVariant("PN-ST15-SLV-130W", "Silver", "#cbd5e1", "130W Studio", 21999, 25999),
            ),
        ),
        StoreProduct(
            product_id="cablix-usbc-hub9",
            title="Cablix 9-in-1 USB-C Docking Station Hub (Renewed)",
            brand="Cablix",
            department="Computer Accessories",
            rating=3.6,
            review_count=209,
            prime=True,
            sponsored=False,
            seller="RefurbTech Depot",
            condition="Renewed",
            delivery_label="FREE delivery Fri, Dec 13",
            subscribe_eligible=False,
            protection_plan_cents=999,
            default_sku="CBX-HUB9-SLV-60W",
            bullets=(
                "Certified renewed 9-port USB-C hub with HDMI and Ethernet.",
                "90-day limited seller warranty.",
            ),
            specs={"Brand": "Cablix", "Ports": "9", "Max PD": "60W", "Condition": "Renewed"},
            variants=(
                ProductVariant("CBX-HUB9-SLV-60W", "Silver", "#cbd5e1", "60W Basic", 3499, 5499),
            ),
        ),
        StoreProduct(
            product_id="deskcore-dock10",
            title="DeskCore 10-in-1 Vertical USB-C Docking Station Stand",
            brand="DeskCore",
            department="Computer Accessories",
            rating=4.2,
            review_count=514,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=1299,
            default_sku="DC-V10-BLK-100W",
            bullets=(
                "Vertical desktop stand saves desk footprint while adding 10 ports.",
                "Includes 100W PD pass-through and Gigabit Ethernet.",
            ),
            specs={"Brand": "DeskCore", "Ports": "10", "Max PD": "100W", "Weight": "11.0 oz"},
            variants=(
                ProductVariant("DC-V10-BLK-100W", "Matte Black", "#1f2937", "100W Vertical", 8499, 9999),
            ),
        ),
        StoreProduct(
            product_id="nexdock-hub12-lite",
            title="NexDock 12-in-1 USB-C Hub Lite Docking Station",
            brand="NexDock",
            department="Computer Accessories",
            rating=3.9,
            review_count=318,
            prime=False,
            sponsored=False,
            seller="NexDock Outlet",
            condition="New",
            delivery_label="$5.99 delivery Dec 17",
            subscribe_eligible=False,
            protection_plan_cents=1299,
            default_sku="ND-L12-GRAY-85W",
            bullets=("Budget 12-in-1 hub with 4K@30Hz HDMI output.",),
            specs={"Brand": "NexDock", "Ports": "12", "Max PD": "85W", "Weight": "7.2 oz"},
            variants=(
                ProductVariant("ND-L12-GRAY-85W", "Space Gray", "#475569", "85W Lite", 5499, 6999),
            ),
        ),
        # --- Additional realistic catalog items across departments ---
        StoreProduct(
            product_id="keyforge-75-mech",
            title="KeyForge 75% Wireless Mechanical Keyboard Hot-Swappable",
            brand="KeyForge",
            department="Computer Accessories",
            rating=4.8,
            review_count=2340,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=False,
            protection_plan_cents=1499,
            default_sku="KF-75-GRAY-TAC",
            bullets=("Tri-mode Bluetooth 5.3 / 2.4GHz / USB-C gasket-mounted aluminum keyboard.",),
            specs={"Brand": "KeyForge", "Layout": "75%", "Battery": "4000 mAh"},
            variants=(
                ProductVariant("KF-75-GRAY-TAC", "Space Gray", "#475569", "Tactile Brown", 12999, 14999),
                ProductVariant("KF-75-WHT-LIN", "Chalk White", "#e2e8f0", "Linear Red", 12999, 14999),
            ),
        ),
        StoreProduct(
            product_id="lumidesk-bar-pro",
            title="LumiDesk Curved Monitor Light Bar with Wireless Dimmer Puck",
            brand="LumiDesk",
            department="Lighting",
            rating=4.6,
            review_count=1120,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=999,
            default_sku="LD-BAR-BLK-STD",
            bullets=("Asymmetric optics illuminate desk surface with zero screen glare.",),
            specs={"Brand": "LumiDesk", "CRI": "95+", "Color Temp": "2700K-6500K"},
            variants=(
                ProductVariant("LD-BAR-BLK-STD", "Matte Black", "#1f2937", "Standard", 6999, 8999),
            ),
        ),
        StoreProduct(
            product_id="soundarc-studio-anc",
            title="SoundArc Studio Over-Ear ANC Headphones (50Hr Battery)",
            brand="SoundArc",
            department="Audio",
            rating=4.5,
            review_count=3180,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=False,
            protection_plan_cents=2499,
            default_sku="SA-ANC-BLK-STD",
            bullets=("Adaptive noise cancellation with multipoint Bluetooth and USB-C audio.",),
            specs={"Brand": "SoundArc", "Battery": "50 Hours", "Weight": "254g"},
            variants=(
                ProductVariant("SA-ANC-BLK-STD", "Midnight Black", "#0f172a", "Standard", 19999, 24999),
                ProductVariant("SA-ANC-SLV-STD", "Silver", "#cbd5e1", "Standard", 19999, 24999),
            ),
        ),
        StoreProduct(
            product_id="ergoarm-dual-gas",
            title="ErgoArm Heavy-Duty Dual Monitor Gas Spring Desk Mount",
            brand="ErgoArm",
            department="Office Products",
            rating=4.7,
            review_count=1890,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=1299,
            default_sku="EA-DUAL-BLK-STD",
            bullets=("Supports two 17-34 inch monitors up to 22 lbs per arm with cable channels.",),
            specs={"Brand": "ErgoArm", "VESA": "75x75 / 100x100", "Clamp": "C-Clamp & Grommet"},
            variants=(
                ProductVariant("EA-DUAL-BLK-STD", "Matte Black", "#1f2937", "Dual Arm", 7499, 9499),
            ),
        ),
        StoreProduct(
            product_id="brewcraft-kettle-gooseneck",
            title="BrewCraft Electric Gooseneck Pour-Over Kettle 0.9L PID",
            brand="BrewCraft",
            department="Home & Kitchen",
            rating=4.8,
            review_count=940,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=False,
            protection_plan_cents=1199,
            default_sku="BC-KET-BLK-09L",
            bullets=("Degree-accurate PID temperature hold from 140F to 212F.",),
            specs={"Brand": "BrewCraft", "Capacity": "0.9L", "Power": "1200W"},
            variants=(
                ProductVariant("BC-KET-BLK-09L", "Matte Black", "#1f2937", "0.9L", 8999, 10999),
            ),
        ),
        StoreProduct(
            product_id="voltpeak-gan-140w",
            title="VoltPeak 140W 4-Port GaN USB-C Wall Charger",
            brand="VoltPeak",
            department="Electronics",
            rating=4.6,
            review_count=1520,
            prime=True,
            sponsored=False,
            seller="VoltPeak Direct",
            condition="New",
            delivery_label="FREE delivery Tomorrow",
            subscribe_eligible=True,
            protection_plan_cents=999,
            default_sku="VP-GAN140-GRAY",
            bullets=("PD 3.1 140W single-port output with foldable prongs and 6ft USB-C cable.",),
            specs={"Brand": "VoltPeak", "Output": "140W", "Ports": "3x USB-C, 1x USB-A"},
            variants=(
                ProductVariant("VP-GAN140-GRAY", "Space Gray", "#475569", "140W GaN", 6499, 7999),
            ),
        ),
        StoreProduct(
            product_id="torqpro-precision-driver",
            title="TorqPro 64-Bit Magnetic Precision Electronics Screwdriver Kit",
            brand="TorqPro",
            department="Tools & Home Improvement",
            rating=4.7,
            review_count=2650,
            prime=True,
            sponsored=False,
            seller="RiverMart Direct",
            condition="New",
            delivery_label="FREE delivery Thu, Dec 12",
            subscribe_eligible=False,
            protection_plan_cents=0,
            default_sku="TP-64-SLV",
            bullets=("S2 steel bits including Torx, Pentalobe, Tri-wing, and Phillips in aluminum case.",),
            specs={"Brand": "TorqPro", "Bits": "64", "Material": "S2 Steel"},
            variants=(
                ProductVariant("TP-64-SLV", "Anodized Silver", "#94a3b8", "64-Bit Kit", 2999, 3999),
            ),
        ),
        StoreProduct(
            product_id="deskpad-wool-xl",
            title="NordDesk Merino Wool Felt Desk Mat XL (36 x 16 in)",
            brand="NordDesk",
            department="Office Products",
            rating=4.4,
            review_count=780,
            prime=True,
            sponsored=False,
            seller="NordDesk Studio",
            condition="New",
            delivery_label="FREE delivery Fri, Dec 13",
            subscribe_eligible=False,
            protection_plan_cents=0,
            default_sku="ND-MAT-CHAR-XL",
            bullets=("Anti-slip cork underside with stitched edge.",),
            specs={"Brand": "NordDesk", "Size": "36 x 16 in"},
            variants=(
                ProductVariant("ND-MAT-CHAR-XL", "Charcoal", "#334155", "XL 36x16", 3899, 4599),
            ),
        ),
    ]
    return products


def compute_storefront_totals(
    *,
    subtotal_cents: int,
    shipping_cents: int,
    promo_code: str | None,
) -> dict[str, int]:
    discount_cents = 0
    if promo_code:
        promo = STOREFRONT_PROMOS.get(promo_code.strip().upper())
        if promo and promo.get("valid"):
            discount_cents = round(subtotal_cents * int(promo["percent_off"]) / 100)
    taxable = max(0, subtotal_cents - discount_cents)
    tax_cents = round(taxable * STOREFRONT_TAX_RATE)
    total_cents = taxable + shipping_cents + tax_cents
    return {
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "shipping_cents": shipping_cents,
        "tax_cents": tax_cents,
        "total_cents": total_cents,
    }
