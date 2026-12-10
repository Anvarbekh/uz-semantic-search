"""Text cleaning for Uzbek PDFs: normalisation, Cyrillic -> Latin, chunking.

Pure functions, no Django and no model, so they are easy to test.
"""

import re

# Uzbek Latin writes o' and g' with many look-alike characters in real documents:
# ʻ ʼ ‘ ’ ` ´ ʹ ′. We turn all of them into a plain apostrophe, otherwise the same
# word ("o'zbek", "oʻzbek", "o‘zbek") becomes three different strings.
_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ‘’`´ʹ′ʽʾ"})

_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")

# Official Uzbek Cyrillic -> Latin table (1995 alphabet).
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "ъ": "'", "ь": "", "ы": "i", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}
_CYR_LETTERS = "".join(_CYR_TO_LAT) + "".join(k.upper() for k in _CYR_TO_LAT)
# "е" at the start of a word is "ye" (епископ -> yepiskop), elsewhere "e".
_WORD_START_E = re.compile(rf"(?<![{_CYR_LETTERS}])([еЕ])")


def normalize_apostrophes(text: str) -> str:
    return text.translate(_APOSTROPHES)


def has_cyrillic(text: str) -> bool:
    return bool(_CYRILLIC_RE.search(text))


def cyrillic_to_latin(text: str) -> str:
    """Transliterate Uzbek Cyrillic into Latin; Latin text passes through unchanged."""
    if not has_cyrillic(text):
        return text
    text = _WORD_START_E.sub(lambda m: "Ye" if m.group(1) == "Е" else "ye", text)
    out = []
    for ch in text:
        low = ch.lower()
        if low in _CYR_TO_LAT:
            lat = _CYR_TO_LAT[low]
            out.append(lat.capitalize() if ch != low and lat else lat)
        else:
            out.append(ch)
    return "".join(out)


def clean_text(text: str) -> str:
    """Make raw PDF text readable: join hyphenated line breaks, unwrap lines."""
    text = text.replace("­", "")  # soft hyphen
    text = re.sub(r"(?<=\w)-\n(?=[a-zа-яёўқғҳ])", "", text)  # "ish-\nhaqi" -> "ishhaqi"
    paragraphs = re.split(r"\n\s*\n", text)
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in paragraphs]
    return "\n".join(p for p in paragraphs if p)


def for_embedding(text: str) -> str:
    """The exact form of text the model sees: one alphabet, one apostrophe."""
    return normalize_apostrophes(cyrillic_to_latin(text))


_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


def is_noise(chunk: str) -> bool:
    """Reference lists, link lists and number tables.

    They answer no question, but their vectors sit close to every short query,
    so they push real results down. A chunk is noise if it holds 2+ links, or
    if more than a quarter of its letters-and-digits are digits.
    """
    if len(_URL_RE.findall(chunk)) >= 2:
        return True
    letters = sum(ch.isalpha() for ch in chunk)
    digits = sum(ch.isdigit() for ch in chunk)
    return letters == 0 or digits / (letters + digits) > 0.25


_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


def _sentences(text: str) -> list[str]:
    out = []
    for paragraph in text.split("\n"):
        out.extend(s.strip() for s in _SENTENCE_END.split(paragraph) if s.strip())
    return out


def _hard_split(sentence: str, max_chars: int) -> list[str]:
    """A sentence longer than max_chars (tables, lists): cut it on word borders."""
    parts, current = [], ""
    for word in sentence.split():
        if current and len(current) + 1 + len(word) > max_chars:
            parts.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        parts.append(current)
    return parts


def chunk_text(text: str, max_chars: int = 600, overlap: int = 120, min_chars: int = 50) -> list[str]:
    """Cut one page into chunks of about max_chars, on sentence borders.

    Consecutive chunks share up to `overlap` characters, so an answer that sits on
    the border of two chunks is still whole in one of them. Chunks shorter than
    min_chars are dropped unless they are a whole sentence (page numbers,
    running headers, a few words left at the end of a page).
    """
    sentences = []
    for s in _sentences(text):
        sentences.extend(_hard_split(s, max_chars) if len(s) > max_chars else [s])

    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for s in sentences:
        if current and length + 1 + len(s) > max_chars:
            chunks.append(" ".join(current))
            # carry the tail of the previous chunk over as overlap
            tail, tail_len = [], 0
            for prev in reversed(current):
                if tail_len + len(prev) > overlap:
                    break
                tail.insert(0, prev)
                tail_len += len(prev) + 1
            current, length = tail, tail_len
        current.append(s)
        length += len(s) + 1
    if current:
        chunks.append(" ".join(current))

    # A final chunk made only of overlap adds nothing: drop it if it is fully contained.
    if len(chunks) > 1 and chunks[-1] in chunks[-2]:
        chunks.pop()
    # A short piece survives only if it is a whole sentence; a few words that a
    # sentence leaves at the end of a page mean nothing on their own.
    return [c for c in chunks if len(c) >= min_chars or (len(c) >= 25 and c[-1] in ".!?…")]
