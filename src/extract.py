import base64
import binascii
import io
import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Protocol

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from src.classifier import MODEL as CLASSIFIER_MODEL
from src.classifier import classify
from src.models import BillInput, ExtractedBill

# Recorded as model_version when no LLM provider is configured.
EXTRACTOR_VERSION = f"regex-v1+{CLASSIFIER_MODEL}"
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 25
AMOUNT = re.compile(r"(?:(?:INR|₹|Rs\.?)\s*)?([0-9][0-9,]{0,14}(?:\.[0-9]{1,2})?)", re.I)
ITEM_AMOUNT = re.compile(r"(?:\s{2,}|\s+[x×]\s+|\s+-\s+)(\d[\d,]*\.\d{2})$")
TOTAL_LABEL = r"grand total|total due|amount due|bill total|total"
DATE_TOKEN = r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)? [A-Za-z]{3,9} \d{4}"
CATEGORIES = {
    "meal": "meal|restaurant|kitchen|cafe|café|thali",
    "cab": "cab|taxi|ride",
    "hotel": "hotel|lodging|guesthouse",
    "train": "train|rail|railway",
    "other": "other",
}
MODEL_TEXT_LIMITS = {"vendor": 300, "bill_number": 100, "gst_number": 40}


class BillReadError(ValueError):
    pass


class ExtractionProvider(Protocol):
    @property
    def model_version(self) -> str: ...

    def fields(self, text: str) -> dict | None: ...


def bill_text(source: BillInput) -> str:
    if source.text is not None:
        return source.text
    try:
        contents = base64.b64decode(source.pdf_base64, validate=True)
        if len(contents) > MAX_PDF_BYTES or not contents.startswith(b"%PDF-"):
            raise BillReadError("Expected a PDF of at most 5 MiB.")
        reader = PdfReader(io.BytesIO(contents))
        if reader.is_encrypted or len(reader.pages) > MAX_PDF_PAGES:
            raise BillReadError("Expected an unencrypted PDF with at most 25 pages.")
        pages = []
        length = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            length += len(page_text)
            if length > 500_000:
                raise BillReadError("Extracted PDF text exceeds the supported limit.")
            pages.append(page_text)
    except (PyPdfError, binascii.Error, RecursionError, UnicodeError) as exc:
        raise BillReadError("Invalid PDF or base64 payload.") from exc
    return "\n".join(pages)


def values(text: str, labels: str) -> list[str]:
    # The explicit separator keeps natural-language instructions out of labelled fields.
    return re.findall(rf"^[ \t]*(?:{labels})[ \t]*(?:[:#][ \t]*|[ \t]{{2,}})([^\r\n]+)", text, re.I | re.M)


def first(text: str, labels: str, maximum: int = 300) -> str | None:
    return next((value.strip() for value in values(text, labels) if 0 < len(value.strip()) <= maximum), None)


def money(value: str | None) -> Decimal | None:
    match = AMOUNT.fullmatch(value.strip()) if value else None
    if not match:
        return None
    amount = Decimal(match[1].replace(",", ""))
    return amount.quantize(Decimal("0.01")) if amount < 10_000_000_000 else None


def dates(value: str) -> list[date]:
    parsed = []
    for match in re.finditer(DATE_TOKEN, value, re.I):
        token = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", match[0]).replace(".", "/")
        formats = ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y",
                   "%d %b %Y", "%d %B %Y")
        for fmt in formats:
            try:
                parsed.append(datetime.strptime(token, fmt).date())
                break
            except ValueError:
                continue
    return parsed


def parse_time(value: str | None) -> time | None:
    if value:
        for fmt in ("%H:%M", "%I:%M %p"):
            try:
                return datetime.strptime(value.strip(), fmt).time()
            except ValueError:
                continue
    return None


def regex_extract(text: str) -> ExtractedBill:
    header = text.lstrip().splitlines()[0].strip() if text.strip() else ""
    vendor = first(text, "vendor|merchant|supplier")
    header_is_field = bool(values(
        header,
        rf"bill no\.?|invoice|receipt id|date|issued|service date|category|expense type|service|"
        rf"gstin|gst number|tax id|subtotal|net amount|net|tax|taxes|gst|[cs]gst|{TOTAL_LABEL}|"
        rf"item|pickup|ride time|route|destination|nights|class",
    ))
    if not vendor and not header_is_field and 2 <= len(header) <= 80 and re.fullmatch(r"[\w .&'-]+", header):
        vendor = header
    number = re.search(r"\b(?:bill no\.?|invoice\s*#(?=\s|:)|receipt id)\s*:?\s*([A-Z0-9][A-Z0-9/-]{0,99})\b",
                       text, re.I)
    bill_dates = dates(first(text, "date|issued|service date") or "")
    if not bill_dates:
        inline = re.search(rf"\b(?:date|issued)\s*:\s*({DATE_TOKEN})", text, re.I)
        bill_dates = dates(inline[1]) if inline else []
    category = first(text, "category|expense type|service", 30)
    category = category.casefold() if category else None
    if category not in CATEGORIES:
        category = next((name for name, pattern in CATEGORIES.items()
                         if re.search(rf"\b(?:{pattern})\b", vendor or "", re.I)), None)
    totals = [money(value) for value in values(text, TOTAL_LABEL)]
    gst = first(text, "gstin|gst number|tax id", 40)
    taxes = [amount for value in values(text, r"tax|taxes|gst|[cs]gst(?:\s+[\d.]+%)?")
             if (amount := money(value)) is not None]
    items = values(text, "item")
    line_amounts = []
    for item in items:
        amount_match = ITEM_AMOUNT.search(item.strip())
        if amount_match and (amount := money(amount_match[1])) is not None:
            line_amounts.append(amount)
    nights = first(text, "nights")
    nights = int(nights) if nights and nights.isascii() and nights.isdigit() and len(nights) <= 3 else None
    train_class = (first(text, "class", 20) or "").upper()
    train_class = "SL" if train_class == "SLEEPER" else train_class
    route = first(text, "route|destination") or ""
    total = totals[0] if len(set(totals)) == 1 else None
    return ExtractedBill(
        vendor=vendor, bill_number=number[1] if number else None,
        bill_date=bill_dates[0] if len(set(bill_dates)) == 1 else None,
        amount=total, category=category, gst_number=gst.upper() if gst else None,
        subtotal=money(first(text, "subtotal|net amount|net")), taxes=taxes,
        line_amounts=line_amounts if len(line_amounts) == len(items) else [],
        pickup=parse_time(first(text, "pickup|ride time")),
        airport=bool(re.search(r"\bairport\b", route, re.I)),
        nights=nights if nights and nights <= 365 else None,
        train_class=train_class if train_class in {"SL", "3A", "2A", "1A"} else None,
        prohibited_item=any(re.search(r"\b(?:beer|wine|whisky|whiskey|vodka|alcohol|tobacco|cigarettes?|personal item)\b",
                                      item, re.I) for item in items),
        ambiguous_total=len(set(totals)) > 1,
        evidence=next((line[:500] for line in text.splitlines() if values(line, TOTAL_LABEL)), None),
    )


def extract_bill(source: BillInput, provider: ExtractionProvider | None = None) -> ExtractedBill:
    text = bill_text(source)
    bill = regex_extract(text)
    if bill.category is None and not values(text, "category|expense type|service"):
        descriptions = values(text, "item|description|particulars|route")
        bill.category = classify(" ".join([bill.vendor or "", *descriptions]))
        if bill.category:
            bill.flags.append("category_from_nb")
    if provider is None or not text.strip():
        return bill
    candidate = provider.fields(text)
    if candidate is None:
        bill.degraded = True
        bill.flags.append("llm_unavailable")
        return bill

    # Limit model-supplied fields to literal evidence. Unconfirmed values never enter the rule engine.
    for field, maximum in MODEL_TEXT_LIMITS.items():
        value = candidate.get(field)
        evidence = candidate.get("evidence")
        if not isinstance(value, str) or not isinstance(evidence, str):
            continue
        value = value.strip()
        current = getattr(bill, field)
        if current and current.casefold() != value.casefold():
            bill.flags.append(f"llm_disagreed_{field}")
        elif not current and 0 < len(value) <= maximum and 0 < len(evidence) <= 500:
            if evidence in text and re.search(rf"(?<!\w){re.escape(value)}(?!\w)", evidence, re.I):
                setattr(bill, field, value.upper() if field == "gst_number" else value)
                bill.flags.append(f"llm_fill_{field}")
    return bill
