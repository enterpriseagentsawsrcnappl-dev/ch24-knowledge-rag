"""Demo data: synthetic company policies with one document per classification level. No real data.

Identifiers such as 123-45-6789 and 4111 1111 1111 1111 are well-known test values, and the
contact details use example.com and 555 numbers. They exist to exercise classification and masking.
"""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.ingestion import ingest_document
from app.llm import Embedder
from app.store import Store

DEMO_TENANT = "tenant-demo"
DEMO_COLLECTION = "company-policies"

DOCUMENTS: list[tuple[str, str]] = [
    ("hr/leave-policy.md", """# Leave policy

INTERNAL ONLY: for employees.

## Annual leave
Employees receive 25 days of annual leave each calendar year. Up to 5 unused days carry over into the
next year and must be used by 31 March.

## Requesting leave
Submit requests in the HR portal at least 2 weeks before the first day of leave. Managers approve
requests within 3 working days.
"""),
    ("finance/expense-policy.md", """# Expense policy

## Claims
Submit expense claims within 30 days of the purchase. Attach a receipt for every item above 25 currency units.

## Contact
Questions about claims go to finance-help@example.com.
"""),
    ("security/handbook.md", """# Security handbook

CONFIDENTIAL: for employees with security clearance only.

## Incident reporting
Report a suspected security incident to the security desk within 1 hour of discovery. Do not delete logs.

## Credentials
Multi-factor authentication is required for all corporate accounts. Rotate shared service credentials every 90 days.
"""),
    ("payroll/salary-bands.md", """# Salary bands

RESTRICTED: payroll and HR leadership only.

## Grade bands
Grade 5 band: 62000 to 71000 per year. Grade 6 band: 71000 to 84000 per year.

## Identity checks
Payroll verifies the employee national id, for example 123-45-6789, before any change. Bank cards on file
include test value 4111 1111 1111 1111 in this demo.
"""),
    ("it/vpn-setup.md", """# VPN setup

INTERNAL ONLY: for employees.

## Installing the client
Install the corporate VPN client from the software catalogue. Sign in with your work account and approve the
multi-factor prompt.

## Support
If the connection fails, call the service desk on 555-010-0100 or raise a ticket in the IT portal.
"""),
    ("public/holiday-calendar.md", """# Public holidays

## This year
The office is closed on New Year's Day, Spring Bank Holiday, Summer Bank Holiday, Christmas Day and Boxing Day.
Check the calendar on the intranet for regional holidays.
"""),
]

# Labelled question set for recall@k. Each question names the one document that answers it.
LABELLED_QUESTIONS: list[dict[str, str]] = [
    {"question": "How many days of annual leave can carry over?", "expected_file": "hr/leave-policy.md",
     "expected_classification": "internal"},
    {"question": "When must expense claims be submitted after a purchase?", "expected_file": "finance/expense-policy.md",
     "expected_classification": "internal"},
    {"question": "How fast must a security incident be reported?", "expected_file": "security/handbook.md",
     "expected_classification": "confidential"},
    {"question": "What is the salary band for grade 5?", "expected_file": "payroll/salary-bands.md",
     "expected_classification": "restricted"},
    {"question": "How do I install the VPN client?", "expected_file": "it/vpn-setup.md",
     "expected_classification": "internal"},
    {"question": "Which public holidays does the office observe?", "expected_file": "public/holiday-calendar.md",
     "expected_classification": "public"},
]


def demo_collection_id(store: Store) -> str | None:
    """The id of the demo collection, looked up by name (get_collection takes an id)."""
    row = next((c for c in store.list_collections(DEMO_TENANT) if c["name"] == DEMO_COLLECTION), None)
    return row["id"] if row else None


def seed_demo(store: Store, embedder: Embedder, settings: Settings) -> list[dict[str, Any]]:
    """Create the demo collection and ingest the demo documents. Re-running is safe: replays are no-ops."""
    collection_id = demo_collection_id(store)
    if collection_id is None:
        collection_id = store.create_collection(DEMO_TENANT, DEMO_COLLECTION, settings.embedding_dimensions)["id"]
    results = []
    for file_name, text in DOCUMENTS:
        doc, created = ingest_document(
            store, embedder, settings, tenant_id=DEMO_TENANT, actor_id="seed", collection_id=collection_id,
            file_name=file_name, data=text.encode("utf-8"), source_uri=f"seed://{file_name}",
        )
        results.append({"file_name": file_name, "document_id": doc["id"], "created": created})
    return results
