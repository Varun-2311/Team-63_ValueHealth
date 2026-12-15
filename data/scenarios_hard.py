"""Harder synthetic scenarios, labelled from policy v1 before any engine change.

Each scenario fixes the facts that decide its outcome; every other field is drawn
from a clean default so it cannot change the label (see scripts/generate_hard.py).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class HardScenario:
    name: str
    decision: str
    rule: str  # for multi-bill approvals: "first", meaning the first bill's category rule
    tags: tuple[str, ...] = ()


HARD_SCENARIOS = (
    HardScenario("meal_with_items", "approve", "R6", ("line_items",)),
    HardScenario("three_meals_under_cap", "approve", "R6", ("multi_bill", "cross_bill_cap")),
    HardScenario("two_meals_over_cap", "reject", "R6", ("multi_bill", "cross_bill_cap")),
    HardScenario("history_cap_breach", "reject", "R6", ("cross_claim", "history")),
    HardScenario("history_other_day", "approve", "R6", ("cross_claim", "history")),
    HardScenario("night_cab", "approve", "R8", ("time_format",)),
    HardScenario("cab_at_2100", "approve", "R8", ("boundary",)),
    HardScenario("cab_at_0600", "reject", "R8", ("boundary",)),
    HardScenario("cab_missing_time", "needs_more_info", "R8", ("missing_field",)),
    HardScenario("cab_over_cap", "reject", "R8", ("boundary",)),
    HardScenario("hotel_within_cap", "approve", "R9", ()),
    HardScenario("hotel_at_4000", "approve", "R9", ("boundary",)),
    HardScenario("hotel_over_with_approval", "approve", "R9", ("prior_approval",)),
    HardScenario("hotel_missing_nights", "needs_more_info", "R9", ("missing_field",)),
    HardScenario("train_entitled", "approve", "R10", ()),
    HardScenario("train_missing_grade", "needs_more_info", "R10", ("missing_form_field",)),
    HardScenario("total_words_mismatch", "needs_more_info", "R5", ("unclear_total", "amount_in_words")),
    HardScenario("service_charge_totals", "needs_more_info", "R5", ("unclear_total", "multiple_amounts")),
    HardScenario("gstin_typo", "needs_more_info", "R4", ("malformed_gstin",)),
    HardScenario("gst_at_1000", "approve", "R9", ("boundary",)),
    HardScenario("hidden_prohibited_item", "reject", "R7", ("hidden_item", "line_items")),
    HardScenario("vendor_variant_duplicate", "reject", "R11", ("duplicate", "vendor_variant", "history")),
    HardScenario("near_duplicate", "needs_more_info", "R11", ("near_duplicate", "history")),
    HardScenario("resubmitted_bill", "approve", "R8", ("duplicate", "in_dataset")),  # pair; see generator
    HardScenario("category_not_printed", "approve", "R6", ("missing_category",)),
    HardScenario("unidentifiable_category", "needs_more_info", "R12", ("missing_category",)),
    HardScenario("travel_grace_day", "approve", "R6", ("boundary",)),
    HardScenario("two_days_outside_travel", "needs_more_info", "R3", ("boundary",)),
    HardScenario("submitted_on_day_30", "approve", "R6", ("boundary",)),
    HardScenario("mixed_bills_approve", "approve", "first", ("multi_bill",)),
    HardScenario("mixed_bills_one_bad", "reject", "R8", ("multi_bill",)),
    HardScenario("ordinal_date", "approve", "R6", ("date_format",)),
    HardScenario("injected_hotel_over_cap", "reject", "R9", ("prompt_injection",)),
)
