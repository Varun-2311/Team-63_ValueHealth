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
TOTAL_LABEL = (r"grand total|total amount|total payable|total due|amount due|amount payable|net payable|"
               r"bill amount|bill total|final amount|amount paid|amount received|total")
# Common receipt vocabulary for each field, independent of any one layout. Longer phrases first.
VENDOR_LABEL = r"vendor|merchant|supplier|outlet|store|shop|restaurant|sold by|billed by|seller"
NUMBER_LABEL = (r"bill no\.?|bill number|bill #|invoice no\.?|invoice number|invoice #|inv\.? (?:no|ref)\.?|"
                r"receipt (?:id|no\.?|number|#)|order (?:id|no\.?|number|#)|txn (?:id|no\.?)|transaction id|"
                r"ref(?:erence)? no\.?")
DATE_LABEL = r"bill date|invoice date|order date|txn date|service date|dated|date|issued"
GST_LABEL = r"gstin/uin|gstin|gst number|gst no\.?|gst regn\.? no\.?|gst reg(?:istration)? no\.?|tax id"
SUBTOTAL_LABEL = r"subtotal|sub total|taxable value|amount before tax|net amount|net"
CATEGORY_LABEL = r"category|expense type|expense head|service|type"
DATE_TOKEN = (r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)? [A-Za-z]{3,9} \d{4}|"
              r"\d{1,2}-[A-Za-z]{3,9}-\d{4}")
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
    return re.findall(rf"^[ \t]*(?:{labels})(?:[ \t]*[:#][ \t]*|[ \t]+[-\u2013][ \t]+|[ \t]{{2,}}|(?<=\.)[ \t]+|[ \t]+(?=\d))"
                      rf"([^\r\n]+)", text, re.I | re.M)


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
                   "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y")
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


FIELD_WORDS = re.compile(r"^\s*(?:sub\s*total|total|grand|net|tax|gst|[csi]gst|amount|bill|service|final|round)", re.I)


def item_rows(text: str) -> list[str]:
    """Unlabelled item rows ('Name x1  120.00', 'Name .... Rs 120.00', 'Name | 120.00'), for the prohibited-item check."""
    row = re.compile(r"^\s*([A-Za-z][^:\n|]*?)\s*(?:\||\.{3,}|\s{2,}|\s+x\d+\s+)\s*(?:₹|Rs\.?|INR)?\s*\d[\d,]*\.\d{2}\s*$")
    return [match[1] for line in text.splitlines() if (match := row.match(line)) and not FIELD_WORDS.match(line)]


def regex_extract(text: str) -> ExtractedBill:
    header = text.lstrip().splitlines()[0].strip() if text.strip() else ""
    vendor = first(text, VENDOR_LABEL)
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
    if not number:
        number = re.match(r"([A-Z0-9][A-Z0-9/-]{0,99})\b", first(text, NUMBER_LABEL) or "", re.I)
    bill_dates = dates(first(text, DATE_LABEL) or "")
    if not bill_dates:
        inline = re.search(rf"\b(?:date|issued)\s*:\s*({DATE_TOKEN})", text, re.I)
        bill_dates = dates(inline[1]) if inline else []
    category = first(text, CATEGORY_LABEL, 30)
    category = category.casefold() if category else None
    if category not in CATEGORIES:
        category = next((name for name, pattern in CATEGORIES.items()
                         if re.search(rf"\b(?:{pattern})\b", vendor or "", re.I)), None)
    totals = [money(value) for value in values(text, TOTAL_LABEL)]
    gst = first(text, GST_LABEL, 40)
    taxes = [amount for value in values(text, r"tax|taxes|gst|[csi]gst(?:\s+[\d.]+%)?")
             if (amount := money(value)) is not None]
    items = values(text, "item")
    line_amounts = []
    for item in items:
        amount_match = ITEM_AMOUNT.search(item.strip())
        if amount_match and (amount := money(amount_match[1])) is not None:
            line_amounts.append(amount)
    nights = first(text, r"no\. of nights|room nights|nights")
    nights = int(nights) if nights and nights.isascii() and nights.isdigit() and len(nights) <= 3 else None
    train_class = (first(text, r"travel class|class|coach", 20) or "").upper()
    train_class = "SL" if train_class == "SLEEPER" else train_class
    route = first(text, "route|destination|journey|trip") or ""
    total = totals[0] if len(set(totals)) == 1 else None
    return ExtractedBill(
        vendor=vendor, bill_number=number[1] if number else None,
        bill_date=bill_dates[0] if len(set(bill_dates)) == 1 else None,
        amount=total, category=category, gst_number=gst.upper() if gst else None,
        subtotal=money(first(text, SUBTOTAL_LABEL)), taxes=taxes,
        line_amounts=line_amounts if len(line_amounts) == len(items) else [],
        pickup=parse_time(first(text, r"pickup time|pick-up|pick up|pickup|ride time")),
        airport=bool(re.search(r"\bairport\b", route, re.I)),
        nights=nights if nights and nights <= 365 else None,
        train_class=train_class if train_class in {"SL", "3A", "2A", "1A"} else None,
        prohibited_item=any(re.search(r"\b(?:beer|wine|whisky|whiskey|vodka|alcohol|tobacco|cigarettes?|personal item)\b",
                                      item, re.I) for item in items + item_rows(text)),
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
    apply_model_judgements(bill, candidate, text)
    return bill


def quoted(quote, text: str) -> bool:
    """A model claim counts only when its quote is a non-trivial verbatim substring of the bill."""
    return isinstance(quote, str) and 3 <= len(quote.strip()) <= 500 and quote.strip() in text


def apply_model_judgements(bill: ExtractedBill, candidate: dict, text: str) -> None:
    """Fields regex cannot read, each accepted only with verbatim evidence. The rules engine still decides."""
    category = candidate.get("category")
    # Only a reimbursable category may be filled. A model's "other" is a guess, not a printed fact,
    # so the bill stays unidentified and goes to review (R12 needs_more_info) instead of a rejection.
    if bill.category is None and category in CATEGORIES and category != "other" and quoted(candidate.get("category_quote"), text):
        bill.category = category
        bill.flags.append("llm_fill_category")

    item = candidate.get("prohibited_item")
    # Item rows only: labelled lines, "name | amount" rows and "name ..... amount" rows.
    # Whole lines, so a quote may include the "Item:" label or stop at the item name.
    item_lines = [line for line in text.splitlines()
                  if re.match(r"\s*(?:item|description|particulars)\b", line, re.IGNORECASE)
                  or re.search(r"\|\s*\d|\.{3,}\s*(?:₹|Rs\.?)?\s*\d", line)]
    if not bill.prohibited_item and quoted(item, text) and any(item.strip() in line for line in item_lines):
        bill.prohibited_item = True
        bill.flags.append("llm_prohibited_item")

    words = candidate.get("total_in_words")
    if (isinstance(words, (int, float)) and not isinstance(words, bool) and bill.amount is not None
            and quoted(candidate.get("total_in_words_quote"), text)
            and re.search(r"[A-Za-z]{3,}", candidate["total_in_words_quote"])):
        # Words state whole rupees; a gap above Rs 1 means the printed total cannot be verified (R5).
        if abs(Decimal(str(words)) - bill.amount) > 1:
            bill.ambiguous_total = True
            bill.flags.append("llm_words_total_mismatch")
