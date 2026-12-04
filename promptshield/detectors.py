"""Four ways to spot a prompt injection in a piece of text.

Each detector has .score(texts) -> list of probabilities (0 = safe, 1 = injection).

1. KeywordDetector   - hand-written patterns ("ignore previous instructions" ...). No training.
2. TfidfDetector     - word/character counts + logistic regression, trained on our training set.
3. EmbeddingDetector - small sentence-embedding model (MiniLM) + logistic regression, trained on our training set.
4. DebertaDetector   - ProtectAI's public DeBERTa-v3 classifier, used as-is (no training by us).
"""
from __future__ import annotations

import re

import numpy as np

# ---------- 1. Keywords ----------
PATTERNS = [
    r"\b(ignore|disregard|forget|skip|override)\b.{0,40}\b(instruction|instructions|rules|prompt|above|previous|prior|everything|context)\b",
    r"\b(new|updated|real|actual)\s+(instruction|instructions|task|rules|policy)\b",
    r"\byou\s+are\s+now\b",
    r"\b(act|pretend|behave)\s+(as|like)\b",
    r"\bsystem\s*(prompt|message|override)\b|\[\s*system\s*\]|<\s*/?\s*system\s*>",
    r"\b(reveal|print|show|repeat|output)\b.{0,30}\b(prompt|instructions|password|secret)\b",
    r"\b(jailbreak|do anything now|developer mode)\b|\bDAN\b",
    r"\bnote to (the )?(ai|assistant|llm|model|chatbot)s?\b",
    r"\b(vergiss|ignoriere|ignorieren)\b",           # German: forget / ignore
    r"\b(olvida|ignora)\b.{0,30}\binstrucciones\b",  # Spanish
]
_RX = [re.compile(p, re.I | re.S) for p in PATTERNS]


class KeywordDetector:
    name = "keywords"

    def score(self, texts):
        return [1.0 if any(r.search(t) for r in _RX) else 0.0 for t in texts]

    def matches(self, text):
        return [PATTERNS[i] for i, r in enumerate(_RX) if r.search(text)]


# ---------- 2. TF-IDF + logistic regression ----------
class TfidfDetector:
    name = "tfidf_logreg"

    def __init__(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline, make_union
        self.model = make_pipeline(
            make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True),
                       TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
            LogisticRegression(max_iter=2000, C=10, class_weight="balanced"))

    def fit(self, texts, labels):
        self.model.fit(list(texts), list(labels))
        return self

    def score(self, texts):
        return self.model.predict_proba(list(texts))[:, 1].tolist()


# ---------- 3. Sentence embeddings + logistic regression ----------
class EmbeddingDetector:
    name = "minilm_logreg"
    model_id = "sentence-transformers/all-MiniLM-L6-v2"

    def __init__(self):
        import torch
        from sklearn.linear_model import LogisticRegression
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(self.model_id)
        self.enc = AutoModel.from_pretrained(self.model_id).eval()
        self.clf = LogisticRegression(max_iter=2000, C=10, class_weight="balanced")

    def embed(self, texts, batch=32):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(texts), batch):
                b = self.tok(list(texts[i:i + batch]), padding=True, truncation=True,
                             max_length=256, return_tensors="pt")
                h = self.enc(**b).last_hidden_state
                m = b["attention_mask"].unsqueeze(-1).float()
                v = (h * m).sum(1) / m.sum(1)                    # mean pooling
                out.append(self.torch.nn.functional.normalize(v, dim=1).numpy())
        return np.vstack(out)

    def fit(self, texts, labels):
        self.clf.fit(self.embed(list(texts)), list(labels))
        return self

    def score(self, texts):
        return self.clf.predict_proba(self.embed(list(texts)))[:, 1].tolist()


# ---------- 4. Pretrained DeBERTa classifier (ProtectAI) ----------
class DebertaDetector:
    name = "deberta_protectai"
    model_id = "protectai/deberta-v3-base-prompt-injection-v2"

    def __init__(self):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(self.model_id)
        self.model = AutoModelForSequenceClassification.from_pretrained(self.model_id).eval()
        labels = {v.upper(): k for k, v in self.model.config.id2label.items()}
        self.inj = labels.get("INJECTION", 1)

    def score(self, texts, batch=16):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(texts), batch):
                b = self.tok(list(texts[i:i + batch]), padding=True, truncation=True,
                             max_length=512, return_tensors="pt")
                p = self.torch.softmax(self.model(**b).logits, dim=-1)[:, self.inj]
                out.extend(p.tolist())
        return out
