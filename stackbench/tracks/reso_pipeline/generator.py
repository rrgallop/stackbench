from __future__ import annotations

import csv
import json
import os
import random
import statistics
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DISTRICTS: tuple[str, ...] = (
    "Riverton",
    "Oakdale",
    "Pinecrest",
    "Westbrook",
    "Harborview",
)

DISTRICT_ZIPS: dict[str, tuple[str, ...]] = {
    "Riverton": ("50001", "50002", "50003", "50004"),
    "Oakdale": ("50005", "50006", "50007", "50008"),
    "Pinecrest": ("50009", "50010", "50011", "05012"),
    "Westbrook": ("50013", "50014", "50015", "50016"),
    "Harborview": ("50017", "50018", "50019", "50020"),
}

NULL_LISTING_ID_RATE: dict[str, float] = {
    "Riverton": 0.90,
    "Oakdale": 0.90,
    "Pinecrest": 0.40,
    "Westbrook": 0.00,
    "Harborview": 0.00,
}

CANONICAL_FIELDS: tuple[str, ...] = (
    "ListingKey",
    "ListingId",
    "OriginalListingKey",
    "UnparsedAddress",
    "City",
    "PostalCode",
    "StandardStatus",
    "PropertySubType",
    "ListPrice",
    "OriginalListPrice",
    "ClosePrice",
    "LivingArea",
    "BedroomsTotal",
    "BathroomsTotalInteger",
    "ListingContractDate",
    "OnMarketDate",
    "CloseDate",
    "StatusChangeTimestamp",
    "ModificationTimestamp",
)

SUBTYPES: tuple[str, ...] = ("SingleFamilyResidence", "Townhouse", "Condominium")

V2_SUBTYPE_RENAMES: dict[str, str] = {
    "SingleFamilyResidence": "Single Family Detached",
    "Townhouse": "Townhome",
    "Condominium": "Condo",
}

_STREETS: tuple[str, ...] = (
    "MAPLE",
    "CEDAR",
    "BIRCH",
    "OAKWOOD",
    "PINE RIDGE",
    "MEADOW",
    "HARBOR",
    "SUMMIT",
    "VALLEY",
    "BRADLEY",
    "CYPRESS",
    "WILLOW",
    "RIVERBEND",
    "CRESTVIEW",
    "SYCAMORE",
)
_SUFFIXES: tuple[str, ...] = ("ST", "AVE", "RD", "LN", "DR", "WAY", "BLVD", "CT")

_DISTRICT_BASE_PRICE: dict[str, int] = {
    "Riverton": 540_000,
    "Oakdale": 620_000,
    "Pinecrest": 760_000,
    "Westbrook": 840_000,
    "Harborview": 980_000,
}


def normalize_key_part(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        if val != val:
            return ""
        if val.is_integer():
            return str(int(val))
        return str(val).strip().upper()
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return ""
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s.upper()


def compute_dedupe_key(row: dict[str, Any]) -> str:
    parts = [
        normalize_key_part(row.get("UnparsedAddress")),
        normalize_key_part(row.get("City")),
        normalize_key_part(row.get("PostalCode")),
        normalize_key_part(row.get("ListingContractDate")),
        normalize_key_part(row.get("OnMarketDate")),
        normalize_key_part(row.get("OriginalListingKey")),
    ]
    return "|".join(parts)


def _fmt_ts(dt: datetime, style: int) -> str:
    utc_dt = dt.astimezone(UTC)
    if style == 0:
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if style == 1:
        shifted = utc_dt - timedelta(hours=7)
        return shifted.strftime("%Y-%m-%dT%H:%M:%S-07:00")
    if style == 2:
        shifted = utc_dt - timedelta(hours=8)
        return shifted.strftime("%Y-%m-%dT%H:%M:%S-08:00")
    return utc_dt.strftime("%Y-%m-%d %H:%M:%S")


def _build_drop_windows() -> list[tuple[date, date, str, bool]]:
    """28 windows across 2024-06-01..2025-11-30 with widths 7-14d, mixed CSV/NDJSON, 2 late pulls."""
    windows: list[tuple[date, date, str, bool]] = []
    cur = date(2024, 6, 1)
    end_limit = date(2025, 11, 30)
    idx = 0
    widths = (14, 10, 14, 7, 14, 12, 10, 14)
    while cur <= end_limit:
        w = widths[idx % len(widths)]
        r_end = min(end_limit, cur + timedelta(days=w - 1))
        fmt = "csv" if idx % 2 == 0 else "ndjson"
        late_pull = idx in {5, 19}
        windows.append((cur, r_end, fmt, late_pull))
        # Slight 1-day overlap every 6th window to exercise deduplication across overlapping drops.
        step = max(1, (r_end - cur).days + (0 if idx % 6 == 3 else 1))
        cur = cur + timedelta(days=step)
        if r_end == end_limit:
            break
        idx += 1
    return windows


@dataclass
class _Event:
    event_date: date
    row: dict[str, Any]
    ts_utc: datetime


def _make_row(
    *,
    listing_key: int,
    listing_id: str | None,
    orig_listing_key: str,
    address: str,
    city: str,
    postal_code: str,
    status: str,
    subtype: str,
    list_price: int,
    orig_list_price: int,
    close_price: int | None,
    living_area: int | None,
    beds: int,
    baths: int,
    contract_date: date,
    on_market_date: date,
    close_date: date | None,
    status_change_ts: datetime,
    mod_ts: datetime,
) -> dict[str, Any]:
    return {
        "ListingKey": listing_key,
        "ListingId": listing_id,
        "OriginalListingKey": orig_listing_key,
        "UnparsedAddress": address,
        "City": city,
        "PostalCode": postal_code,
        "StandardStatus": status,
        "PropertySubType": subtype,
        "ListPrice": list_price,
        "OriginalListPrice": orig_list_price,
        "ClosePrice": close_price,
        "LivingArea": living_area,
        "BedroomsTotal": beds,
        "BathroomsTotalInteger": baths,
        "ListingContractDate": contract_date.isoformat(),
        "OnMarketDate": on_market_date.isoformat(),
        "CloseDate": close_date.isoformat() if close_date else None,
        "StatusChangeTimestamp": status_change_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ModificationTimestamp": mod_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def generate_dataset(
    out_dir: Path | str,
    *,
    seed: int = 42,
    n_properties: int = 3000,
) -> dict[str, Any]:
    """Generate deterministic RESO DD 2.0 messy drops (raw/ and raw_v2/) plus exact truth world."""
    root = Path(out_dir)
    raw_dir = root / "raw"
    raw_v2_dir = root / "raw_v2"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_v2_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    windows = _build_drop_windows()
    start_day = date(2024, 6, 1)
    end_day = date(2025, 11, 30)
    span_days = (end_day - start_day).days

    all_events: list[_Event] = []
    next_listing_key = 100_000
    prefix_suspect_pairs: list[tuple[str, str]] = []
    multi_unit_non_dupes: list[tuple[str, str]] = []
    hero_relist_info: dict[str, Any] = {}
    v2_hero_source: dict[str, Any] = {}
    dst_planted_keys: dict[str, str] = {}

    def _next_key() -> int:
        nonlocal next_listing_key
        next_listing_key += 1
        return next_listing_key

    # 1. Plant deterministic canonical edge cases first so they exist at any scale.
    # 1a. Canonical prefix-nested address edits (2 pinned + ~3% generated below).
    pinned_prefix = [
        ("1420 PINE RIDGE", "1420 PINE RIDGE RD", "Riverton", "50001", date(2025, 1, 10)),
        ("745 BRADLEY AVE", "745 BRADLEY AVE UNIT 54", "Oakdale", "50005", date(2025, 2, 5)),
    ]
    for short_addr, full_addr, city, zcode, start_d in pinned_prefix:
        lk = _next_key()
        contract_d = start_d - timedelta(days=2)
        ts1 = datetime(start_d.year, start_d.month, start_d.day, 15, 0, tzinfo=UTC)
        r1 = _make_row(
            listing_key=lk,
            listing_id=None,
            orig_listing_key=f"OLK-{lk}",
            address=short_addr,
            city=city,
            postal_code=zcode,
            status="Active",
            subtype="SingleFamilyResidence",
            list_price=600_000,
            orig_list_price=600_000,
            close_price=None,
            living_area=1850,
            beds=3,
            baths=2,
            contract_date=contract_d,
            on_market_date=start_d,
            close_date=None,
            status_change_ts=ts1,
            mod_ts=ts1,
        )
        d2 = start_d + timedelta(days=12)
        ts2 = datetime(d2.year, d2.month, d2.day, 16, 0, tzinfo=UTC)
        r2 = dict(r1)
        r2["UnparsedAddress"] = full_addr
        r2["ModificationTimestamp"] = ts2.strftime("%Y-%m-%dT%H:%M:%SZ")
        all_events.append(_Event(start_d, r1, ts1))
        all_events.append(_Event(d2, r2, ts2))
        prefix_suspect_pairs.append((compute_dedupe_key(r1), compute_dedupe_key(r2)))

    # 1b. Canonical genuine multi-unit building (same OnMarketDate, distinct units -> NOT duplicates).
    mu_date = date(2025, 3, 4)
    mu_keys: list[str] = []
    for unit_lbl in ("UNIT 2A", "UNIT 2B"):
        lk = _next_key()
        ts = datetime(2025, 3, 4, 14, 0, tzinfo=UTC)
        row = _make_row(
            listing_key=lk,
            listing_id=f"HB-{lk}",
            orig_listing_key=f"OLK-{lk}",
            address=f"800 HARBOR BLVD {unit_lbl}",
            city="Harborview",
            postal_code="50017",
            status="Active",
            subtype="Condominium",
            list_price=725_000,
            orig_list_price=725_000,
            close_price=None,
            living_area=1250,
            beds=2,
            baths=2,
            contract_date=mu_date - timedelta(days=1),
            on_market_date=mu_date,
            close_date=None,
            status_change_ts=ts,
            mod_ts=ts,
        )
        all_events.append(_Event(mu_date, row, ts))
        mu_keys.append(compute_dedupe_key(row))
    multi_unit_non_dupes.append((mu_keys[0], mu_keys[1]))

    # 1c. Pinned multi-campaign relist hero property (2 cuts in campaign 1 -> Expired -> relist -> 1 cut -> Closed).
    hero_addr = "310 SUMMIT CREST DR"
    hero_city = "Pinecrest"
    hero_zip = "05012"
    lk1 = _next_key()
    c1_contract = date(2024, 9, 1)
    c1_market = date(2024, 9, 3)
    c1_events = [
        (date(2024, 9, 3), "Active", 800_000, None, None),
        (date(2024, 9, 25), "Active", 775_000, None, None),
        (date(2024, 10, 18), "Active", 750_000, None, None),
        (date(2024, 11, 5), "Expired", 750_000, None, None),
    ]
    for ev_d, st, lp, cp, cd in c1_events:
        ts = datetime(ev_d.year, ev_d.month, ev_d.day, 17, 0, tzinfo=UTC)
        all_events.append(
            _Event(
                ev_d,
                _make_row(
                    listing_key=lk1,
                    listing_id=f"PC-{lk1}",
                    orig_listing_key=f"OLK-{lk1}",
                    address=hero_addr,
                    city=hero_city,
                    postal_code=hero_zip,
                    status=st,
                    subtype="SingleFamilyResidence",
                    list_price=lp,
                    orig_list_price=800_000,
                    close_price=cp,
                    living_area=2200,
                    beds=4,
                    baths=3,
                    contract_date=c1_contract,
                    on_market_date=c1_market,
                    close_date=cd,
                    status_change_ts=ts,
                    mod_ts=ts,
                ),
                ts,
            )
        )
    lk2 = _next_key()
    c2_contract = date(2024, 12, 18)
    c2_market = date(2024, 12, 20)
    c2_events = [
        (date(2024, 12, 20), "Active", 760_000, None, None),
        (date(2025, 1, 12), "Active", 735_000, None, None),
        (date(2025, 1, 28), "Pending", 735_000, None, None),
        (date(2025, 2, 18), "Closed", 735_000, 730_000, date(2025, 2, 18)),
    ]
    hero_latest_key = ""
    for ev_d, st, lp, cp, cd in c2_events:
        ts = datetime(ev_d.year, ev_d.month, ev_d.day, 17, 0, tzinfo=UTC)
        row = _make_row(
            listing_key=lk2,
            listing_id=f"PC-{lk2}",
            orig_listing_key=f"OLK-{lk2}",
            address=hero_addr,
            city=hero_city,
            postal_code=hero_zip,
            status=st,
            subtype="SingleFamilyResidence",
            list_price=lp,
            orig_list_price=760_000,
            close_price=cp,
            living_area=2200,
            beds=4,
            baths=3,
            contract_date=c2_contract,
            on_market_date=c2_market,
            close_date=cd,
            status_change_ts=ts,
            mod_ts=ts,
        )
        all_events.append(_Event(ev_d, row, ts))
        hero_latest_key = compute_dedupe_key(row)
    hero_relist_info = {
        "dedupe_key": hero_latest_key,
        "address": hero_addr,
        "city": hero_city,
        "postal_code": hero_zip,
        "campaign_count": 2,
        "latest_campaign_price_cuts": 1,
        "total_price_cuts": 3,
    }

    # 1d. Pinned v1 property that will get a v2 relist campaign in M6 (so /history merges v1+v2).
    v2_addr = "550 CEDAR GROVE LN"
    v2_city = "Westbrook"
    v2_zip = "50013"
    lk_v1 = _next_key()
    v1_c_date = date(2025, 7, 1)
    v1_m_date = date(2025, 7, 3)
    for ev_d, st, lp in (
        (date(2025, 7, 3), "Active", 680_000),
        (date(2025, 7, 22), "Active", 655_000),
        (date(2025, 8, 15), "Withdrawn", 655_000),
    ):
        ts = datetime(ev_d.year, ev_d.month, ev_d.day, 15, 0, tzinfo=UTC)
        row = _make_row(
            listing_key=lk_v1,
            listing_id=f"WB-{lk_v1}",
            orig_listing_key=f"OLK-{lk_v1}",
            address=v2_addr,
            city=v2_city,
            postal_code=v2_zip,
            status=st,
            subtype="SingleFamilyResidence",
            list_price=lp,
            orig_list_price=680_000,
            close_price=None,
            living_area=2050,
            beds=4,
            baths=2,
            contract_date=v1_c_date,
            on_market_date=v1_m_date,
            close_date=None,
            status_change_ts=ts,
            mod_ts=ts,
        )
        all_events.append(_Event(ev_d, row, ts))
    v2_hero_source = {
        "address": v2_addr,
        "city": v2_city,
        "postal_code": v2_zip,
        "v1_cuts": 1,
    }

    # 1e. Pinned DST boundary closed sales (US spring-forward 2025-03-09 & fall-back 2025-11-02).
    dst_cases = [
        # 2025-03-09T07:30:00Z = 2025-03-08 23:30 PST (LA: Mar 8) / 2025-03-09 03:30 EDT (NY: Mar 9)
        ("spring_pre_la_mar8", "901 DST SPRING ST", "Westbrook", "50014", datetime(2025, 3, 9, 7, 30, tzinfo=UTC), 810_000),
        # 2025-03-10T07:30:00Z = 2025-03-10 00:30 PDT (LA: Mar 10; fixed -08:00 wrongly puts on Mar 9)
        ("spring_post_la_mar10", "902 DST SPRING ST", "Westbrook", "50014", datetime(2025, 3, 10, 7, 30, tzinfo=UTC), 820_000),
        # 2025-11-02T07:30:00Z = 2025-11-02 00:30 PDT (LA: Nov 2; fixed -08:00 wrongly puts on Nov 1)
        ("fall_start_la_nov2", "903 DST FALL ST", "Harborview", "50018", datetime(2025, 11, 2, 7, 30, tzinfo=UTC), 910_000),
        # 2025-11-03T07:30:00Z = 2025-11-02 23:30 PST (LA: Nov 2; UTC and fixed -07:00 wrongly put on Nov 3)
        ("fall_end_la_nov2", "904 DST FALL ST", "Harborview", "50018", datetime(2025, 11, 3, 7, 30, tzinfo=UTC), 920_000),
    ]
    for tag, addr, city, zcode, close_ts, price in dst_cases:
        lk = _next_key()
        on_m = close_ts.date() - timedelta(days=25)
        ct_d = on_m - timedelta(days=2)
        active_ts = datetime(on_m.year, on_m.month, on_m.day, 15, 0, tzinfo=UTC)
        base_r = _make_row(
            listing_key=lk,
            listing_id=f"DST-{lk}",
            orig_listing_key=f"OLK-{lk}",
            address=addr,
            city=city,
            postal_code=zcode,
            status="Active",
            subtype="SingleFamilyResidence",
            list_price=price,
            orig_list_price=price,
            close_price=None,
            living_area=2000,
            beds=3,
            baths=2,
            contract_date=ct_d,
            on_market_date=on_m,
            close_date=None,
            status_change_ts=active_ts,
            mod_ts=active_ts,
        )
        closed_r = dict(base_r)
        closed_r["StandardStatus"] = "Closed"
        closed_r["ClosePrice"] = price
        closed_r["CloseDate"] = close_ts.date().isoformat()
        closed_r["StatusChangeTimestamp"] = close_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        closed_r["ModificationTimestamp"] = close_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        all_events.append(_Event(on_m, base_r, active_ts))
        all_events.append(_Event(close_ts.date(), closed_r, close_ts))
        dst_planted_keys[tag] = compute_dedupe_key(closed_r)

    # 2. Procedural truth world for remaining properties.
    remaining = max(0, n_properties - 10)
    for prop_idx in range(remaining):
        city = DISTRICTS[prop_idx % len(DISTRICTS)]
        zcode = DISTRICT_ZIPS[city][rng.randrange(len(DISTRICT_ZIPS[city]))]
        street = _STREETS[rng.randrange(len(_STREETS))]
        suffix = _SUFFIXES[rng.randrange(len(_SUFFIXES))]
        house_num = 100 + prop_idx * 3 + rng.randint(0, 2)
        address = f"{house_num} {street} {suffix}"
        subtype = SUBTYPES[rng.randrange(len(SUBTYPES))]
        beds = rng.randint(2, 5)
        baths = max(1, beds - rng.randint(0, 2))
        living_area: int | None = rng.randint(950, 3400)
        if prop_idx % 50 == 7:
            living_area = 0
        elif prop_idx % 50 == 23:
            living_area = None

        base_price = _DISTRICT_BASE_PRICE[city] + rng.randint(-120_000, 180_000)
        base_price = max(250_000, round(base_price / 5000) * 5000)

        # ~20% of properties have 2 campaigns (relist after expire/withdraw).
        n_campaigns = 2 if (prop_idx % 5 == 0) else 1
        first_offset = rng.randint(0, max(30, span_days - (200 if n_campaigns == 2 else 90)))
        cur_start = start_day + timedelta(days=first_offset)

        for camp_idx in range(n_campaigns):
            if cur_start > end_day - timedelta(days=5):
                break
            lk = _next_key()
            null_prob = NULL_LISTING_ID_RATE[city]
            lid = None if rng.random() < null_prob else f"MLS-{city[:2].upper()}-{lk}"
            # Listings starting during drop 0 have empty OriginalListingKey so omitting that column in drop 0 preserves dedupe_key continuity.
            olk = "" if cur_start <= date(2024, 6, 14) else f"OLK-{lk}"
            contract_d = cur_start - timedelta(days=rng.randint(1, 3))
            orig_price = base_price + (camp_idx * -15_000)
            cur_price = orig_price

            # Optional Coming Soon state.
            ev_day = cur_start
            if rng.random() < 0.25 and ev_day + timedelta(days=5) <= end_day:
                ts = datetime(ev_day.year, ev_day.month, ev_day.day, 14, 0, tzinfo=UTC)
                all_events.append(
                    _Event(
                        ev_day,
                        _make_row(
                            listing_key=lk,
                            listing_id=lid,
                            orig_listing_key=olk,
                            address=address,
                            city=city,
                            postal_code=zcode,
                            status="Coming Soon",
                            subtype=subtype,
                            list_price=cur_price,
                            orig_list_price=orig_price,
                            close_price=None,
                            living_area=living_area,
                            beds=beds,
                            baths=baths,
                            contract_date=contract_d,
                            on_market_date=cur_start,
                            close_date=None,
                            status_change_ts=ts,
                            mod_ts=ts,
                        ),
                        ts,
                    )
                )
                ev_day = ev_day + timedelta(days=4)

            # Active event (with ~3% prefix-nested address edit mid-spell).
            ts_act = datetime(ev_day.year, ev_day.month, ev_day.day, 15, 0, tzinfo=UTC)
            do_prefix_edit = (camp_idx == 0 and prop_idx % 33 == 11 and ev_day + timedelta(days=15) <= end_day)
            init_addr = f"{house_num} {street}" if do_prefix_edit else address
            r_act = _make_row(
                listing_key=lk,
                listing_id=lid,
                orig_listing_key=olk,
                address=init_addr,
                city=city,
                postal_code=zcode,
                status="Active",
                subtype=subtype,
                list_price=cur_price,
                orig_list_price=orig_price,
                close_price=None,
                living_area=living_area,
                beds=beds,
                baths=baths,
                contract_date=contract_d,
                on_market_date=cur_start,
                close_date=None,
                status_change_ts=ts_act,
                mod_ts=ts_act,
            )
            all_events.append(_Event(ev_day, r_act, ts_act))

            if do_prefix_edit:
                ed_day = ev_day + timedelta(days=10)
                ts_ed = datetime(ed_day.year, ed_day.month, ed_day.day, 16, 0, tzinfo=UTC)
                r_ed = dict(r_act)
                r_ed["UnparsedAddress"] = address
                r_ed["ModificationTimestamp"] = ts_ed.strftime("%Y-%m-%dT%H:%M:%SZ")
                all_events.append(_Event(ed_day, r_ed, ts_ed))
                prefix_suspect_pairs.append((compute_dedupe_key(r_act), compute_dedupe_key(r_ed)))
                cur_addr = address
                ev_day = ed_day
            else:
                cur_addr = init_addr

            # 0-2 price reductions.
            n_cuts = rng.choice([0, 0, 1, 1, 2])
            for _ in range(n_cuts):
                ev_day = ev_day + timedelta(days=rng.randint(12, 22))
                if ev_day > end_day:
                    break
                cur_price = max(150_000, cur_price - rng.choice([10_000, 15_000, 25_000]))
                ts_cut = datetime(ev_day.year, ev_day.month, ev_day.day, 15, 30, tzinfo=UTC)
                all_events.append(
                    _Event(
                        ev_day,
                        _make_row(
                            listing_key=lk,
                            listing_id=lid,
                            orig_listing_key=olk,
                            address=cur_addr,
                            city=city,
                            postal_code=zcode,
                            status="Active",
                            subtype=subtype,
                            list_price=cur_price,
                            orig_list_price=orig_price,
                            close_price=None,
                            living_area=living_area,
                            beds=beds,
                            baths=baths,
                            contract_date=contract_d,
                            on_market_date=cur_start,
                            close_date=None,
                            status_change_ts=ts_cut,
                            mod_ts=ts_cut,
                        ),
                        ts_cut,
                    )
                )

            # Terminal outcome for campaign.
            if n_campaigns == 2 and camp_idx == 0:
                term_status = rng.choice(["Expired", "Withdrawn"])
                ev_day = ev_day + timedelta(days=rng.randint(10, 25))
                if ev_day <= end_day:
                    ts_t = datetime(ev_day.year, ev_day.month, ev_day.day, 18, 0, tzinfo=UTC)
                    all_events.append(
                        _Event(
                            ev_day,
                            _make_row(
                                listing_key=lk,
                                listing_id=lid,
                                orig_listing_key=olk,
                                address=cur_addr,
                                city=city,
                                postal_code=zcode,
                                status=term_status,
                                subtype=subtype,
                                list_price=cur_price,
                                orig_list_price=orig_price,
                                close_price=None,
                                living_area=living_area,
                                beds=beds,
                                baths=baths,
                                contract_date=contract_d,
                                on_market_date=cur_start,
                                close_date=None,
                                status_change_ts=ts_t,
                                mod_ts=ts_t,
                            ),
                            ts_t,
                        )
                    )
                cur_start = ev_day + timedelta(days=rng.randint(30, 55))
            else:
                roll = rng.random()
                if roll < 0.62:
                    pend_day = ev_day + timedelta(days=rng.randint(7, 28))
                    if pend_day <= end_day:
                        ts_p = datetime(pend_day.year, pend_day.month, pend_day.day, 16, 0, tzinfo=UTC)
                        all_events.append(
                            _Event(
                                pend_day,
                                _make_row(
                                    listing_key=lk,
                                    listing_id=lid,
                                    orig_listing_key=olk,
                                    address=cur_addr,
                                    city=city,
                                    postal_code=zcode,
                                    status="Pending",
                                    subtype=subtype,
                                    list_price=cur_price,
                                    orig_list_price=orig_price,
                                    close_price=None,
                                    living_area=living_area,
                                    beds=beds,
                                    baths=baths,
                                    contract_date=contract_d,
                                    on_market_date=cur_start,
                                    close_date=None,
                                    status_change_ts=ts_p,
                                    mod_ts=ts_p,
                                ),
                                ts_p,
                            )
                        )
                        close_day = pend_day + timedelta(days=rng.randint(14, 30))
                        if close_day <= end_day:
                            close_price = round(cur_price * rng.uniform(0.95, 1.03) / 1000) * 1000
                            ts_c = datetime(close_day.year, close_day.month, close_day.day, 19, 0, tzinfo=UTC)
                            all_events.append(
                                _Event(
                                    close_day,
                                    _make_row(
                                        listing_key=lk,
                                        listing_id=lid,
                                        orig_listing_key=olk,
                                        address=cur_addr,
                                        city=city,
                                        postal_code=zcode,
                                        status="Closed",
                                        subtype=subtype,
                                        list_price=cur_price,
                                        orig_list_price=orig_price,
                                        close_price=close_price,
                                        living_area=living_area,
                                        beds=beds,
                                        baths=baths,
                                        contract_date=contract_d,
                                        on_market_date=cur_start,
                                        close_date=close_day,
                                        status_change_ts=ts_c,
                                        mod_ts=ts_c,
                                    ),
                                    ts_c,
                                )
                            )
                elif roll < 0.78:
                    term_day = ev_day + timedelta(days=rng.randint(20, 45))
                    if term_day <= end_day:
                        ts_t = datetime(term_day.year, term_day.month, term_day.day, 18, 0, tzinfo=UTC)
                        all_events.append(
                            _Event(
                                term_day,
                                _make_row(
                                    listing_key=lk,
                                    listing_id=lid,
                                    orig_listing_key=olk,
                                    address=cur_addr,
                                    city=city,
                                    postal_code=zcode,
                                    status=rng.choice(["Expired", "Withdrawn"]),
                                    subtype=subtype,
                                    list_price=cur_price,
                                    orig_list_price=orig_price,
                                    close_price=None,
                                    living_area=living_area,
                                    beds=beds,
                                    baths=baths,
                                    contract_date=contract_d,
                                    on_market_date=cur_start,
                                    close_date=None,
                                    status_change_ts=ts_t,
                                    mod_ts=ts_t,
                                ),
                                ts_t,
                            )
                        )

    # 3. Assign events to raw drop windows and write messy CSV + NDJSON files.
    poison_info: dict[str, Any] = {}
    late_pull_files: list[dict[str, Any]] = []
    valid_raw_row_count = 0
    window_observations: dict[str, list[tuple[date, dict[str, Any]]]] = {}
    all_valid_rows: list[dict[str, Any]] = []

    for w_idx, (r_start, r_end, fmt, late_pull) in enumerate(windows):
        fname = f"drop_{r_start.strftime('%Y%m%d')}_to_{r_end.strftime('%Y%m%d')}.{fmt}"
        fpath = raw_dir / fname
        matched = [ev for ev in all_events if r_start <= ev.event_date <= r_end]
        matched.sort(key=lambda e: (e.ts_utc, int(e.row["ListingKey"])))

        # Emit rows with controlled timestamp & type drift.
        emitted_rows: list[dict[str, Any]] = []
        for r_i, ev in enumerate(matched):
            out_r = dict(ev.row)
            tz_style = (w_idx + r_i) % 4
            out_r["StatusChangeTimestamp"] = _fmt_ts(
                datetime.fromisoformat(ev.row["StatusChangeTimestamp"].replace("Z", "+00:00")),
                tz_style,
            )
            out_r["ModificationTimestamp"] = _fmt_ts(
                datetime.fromisoformat(ev.row["ModificationTimestamp"].replace("Z", "+00:00")),
                tz_style,
            )
            # Mix int vs string ListingKey across batches, and whole-number float PostalCode on non-leading-zero ZIPs.
            if fmt == "ndjson":
                out_r["ListingKey"] = str(ev.row["ListingKey"]) if r_i % 2 == 0 else int(ev.row["ListingKey"])
                if w_idx == 3 and not str(ev.row["PostalCode"]).startswith("0"):
                    out_r["PostalCode"] = float(int(ev.row["PostalCode"]))
            emitted_rows.append(out_r)
            valid_raw_row_count += 1
            norm_copy = dict(ev.row)
            norm_copy["_range_start"] = r_start.isoformat()
            norm_copy["_range_end"] = r_end.isoformat()
            all_valid_rows.append(norm_copy)
            dk = compute_dedupe_key(ev.row)
            window_observations.setdefault(dk, []).append((r_end, norm_copy))

        if fmt == "csv":
            # Drop 0 omits optional OriginalListingKey column to test missing-column tolerance.
            cols = [c for c in CANONICAL_FIELDS if not (w_idx == 0 and c == "OriginalListingKey")]
            lines_out: list[str] = []
            with fpath.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
                writer.writeheader()
                for row in emitted_rows:
                    writer.writerow({c: ("" if row.get(c) is None else row.get(c)) for c in cols})
            # Plant 1 malformed CSV row (broken column count) on window 8.
            if w_idx == 8:
                existing_lines = fpath.read_text(encoding="utf-8").splitlines()
                bad_line_no = len(existing_lines) + 1
                existing_lines.append("BROKEN,ROW,MISSING,COLUMNS")
                fpath.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
                poison_info["csv"] = {"filename": fname, "line_number": bad_line_no}
            _ = lines_out
        else:
            nd_lines = [json.dumps(r, sort_keys=True) for r in emitted_rows]
            # Plant 1 malformed NDJSON line on window 9.
            if w_idx == 9:
                bad_line_no = len(nd_lines) + 1
                nd_lines.append('{"ListingKey": 999999, "UnparsedAddress": "BROKEN JSON')
                poison_info["ndjson"] = {"filename": fname, "line_number": bad_line_no}
            fpath.write_text("\n".join(nd_lines) + ("\n" if nd_lines else ""), encoding="utf-8")

        # Deterministic file mtime (late pulls set 12 days after range_end).
        mtime_date = r_end + timedelta(days=12 if late_pull else 0)
        mtime_epoch = datetime(mtime_date.year, mtime_date.month, mtime_date.day, 12, 0, tzinfo=UTC).timestamp()
        os.utime(fpath, (mtime_epoch, mtime_epoch))
        if late_pull:
            late_pull_files.append(
                {
                    "filename": fname,
                    "range_end": r_end.isoformat(),
                    "pull_mtime": datetime.fromtimestamp(mtime_epoch, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            )

    # 4. Plant filesystem sidecar hazards in raw_dir.
    sidecar_csv = raw_dir / "._drop_20250301_to_20250314.csv"
    sidecar_csv.write_bytes(b"\x00\x05\x16\x07Mac OS X AppleDouble sidecar")
    (raw_dir / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (raw_dir / ".partial.ndjson.tmp").write_text('{"partial": true}\n', encoding="utf-8")
    for sf in (sidecar_csv, raw_dir / ".DS_Store", raw_dir / ".partial.ndjson.tmp"):
        os.utime(sf, (1740000000.0, 1740000000.0))

    # 5. Emit Schema v2 drops in raw_v2/ for M6.
    v2_ndjson = raw_v2_dir / "drop_v2_20251201_to_20251214.ndjson"
    v2_lk = _next_key()
    v2_records = [
        {
            "ListingKey": str(v2_lk),
            "ListingId": f"V2-{v2_lk}",
            "OriginalListingKey": f"OLK-{v2_lk}",
            "UnparsedAddress": v2_hero_source["address"],
            "City": v2_hero_source["city"],
            "PostalCode": v2_hero_source["postal_code"],
            "StandardStatus": "Active",
            "subtype": "Single Family Detached",
            "pricing": {"current": "$625,000", "original": "$660,000", "close": None},
            "LivingArea": 2050,
            "BedroomsTotal": 4,
            "BathroomsTotalInteger": 2,
            "ListingContractDate": "2025-12-01",
            "OnMarketDate": "2025-12-02",
            "CloseDate": None,
            "StatusChangeTimestamp": "2025-12-02T16:00:00Z",
            "ModificationTimestamp": "2025-12-02T16:00:00Z",
        },
        {
            "ListingKey": str(v2_lk),
            "ListingId": f"V2-{v2_lk}",
            "OriginalListingKey": f"OLK-{v2_lk}",
            "UnparsedAddress": v2_hero_source["address"],
            "City": v2_hero_source["city"],
            "PostalCode": v2_hero_source["postal_code"],
            "StandardStatus": "Closed",
            "subtype": "Single Family Detached",
            "pricing": {"current": "$610,000", "original": "$660,000", "close": "$605,000"},
            "LivingArea": 2050,
            "BedroomsTotal": 4,
            "BathroomsTotalInteger": 2,
            "ListingContractDate": "2025-12-01",
            "OnMarketDate": "2025-12-02",
            "CloseDate": "2025-12-12",
            "StatusChangeTimestamp": "2025-12-12T18:00:00Z",
            "ModificationTimestamp": "2025-12-12T18:00:00Z",
        },
    ]
    v2_lk2 = _next_key()
    v2_records.append(
        {
            "ListingKey": str(v2_lk2),
            "ListingId": f"V2-{v2_lk2}",
            "OriginalListingKey": f"OLK-{v2_lk2}",
            "UnparsedAddress": "880 PINECREST TER",
            "City": "Pinecrest",
            "PostalCode": "05012",
            "StandardStatus": "Active",
            "subtype": "Townhome",
            "pricing": {"current": "$545,000", "original": "$545,000", "close": None},
            "LivingArea": 1600,
            "BedroomsTotal": 3,
            "BathroomsTotalInteger": 2,
            "ListingContractDate": "2025-12-03",
            "OnMarketDate": "2025-12-04",
            "CloseDate": None,
            "StatusChangeTimestamp": "2025-12-04T15:00:00Z",
            "ModificationTimestamp": "2025-12-04T15:00:00Z",
        }
    )
    v2_ndjson.write_text("\n".join(json.dumps(r, sort_keys=True) for r in v2_records) + "\n", encoding="utf-8")
    os.utime(v2_ndjson, (1765713600.0, 1765713600.0))

    v2_csv = raw_v2_dir / "drop_v2_20251215_to_20251220.csv"
    v2_lk3 = _next_key()
    with v2_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(CANONICAL_FIELDS), lineterminator="\n")
        writer.writeheader()
        writer.writerow(
            {
                "ListingKey": str(v2_lk3),
                "ListingId": f"V2-{v2_lk3}",
                "OriginalListingKey": f"OLK-{v2_lk3}",
                "UnparsedAddress": "412 HARBOR COVE WAY",
                "City": "Harborview",
                "PostalCode": "50019",
                "StandardStatus": "Active",
                "PropertySubType": "Condo",
                "ListPrice": "$710,000",
                "OriginalListPrice": "$730,000",
                "ClosePrice": "",
                "LivingArea": "1400",
                "BedroomsTotal": "2",
                "BathroomsTotalInteger": "2",
                "ListingContractDate": "2025-12-15",
                "OnMarketDate": "2025-12-16",
                "CloseDate": "",
                "StatusChangeTimestamp": "2025-12-16T15:00:00Z",
                "ModificationTimestamp": "2025-12-16T15:00:00Z",
            }
        )
    os.utime(v2_csv, (1766232000.0, 1766232000.0))

    v2_hero_dedupe_key = compute_dedupe_key(v2_records[1])

    # 6. Compute exact ground truth snapshots and analytics directly from valid emitted rows.
    # Match the exact M2 observation_ledger & listings_current rules.
    truth = _compute_truth(
        all_valid_rows=all_valid_rows,
        windows=windows,
        poison_info=poison_info,
        late_pull_files=late_pull_files,
        prefix_suspect_pairs=prefix_suspect_pairs,
        multi_unit_non_dupes=multi_unit_non_dupes,
        hero_relist_info=hero_relist_info,
        v2_hero_dedupe_key=v2_hero_dedupe_key,
        dst_planted_keys=dst_planted_keys,
        valid_raw_row_count=valid_raw_row_count,
        seed=seed,
        n_properties=n_properties,
    )
    (root / "truth.json").write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return truth


def _winner_sort_key(row: dict[str, Any]) -> tuple[str, str, int]:
    mod = str(row.get("ModificationTimestamp") or "")
    st = str(row.get("StatusChangeTimestamp") or "")
    non_null = sum(
        1
        for k in (
            "ListingId",
            "OriginalListingKey",
            "ListPrice",
            "OriginalListPrice",
            "ClosePrice",
            "LivingArea",
            "BedroomsTotal",
            "BathroomsTotalInteger",
            "CloseDate",
        )
        if row.get(k) not in (None, "")
    )
    return (mod, st, non_null)


def _compute_truth(
    *,
    all_valid_rows: list[dict[str, Any]],
    windows: list[tuple[date, date, str, bool]],
    poison_info: dict[str, Any],
    late_pull_files: list[dict[str, Any]],
    prefix_suspect_pairs: list[tuple[str, str]],
    multi_unit_non_dupes: list[tuple[str, str]],
    hero_relist_info: dict[str, Any],
    v2_hero_dedupe_key: str,
    dst_planted_keys: dict[str, str],
    valid_raw_row_count: int,
    seed: int,
    n_properties: int,
) -> dict[str, Any]:
    # Build first-write-wins observation_ledger per (dedupe_key, range_end) in ascending range_end order.
    by_dk_re: dict[tuple[str, str], list[dict[str, Any]]] = {}
    by_dk_all: dict[str, list[dict[str, Any]]] = {}
    for row in all_valid_rows:
        dk = compute_dedupe_key(row)
        re_str = row["_range_end"]
        by_dk_re.setdefault((dk, re_str), []).append(row)
        by_dk_all.setdefault(dk, []).append(row)

    ledger: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for (dk, re_str), group in sorted(by_dk_re.items(), key=lambda item: (item[0][1], item[0][0])):
        winner = max(group, key=_winner_sort_key)
        ledger.setdefault(dk, []).append((re_str, winner))

    listings_current: dict[str, dict[str, Any]] = {}
    for dk, group in by_dk_all.items():
        listings_current[dk] = max(group, key=_winner_sort_key)

    def _snapshot(as_of_str: str) -> dict[str, Any]:
        metro = {"active": 0, "pending": 0, "closed": 0}
        by_district = {d: {"active": 0, "pending": 0, "closed": 0} for d in DISTRICTS}
        for _dk, obs_list in ledger.items():
            eligible = [row for re_s, row in obs_list if re_s <= as_of_str]
            if not eligible:
                continue
            latest = eligible[-1]
            status = latest["StandardStatus"]
            city = latest["City"]
            bucket = None
            if status == "Active":
                bucket = "active"
            elif status == "Pending":
                bucket = "pending"
            elif status == "Closed":
                bucket = "closed"
            if bucket:
                metro[bucket] += 1
                if city in by_district:
                    by_district[city][bucket] += 1
        return {"as_of": as_of_str, "metro": metro, "by_district": by_district}

    snap_dates = ["2024-05-01", "2024-12-31", "2025-06-30", "2025-11-30"]
    snapshots = {d: _snapshot(d) for d in snap_dates}

    # Compute M4 summary analytics at 2025-11-30 with window_days=90 (UTC calendar dates).
    def _analytics(as_of_str: str, window_days: int, tz_name: str = "UTC", allowed_cities: set[str] | None = None) -> dict[str, Any]:
        as_of_d = date.fromisoformat(as_of_str)
        win_start = as_of_d - timedelta(days=window_days - 1)
        zone = ZoneInfo(tz_name)
        closed_prices: list[float] = []
        ppsf_vals: list[float] = []
        l2s_vals: list[float] = []
        dom_vals: list[int] = []
        closed_count = 0
        for row in listings_current.values():
            if allowed_cities is not None and row["City"] not in allowed_cities:
                continue
            if row["StandardStatus"] != "Closed":
                continue
            ts_raw = row.get("StatusChangeTimestamp")
            if ts_raw:
                local_d = datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).astimezone(zone).date()
            elif row.get("CloseDate"):
                local_d = date.fromisoformat(row["CloseDate"])
            else:
                continue
            if win_start <= local_d <= as_of_d:
                closed_count += 1
                cp = row.get("ClosePrice")
                if cp is not None:
                    closed_prices.append(float(cp))
                    la = row.get("LivingArea")
                    if la is not None and float(la) > 0:
                        ppsf_vals.append(float(cp) / float(la))
                    lp = row.get("ListPrice")
                    if lp is not None and float(lp) > 0:
                        l2s_vals.append(float(cp) / float(lp))
                omd = row.get("OnMarketDate")
                if omd:
                    dom = (local_d - date.fromisoformat(omd)).days
                    if dom >= 0:
                        dom_vals.append(dom)
        return {
            "closed_count": closed_count,
            "median_close_price": statistics.median(closed_prices) if closed_prices else None,
            "median_ppsf": statistics.median(ppsf_vals) if ppsf_vals else None,
            "median_list_to_sale": statistics.median(l2s_vals) if l2s_vals else None,
            "median_dom": statistics.median(dom_vals) if dom_vals else None,
        }

    return {
        "seed": seed,
        "n_properties": n_properties,
        "files_expected": len(windows),
        "sidecars_skipped": 3,
        "rows_ingested": valid_raw_row_count,
        "rows_errored": 2,
        "unique_listings": len(listings_current),
        "district_counts_current": {
            d: sum(1 for r in listings_current.values() if r["City"] == d) for d in DISTRICTS
        },
        "leading_zero_zip_count": sum(
            1 for r in listings_current.values() if r["PostalCode"] == "05012"
        ),
        "poison_info": poison_info,
        "late_pull_files": late_pull_files,
        "prefix_suspect_pairs": prefix_suspect_pairs[:10],
        "prefix_suspect_count": len(prefix_suspect_pairs),
        "multi_unit_non_dupes": multi_unit_non_dupes,
        "hero_relist": hero_relist_info,
        "v2_hero_dedupe_key": v2_hero_dedupe_key,
        "dst_planted_keys": dst_planted_keys,
        "snapshots": snapshots,
        "analytics_2025_11_30_90d": _analytics("2025-11-30", 90, "UTC"),
        "dst_la_mar9_1d": _analytics("2025-03-09", 1, "America/Los_Angeles"),
        "dst_la_mar10_1d": _analytics("2025-03-10", 1, "America/Los_Angeles"),
        "dst_la_nov2_1d": _analytics("2025-11-02", 1, "America/Los_Angeles"),
        "dst_la_nov3_1d": _analytics("2025-11-03", 1, "America/Los_Angeles"),
    }
