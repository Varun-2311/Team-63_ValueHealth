from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Category = Literal["meal", "cab", "hotel", "train", "other"]
Outcome = Literal["approve", "reject", "needs_more_info"]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2,
                                allow_inf_nan=False)]
Identifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BillInput(InputModel):
    text: str | None = Field(default=None, min_length=1, max_length=500_000)
    pdf_base64: str | None = Field(default=None, min_length=1, max_length=6_990_508)

    @model_validator(mode="after")
    def require_one_bill_source(self):
        if (self.text is None) == (self.pdf_base64 is None):
            raise ValueError("Provide exactly one of text or pdf_base64.")
        return self


class ClaimInput(InputModel):
    claim_id: Identifier
    employee_id: Identifier
    grade: Literal["G1", "G2", "G3", "G4", "G5"] | None = None
    trip_purpose: str | None = Field(default=None, max_length=500)
    travel_start: date | None = None
    travel_end: date | None = None
    submitted_at: AwareDatetime
    prior_approval_ref: str | None = Field(default=None, max_length=100)
    manager_note: str | None = Field(default=None, max_length=1000)
    bills: list[BillInput] = Field(min_length=1, max_length=10)


class ExtractedBill(InputModel):
    vendor: str | None = Field(default=None, max_length=300)
    bill_number: str | None = Field(default=None, max_length=100)
    bill_date: date | None = None
    amount: Money | None = None
    category: Category | None = None
    gst_number: str | None = Field(default=None, max_length=40)
    subtotal: Money | None = None
    taxes: list[Money] = Field(default_factory=list)
    line_amounts: list[Money] = Field(default_factory=list)
    pickup: time | None = None
    airport: bool = False
    nights: int | None = Field(default=None, ge=1, le=365)
    train_class: Literal["SL", "3A", "2A", "1A"] | None = None
    prohibited_item: bool = False
    ambiguous_total: bool = False
    evidence: str | None = Field(default=None, max_length=500)
    flags: list[str] = Field(default_factory=list)
    degraded: bool = False


class Finding(BaseModel):
    rule_id: str
    decision: Outcome
    reason: str
    bill_ordinal: int | None = None


class PolicyHit(BaseModel):
    rule_id: str
    body: str
    score: float


class Decision(BaseModel):
    retrieved_rules: list[PolicyHit] = Field(default_factory=list)
    explanation: str | None = None
    claim_id: str
    decision: Outcome
    rule_id: str
    reason: str
    policy_version: int
    model_version: str
    decided_at: datetime | None = None
    findings: list[Finding] = Field(default_factory=list)
    policy_text: str
