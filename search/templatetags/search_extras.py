from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from search.text import WORD_RE, keyword_form, query_terms, word_matches

register = template.Library()


@register.filter
def highlight(text: str, query: str):
    """Wrap words of `text` that match the query in <mark>.

    Display only: results are ranked by meaning alone. Words match with Uzbek
    endings and across scripts ("ish haqi" marks "иш ҳақи"). A result found
    purely by meaning, with none of the query's words, has no marks.
    """
    terms = query_terms(query or "")
    if not terms:
        return escape(text)

    out, last = [], 0
    for m in WORD_RE.finditer(text):
        if word_matches(keyword_form(m.group(0)), terms):
            out.append(escape(text[last : m.start()]))
            out.append(f"<mark>{escape(m.group(0))}</mark>")
            last = m.end()
    out.append(escape(text[last:]))
    return mark_safe("".join(out))
