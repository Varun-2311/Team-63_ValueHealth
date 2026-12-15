"""Independent labels from the facts used to design each synthetic scenario."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    name: str
    category: str
    decision: str
    rule: str
    amount: int = 500


SCENARIOS = (
    Scenario("clean_meal", "meal", "approve", "R6"),
    Scenario("missing_number", "meal", "needs_more_info", "R1"),
    Scenario("stale", "meal", "reject", "R2"),
    Scenario("outside_travel", "meal", "needs_more_info", "R3"),
    Scenario("missing_gst", "hotel", "needs_more_info", "R4", 1500),
    Scenario("unclear_total", "meal", "needs_more_info", "R5"),
    Scenario("meal_boundary", "meal", "approve", "R6", 800),
    Scenario("multiple_meals", "meal", "reject", "R6", 401),
    Scenario("history_cap", "meal", "reject", "R6", 401),
    Scenario("unreimbursable_item", "meal", "reject", "R7"),
    Scenario("early_cab", "cab", "reject", "R8"),
    Scenario("airport_cab", "cab", "approve", "R8"),
    Scenario("hotel_over_cap", "hotel", "reject", "R9", 4001),
    Scenario("train_class", "train", "reject", "R10"),
    Scenario("history_duplicate", "meal", "reject", "R11"),
    Scenario("unsupported", "other", "reject", "R12"),
)
