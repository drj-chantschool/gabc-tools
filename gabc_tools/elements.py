"""
Chant element lists: the one storage form of a chant score in liturgio (``chants.elements``).

A chant is an ordered list of **elements** ``[type, content, options]``:

* ``type`` is ``'gabc'`` (a score) or ``'tex'`` (TeX: spacing tweaks, rubrics, text verses)
* ``content`` is the element's source text
* ``options`` is a dict. Keys in use:
    * ``verse`` (int): stanza number. "First verse only" keeps elements with no ``verse``
      or ``verse == 1``
    * ``continues`` (bool): a gabc element that continues the previous score (no clef,
      no header), so it is joined to it rather than engraved as a new score
    * ``reconstructed`` (bool): a ``tex`` verse block rebuilt from GregoBase's PDFs
      (``gregobase_chants.tex_verses_pdf``), not the real TeX source

:func:`to_elements` turns a GregoBase row (or a local chant's single gabc file) into
that list. The ``elements_*`` functions render it for the web: the one gabc body that
exsurge engraves, its header, and the text-verse block set under the score.
See ROADMAP.md, "Chant element lists".
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

from gabc_tools.gbchant import gabc_elements
from gabc_tools.tex_text import tex_to_html

__all__ = [
    'to_elements',
    'split_gabc_verses',
    'load_elements',
    'first_verse_only',
    'elements_gabc_body',
    'elements_gabc_header',
    'elements_verses_html',
]

# A stanza number at the start of a syllable: "2. Os,(e) lin(g)gua..."
_STANZA_RE = re.compile(r'(?:^|(?<=[\s)]))(\d{1,2})\.\s')


def _opts(el) -> dict:
    return el[2] if len(el) > 2 and isinstance(el[2], dict) else {}


def split_gabc_verses(gabc_verses: str) -> list[list]:
    """
    Split a GregoBase ``gabc_verses`` blob (stanzas 2..n, continuing the score)
    into one element per stanza.

    It splits only when the printed stanza numbers run ``2, 3, 4...`` without a
    gap; otherwise the whole blob becomes one ``verse: 2`` element. Every piece
    gets ``continues``, since ``gabc_verses`` has no clef of its own.
    """
    blob = gabc_verses.strip()
    if not blob:
        return []
    marks = list(_STANZA_RE.finditer(blob))
    nums = [int(m.group(1)) for m in marks]
    if not nums or nums != list(range(2, 2 + len(nums))):
        return [['gabc', blob, {'verse': 2, 'continues': True}]]
    starts = [0] + [m.start() for m in marks[1:]] + [len(blob)]
    return [['gabc', blob[a:b].strip(), {'verse': n, 'continues': True}]
            for n, a, b in zip(nums, starts, starts[1:])]


def to_elements(row: Mapping) -> list[list]:
    """
    Normalize a GregoBase-shaped row into an element list.

    ``row`` needs ``gabc`` and may have ``gabc_verses``, ``tex_verses`` and
    ``tex_verses_pdf`` (a local chant passes just its ``gabc`` file). GregoBase's
    render order decides which columns count:

    1. ``gabc`` is a JSON element array: its elements in order, with ``gabc_verses``
       (one ``continues`` element per stanza) right after the last ``gabc`` element,
       and ``tex_verses`` (or ``tex_verses_pdf``) at the very end. GregoBase renders
       lists this way since 2026-12-13 (upstream issue #20); before that it ignored
       both verse columns for lists.
    2. ``gabc`` is a string (plain or JSON) and ``gabc_verses`` is set: the score,
       then one ``continues`` element per stanza (``tex_verses`` is not rendered).
    3. ``gabc`` is a string and ``tex_verses`` is set: the score, then a trailing
       ``tex`` verse block. ``tex_verses_pdf`` stands in when ``tex_verses`` is empty.
    4. Otherwise just the score.
    """
    raw = row.get('gabc') or ''
    if raw.lstrip().startswith('['):
        try:
            arr = json.loads(raw)
        except ValueError:
            arr = None
        if isinstance(arr, list):
            els = [[el[0], el[1], dict(_opts(el))] for el in arr
                   if isinstance(el, (list, tuple)) and len(el) >= 2 and isinstance(el[1], str)]
            verses = row.get('gabc_verses')
            last = max((i for i, el in enumerate(els) if el[0] == 'gabc'), default=None)
            if verses and verses.strip() and last is not None:
                els[last + 1:last + 1] = split_gabc_verses(verses)
            tail = _tex_verse_element(row)
            if tail:
                els.append(tail)
            return els

    els = [[kind, content, {}] for kind, content in gabc_elements(raw) if content.strip()]
    gabc_verses = row.get('gabc_verses')
    if gabc_verses and gabc_verses.strip():
        els += split_gabc_verses(gabc_verses)
    else:
        tail = _tex_verse_element(row)
        if tail:
            els.append(tail)
    return els


def _tex_verse_element(row: Mapping) -> list | None:
    """The trailing ``tex`` verse block: ``tex_verses``, else its PDF reconstruction."""
    tex_verses = row.get('tex_verses')
    tex_verses_pdf = row.get('tex_verses_pdf')
    if tex_verses and tex_verses.strip():
        return ['tex', tex_verses, {'verse': 2}]
    if tex_verses_pdf and tex_verses_pdf.strip():
        return ['tex', tex_verses_pdf, {'verse': 2, 'reconstructed': True}]
    return None


def load_elements(value) -> list[list]:
    """An element list from a DB value: JSON text/bytes, an already-decoded list, or NULL."""
    if value is None:
        return []
    if isinstance(value, (bytes, bytearray)):
        value = value.decode('utf-8')
    if isinstance(value, str):
        value = json.loads(value) if value.strip() else []
    return [list(el) for el in value]


def first_verse_only(elements: list) -> list:
    """The elements GregoBase's "1st verse only" prints: no ``verse``, or ``verse == 1``."""
    return [el for el in elements if _opts(el).get('verse', 1) == 1]


def _split_header(content: str) -> tuple[str, str]:
    parts = content.split('%%')
    return (parts[0].strip(), parts[-1].strip()) if len(parts) > 1 else ('', content.strip())


def elements_gabc_body(elements: list, first_verse: bool = False) -> str:
    """
    The single GABC body to engrave: every ``gabc`` element in order, joined by
    newlines, each new score without its header (``continues`` elements have none
    to strip). ``tex`` elements are dropped, as the web renderer has no TeX.
    """
    if first_verse:
        elements = first_verse_only(elements)
    pieces = []
    for el in elements:
        if el[0] != 'gabc':
            continue
        body = el[1].strip() if _opts(el).get('continues') else _split_header(el[1])[1]
        if body:
            pieces.append(body)
    return '\n'.join(pieces)


def elements_gabc_header(elements: list) -> str:
    """The GABC header (before ``%%``) of the first score, or ``''``."""
    for el in elements:
        if el[0] == 'gabc' and not _opts(el).get('continues'):
            return _split_header(el[1])[0]
    return ''


def elements_verses_html(elements: list, first_verse: bool = False) -> str | None:
    """
    The text verses set under the score, as safe HTML: every ``tex`` element that
    has a ``verse`` (TeX tweaks and rubrics between scores have none, and the web
    view has never shown them). None if there are none.
    """
    if first_verse:
        elements = first_verse_only(elements)
    out = [tex_to_html(el[1]) for el in elements if el[0] == 'tex' and 'verse' in _opts(el)]
    out = [h for h in out if h]
    return '<br>'.join(out) or None
