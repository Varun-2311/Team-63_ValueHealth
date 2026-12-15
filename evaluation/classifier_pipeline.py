"""Reproducible synthetic dataset generator, leakage verifier, and classifier training pipeline.

Reads no sealed data. Keeps src/classifier.py (receipt-nb-v1) untouched as the production baseline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

CATEGORIES = ("meal", "cab", "hotel", "train", "other")
DEFAULT_SEED = 6302
DEFAULT_ARTIFACT_DIR = Path(".data/classifier")

# Vendor families are strictly partitioned across train / val / test (disjoint from scripts/generate*.py).
VENDOR_FAMILIES = {
    "meal": {
        "train": ("Banyan Spice", "Copper Kettle", "Millet Bowl", "Tulasi Bhavan"),
        "val": ("Nutmeg Pantry", "Pebble Kitchenette"),
        "test": ("Cardamom Table", "Veranda Dining"),
    },
    "cab": {
        "train": ("Orbit Mobility", "Citylink Fleet", "Beacon Transit", "Arrow Wheels"),
        "val": ("Harbor Commute", "Pinnacle Motors"),
        "test": ("Summit Shuttle", "Horizon Drop"),
    },
    "hotel": {
        "train": ("Courtyard Residency", "Oakwood Suites", "Breeze Lodge", "Harbour Retreat"),
        "val": ("Meadows Inn", "Terrace Stay"),
        "test": ("Palms Residency", "Crestview Rooms"),
    },
    "train": {
        "train": ("Deccan Rail Services", "Southern Track", "Konkan Express", "Metro Rail Desk"),
        "val": ("Vindhya Rail Bookings", "Eastern Coach"),
        "test": ("Malabar Rail", "Northern Berth Desk"),
    },
    "other": {
        "train": ("Apex Supplies", "Vertex Gear", "Prism Stationery", "Nimbus Retail"),
        "val": ("Quill Mart", "Signal Hardware"),
        "test": ("Beacon Office", "Delta Gadgets"),
    },
    None: {
        "train": ("Asterisk Counter", "Nexus Desk", "General Point", "Standard Hub"),
        "val": ("Central Window", "Unified Services"),
        "test": ("Civic Counter", "Bridge Ledger"),
    },
}

# Templates are also strictly partitioned across splits so layout tokens never leak across train/val/test.
TEMPLATES = {
    "train": ("tpl-a-pipe", "tpl-b-comma", "tpl-c-slash", "tpl-d-plain"),
    "val": ("tpl-e-semi", "tpl-f-colon"),
    "test": ("tpl-g-dash", "tpl-h-compact"),
}

CLASS_VOCAB = {
    "meal": {
        "items": (
            "masala uttapam", "filter coffee", "veg thali", "paneer rice bowl", "idli vada",
            "lunch buffet", "breakfast platter", "dinner combo", "tea snacks", "curd rice",
            "dal khichdi", "roti sabzi", "biryani parcel", "sandwich platter", "catering meal",
            "south indian tiffin", "soup salad", "poha chai", "paratha meal", "thali dining",
        ),
        "modifiers": ("takeaway", "dine in", "parcel", "combo", "tiffin", "beverages", "kitchen order"),
    },
    "cab": {
        "items": (
            "airport pickup", "late night drop", "city taxi fare", "toll plaza charge", "sedan ride",
            "cab transfer", "km distance fare", "driver waiting fee", "station dropoff", "highway toll",
            "shuttle trip", "night pickup ride", "point to point taxi", "chauffeur fare", "expressway cab",
            "meter ride", "terminal transfer", "outstation km", "local cab journey", "midnight drop",
        ),
        "modifiers": ("pickup", "dropoff", "toll", "km", "fare", "ride", "transfer"),
    },
    "hotel": {
        "items": (
            "deluxe room tariff", "single night stay", "twin room lodging", "checkin checkout stay",
            "executive suite rent", "guest house accommodation", "nightly room charges", "two nights stay",
            "boarding lodging", "bed and breakfast room", "resort accommodation", "homestay room night",
            "occupancy tariff", "standard room booking", "extended stay lodging", "conference hotel room",
            "double occupancy night", "inn room tariff", "studio suite stay", "lodging night",
        ),
        "modifiers": ("nights", "tariff", "checkin", "checkout", "room", "stay", "accommodation"),
    },
    "train": {
        "items": (
            "sleeper class ticket", "3a ac berth", "2a tier reservation", "1a first class fare",
            "railway e ticket", "pnr coach seat", "tatkal rail booking", "express train fare",
            "passenger reservation quota", "ac chair car ticket", "superfast express berth",
            "railways booking fee", "confirmed berth pnr", "coach seat ticket", "intercity rail pass",
            "second ac ticket", "sleeper coach pnr", "junction express ticket", "rail reservation",
            "shatabdi chair car",
        ),
        "modifiers": ("pnr", "berth", "coach", "quota", "reservation", "ticket", "rail"),
    },
    "other": {
        "items": (
            "spiral notebook pack", "ballpoint pen box", "usb type c cable", "laptop charger adapter",
            "running shoes pair", "cotton shirt retail", "gift hamper wrap", "printer paper ream",
            "hdmi display cable", "wireless mouse hardware", "office stationery kit", "courier parcel fee",
            "toner cartridge", "luggage backpack", "cosmetics retail pack", "grocery household bag",
            "phone screen guard", "power bank electronics", "binding folder set", "desk organizer",
        ),
        "modifiers": ("stationery", "electronics", "retail", "accessories", "supplies", "hardware", "gear"),
    },
}

AMBIGUOUS_PHRASES = (
    "counter service charge",
    "miscellaneous fee adjustment",
    "round off settlement debit",
    "front desk handling charge",
    "invoice convenience surcharge",
    "unlabelled voucher entry",
    "general booking adjustment",
    "dinner and airport cab package",
    "hotel stay and train ticket bundle",
    "cafe snack with usb cable",
    "monthly pass balance",
    "sundry receipt slip",
    "counter 12 service charge",
    "terminal miscellaneous slip",
    "pending voucher folio",
)

SPLIT_COUNTS = {
    "train": {"per_class": 60, "ambiguous": 50},
    "val": {"per_class": 25, "ambiguous": 25},
    "test": {"per_class": 25, "ambiguous": 25},
}


def normalize_description(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def format_description(vendor: str, item: str, modifier: str, template: str, rng: random.Random) -> str:
    noise = rng.choice(("", "", f"ref {rng.randint(10, 99)}", f"#{rng.randint(100, 999)}", "gst incl"))
    # Strip explicit category names if present in vendor/item only as part of realistic noise? No, keep clean descriptions.
    if rng.random() < 0.25:
        item = item.upper()
    if rng.random() < 0.20:
        item = item.replace(" ", "-")
    parts = [vendor, item, modifier] if modifier else [vendor, item]
    if noise:
        parts.append(noise)
    sep = {
        "tpl-a-pipe": " | ",
        "tpl-b-comma": ", ",
        "tpl-c-slash": " / ",
        "tpl-d-plain": " ",
        "tpl-e-semi": "; ",
        "tpl-f-colon": " :: ",
        "tpl-g-dash": " - ",
        "tpl-h-compact": "  ",
    }[template]
    return sep.join(parts)


def generate_dataset(seed: int = DEFAULT_SEED) -> list[dict]:
    """Generate a reproducible synthetic receipt description dataset partitioned by vendor family & template."""
    rng = random.Random(seed)
    rows: list[dict] = []
    seen_norm: set[str] = set()
    serial = 1

    for split in ("train", "val", "test"):
        templates = TEMPLATES[split]
        per_class = SPLIT_COUNTS[split]["per_class"]
        for category in CATEGORIES:
            vendors = VENDOR_FAMILIES[category][split]
            vocab = CLASS_VOCAB[category]
            split_items = {
                "train": vocab["items"][:12],
                "val": vocab["items"][12:16],
                "test": vocab["items"][16:],
            }[split]
            for i in range(per_class):
                vendor_family = vendors[i % len(vendors)]
                template = templates[(i // len(vendors)) % len(templates)]
                group = f"{split}:{category}:{vendor_family}:{template}"
                for _attempt in range(30):
                    item = rng.choice(split_items)
                    modifier = rng.choice(vocab["modifiers"]) if rng.random() < 0.7 else ""
                    # Occasionally omit vendor name (neutral generic header) to test item-only generalization
                    vendor_text = vendor_family if rng.random() < 0.8 else rng.choice(("Merchant Slip", "Bill Counter", "Desk Copy"))
                    desc = format_description(vendor_text, item, modifier, template, rng)
                    norm = normalize_description(desc)
                    if norm not in seen_norm:
                        seen_norm.add(norm)
                        break
                rows.append({
                    "id": f"clf-{split}-{serial:04d}",
                    "split": split,
                    "group": group,
                    "vendor_family": vendor_family,
                    "template": template,
                    "description": desc,
                    "category": category,
                })
                serial += 1

        amb_count = SPLIT_COUNTS[split]["ambiguous"]
        amb_vendors = VENDOR_FAMILIES[None][split]
        for i in range(amb_count):
            vendor_family = amb_vendors[i % len(amb_vendors)]
            template = templates[(i // len(amb_vendors)) % len(templates)]
            group = f"{split}:ambiguous:{vendor_family}:{template}"
            for _attempt in range(30):
                phrase = rng.choice(AMBIGUOUS_PHRASES)
                modifier = rng.choice(("", "receipt", "entry", "memo", "folio"))
                desc = format_description(vendor_family, phrase, modifier, template, rng)
                norm = normalize_description(desc)
                if norm not in seen_norm:
                    seen_norm.add(norm)
                    break
            rows.append({
                "id": f"clf-{split}-{serial:04d}",
                "split": split,
                "group": group,
                "vendor_family": vendor_family,
                "template": template,
                "description": desc,
                "category": None,
            })
            serial += 1
    return rows


def verify_no_leakage(rows: list[dict]) -> dict:
    """Verify zero overlap of IDs, groups, vendor families, templates, and normalized descriptions across splits."""
    by_split: dict[str, dict[str, set[str]]] = {
        split: {"id": set(), "group": set(), "vendor_family": set(), "template": set(), "norm_desc": set()}
        for split in ("train", "val", "test")
    }
    split_counts: dict[str, Counter] = {split: Counter() for split in ("train", "val", "test")}
    for row in rows:
        split = row["split"]
        by_split[split]["id"].add(row["id"])
        by_split[split]["group"].add(row["group"])
        by_split[split]["vendor_family"].add(row["vendor_family"])
        by_split[split]["template"].add(row["template"])
        by_split[split]["norm_desc"].add(normalize_description(row["description"]))
        split_counts[split][str(row["category"])] += 1

    overlaps = {}
    pairs = (("train", "val"), ("train", "test"), ("val", "test"))
    for field in ("id", "group", "vendor_family", "template", "norm_desc"):
        overlaps[field] = {
            f"{a}_vs_{b}": len(by_split[a][field] & by_split[b][field])
            for a, b in pairs
        }
        for pair, count in overlaps[field].items():
            if count > 0:
                raise ValueError(f"Data leakage detected for {field} in {pair}: {count} overlapping values.")
    return {
        "overlaps": overlaps,
        "split_counts": {split: dict(counts) for split, counts in split_counts.items()},
        "total_rows": len(rows),
    }


def word_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def extract_ngrams(text: str, *, include_chars: bool = False) -> list[str]:
    words = word_tokens(text)
    feats = [f"w:{w}" for w in words]
    feats.extend(f"w2:{words[i]}_{words[i + 1]}" for i in range(len(words) - 1))
    if include_chars:
        norm = f" {normalize_description(text)} "
        for n in (3, 4, 5):
            if len(norm) >= n:
                feats.extend(f"c{n}:{norm[i:i + n]}" for i in range(len(norm) - n + 1))
    return feats


@dataclass
class MultinomialNBCandidate:
    """Trained Multinomial Naive Bayes candidate preserving term frequencies and word bigrams."""

    alpha: float
    ratio_threshold: float
    min_tokens: int
    vocab: list[str]
    class_counts: dict[str, dict[str, int]]
    class_totals: dict[str, int]
    model_version: str = "candidate-mnb-v2"

    def predict(self, description: str) -> str | None:
        vocab_set = set(self.vocab)
        feats = [tok for tok in extract_ngrams(description, include_chars=False) if tok in vocab_set]
        unigram_hits = {tok for tok in feats if tok.startswith("w:")}
        if len(unigram_hits) < self.min_tokens:
            return None
        v_size = len(self.vocab)
        scores = {}
        for category in CATEGORIES:
            counts = self.class_counts[category]
            denom = self.class_totals[category] + self.alpha * v_size
            scores[category] = sum(math.log((counts.get(tok, 0) + self.alpha) / denom) for tok in feats)
        best, runner_up = sorted(scores, key=scores.get, reverse=True)[:2]
        if scores[best] - scores[runner_up] < math.log(self.ratio_threshold):
            return None
        return best

    def to_dict(self) -> dict:
        return {
            "type": "multinomial_nb",
            "model_version": self.model_version,
            "alpha": self.alpha,
            "ratio_threshold": self.ratio_threshold,
            "min_tokens": self.min_tokens,
            "vocab": self.vocab,
            "class_counts": self.class_counts,
            "class_totals": self.class_totals,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MultinomialNBCandidate":
        return cls(
            alpha=data["alpha"],
            ratio_threshold=data["ratio_threshold"],
            min_tokens=data["min_tokens"],
            vocab=data["vocab"],
            class_counts=data["class_counts"],
            class_totals=data["class_totals"],
            model_version=data["model_version"],
        )


@dataclass
class TfidfLogRegCandidate:
    """Word 1-2gram + Char 3-5gram TF-IDF with L2-regularized Multinomial Logistic Regression."""

    vocab: list[str]
    idf: list[float]
    weights: list[list[float]]  # shape: [5 classes][len(vocab)]
    bias: list[float]
    min_prob: float
    margin_ratio: float
    min_features: int
    l2_reg: float
    epochs: int
    lr: float
    seed: int
    model_version: str = "candidate-tfidf-logreg-v1"

    def _vectorize(self, description: str) -> dict[int, float]:
        vocab_index = getattr(self, "_vocab_index", None)
        if vocab_index is None:
            vocab_index = {tok: idx for idx, tok in enumerate(self.vocab)}
            self._vocab_index = vocab_index
        tf = Counter(extract_ngrams(description, include_chars=True))
        vec: dict[int, float] = {}
        norm_sq = 0.0
        for tok, count in tf.items():
            idx = vocab_index.get(tok)
            if idx is not None:
                val = (1.0 + math.log(count)) * self.idf[idx]
                vec[idx] = val
                norm_sq += val * val
        if norm_sq > 0.0:
            inv_norm = 1.0 / math.sqrt(norm_sq)
            for idx in vec:
                vec[idx] *= inv_norm
        return vec

    def predict_proba(self, description: str) -> tuple[dict[str, float], int]:
        vec = self._vectorize(description)
        logits = []
        for c_idx in range(len(CATEGORIES)):
            w_row = self.weights[c_idx]
            z = self.bias[c_idx] + sum(w_row[idx] * val for idx, val in vec.items())
            logits.append(z)
        max_z = max(logits)
        exps = [math.exp(z - max_z) for z in logits]
        total = sum(exps)
        probs = {CATEGORIES[i]: exps[i] / total for i in range(len(CATEGORIES))}
        return probs, len(vec)

    def predict(self, description: str) -> str | None:
        probs, n_feats = self.predict_proba(description)
        if n_feats < self.min_features:
            return None
        ordered = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        (best_cls, best_p), (_, second_p) = ordered[0], ordered[1]
        if best_p < self.min_prob:
            return None
        if second_p > 0.0 and (best_p / second_p) < self.margin_ratio:
            return None
        return best_cls

    def to_dict(self) -> dict:
        return {
            "type": "tfidf_logreg",
            "model_version": self.model_version,
            "vocab": self.vocab,
            "idf": self.idf,
            "weights": self.weights,
            "bias": self.bias,
            "min_prob": self.min_prob,
            "margin_ratio": self.margin_ratio,
            "min_features": self.min_features,
            "l2_reg": self.l2_reg,
            "epochs": self.epochs,
            "lr": self.lr,
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TfidfLogRegCandidate":
        return cls(
            vocab=data["vocab"],
            idf=data["idf"],
            weights=data["weights"],
            bias=data["bias"],
            min_prob=data["min_prob"],
            margin_ratio=data["margin_ratio"],
            min_features=data["min_features"],
            l2_reg=data["l2_reg"],
            epochs=data["epochs"],
            lr=data["lr"],
            seed=data["seed"],
            model_version=data["model_version"],
        )


def train_multinomial_nb(
    train_rows: list[dict],
    alpha: float = 0.5,
    ratio_threshold: float = 2.0,
    min_tokens: int = 2,
) -> MultinomialNBCandidate:
    """Fit MNB vocabulary and counts strictly on known-class training rows."""
    known_train = [row for row in train_rows if row["category"] in CATEGORIES]
    class_counts: dict[str, dict[str, int]] = {c: defaultdict(int) for c in CATEGORIES}
    class_totals: dict[str, int] = {c: 0 for c in CATEGORIES}
    vocab_set: set[str] = set()
    for row in known_train:
        cat = row["category"]
        feats = extract_ngrams(row["description"], include_chars=False)
        for tok in feats:
            class_counts[cat][tok] += 1
            class_totals[cat] += 1
            vocab_set.add(tok)
    vocab = sorted(vocab_set)
    return MultinomialNBCandidate(
        alpha=alpha,
        ratio_threshold=ratio_threshold,
        min_tokens=min_tokens,
        vocab=vocab,
        class_counts={c: dict(class_counts[c]) for c in CATEGORIES},
        class_totals=class_totals,
    )


def train_tfidf_logreg(
    train_rows: list[dict],
    *,
    l2_reg: float = 0.001,
    epochs: int = 35,
    lr: float = 0.45,
    min_df: int = 2,
    min_prob: float = 0.35,
    margin_ratio: float = 1.8,
    min_features: int = 3,
    seed: int = DEFAULT_SEED,
) -> TfidfLogRegCandidate:
    """Fit word+char TF-IDF and L2-regularized softmax logistic regression strictly on training rows."""
    known_train = [row for row in train_rows if row["category"] in CATEGORIES]
    n_docs = len(known_train)
    doc_tfs = [Counter(extract_ngrams(row["description"], include_chars=True)) for row in known_train]
    df = Counter()
    for tf in doc_tfs:
        df.update(tf.keys())
    vocab = sorted(tok for tok, count in df.items() if count >= min_df)
    vocab_index = {tok: idx for idx, tok in enumerate(vocab)}
    idf = [math.log((1.0 + n_docs) / (1.0 + df[tok])) + 1.0 for tok in vocab]

    vectors: list[tuple[dict[int, float], int]] = []
    cat_to_idx = {c: i for i, c in enumerate(CATEGORIES)}
    for row, tf in zip(known_train, doc_tfs):
        vec: dict[int, float] = {}
        norm_sq = 0.0
        for tok, count in tf.items():
            idx = vocab_index.get(tok)
            if idx is not None:
                val = (1.0 + math.log(count)) * idf[idx]
                vec[idx] = val
                norm_sq += val * val
        if norm_sq > 0.0:
            inv = 1.0 / math.sqrt(norm_sq)
            for idx in vec:
                vec[idx] *= inv
        vectors.append((vec, cat_to_idx[row["category"]]))

    n_classes = len(CATEGORIES)
    n_feats = len(vocab)
    weights = [[0.0] * n_feats for _ in range(n_classes)]
    bias = [0.0] * n_classes

    rng = random.Random(seed)
    order = list(range(len(vectors)))
    for epoch in range(epochs):
        rng.shuffle(order)
        step_lr = lr / (1.0 + 0.05 * epoch)
        decay = 1.0 - step_lr * l2_reg
        for doc_i in order:
            vec, y_true = vectors[doc_i]
            logits = [bias[c] + sum(weights[c][idx] * val for idx, val in vec.items()) for c in range(n_classes)]
            max_z = max(logits)
            exps = [math.exp(z - max_z) for z in logits]
            denom = sum(exps)
            for c in range(n_classes):
                err = (exps[c] / denom) - (1.0 if c == y_true else 0.0)
                bias[c] -= step_lr * err
                w_row = weights[c]
                for idx, val in vec.items():
                    w_row[idx] -= step_lr * err * val
        # Apply L2 weight decay once per epoch (equivalent over sparse updates)
        if l2_reg > 0.0:
            for c in range(n_classes):
                w_row = weights[c]
                for j in range(n_feats):
                    w_row[j] *= decay

    return TfidfLogRegCandidate(
        vocab=vocab,
        idf=idf,
        weights=weights,
        bias=bias,
        min_prob=min_prob,
        margin_ratio=margin_ratio,
        min_features=min_features,
        l2_reg=l2_reg,
        epochs=epochs,
        lr=lr,
        seed=seed,
    )


def save_dataset_jsonl(rows: list[dict], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    all_path = out_dir / "dataset.jsonl"
    all_path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    paths["all"] = all_path
    for split in ("train", "val", "test"):
        split_path = out_dir / f"{split}.jsonl"
        split_rows = [r for r in rows if r["split"] == split]
        split_path.write_text("".join(json.dumps(r) + "\n" for r in split_rows), encoding="utf-8")
        paths[split] = split_path
    return paths


def save_artifact(model, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(model.to_dict(), sort_keys=True, indent=2) + "\n"
    path.write_text(payload, encoding="utf-8")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_artifact(path: Path, expected_sha256: str | None = None):
    raw = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError(f"Checksum mismatch for {path}: expected {expected_sha256}, got {digest}")
    data = json.loads(raw)
    if data["type"] == "multinomial_nb":
        return MultinomialNBCandidate.from_dict(data), digest
    if data["type"] == "tfidf_logreg":
        return TfidfLogRegCandidate.from_dict(data), digest
    raise ValueError(f"Unknown artifact type: {data['type']}")


def _quick_macro_f1_and_abstention(predict_fn, rows: list[dict]) -> tuple[float, float]:
    """Lightweight validation objective for hyperparameter/threshold selection (val split only)."""
    tp = Counter()
    fp = Counter()
    fn = Counter()
    amb_total = 0
    amb_abstain = 0
    for row in rows:
        truth = row["category"]
        pred = predict_fn(row["description"])
        if truth is None:
            amb_total += 1
            if pred is None:
                amb_abstain += 1
        else:
            if pred == truth:
                tp[truth] += 1
            elif pred is None:
                fn[truth] += 1
            else:
                fp[pred] += 1
                fn[truth] += 1
    f1s = []
    for c in CATEGORIES:
        p = tp[c] / (tp[c] + fp[c]) if (tp[c] + fp[c]) > 0 else 0.0
        r = tp[c] / (tp[c] + fn[c]) if (tp[c] + fn[c]) > 0 else 0.0
        f1s.append((2 * p * r / (p + r)) if (p + r) > 0 else 0.0)
    macro_f1 = sum(f1s) / len(CATEGORIES)
    amb_rate = (amb_abstain / amb_total) if amb_total else 1.0
    return macro_f1, amb_rate


def select_best_mnb(train_rows: list[dict], val_rows: list[dict]) -> tuple[MultinomialNBCandidate, dict]:
    """Select MNB Laplace alpha and confidence ratio strictly on the validation split."""
    best_model = None
    best_score = (-1.0, -1.0)
    best_cfg = {}
    for alpha in (0.25, 0.5, 1.0):
        base = train_multinomial_nb(train_rows, alpha=alpha, ratio_threshold=1.5, min_tokens=2)
        for ratio in (2.0, 2.5, 3.0, 5.0, 8.0, 12.0):
            cand = MultinomialNBCandidate(
                alpha=alpha, ratio_threshold=ratio, min_tokens=2,
                vocab=base.vocab, class_counts=base.class_counts, class_totals=base.class_totals,
            )
            f1, amb = _quick_macro_f1_and_abstention(cand.predict, val_rows)
            # Require at least 80% abstention on ambiguous rows, then maximize Macro F1.
            key = (1.0 if amb >= 0.80 else amb, f1)
            if key > best_score:
                best_score = key
                best_model = cand
                best_cfg = {"alpha": alpha, "ratio_threshold": ratio, "min_tokens": 2,
                            "val_macro_f1": round(f1, 4), "val_amb_abstention": round(amb, 4)}
    return best_model, best_cfg


def select_best_logreg(train_rows: list[dict], val_rows: list[dict], seed: int = DEFAULT_SEED) -> tuple[TfidfLogRegCandidate, dict]:
    """Select TF-IDF + Logistic Regression L2 and abstention thresholds strictly on validation rows."""
    best_model = None
    best_score = (-1.0, -1.0)
    best_cfg = {}
    for l2_reg in (0.001, 0.002, 0.005):
        base = train_tfidf_logreg(train_rows, l2_reg=l2_reg, seed=seed)
        for min_prob in (0.35, 0.42, 0.50):
            for margin_ratio in (1.5, 1.8, 2.2):
                cand = TfidfLogRegCandidate(
                    vocab=base.vocab, idf=base.idf, weights=base.weights, bias=base.bias,
                    min_prob=min_prob, margin_ratio=margin_ratio, min_features=3,
                    l2_reg=l2_reg, epochs=base.epochs, lr=base.lr, seed=seed,
                )
                f1, amb = _quick_macro_f1_and_abstention(cand.predict, val_rows)
                key = (1.0 if amb >= 0.80 else amb, f1)
                if key > best_score:
                    best_score = key
                    best_model = cand
                    best_cfg = {"l2_reg": l2_reg, "min_prob": min_prob, "margin_ratio": margin_ratio,
                                "min_features": 3, "epochs": base.epochs, "lr": base.lr,
                                "val_macro_f1": round(f1, 4), "val_amb_abstention": round(amb, 4)}
    return best_model, best_cfg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACT_DIR)
    args = parser.parse_args()

    rows = generate_dataset(args.seed)
    leakage = verify_no_leakage(rows)
    save_dataset_jsonl(rows, args.output)

    train_rows = [r for r in rows if r["split"] == "train"]
    val_rows = [r for r in rows if r["split"] == "val"]
    mnb, mnb_cfg = select_best_mnb(train_rows, val_rows)
    logreg, logreg_cfg = select_best_logreg(train_rows, val_rows, seed=args.seed)

    mnb_sha = save_artifact(mnb, args.output / "mnb_v2.json")
    logreg_sha = save_artifact(logreg, args.output / "tfidf_logreg_v1.json")

    summary = {
        "seed": args.seed,
        "leakage": leakage,
        "artifacts": {
            "mnb_v2": {"path": str(args.output / "mnb_v2.json"), "sha256": mnb_sha,
                       "vocab_size": len(mnb.vocab), "selected_params": mnb_cfg},
            "tfidf_logreg_v1": {"path": str(args.output / "tfidf_logreg_v1.json"), "sha256": logreg_sha,
                                "vocab_size": len(logreg.vocab), "selected_params": logreg_cfg},
        },
    }
    (args.output / "training_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
