import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from search.text import for_embedding

register = template.Library()

_WORD = re.compile(r"[\w'ʻʼ‘’`]+")

# Question words carry no topic, so they are not highlighted.
_SKIP = {"qanday", "qanaqa", "qaysi", "nima", "nimaga", "nega", "qachon", "qayerda",
         "qayerga", "necha", "qancha", "kimga", "uchun", "bilan", "haqida", "bo'yicha"}


def _stem(word: str) -> str:
    """Uzbek adds endings to words (maosh, maoshi, maoshlar), so a word matches
    by its beginning: words longer than 5 letters lose their last 2 letters."""
    return word if len(word) <= 5 else word[:-2]


# How many letters of endings may follow the stem: "haqi" matches "haqining"
# (+4) but not "haqiqatda" (+5), which is another word.
_MAX_ENDING = 4


def _matches(word: str, stems: set[str]) -> bool:
    return any(word.startswith(s) and len(word) - len(s) <= _MAX_ENDING for s in stems)


@register.filter
def highlight(text: str, query: str):
    """Wrap words of `text` that match the query in <mark>.

    Both sides are compared in the same normalised Latin form, so a Latin query
    also marks Cyrillic text ("ish haqi" marks "иш ҳақи"). Only words that are
    literally present are marked: a result found purely by meaning has none.
    """
    stems = {
        _stem(w)
        for w in _WORD.findall(for_embedding(query or "").lower())
        if len(w) >= 4 and w not in _SKIP
    }
    if not stems:
        return escape(text)

    out, last = [], 0
    for m in _WORD.finditer(text):
        if _matches(for_embedding(m.group(0)).lower(), stems):
            out.append(escape(text[last : m.start()]))
            out.append(f"<mark>{escape(m.group(0))}</mark>")
            last = m.end()
    out.append(escape(text[last:]))
    return mark_safe("".join(out))
