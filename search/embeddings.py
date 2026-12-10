"""Text -> vector with the open multilingual-e5 model (no API key, runs on CPU).

How a sentence becomes one vector:
  1. the tokenizer cuts the text into tokens;
  2. the model gives one 768-number vector per token;
  3. we average the token vectors (mean pooling, padding ignored);
  4. we scale the result to length 1, so cosine similarity = dot product.

E5 was trained with two prefixes: "passage: " for the text being searched and
"query: " for what the user types. Leaving them out noticeably hurts quality.
"""

import threading

from django.conf import settings

MAX_TOKENS = 256  # a 600-character chunk is ~150-200 tokens

_model = None
_tokenizer = None
_load_lock = threading.Lock()
# The tokenizer is not safe to call from several threads at once, and the web
# server runs 4 threads, so calls to the model go one at a time.
_encode_lock = threading.Lock()


def _load():
    global _model, _tokenizer
    if _model is None:
        with _load_lock:
            if _model is None:
                import torch
                from transformers import AutoModel, AutoTokenizer

                _tokenizer = AutoTokenizer.from_pretrained(settings.EMBEDDING_MODEL)
                model = AutoModel.from_pretrained(settings.EMBEDDING_MODEL)
                model.eval()
                torch.set_grad_enabled(False)
                _model = model
    return _tokenizer, _model


def warm_up() -> None:
    _load()


def _encode(texts: list[str], batch_size: int = 16) -> list[list[float]]:
    import torch
    import torch.nn.functional as F

    tokenizer, model = _load()
    vectors: list[list[float]] = []
    with _encode_lock, torch.inference_mode():
        for start in range(0, len(texts), batch_size):
            batch = tokenizer(
                texts[start : start + batch_size],
                padding=True,
                truncation=True,
                max_length=MAX_TOKENS,
                return_tensors="pt",
            )
            tokens = model(**batch).last_hidden_state  # (batch, tokens, 768)
            mask = batch["attention_mask"].unsqueeze(-1).to(tokens.dtype)
            mean = (tokens * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            vectors.extend(F.normalize(mean, p=2, dim=1).tolist())
    return vectors


def embed_passages(texts: list[str]) -> list[list[float]]:
    return _encode([f"passage: {t}" for t in texts])


def embed_query(text: str) -> list[float]:
    return _encode([f"query: {text}"])[0]
