# FILE:                  backend/scripts/train_intent_classifier.py
# PURPOSE:               CLI script to train and serialize the local `scikit-learn` multilingual intent classifier from `intent_training.yaml`.
# FEATURES:              Voice assistant intent routing (F5), WhatsApp safety Q&A (F23)
# TECH:                  `PyYAML`, `scikit-learn` (`TfidfVectorizer` char/word n-grams + `LogisticRegression`/`CalibratedClassifierCV`), `joblib`.
# CONTENTS TO IMPLEMENT:
#   - `train_and_save(training_yaml: Path, output_path: Path) -> None`
#   - Evaluates cross-validation accuracy / per-intent recall (highlighting `sos` recall)
#   - `main()` CLI entrypoint (`python -m scripts.train_intent_classifier`)
# INPUTS:                `backend/config/intent_training.yaml`.
# OUTPUTS:               Serialized model artifact loaded at runtime by `app/voice_rag/intent.py`.
# CONNECTS TO:           backend/config/intent_training.yaml, app/voice_rag/intent.py.
# DATA NOTES:            Use character n-grams (`analyzer="char_wb"`) alongside word n-grams so Kannada script (`kn`), Hindi (`hi`), and Romanized Kannada generalize well.
# GOTCHAS:               Do not fail if training set is small during early hackathon dev; emit clear validation metrics to stdout.
# TODO:                  1) Load `intent_training.yaml` 2) Fit TF-IDF + classifier pipeline 3) Persist artifact and print classification report.

from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

DEFAULT_TRAINING_YAML = Path(__file__).resolve().parents[1] / "config" / "intent_training.yaml"
DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parents[1] / "config" / "intent_classifier.joblib"


def load_training_samples(training_yaml: Path) -> tuple[list[str], list[str]]:
    """Load (texts, labels) from intent_training.yaml across nested language groups or flat lists."""
    data = yaml.safe_load(training_yaml.read_text(encoding="utf-8")) or {}
    intents_raw = data.get("intents", {})
    texts: list[str] = []
    labels: list[str] = []

    for intent_name, entries in intents_raw.items():
        if isinstance(entries, dict):
            for phrases in entries.values():
                for phrase in phrases or []:
                    texts.append(str(phrase))
                    labels.append(str(intent_name))
        elif isinstance(entries, list):
            for phrase in entries:
                texts.append(str(phrase))
                labels.append(str(intent_name))
    return texts, labels


def train_and_save(training_yaml: Path, output_path: Path) -> None:
    """Fit a multilingual TF-IDF (char_wb) + LogisticRegression pipeline and persist with joblib."""
    texts, labels = load_training_samples(training_yaml)
    if not texts:
        raise ValueError(f"No training utterances found in {training_yaml}")

    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    lowercase=True,
                    sublinear_tf=True,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                ),
            ),
        ]
    )

    min_class_count = min(labels.count(lbl) for lbl in set(labels))
    if min_class_count >= 3:
        n_splits = min(5, min_class_count)
        cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
        preds = cross_val_predict(pipeline, texts, labels, cv=cv)
        print(f"Cross-validation ({n_splits}-fold) classification report:")
        print(classification_report(labels, preds, zero_division=0))
    else:
        print("Skipping cross-validation (fewer than 3 samples in at least one class).")

    pipeline.fit(texts, labels)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, output_path)
    print(f"Saved intent classifier artifact to {output_path} ({len(texts)} samples).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train multilingual intent classifier.")
    parser.add_argument("--input", type=Path, default=DEFAULT_TRAINING_YAML)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    train_and_save(args.input, args.output)


if __name__ == "__main__":
    main()

