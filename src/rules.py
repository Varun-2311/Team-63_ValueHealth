"""Versioned reimbursement rules over extracted facts and database findings."""

import re
from dataclasses import dataclass, field
from datetime import time, timedelta
from decimal import Decimal

from src.models import ClaimInput, ExtractedBill, Finding

LATEST_POLICY_VERSION = 2
CATEGORY_RULE = {"meal": "R6", "cab": "R8", "hotel": "R9", "train": "R10"}
SEVERITY = {"approve": 0, "needs_more_info": 1, "reject": 2}
GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", re.ASCII)
TRAIN_CLASSES = {"SL": 0, "3A": 1, "2A": 2, "1A": 3}
TRAIN_ENTITLEMENT = {"G1": 1, "G2": 1, "G3": 2, "G4": 3, "G5": 3}


@dataclass(frozen=True)
class Policy:
    version: int = 1
    submission_days: int = 30
    travel_grace_days: int = 1
    gst_threshold: Decimal = Decimal("1000")
    total_tolerance: Decimal = Decimal("1")
    meal_limit: Decimal = Decimal("800")
    cab_limit: Decimal = Decimal("3000")
    cab_night_start: time = time(21, 0)
    cab_night_end: time = time(6, 0)
    hotel_nightly_limit: Decimal = Decimal("4000")
    # Policy v2: grade-based caps (None keeps the flat v1 cap), R13 weekend note, R14 register check.
    meal_limits: dict | None = None
    hotel_limits: dict | None = None
    weekend_note: bool = False
    register_check: bool = False

    def meal_cap(self, grade: str | None) -> Decimal:
        return self.meal_limits[grade or "G1"] if self.meal_limits else self.meal_limit

    def hotel_cap(self, grade: str | None) -> Decimal:
        return self.hotel_limits[grade or "G1"] if self.hotel_limits else self.hotel_nightly_limit

    def grade(self, claim: ClaimInput, context: "DatabaseFindings") -> str | None:
        """v1 trusts the form; v2 prefers the register and falls back to the form."""
        return (context.registered_grade or claim.grade) if self.register_check else claim.grade


def _by_grade(junior: str, g3: str, senior: str) -> dict:
    return {"G1": Decimal(junior), "G2": Decimal(junior), "G3": Decimal(g3), "G4": Decimal(senior),
            "G5": Decimal(senior)}


@dataclass
class DatabaseFindings:
    duplicates: dict[int, str] = field(default_factory=dict)
    meal_totals: dict = field(default_factory=dict)
    registered_grade: str | None = None  # None: employee not in the register


POLICIES = {
    1: Policy(),
    2: Policy(version=2, meal_limits=_by_grade("800", "1000", "1500"),
              hotel_limits=_by_grade("4000", "5500", "7500"), weekend_note=True, register_check=True),
}


def local_findings(claim: ClaimInput, bill: ExtractedBill, ordinal: int, policy: Policy,
                   grade: str | None = None) -> list[Finding]:
    findings = []
    grade = grade if policy.register_check else claim.grade

    def add(rule_id, decision, reason):
        findings.append(Finding(rule_id=rule_id, decision=decision, reason=reason, bill_ordinal=ordinal))

    required = {"vendor": bill.vendor, "bill number": bill.bill_number, "bill date": bill.bill_date}
    if not bill.ambiguous_total:
        required["total"] = bill.amount
    missing = [label for label, value in required.items() if value is None]
    if missing:
        add("R1", "needs_more_info", f"Missing {', '.join(missing)}.")
    if bill.bill_date:
        age = (claim.submitted_at.date() - bill.bill_date).days
        if age < 0 or age > policy.submission_days:
            add("R2", "reject", f"Submission is {age} days after the bill date, outside the allowed window.")
    start, end = claim.travel_start, claim.travel_end
    grace = timedelta(days=policy.travel_grace_days)
    if start is None or end is None or start > end:
        add("R3", "needs_more_info", "Travel dates are missing or out of order.")
    elif bill.bill_date and (start - bill.bill_date > grace or bill.bill_date - end > grace):
        add("R3", "needs_more_info", "Bill date is outside the travel window.")
    if bill.amount is not None and bill.amount > policy.gst_threshold:
        if not GSTIN.fullmatch(bill.gst_number or ""):
            add("R4", "needs_more_info", "A valid GSTIN is required for this amount.")
    if bill.ambiguous_total:
        add("R5", "needs_more_info", "The bill shows conflicting totals.")
    elif bill.amount is not None:
        subtotal = bill.subtotal
        if subtotal is None or abs(subtotal + sum(bill.taxes) - bill.amount) > policy.total_tolerance:
            add("R5", "needs_more_info", "Subtotal plus tax does not substantiate the printed total.")
        elif bill.line_amounts and abs(sum(bill.line_amounts) - subtotal) > policy.total_tolerance:
            add("R5", "needs_more_info", "Line items do not reconcile with the subtotal.")
    if bill.prohibited_item:
        add("R7", "reject", "The bill includes an ineligible item.")
    if bill.category == "cab":
        if bill.amount is not None and bill.amount > policy.cab_limit:
            add("R8", "reject", f"The ride exceeds the INR {policy.cab_limit:.2f} cap.")
        elif not bill.airport:
            if bill.pickup is None:
                add("R8", "needs_more_info", "Non-airport rides require a pickup time.")
            elif policy.cab_night_end <= bill.pickup < policy.cab_night_start:
                add("R8", "reject", "Non-airport pickup is outside the eligible window.")
    if bill.category == "hotel":
        if bill.nights is None:
            add("R9", "needs_more_info", "A night count is required.")
        elif bill.amount is not None and bill.amount > policy.hotel_cap(grade) * bill.nights:
            if not claim.prior_approval_ref:
                add("R9", "reject", f"Nightly cost exceeds INR {policy.hotel_cap(grade):.2f} without prior approval.")
    if bill.category == "train":
        if not grade or not bill.train_class:
            add("R10", "needs_more_info", "Employee grade and rail class are required.")
        elif TRAIN_CLASSES[bill.train_class] > TRAIN_ENTITLEMENT[grade]:
            add("R10", "reject", f"{bill.train_class} exceeds the entitlement for grade {grade}.")
    if bill.category == "other":
        add("R12", "reject", "This expense category is ineligible.")
    elif bill.category is None:
        add("R12", "needs_more_info", "The expense category could not be identified.")
    if policy.weekend_note and bill.bill_date and bill.bill_date.weekday() >= 5 and not claim.manager_note:
        add("R13", "needs_more_info", f"Bill dated {bill.bill_date:%A %d %b %Y} needs a manager note.")
    return findings


def decide(
    claim: ClaimInput, bills: list[ExtractedBill], context: DatabaseFindings, policy: Policy = POLICIES[1],
) -> tuple[Finding, list[Finding]]:
    findings = []
    grade = policy.grade(claim, context)
    if policy.register_check:
        if context.registered_grade is None:
            findings.append(Finding(rule_id="R14", decision="needs_more_info",
                                    reason=f"Employee {claim.employee_id} is not in the employee register."))
        elif claim.grade and claim.grade != context.registered_grade:
            findings.append(Finding(rule_id="R14", decision="needs_more_info",
                                    reason=f"Form grade {claim.grade} does not match registered grade "
                                           f"{context.registered_grade}."))
    meal_cap = policy.meal_cap(grade)
    for ordinal, bill in enumerate(bills, 1):
        findings.extend(local_findings(claim, bill, ordinal, policy, grade))
        if bill.category == "meal":
            total = context.meal_totals.get(bill.bill_date)
            if total is not None and total > meal_cap:
                findings.append(Finding(rule_id="R6", decision="reject", bill_ordinal=ordinal,
                                        reason=f"Daily meal total INR {total:.2f} exceeds INR {meal_cap:.2f}."))
        duplicate = context.duplicates.get(ordinal)
        if duplicate == "exact":
            findings.append(Finding(rule_id="R11", decision="reject", bill_ordinal=ordinal,
                                    reason="The same vendor, bill number, date and amount are already recorded."))
        elif duplicate == "near":
            findings.append(Finding(rule_id="R11", decision="needs_more_info", bill_ordinal=ordinal,
                                    reason="A bill with the same vendor and number has a different date or amount."))
    if findings:
        findings.sort(key=lambda item: (-SEVERITY[item.decision], int(item.rule_id[1:]), item.bill_ordinal or 0))
    else:
        findings.append(Finding(rule_id=CATEGORY_RULE[bills[0].category], decision="approve", bill_ordinal=1,
                                reason="The supplied bills meet the applicable reimbursement rules."))
    return findings[0], findings
