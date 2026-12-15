"""Rank policy clauses from extracted facts, independently of the final decision."""
import json
import re
from decimal import Decimal


def search_terms(claim, bills, context):
    terms = set()
    for bill in bills:
        if bill.category:
            terms.add(bill.category)
        if not all((bill.vendor, bill.bill_number, bill.bill_date)) or bill.amount is None:
            terms.update(["vendor", "number", "total"])
        if bill.bill_date:
            terms.update(["submit", "calendar"] if (claim.submitted_at.date() - bill.bill_date).days > 30 else [])
            if not claim.travel_start or not claim.travel_end or not (
                claim.travel_start <= bill.bill_date <= claim.travel_end
            ):
                terms.update(["travel", "grace"])
        if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", bill.gst_number or ""):
            terms.add("GSTIN")
        if bill.ambiguous_total or bill.subtotal is None or (
            bill.amount is not None and abs(bill.subtotal + sum(bill.taxes) - bill.amount) > Decimal("1")
        ):
            terms.update(["subtotal", "reconcile", "taxes"])
        if bill.prohibited_item:
            terms.update(["alcohol", "tobacco", "personal"])
        if bill.category in (None, "other"):
            terms.update(["category", "covers"])
        if bill.airport:
            terms.add("airport")
    if context.duplicates:
        terms.update(["same", "normalized", "different", "duplicate"])
    return sorted(terms)


def retrieve(db, version, terms):
    if not terms:
        return []
    return db.execute("""
        WITH query AS (SELECT to_tsquery('english', %s) AS q),
        documents AS (
            SELECT rule_id, body, to_tsvector('english', body) AS document
            FROM policy_rule WHERE version = %s
        )
        SELECT rule_id, body, ts_rank(document, q) AS score
        FROM documents CROSS JOIN query WHERE document @@ q
        ORDER BY score DESC, rule_id LIMIT 3
    """, (" | ".join(terms), version)).fetchall()


def explain(primary, retrieved):
    """Constrained generation uses only the matching retrieved clause and verified reason."""
    for hit in retrieved:
        if hit["rule_id"] == primary.rule_id:
            return f'{primary.reason} Policy {primary.rule_id} — {hit["body"]}'
    return primary.reason


def grounded_answer(result, provider):
    """Use retrieved evidence after commit, outside the decision transaction."""
    fallback = {"source": "local", "explanation": result.explanation or result.reason}
    matching = next((hit for hit in result.retrieved_rules if hit.rule_id == result.rule_id), None)
    if not matching or not hasattr(provider, "complete"):
        return fallback
    prompt = (
        "Explain a fixed reimbursement decision using only the supplied evidence. "
        "Return JSON with rule_id and quote. Select the most relevant complete sentence "
        "verbatim from the matching policy clause. Never change the decision."
    )
    context = {"decision": result.decision, "reason": result.reason, "rule_id": result.rule_id,
               "rules": [hit.model_dump() for hit in result.retrieved_rules]}
    response = provider.complete(prompt, json.dumps(context))
    if not response or response.get("rule_id") != result.rule_id:
        return fallback
    quote = response.get("quote")
    if not isinstance(quote, str) or quote not in re.split(r"(?<=\.)\s+", matching.body):
        return fallback
    return {"source": "model", "explanation": f"{result.reason} Policy {result.rule_id} — {quote}"}
