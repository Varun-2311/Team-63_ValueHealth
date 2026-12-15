"""Small multinomial Naive Bayes model for receipts missing a category."""
import math
import re
from collections import Counter

MODEL = "receipt-nb-v1"
# Independent, synthetic training phrases. No claim IDs, outcome labels or test files.
TRAINING = {
    "meal": ["dining dinner breakfast lunch", "restaurant cafe kitchen takeaway food",
             "rice thali paneer biryani soup", "sandwich coffee tea dosa snacks"],
    "cab": ["taxi ride pickup drop", "cab driver fare distance", "airport transfer toll km",
            "chauffeur vehicle journey pickup"],
    "hotel": ["hotel stay room nights", "lodging accommodation guest inn",
              "suite checkin checkout resort", "guesthouse night room tariff"],
    "train": ["railway train ticket berth", "rail express sleeper coach",
              "pnr station reservation quota", "railways passenger class berth"],
    "other": ["stationery notebook pen paper", "electronics charger cable phone",
              "apparel shoes clothing retail", "grocery cosmetics gifts shop"],
}


def tokens(text):
    return re.findall(r"[a-z]+", text.lower())


COUNTS = {category: Counter(tokens(" ".join(phrases))) for category, phrases in TRAINING.items()}
VOCAB = set().union(*COUNTS.values())


def classify(description: str) -> str | None:
    words = set(tokens(description)) & VOCAB
    if len(words) < 2:
        return None
    scores = {}
    for category, counts in COUNTS.items():
        denominator = sum(counts.values()) + len(VOCAB)
        scores[category] = sum(math.log((counts[word] + 1) / denominator) for word in words)
    best, runner_up = sorted(scores, key=scores.get, reverse=True)[:2]
    return best if scores[best] - scores[runner_up] >= math.log(2.5) else None
