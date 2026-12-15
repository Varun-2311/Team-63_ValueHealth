"""Policy v2 scenarios (R13 weekend note, R14 register grade, grade-based R6/R9 caps).

Labelled from data/policy_v2.md before any v2 engine code exists.
"""

from data.scenarios_hard import HardScenario as Scenario

V2_SCENARIOS = (
    Scenario("weekend_with_note", "approve", "first", ("weekend",)),
    Scenario("weekend_without_note", "needs_more_info", "R13", ("weekend",)),
    Scenario("weekday_without_note", "approve", "first", ()),
    Scenario("form_grade_mismatch", "needs_more_info", "R14", ("register",)),
    Scenario("unregistered_employee", "needs_more_info", "R14", ("register",)),
    Scenario("senior_meals_within_grade_cap", "approve", "R6", ("grade_cap", "multi_bill")),
    Scenario("g3_meal_over_grade_cap", "reject", "R6", ("grade_cap",)),
    Scenario("junior_meal_over_cap", "reject", "R6", ("grade_cap",)),
    Scenario("senior_hotel_within_grade_cap", "approve", "R9", ("grade_cap",)),
    Scenario("g3_hotel_over_grade_cap", "reject", "R9", ("grade_cap",)),
    Scenario("form_grade_missing_register_used", "approve", "R10", ("register",)),
    Scenario("weekend_and_grade_mismatch", "needs_more_info", "R13", ("weekend", "register", "precedence")),
    Scenario("g3_meal_at_cap", "approve", "R6", ("grade_cap", "boundary")),
    Scenario("weekend_reject_outranks_note", "reject", "R8", ("weekend", "precedence")),
)
