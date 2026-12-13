import json

from gabc_tools.elements import (
    elements_gabc_body, elements_gabc_header, elements_verses_html, first_verse_only,
    load_elements, split_gabc_verses, to_elements,
)

BODY = '(c4) Ve(f)ni(g) (::)'
VERSES = '2. Os,(e) lin(g)gua (::) \n3. Prae(e)sta (::) \nA(ded)men.(cd..) (::)'


def test_plain_string_is_one_gabc_element():
    assert to_elements({'gabc': BODY}) == [['gabc', BODY, {}]]
    assert to_elements({'gabc': json.dumps(BODY)}) == [['gabc', BODY, {}]]
    assert to_elements({'gabc': ''}) == []


def test_array_keeps_order_and_options():
    arr = [['tex', '\\vspace{1mm}', {}], ['gabc', BODY, {'annotation_prefix': 'x'}], ['gabc', 'B(f)']]
    els = to_elements({'gabc': json.dumps(arr)})
    assert els == [['tex', '\\vspace{1mm}', {}], ['gabc', BODY, {'annotation_prefix': 'x'}], ['gabc', 'B(f)', {}]]


def test_array_verses_follow_last_gabc_element_and_tex_verses_close():
    # GregoBase's render order for lists since upstream issue #20 (2026-12-13)
    arr = [['tex', '\\vspace{1mm}'], ['gabc', BODY], ['tex', 'rubric']]
    els = to_elements({'gabc': json.dumps(arr), 'gabc_verses': VERSES, 'tex_verses': 'text'})
    assert els == [
        ['tex', '\\vspace{1mm}', {}],
        ['gabc', BODY, {}],
        ['gabc', '2. Os,(e) lin(g)gua (::)', {'verse': 2, 'continues': True}],
        ['gabc', '3. Prae(e)sta (::) \nA(ded)men.(cd..) (::)', {'verse': 3, 'continues': True}],
        ['tex', 'rubric', {}],
        ['tex', 'text', {'verse': 2}],
    ]
    assert elements_gabc_body(els, first_verse=True) == BODY


def test_gabc_verses_split_per_stanza_and_beat_tex_verses():
    els = to_elements({'gabc': BODY, 'gabc_verses': VERSES, 'tex_verses': 'ignored'})
    assert els == [
        ['gabc', BODY, {}],
        ['gabc', '2. Os,(e) lin(g)gua (::)', {'verse': 2, 'continues': True}],
        ['gabc', '3. Prae(e)sta (::) \nA(ded)men.(cd..) (::)', {'verse': 3, 'continues': True}],
    ]
    assert elements_gabc_body(els) == BODY + '\n2. Os,(e) lin(g)gua (::)\n3. Prae(e)sta (::) \nA(ded)men.(cd..) (::)'
    assert elements_gabc_body(els, first_verse=True) == BODY
    assert elements_verses_html(els) is None


def test_unnumbered_or_gapped_verses_stay_one_element():
    assert split_gabc_verses('Al(f)le(g) (::)') == [['gabc', 'Al(f)le(g) (::)', {'verse': 2, 'continues': True}]]
    assert len(split_gabc_verses('2. A(f) (::) 4. B(g) (::)')) == 1


def test_tex_verses_then_reconstruction():
    els = to_elements({'gabc': BODY, 'tex_verses': '2.~text'})
    assert els[-1] == ['tex', '2.~text', {'verse': 2}]
    assert elements_verses_html(els) == '2. text'
    assert elements_verses_html(els, first_verse=True) is None
    els = to_elements({'gabc': BODY, 'tex_verses': ' ', 'tex_verses_pdf': '2.~pdf'})
    assert els[-1] == ['tex', '2.~pdf', {'verse': 2, 'reconstructed': True}]


def test_header_comes_from_first_score_and_is_stripped_from_body():
    raw = 'name:Ky;\nmode:1;\n%%\n(c4) Ky(f)'
    els = to_elements({'gabc': raw})
    assert elements_gabc_header(els) == 'name:Ky;\nmode:1;'
    assert elements_gabc_body(els) == '(c4) Ky(f)'
    assert elements_gabc_header(to_elements({'gabc': BODY})) == ''


def test_tex_without_verse_is_not_shown():
    els = [['tex', 'rubric', {}], ['gabc', BODY, {}]]
    assert elements_verses_html(els) is None
    assert elements_gabc_body(els) == BODY


def test_load_and_first_verse():
    els = load_elements(json.dumps([['gabc', BODY, {}], ['gabc', 'x', {'verse': 2}], ['gabc', 'y', {'verse': 1}]]))
    assert first_verse_only(els) == [['gabc', BODY, {}], ['gabc', 'y', {'verse': 1}]]
    assert load_elements(None) == [] and load_elements(b'[]') == []
