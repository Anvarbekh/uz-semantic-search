import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_APOS = "['ʻʼ‘’`´]"


@register.filter
def highlight(text: str, query: str):
    """Wrap the query's words in <mark>. Uzbek adds endings to words (maosh, maoshi,
    maoshlar), so a word matches by its beginning, not exactly."""
    safe = escape(text)
    terms = {t.lower() for t in re.findall(r"[\w'ʻʼ‘’]+", query or "") if len(t) >= 4}
    if not terms:
        return safe
    patterns = []
    for term in sorted(terms, key=len, reverse=True):
        stem = term if len(term) <= 5 else term[:-2]
        patterns.append(re.escape(stem).replace("'", _APOS).replace("ʻ", _APOS).replace("ʼ", _APOS))
    regex = re.compile(r"\b(?:%s)\w*" % "|".join(patterns), re.IGNORECASE)
    return mark_safe(regex.sub(lambda m: f"<mark>{m.group(0)}</mark>", safe))
