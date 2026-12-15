# Expense reimbursement policy v2

Policy v2 keeps every v1 rule and definition except where this document amends it. Amounts are in INR. Use the printed bill date for per-day totals. Claims are processed by submission timestamp, breaking ties by claim ID. Settled history and previously approved claims count toward daily caps. An exact duplicate of any previously recorded complete bill is rejected, regardless of its original claim outcome.

The employee register is the source of truth for grade. When the register has no entry for the employee, grade-dependent rules use the grade on the claim form. When neither is known, they apply the G1–G2 limits. A weekend is a bill date that falls on a Saturday or Sunday.

| Rule | Policy | Adverse outcome |
| --- | --- | --- |
| R1 | Each bill must show vendor, bill number, date and total. | Needs more info |
| R2 | Submit no later than 30 calendar days after the bill date. A submission before the bill date also violates this rule. | Reject |
| R3 | Bill date must fall within the travel dates, with one calendar day of grace on either side. | Needs more info |
| R4 | Bills above ₹1,000 must show a GSTIN in the standard 15-character format. | Needs more info |
| R5 | The printed total must reconcile with the sum of the printed subtotal and taxes within ₹1. An ambiguous or unverifiable total needs review. | Needs more info |
| R6 | Meals have a daily cap per employee across all their meal bills for the day: ₹800 for G1–G2, ₹1,000 for G3 and ₹1,500 for G4–G5. A total exactly at the cap is allowed. | Reject |
| R7 | Alcohol, tobacco and personal items are never reimbursable. | Reject |
| R8 | Cabs are reimbursable from 21:00 inclusive to 06:00 exclusive, or on airport trips. The cap is ₹3,000 per ride. For non-airport rides, a missing pickup time needs review. | Reject or needs more info |
| R9 | Hotels above the nightly cap require the claim's prior approval reference: ₹4,000 per night for G1–G2, ₹5,500 for G3 and ₹7,500 for G4–G5. A missing night count needs review. | Reject or needs more info |
| R10 | G1–G2 may use Sleeper or 3A, G3 may also use 2A, and G4–G5 may also use 1A. A missing grade or travel class needs review. | Reject or needs more info |
| R11 | Same normalized vendor, bill number, date and total is an exact duplicate. Same vendor and bill number with a different date or total needs review. | Reject or needs more info |
| R12 | Reimbursement covers meals, cabs, hotel stays and train travel. An unidentified category needs review. | Reject or needs more info |
| R13 | A bill dated on a weekend requires a manager note on the claim form. | Needs more info |
| R14 | The employee must exist in the employee register, and a grade stated on the claim form must match the registered grade. | Needs more info |

Reject takes precedence over needs more info, which takes precedence over approve. Ties go to the lowest rule number. A multi-bill claim takes the most severe finding. If the claim is approved, cite the category rule for the first supplied bill. Normalize vendor and bill numbers by removing non-alphanumeric ASCII characters and lowercasing. For R5 use line items in addition to subtotal and taxes if line items are enumerated.
