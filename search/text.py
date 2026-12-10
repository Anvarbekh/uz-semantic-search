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


# --- word matching for highlighting (display only; ranking is by meaning) -------

WORD_RE = re.compile(r"[\w'\u02bb\u02bc\u2018\u2019`]+")
_Y_AFTER_CONSONANT = re.compile(r"(?<=[bcdfghjklmnpqrstvxz])y")

# Question words and very common words carry no topic, so they are never
# highlighted (words under 4 letters, like "va", "bu", "har", are skipped anyway).
STOP_WORDS = {
    "qanday", "qanaqa", "qaysi", "nima", "nimaga", "nega", "qachon", "qayerda", "qayerga",
    "necha", "qancha", "kimga", "uchun", "bilan", "haqida", "bo'yicha", "orqali", "kabi",
    "hamda", "yoki", "lekin", "ammo", "agar", "ushbu", "barcha", "boshqa", "tomonidan",
    "mumkin", "kerak", "bo'ladi", "bo'lgan", "bo'lsa", "beriladi", "qilinadi", "qiladi",
    "etiladi", "etadi", "olinadi", "hisoblanadi",
}


def keyword_form(text: str) -> str:
    """Lower-case Latin form used for word matching. It also drops a "y" after a
    consonant, so common spelling variants meet: byudjet/budjet, kompyuter/komputer."""
    return _Y_AFTER_CONSONANT.sub("", for_embedding(text).lower())


def query_terms(query: str) -> list[tuple[str, int]]:
    """The query's keywords as (stem, longest allowed word).

    Uzbek adds endings to words (maosh, maoshi, maoshlar), so a word matches by its
    beginning: words longer than 5 letters lose their last 2 letters. A matching word
    may be at most 4 letters longer than the query word, so "haqi" matches "haqining"
    but not "haqiqatda", which is another word.
    """
    terms: list[tuple[str, int]] = []
    for word in WORD_RE.findall(keyword_form(query)):
        if len(word) < 4 or word in STOP_WORDS:
            continue
        term = (word if len(word) <= 5 else word[:-2], len(word) + 4)
        if term not in terms:
            terms.append(term)
    return terms


def word_matches(word: str, terms: list[tuple[str, int]]) -> bool:
    return any(word.startswith(stem) and len(word) <= longest for stem, longest in terms)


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
    fresh = 0  # sentences in `current` that are new, not carried over as overlap
    for s in sentences:
        if current and length + 1 + len(s) > max_chars:
            if fresh and length >= min_chars:
                chunks.append(" ".join(current))
                # carry the tail of the previous chunk over as overlap
                tail, tail_len = [], 0
                for prev in reversed(current):
                    if tail_len + len(prev) > overlap:
                        break
                    tail.insert(0, prev)
                    tail_len += len(prev) + 1
                current, length, fresh = tail, tail_len, 0
            if not fresh and current and length + 1 + len(s) > max_chars:
                # the overlap and the next sentence don't fit together: drop the
                # overlap rather than emit a chunk that repeats the previous one
                current, length = [], 0
        # (a chunk under min_chars, e.g. a lone heading, is never emitted mid-page:
        #  it takes the next sentence along, even if that passes max_chars)
        current.append(s)
        length += len(s) + 1
        fresh += 1
    if fresh:
        chunks.append(" ".join(current))

    # A short leftover at the end of the page means little alone:
    # glue it to the previous chunk instead of keeping it as a separate result.
    if len(chunks) > 1 and len(chunks[-1]) < min_chars:
        tail = chunks.pop()
        chunks[-1] = f"{chunks[-1]} {tail}"

    # A short piece survives only if it is a whole sentence; a few words that a
    # sentence leaves at the end of a page mean nothing on their own.
    return [c for c in chunks if len(c) >= min_chars or (len(c) >= 25 and c[-1] in ".!?…")]
