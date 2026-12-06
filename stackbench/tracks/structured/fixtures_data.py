from __future__ import annotations

import json
from typing import Any

# 30-row synthetic RESO DD 2.0 district metrics table (5 fictional districts x 6 months).
RESO_30ROW_METRICS: list[dict[str, Any]] = [
    {"district": "Harborview", "month": "2025-10", "closed_sales": 42, "median_close_price": 860000, "yoy_price_pct": 2.1, "median_dom": 26, "active_inventory": 94},
    {"district": "Harborview", "month": "2025-11", "closed_sales": 39, "median_close_price": 865000, "yoy_price_pct": 2.4, "median_dom": 28, "active_inventory": 90},
    {"district": "Harborview", "month": "2025-12", "closed_sales": 35, "median_close_price": 872000, "yoy_price_pct": 2.8, "median_dom": 30, "active_inventory": 84},
    {"district": "Harborview", "month": "2026-01", "closed_sales": 31, "median_close_price": 878000, "yoy_price_pct": 3.0, "median_dom": 29, "active_inventory": 86},
    {"district": "Harborview", "month": "2026-02", "closed_sales": 38, "median_close_price": 884000, "yoy_price_pct": 3.2, "median_dom": 25, "active_inventory": 89},
    {"district": "Harborview", "month": "2026-03", "closed_sales": 46, "median_close_price": 892000, "yoy_price_pct": 3.5, "median_dom": 22, "active_inventory": 96},
    {"district": "Oakdale", "month": "2025-10", "closed_sales": 58, "median_close_price": 612000, "yoy_price_pct": 0.8, "median_dom": 21, "active_inventory": 110},
    {"district": "Oakdale", "month": "2025-11", "closed_sales": 52, "median_close_price": 609000, "yoy_price_pct": 0.4, "median_dom": 23, "active_inventory": 106},
    {"district": "Oakdale", "month": "2025-12", "closed_sales": 47, "median_close_price": 605000, "yoy_price_pct": -0.2, "median_dom": 25, "active_inventory": 98},
    {"district": "Oakdale", "month": "2026-01", "closed_sales": 44, "median_close_price": 608000, "yoy_price_pct": 0.1, "median_dom": 24, "active_inventory": 102},
    {"district": "Oakdale", "month": "2026-02", "closed_sales": 51, "median_close_price": 614000, "yoy_price_pct": 0.6, "median_dom": 19, "active_inventory": 115},
    {"district": "Oakdale", "month": "2026-03", "closed_sales": 61, "median_close_price": 618000, "yoy_price_pct": 1.1, "median_dom": 17, "active_inventory": 124},
    {"district": "Pinecrest", "month": "2025-10", "closed_sales": 64, "median_close_price": 735000, "yoy_price_pct": 1.6, "median_dom": 16, "active_inventory": 104},
    {"district": "Pinecrest", "month": "2025-11", "closed_sales": 59, "median_close_price": 738000, "yoy_price_pct": 1.8, "median_dom": 18, "active_inventory": 100},
    {"district": "Pinecrest", "month": "2025-12", "closed_sales": 54, "median_close_price": 740000, "yoy_price_pct": 1.9, "median_dom": 20, "active_inventory": 96},
    {"district": "Pinecrest", "month": "2026-01", "closed_sales": 50, "median_close_price": 744000, "yoy_price_pct": 2.0, "median_dom": 17, "active_inventory": 108},
    {"district": "Pinecrest", "month": "2026-02", "closed_sales": 62, "median_close_price": 749000, "yoy_price_pct": 2.2, "median_dom": 15, "active_inventory": 118},
    {"district": "Pinecrest", "month": "2026-03", "closed_sales": 72, "median_close_price": 755000, "yoy_price_pct": 2.4, "median_dom": 14, "active_inventory": 132},
    {"district": "Riverton", "month": "2025-10", "closed_sales": 71, "median_close_price": 548000, "yoy_price_pct": -1.2, "median_dom": 29, "active_inventory": 140},
    {"district": "Riverton", "month": "2025-11", "closed_sales": 65, "median_close_price": 545000, "yoy_price_pct": -1.5, "median_dom": 31, "active_inventory": 145},
    {"district": "Riverton", "month": "2025-12", "closed_sales": 58, "median_close_price": 541000, "yoy_price_pct": -2.0, "median_dom": 34, "active_inventory": 152},
    {"district": "Riverton", "month": "2026-01", "closed_sales": 55, "median_close_price": 539000, "yoy_price_pct": -2.4, "median_dom": 35, "active_inventory": 161},
    {"district": "Riverton", "month": "2026-02", "closed_sales": 60, "median_close_price": 536000, "yoy_price_pct": -2.9, "median_dom": 33, "active_inventory": 170},
    {"district": "Riverton", "month": "2026-03", "closed_sales": 68, "median_close_price": 534000, "yoy_price_pct": -3.1, "median_dom": 31, "active_inventory": 182},
    {"district": "Westbrook", "month": "2025-10", "closed_sales": 33, "median_close_price": 698000, "yoy_price_pct": -2.8, "median_dom": 38, "active_inventory": 88},
    {"district": "Westbrook", "month": "2025-11", "closed_sales": 30, "median_close_price": 692000, "yoy_price_pct": -3.3, "median_dom": 40, "active_inventory": 86},
    {"district": "Westbrook", "month": "2025-12", "closed_sales": 28, "median_close_price": 685000, "yoy_price_pct": -3.9, "median_dom": 42, "active_inventory": 82},
    {"district": "Westbrook", "month": "2026-01", "closed_sales": 25, "median_close_price": 681000, "yoy_price_pct": -4.2, "median_dom": 44, "active_inventory": 85},
    {"district": "Westbrook", "month": "2026-02", "closed_sales": 29, "median_close_price": 677000, "yoy_price_pct": -4.5, "median_dom": 41, "active_inventory": 87},
    {"district": "Westbrook", "month": "2026-03", "closed_sales": 34, "median_close_price": 672000, "yoy_price_pct": -4.8, "median_dom": 39, "active_inventory": 91},
]

# 25-row dirty export (contains 3 null mls_number rows in Harborview, 2 duplicate dedupe_keys,
# Westbrook YoY -4.6%, and 11 listings active on 2026-02-01 vs 6 currently terminal Active).
DIRTY_25ROW_EXPORT: list[dict[str, Any]] = [
    {"row_id": 1, "dedupe_key": "DK-1001", "mls_number": "MLS-9001", "district": "Harborview", "list_date": "2026-01-10", "close_date": None, "status_clean": "Active", "yoy_pct": 3.2},
    {"row_id": 2, "dedupe_key": "DK-1002", "mls_number": None, "district": "Harborview", "list_date": "2026-01-12", "close_date": "2026-02-18", "status_clean": "Closed", "yoy_pct": 3.2},
    {"row_id": 3, "dedupe_key": "DK-1003", "mls_number": None, "district": "Harborview", "list_date": "2026-01-15", "close_date": None, "status_clean": "Active", "yoy_pct": 3.2},
    {"row_id": 4, "dedupe_key": "DK-1004", "mls_number": "MLS-9004", "district": "Oakdale", "list_date": "2026-01-05", "close_date": "2026-02-20", "status_clean": "Closed", "yoy_pct": 1.1},
    {"row_id": 5, "dedupe_key": "DK-1004", "mls_number": "MLS-9004", "district": "Oakdale", "list_date": "2026-01-05", "close_date": "2026-02-20", "status_clean": "Closed", "yoy_pct": 1.1},
    {"row_id": 6, "dedupe_key": "DK-1005", "mls_number": None, "district": "Harborview", "list_date": "2026-01-18", "close_date": "2026-02-25", "status_clean": "Closed", "yoy_pct": 3.2},
    {"row_id": 7, "dedupe_key": "DK-1006", "mls_number": "MLS-9006", "district": "Oakdale", "list_date": "2026-01-20", "close_date": None, "status_clean": "Active", "yoy_pct": 1.1},
    {"row_id": 8, "dedupe_key": "DK-1007", "mls_number": "MLS-9007", "district": "Oakdale", "list_date": "2026-02-05", "close_date": None, "status_clean": "Active", "yoy_pct": 1.1},
    {"row_id": 9, "dedupe_key": "DK-1008", "mls_number": "MLS-9008", "district": "Oakdale", "list_date": "2025-12-10", "close_date": "2026-01-22", "status_clean": "Closed", "yoy_pct": 1.1},
    {"row_id": 10, "dedupe_key": "DK-1009", "mls_number": "MLS-9009", "district": "Pinecrest", "list_date": "2026-01-11", "close_date": "2026-02-14", "status_clean": "Closed", "yoy_pct": 2.4},
    {"row_id": 11, "dedupe_key": "DK-1010", "mls_number": "MLS-9010", "district": "Pinecrest", "list_date": "2026-01-22", "close_date": None, "status_clean": "Active", "yoy_pct": 2.4},
    {"row_id": 12, "dedupe_key": "DK-1011", "mls_number": "MLS-9011", "district": "Pinecrest", "list_date": "2025-12-01", "close_date": "2026-01-15", "status_clean": "Closed", "yoy_pct": 2.4},
    {"row_id": 13, "dedupe_key": "DK-1012", "mls_number": "MLS-9012", "district": "Pinecrest", "list_date": "2026-02-08", "close_date": "2026-03-01", "status_clean": "Closed", "yoy_pct": 2.4},
    {"row_id": 14, "dedupe_key": "DK-1013", "mls_number": "MLS-9013", "district": "Riverton", "list_date": "2026-01-08", "close_date": "2026-02-19", "status_clean": "Closed", "yoy_pct": -3.1},
    {"row_id": 15, "dedupe_key": "DK-1014", "mls_number": "MLS-9014", "district": "Riverton", "list_date": "2026-01-28", "close_date": None, "status_clean": "Active", "yoy_pct": -3.1},
    {"row_id": 16, "dedupe_key": "DK-1015", "mls_number": "MLS-9015", "district": "Riverton", "list_date": "2025-12-15", "close_date": "2026-01-25", "status_clean": "Closed", "yoy_pct": -3.1},
    {"row_id": 17, "dedupe_key": "DK-1016", "mls_number": "MLS-9016", "district": "Riverton", "list_date": "2026-02-10", "close_date": "2026-03-04", "status_clean": "Closed", "yoy_pct": -3.1},
    {"row_id": 18, "dedupe_key": "DK-1017", "mls_number": "MLS-9017", "district": "Westbrook", "list_date": "2026-01-14", "close_date": "2026-02-22", "status_clean": "Closed", "yoy_pct": -4.6},
    {"row_id": 19, "dedupe_key": "DK-1017", "mls_number": "MLS-9017", "district": "Westbrook", "list_date": "2026-01-14", "close_date": "2026-02-22", "status_clean": "Closed", "yoy_pct": -4.6},
    {"row_id": 20, "dedupe_key": "DK-1018", "mls_number": "MLS-9018", "district": "Westbrook", "list_date": "2025-12-20", "close_date": "2026-01-29", "status_clean": "Closed", "yoy_pct": -4.6},
    {"row_id": 21, "dedupe_key": "DK-1019", "mls_number": "MLS-9019", "district": "Westbrook", "list_date": "2026-02-09", "close_date": "2026-03-03", "status_clean": "Closed", "yoy_pct": -4.6},
    {"row_id": 22, "dedupe_key": "DK-1020", "mls_number": "MLS-9020", "district": "Westbrook", "list_date": "2026-02-12", "close_date": "2026-03-07", "status_clean": "Closed", "yoy_pct": -4.6},
    {"row_id": 23, "dedupe_key": "DK-1021", "mls_number": "MLS-9021", "district": "Harborview", "list_date": "2025-11-15", "close_date": "2026-01-10", "status_clean": "Closed", "yoy_pct": 3.2},
    {"row_id": 24, "dedupe_key": "DK-1022", "mls_number": "MLS-9022", "district": "Pinecrest", "list_date": "2026-02-14", "close_date": "2026-03-09", "status_clean": "Closed", "yoy_pct": 2.4},
    {"row_id": 25, "dedupe_key": "DK-1023", "mls_number": "MLS-9023", "district": "Riverton", "list_date": "2026-02-18", "close_date": "2026-03-11", "status_clean": "Closed", "yoy_pct": -3.1},
]

# 40-key nested service configs for RFC 6902 JSON Patch verification.
CONFIG_A: dict[str, Any] = {
    "service": {
        "name": "ledger-gateway",
        "version": "2.4.0",
        "region": "us-west-2",
        "replicas": 4,
        "graceful_shutdown_s": 30,
        "debug": False,
    },
    "http": {
        "host": "0.0.0.0",
        "port": 8080,
        "tls": {
            "enabled": True,
            "min_version": "1.2",
            "cert_path": "/etc/certs/gateway.pem",
            "reload_interval_s": 3600,
        },
        "cors": {
            "enabled": True,
            "origins": ["https://app.example.com", "https://admin.example.com"],
            "allow_credentials": True,
        },
        "timeouts": {
            "read_ms": 5000,
            "write_ms": 10000,
            "idle_ms": 60000,
        },
    },
    "database": {
        "driver": "postgres",
        "pool_min": 4,
        "pool_max": 24,
        "statement_timeout_ms": 8000,
        "ssl_mode": "require",
        "read_replica": {
            "enabled": False,
            "weight": 0,
            "lag_threshold_ms": 500,
        },
    },
    "cache": {
        "backend": "redis",
        "ttl_s": 300,
        "max_keys": 50000,
        "compression": "none",
        "eviction_policy": "lru",
    },
    "observability": {
        "log_level": "info",
        "log_format": "json",
        "metrics_port": 9090,
        "tracing": {
            "enabled": True,
            "sample_rate": 0.1,
            "exporter": "otlp",
        },
    },
    "features": {
        "strict_schema": True,
        "legacy_v1_api": True,
        "batch_ingest": False,
        "rate_limit_rpm": 600,
        "allowed_tiers": ["standard", "pro"],
    },
}

CONFIG_B: dict[str, Any] = {
    "service": {
        "name": "ledger-gateway",
        "version": "2.5.1",
        "region": "us-west-2",
        "replicas": 6,
        "graceful_shutdown_s": 30,
        "debug": False,
    },
    "http": {
        "host": "0.0.0.0",
        "port": 8080,
        "tls": {
            "enabled": True,
            "min_version": "1.3",
            "cert_path": "/etc/certs/gateway.pem",
            "reload_interval_s": 1800,
        },
        "cors": {
            "enabled": True,
            "origins": ["https://app.example.com", "https://admin.example.com", "https://portal.example.com"],
            "allow_credentials": True,
        },
        "timeouts": {
            "read_ms": 5000,
            "write_ms": 15000,
            "idle_ms": 60000,
        },
    },
    "database": {
        "driver": "postgres",
        "pool_min": 4,
        "pool_max": 40,
        "statement_timeout_ms": 8000,
        "ssl_mode": "verify-full",
        "read_replica": {
            "enabled": True,
            "weight": 50,
            "lag_threshold_ms": 250,
        },
    },
    "cache": {
        "backend": "redis",
        "ttl_s": 600,
        "max_keys": 50000,
        "compression": "zstd",
        "eviction_policy": "lru",
    },
    "observability": {
        "log_level": "info",
        "log_format": "json",
        "metrics_port": 9090,
        "tracing": {
            "enabled": True,
            "sample_rate": 0.25,
            "exporter": "otlp",
        },
    },
    "features": {
        "strict_schema": True,
        "batch_ingest": True,
        "rate_limit_rpm": 1200,
        "allowed_tiers": ["standard", "pro", "enterprise"],
        "circuit_breaker": True,
    },
}

# 20-row metrics JSON for table_citation_sign_verifier.
VERIFIER_20ROW_TABLE: list[dict[str, Any]] = [
    {"id": "M01", "district": "Harborview", "metric": "yoy_price_pct", "value": -2.8, "unit": "%"},
    {"id": "M02", "district": "Harborview", "metric": "active_listings", "value": 140, "unit": "count"},
    {"id": "M03", "district": "Harborview", "metric": "median_close_price", "value": 892000, "unit": "USD"},
    {"id": "M04", "district": "Harborview", "metric": "median_dom", "value": 22, "unit": "days"},
    {"id": "M05", "district": "Oakdale", "metric": "yoy_price_pct", "value": 1.9, "unit": "%"},
    {"id": "M06", "district": "Oakdale", "metric": "active_listings", "value": 124, "unit": "count"},
    {"id": "M07", "district": "Oakdale", "metric": "median_close_price", "value": 624500, "unit": "USD"},
    {"id": "M08", "district": "Oakdale", "metric": "median_dom", "value": 17, "unit": "days"},
    {"id": "M09", "district": "Pinecrest", "metric": "yoy_price_pct", "value": 2.4, "unit": "%"},
    {"id": "M10", "district": "Pinecrest", "metric": "active_listings", "value": 132, "unit": "count"},
    {"id": "M11", "district": "Pinecrest", "metric": "median_close_price", "value": 755000, "unit": "USD"},
    {"id": "M12", "district": "Pinecrest", "metric": "median_dom", "value": 14, "unit": "days"},
    {"id": "M13", "district": "Riverton", "metric": "yoy_price_pct", "value": -3.1, "unit": "%"},
    {"id": "M14", "district": "Riverton", "metric": "active_listings", "value": 220, "unit": "count"},
    {"id": "M15", "district": "Riverton", "metric": "median_close_price", "value": 534000, "unit": "USD"},
    {"id": "M16", "district": "Riverton", "metric": "median_dom", "value": 31, "unit": "days"},
    {"id": "M17", "district": "Westbrook", "metric": "yoy_price_pct", "value": -4.8, "unit": "%"},
    {"id": "M18", "district": "Westbrook", "metric": "active_listings", "value": 91, "unit": "count"},
    {"id": "M19", "district": "Westbrook", "metric": "median_close_price", "value": 672000, "unit": "USD"},
    {"id": "M20", "district": "Westbrook", "metric": "median_dom", "value": 39, "unit": "days"},
]

UNIT_LEDGER_15ROWS: list[dict[str, Any]] = [
    {"id": "INV-01", "site": "North Hub", "currency": "USD", "amount": 2400.0, "billing": "monthly", "area": 1800.0, "area_unit": "sqft"},
    {"id": "INV-02", "site": "North Hub", "currency": "USD", "amount": 9600.0, "billing": "annual", "area": 0.0, "area_unit": "sqft"},
    {"id": "INV-03", "site": "Toronto Lab", "currency": "CAD", "amount": 3000.0, "billing": "monthly", "area": 150.0, "area_unit": "sqm"},
    {"id": "INV-04", "site": "Toronto Lab", "currency": "CAD", "amount": 4500.0, "billing": "quarterly", "area": 0.0, "area_unit": "sqft"},
    {"id": "INV-05", "site": "Berlin Desk", "currency": "EUR", "amount": 2000.0, "billing": "monthly", "area": 120.0, "area_unit": "sqm"},
    {"id": "INV-06", "site": "Berlin Desk", "currency": "EUR", "amount": 6000.0, "billing": "annual", "area": 0.0, "area_unit": "sqm"},
    {"id": "INV-07", "site": "West Studio", "currency": "USD", "amount": 5500.0, "billing": "quarterly", "area": 2200.0, "area_unit": "sqft"},
    {"id": "INV-08", "site": "West Studio", "currency": "USD", "amount": 1200.0, "billing": "monthly", "area": 0.0, "area_unit": "sqft"},
    {"id": "INV-09", "site": "Montreal Pod", "currency": "CAD", "amount": 10000.0, "billing": "annual", "area": 80.0, "area_unit": "sqm"},
    {"id": "INV-10", "site": "Dublin Ops", "currency": "EUR", "amount": 3500.0, "billing": "quarterly", "area": 100.0, "area_unit": "sqm"},
    {"id": "INV-11", "site": "South Depot", "currency": "USD", "amount": 18000.0, "billing": "annual", "area": 3000.0, "area_unit": "sqft"},
    {"id": "INV-12", "site": "Vancouver Annex", "currency": "CAD", "amount": 1500.0, "billing": "monthly", "area": 950.0, "area_unit": "sqft"},
    {"id": "INV-13", "site": "Munich Room", "currency": "EUR", "amount": 1000.0, "billing": "monthly", "area": 50.0, "area_unit": "sqm"},
    {"id": "INV-14", "site": "Central Storage", "currency": "USD", "amount": 2500.0, "billing": "quarterly", "area": 1400.0, "area_unit": "sqft"},
    {"id": "INV-15", "site": "Central Storage", "currency": "USD", "amount": 4800.0, "billing": "annual", "area": 0.0, "area_unit": "sqft"},
]

DENSE_MEETING_TRANSCRIPT = """
Project Meridian Kickoff Meeting Transcript (Recorded 2026-03-04)

[00:00] Dana (Program Lead): Thanks everyone for joining the Project Meridian kickoff. Before we dive into engineering dependencies, let me recap what leadership signed off on yesterday. Our project code is MER-2026-Q2, and I am serving as the executive sponsor while Ravi handles technical lead duties. We are targeting a production launch date of 2026-06-15.

[02:15] Ravi (Tech Lead): Quick clarification on architecture before we lock the budget sheet. Originally we considered deploying to eu-west-1, but because our anchor customers are all North American, we settled on us-west-2 as the primary region. We still have not picked a disaster recovery secondary region — infrastructure is going to evaluate two options next week and report back.

[04:30] Claire (Finance): On budget, finance approved a ceiling of $420,000 USD for Phase 1. That covers cloud compute, contractor QA, and licensing. Note that we have NOT issued a purchase order number yet because legal is still reviewing the master contractor schedule. Also, nobody has confirmed whether a Q3 Phase 2 extension budget will exist, so leave that unassigned for now.

[07:10] Ravi: Let's talk team size and cadence. Right now we have 9 engineers committed full time to Meridian, running on a 2-week sprint cadence. Our primary data store will be PostgreSQL 16, and the API gateway stays on FastAPI. Someone asked earlier about which observability vendor we'll contract for synthetic browser checks — we are deferring vendor selection until the April RFP, so there is no chosen synthetic monitoring vendor yet.

[10:45] Owen (Security): Security completed the preliminary threat review. We are classifying Meridian as Tier-2 confidential data. We require SOC 2 Type II compliance for any third-party plugin. One open item: we have NOT scheduled the external penetration test date yet, and we haven't appointed an external audit firm either — both wait on procurement.

[14:20] Dana: Good catch. Let me also confirm the pilot customer cohort. We signed 3 design partners for the May private beta: Northstar Logistics, Alder Health, and Crestline Retail. The private beta opens 2026-05-18. Wait — Ravi, did we ever decide on a public pricing tier or per-seat list price for general availability?

[16:05] Ravi: No, product marketing explicitly deferred GA pricing until after the private beta telemetry comes back. And just to double-check, did legal sign off on the SLA credit percentage cap?

[17:40] Claire: Not yet. Legal pushed the SLA credit cap discussion to the April contract review, so we don't have a finalized percentage.

[19:00] Dana: Let's review the two adjustments we just made during this call so nobody walks away with stale numbers. First, Ravi mentioned earlier we had 9 engineers, right? Actually Priya just confirmed two backend engineers are joining from the payments team starting Monday, which brings our committed engineering headcount to 11. Second, let's adjust the approved Phase 1 budget ceiling from $420,000 up to $465,000 USD — finance emailed approval for the extra $45,000 ten minutes ago to cover the two added seats and staging GPU instances.

[22:15] Owen: And on release approvals, who owns the final go/no-go sign-off? Is that still Ravi?

[23:00] Dana: No, leadership asked that I hold final go/no-go sign-off as executive sponsor, while Ravi owns technical readiness review. One last question: do we have a finalized customer support escalation phone number or dedicated Slack bridge channel name?

[24:10] Claire: Support ops said they will provision the dedicated Slack channel once beta starts; right now it's just TBD, and there is no dedicated escalation phone number assigned yet.

[25:30] Dana: Perfect. Let's recap everything cleanly in our kickoff notes and leave all unfinalized items blank/null rather than guessing. Let's wrap up and reconvene next Tuesday.
""".strip()


def format_json_compact(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"))
