"""Generate policy v2 claims and the employee register.

Labels come from data/scenarios_v2.py under data/policy_v2.md, never from the checker.
Defaults keep untargeted facts clean: weekday bill dates, a registered grade equal to the
form grade, valid GSTINs, night pickups and totals under the grade's caps.
"""

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from data.scenarios_v2 import V2_SCENARIOS
from scripts.generate_hard import (CATEGORY_RULE, CENT, ENTITLED_CLASSES, FARE_RANGE, PDF_SHARE, SEEN_LAYOUTS, Draw,
                                   pdf_base64, render)

V2_SEED = 63
VARIANTS = 5
TEST_VARIANTS = 2
GRADES = ("G1", "G2", "G3", "G4", "G5")
REGISTER_FIELDS = ("employee_id", "grade", "manager_id")


def pick_day(rng: random.Random, weekend: bool) -> date:
    days = [date(2026, 12, 1) + timedelta(days=offset) for offset in range(18)]
    return rng.choice([day for day in days if (day.weekday() >= 5) == weekend])


def build(scenario, claim_id: str, seed: int):
    """Return (claim, decision, rule, registered grade or None if unregistered)."""
    d = Draw(seed, f"v2:{claim_id}")
    r = d.rng
    name = scenario.name
    weekend = name.startswith("weekend") and name != "weekday_without_note"
    day = pick_day(r, weekend)
    start, end = day - timedelta(days=r.randint(0, 1)), day + timedelta(days=r.randint(0, 1))
    if not weekend:  # keep every bill of a weekday scenario on a weekday
        start = end = day
    registered = r.choice(GRADES)
    form_grade = registered
    note = None
    approval = None

    def clean_bill(category):
        if category == "meal":
            return d.meal(day, d.money(180, 760))
        if category == "cab":
            return d.cab(day, d.money(240, 1800))
        return d.hotel(day, d.money(1800, 3900), r.randint(1, 2))

    if name in ("weekend_with_note", "weekend_without_note", "weekday_without_note"):
        bills = [clean_bill(r.choice(("meal", "cab", "hotel")))]
        if name == "weekend_with_note":
            note = r.choice(("Client workshop ran through Saturday; approved by R. Iyer.",
                             "Weekend site visit agreed with manager in advance.",
                             "Sunday travel required for Monday 9am audit start."))
    elif name in ("form_grade_mismatch", "weekend_and_grade_mismatch"):
        registered = r.choice(("G1", "G2"))
        form_grade = r.choice(("G4", "G5"))
        bills = [d.meal(day, d.money(180, 760))]
    elif name == "unregistered_employee":
        registered = None
        form_grade = r.choice(GRADES)
        bills = [d.meal(day, d.money(180, 760))]
    elif name == "senior_meals_within_grade_cap":
        registered = form_grade = r.choice(("G4", "G5"))
        total = d.money(900, 1500)
        first = (total * Decimal(r.uniform(0.4, 0.6))).quantize(CENT)
        vendors = r.sample(("Saffron Leaf", "Canopy Table", "Blue Lotus Cafe", "Tamarind Court"), 2)
        bills = [d.meal(day, first, vendors[0]), d.meal(day, total - first, vendors[1])]
    elif name == "g3_meal_over_grade_cap":
        registered = form_grade = "G3"
        bills = [d.meal(day, d.money(1000.01, 1300))]
    elif name == "junior_meal_over_cap":
        registered = form_grade = r.choice(("G1", "G2"))
        bills = [d.meal(day, d.money(800.01, 990))]
    elif name == "g3_meal_at_cap":
        registered = form_grade = "G3"
        bills = [d.meal(day, Decimal("1000.00"))]
    elif name == "senior_hotel_within_grade_cap":
        registered = form_grade = r.choice(("G4", "G5"))
        bills = [d.hotel(day, d.money(4200, 7500), r.randint(1, 2))]
    elif name == "g3_hotel_over_grade_cap":
        registered = form_grade = "G3"
        bills = [d.hotel(day, d.money(5500.01, 7000), r.randint(1, 2))]
    elif name == "form_grade_missing_register_used":
        registered = r.choice(("G3", "G4", "G5"))
        form_grade = None
        bill = d.train(day, registered)
        top = ENTITLED_CLASSES[registered][-1]  # a class only the registered grade unlocks
        bill.train_class = top
        bill.total = d.money(*FARE_RANGE[top])
        bill.items = [("Ticket fare", bill.subtotal)]  # recompute: the fare changed
        bills = [bill]
    elif name == "weekend_reject_outranks_note":
        bills = [d.cab(day, d.money(240, 1800), pickup=r.choice(("19:10", "7:30 PM", "15:45")))]
    else:
        raise ValueError(f"No builder for scenario {name}")

    rule = CATEGORY_RULE[bills[0].category] if scenario.rule == "first" else scenario.rule
    submitted = end + timedelta(days=r.randint(1, 7))
    claim = {
        "claim_id": claim_id, "employee_id": f"E-{claim_id}", "grade": form_grade,
        "trip_purpose": r.choice(("Client workshop", "Site audit", "Vendor review", "Quarterly review")),
        "travel_start": start.isoformat(), "travel_end": end.isoformat(),
        "submitted_at": f"{submitted}T{r.randint(9, 19):02d}:{r.choice(('05', '20', '35', '50'))}:00+05:30",
        "prior_approval_ref": approval, "manager_note": note, "bills": bills,
    }
    return claim, scenario.decision, rule, registered


def make_v2_split(seed: int = V2_SEED) -> dict:
    rng = random.Random(seed)
    splits = {"dev": [], "test": []}
    for index, _ in enumerate(V2_SCENARIOS, start=1):
        test_variants = set(rng.sample(range(1, VARIANTS + 1), TEST_VARIANTS))
        for variant in range(1, VARIANTS + 1):
            splits["test" if variant in test_variants else "dev"].append(f"V{index:02d}-{variant:02d}")
    return {"seed": seed, **splits}


def v2_dataset(split: dict, seed: int = V2_SEED) -> tuple[dict, dict, dict]:
    """Claims and labels per split, plus {employee_id: registered grade} (unregistered omitted).

    v2 uses seen layouts only, so results isolate the new rules from extraction of unseen formats.
    """
    Draw.serial = 70000
    claims, labels, register = {"dev": [], "test": []}, {"dev": [], "test": []}, {}
    for name in ("dev", "test"):
        for claim_id in split[name]:
            scenario = V2_SCENARIOS[int(claim_id[1:3]) - 1]
            claim, decision, rule, registered = build(scenario, claim_id, seed)
            if registered:
                register[claim["employee_id"]] = registered
            layout_rng = random.Random(f"{seed}:v2-layout:{claim_id}")
            layout = layout_rng.choice(SEEN_LAYOUTS)
            as_pdf = layout_rng.random() < PDF_SHARE
            texts = [render(bill, layout) for bill in claim["bills"]]
            claim["bills"] = [{"pdf_base64": pdf_base64(text)} if as_pdf else {"text": text} for text in texts]
            claims[name].append(claim)
            tags = ";".join(scenario.tags + (("pdf",) if as_pdf else ()))
            labels[name].append((claim_id, decision, rule, scenario.name, "seen", tags))
    return claims, labels, register


def register_rows(seed: int, claim_grades: dict, history_employees: int = 500) -> list[tuple]:
    """Employee register: every claimant with a known grade, plus the history employees."""
    rng = random.Random(f"{seed}:register")
    rows = {employee: grade for employee, grade in claim_grades.items() if grade}
    rows["example-employee"] = "G2"  # the documented sample in examples/meal-claim.json
    for number in range(1, history_employees + 1):
        rows.setdefault(f"H-{number:04}", rng.choice(GRADES))
    return [(employee, grade, f"M-{rng.randint(1, 40):03}") for employee, grade in sorted(rows.items())]


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/split_v2.json"))
    args = parser.parse_args()
    args.output.write_text(json.dumps(make_v2_split(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
