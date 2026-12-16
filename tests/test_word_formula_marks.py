from io import BytesIO
import zipfile
import xml.etree.ElementTree as ET

import pytest

from mathbank.docx_helper import extract_docx_markdown
from mathbank.docx_source_scopes import verify_source_review_evidence
from mathbank.omml_helper import omml_element_to_latex, normalize_word_formula_latex


M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'


def run(text):
    return '<m:r><m:t>' + text + '</m:t></m:r>'


def convert(body):
    diagnostics = {}
    element = ET.fromstring(f'<m:oMath xmlns:m="{M}">{body}</m:oMath>')
    output = omml_element_to_latex(element, diagnostics)
    return normalize_word_formula_latex(output, diagnostics), diagnostics


def multi_delimiter(props):
    return ('<m:d><m:dPr>' + props + '</m:dPr><m:e>' + run('a')
            + '</m:e><m:e>' + run('b') + '</m:e></m:d>')


def nary(props='', lower='', upper=''):
    return ('<m:nary><m:naryPr>' + props + '</m:naryPr><m:sub>' + run(lower)
            + '</m:sub><m:sup>' + run(upper) + '</m:sup><m:e>' + run('x') + '</m:e></m:nary>')


def radical(props, degree):
    return ('<m:rad><m:radPr>' + props + '</m:radPr><m:deg>' + run(degree)
            + '</m:deg><m:e>' + run('x') + '</m:e></m:rad>')


@pytest.mark.parametrize('props,expected', [
    ('', r'\left(a\middle|b\right)'),
    ('<m:begChr/>', r'\left.a\middle|b\right)'),
    ('<m:endChr/>', r'\left(a\middle|b\right.'),
    ('<m:begChr m:val="{"/><m:endChr/>', r'\left\{a\middle|b\right.'),
    ('<m:sepChr/>', r'\left(ab\right)'),
    ('<m:sepChr m:val=""/>', r'\left(ab\right)'),
    ('<m:sepChr val=";"/>', r'\left(a;b\right)'),
    ('<m:sepChr m:val="‖"/>', r'\left(a\middle\Vert b\right)'),
])
def test_delimiter_marks_distinguish_absence_from_a_suppressed_character(props, expected):
    latex, diagnostics = convert(multi_delimiter(props))
    assert latex == expected
    assert not diagnostics.get('unsupported_omml_tags')


def test_unknown_delimiter_does_not_leave_middle_outside_left_and_right():
    latex, diagnostics = convert(multi_delimiter('<m:begChr m:val="★"/>'))
    assert latex == '{a|b}'
    assert diagnostics['unsupported_omml_tags']


def accent(char=None, props=''):
    if char is not None:
        props = f'<m:chr m:val="{char}"/>' + props
    properties = '<m:accPr>' + props + '</m:accPr>' if props else ''
    return '<m:acc>' + properties + '<m:e>' + run('AB') + '</m:e></m:acc>'


def test_explicit_empty_accent_cannot_invent_a_hat():
    assert convert(accent(props='<m:chr/>')) == convert(accent(''))


@pytest.mark.parametrize('body,expected', [
    (nary(), r'\int x'), (nary('<m:chr/>'), 'x'), (nary('<m:chr m:val=""/>'), 'x'),
    (nary('<m:chr val="∑"/><m:subHide m:val="0"/><m:supHide m:val="false"/>', 'k=1', 'n'),
     r'\sum_{k=1}^{n} x'),
    (nary('<m:chr m:val="∬"/><m:subHide/><m:supHide m:val="1"/>'), r'\iint x'),
    (radical('<m:degHide/>', ''), r'\sqrt{x}'),
    (radical('<m:degHide m:val="0"/>', '3'), r'\sqrt[3]{x}'),
    (radical('', 'n'), r'\sqrt[n]{x}'),
])
def test_omitted_and_empty_operator_and_valid_visible_arguments(body, expected):
    latex, diagnostics = convert(body)
    assert latex == expected
    assert not diagnostics.get('unsupported_omml_tags')


@pytest.mark.parametrize('body,expected', [
    (nary('<m:chr m:val="∑"/><m:subHide/>', 'k=1', 'n'), r'\sum^{n} x'),
    (nary('<m:chr m:val="∑"/><m:supHide m:val="true"/>', 'k=1', 'n'), r'\sum_{k=1} x'),
    (nary('<m:chr m:val="∑"/><m:supHide m:val="future"/>', '', 'n'), r'\sum x'),
    (radical('<m:degHide/>', '3'), r'\sqrt{x}'),
    (radical('<m:degHide m:val="1"/>', '3'), r'\sqrt{x}'),
    (radical('<m:degHide m:val="future"/>', '3'), r'\sqrt{x}'),
    (nary('<m:chr m:val="★"/>', '1', 'n'), ''),
    (nary('<m:chr/>', '1', 'n'), '{}_{1}^{n} x'),
    (multi_delimiter('<m:sepChr m:val="futurePr"/>'), ''),
])
def test_uncertain_marks_and_hidden_arguments_cannot_be_certified(body, expected):
    latex, diagnostics = convert(body)
    assert latex == expected
    assert diagnostics['unsupported_omml_tags']


def group_character(props):
    properties = '' if props is None else '<m:groupChrPr>' + props + '</m:groupChrPr>'
    return '<m:groupChr>' + properties + '<m:e>' + run('a+b') + '</m:e></m:groupChr>'


@pytest.mark.parametrize('props,expected', [
    (None, r'\underbrace{a+b}'),
    ('', r'\underbrace{a+b}'),
    ('<m:pos/>', r'\underbrace{a+b}'),
    ('<m:pos m:val="bot"/>', r'\underbrace{a+b}'),
    ('<m:chr m:val="⏟"/>', r'\underbrace{a+b}'),
    ('<m:chr m:val="︸"/><m:pos m:val="bot"/>', r'\underbrace{a+b}'),
    ('<m:chr m:val="︷"/><m:pos m:val="top"/>', r'\overbrace{a+b}'),
    ('<m:chr m:val="⏞"/><m:pos m:val="top"/>', r'\overbrace{a+b}'),
    ('<m:chr m:val="⏞"/><m:pos m:val="top"/><m:vertJc m:val="bot"/>', r'\overbrace{a+b}'),
    ('<m:chr/>', 'a+b'),
    ('<m:chr m:val=""/><m:pos m:val="top"/>', 'a+b'),
])
def test_group_character_distinguishes_omitted_empty_and_explicit_marks(props, expected):
    latex, diagnostics = convert(group_character(props))
    assert latex == expected
    assert not diagnostics.get('unsupported_omml_tags')


@pytest.mark.parametrize('char', ['←', '→', '↔', '⏜'])
@pytest.mark.parametrize('position', ['', '<m:pos/>', '<m:pos m:val="bot"/>', '<m:pos m:val="top"/>'])
def test_group_character_position_never_turns_other_marks_into_braces(char, position):
    latex, diagnostics = convert(group_character(f'<m:chr m:val="{char}"/>' + position))
    assert latex == 'a+b'
    assert f'groupChr:{char}' in diagnostics['unsupported_omml_tags']


@pytest.mark.parametrize('props', [
    '<m:pos m:val="top"/>',
    '<m:chr m:val="⏟"/><m:pos m:val="top"/>',
    '<m:chr m:val="⏞"/>',
    '<m:chr m:val="⏞"/><m:pos m:val="bot"/>',
    '<m:chr m:val="futurePr"/>',
    '<m:pos m:val="future"/>',
])
def test_unrepresentable_group_character_placement_keeps_review(props):
    latex, diagnostics = convert(group_character(props))
    assert latex == 'a+b'
    assert diagnostics['unsupported_omml_tags']


def test_unrecognized_bar_position_does_not_invent_an_overline():
    latex, diagnostics = convert('<m:bar><m:barPr><m:pos m:val="future"/></m:barPr>'
                                 '<m:e>' + run('x') + '</m:e></m:bar>')
    assert latex == 'x'
    assert diagnostics['unsupported_omml_tags']


def docx(body, suffix="，求值。"):
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        archive.writestr('word/document.xml', f'<w:document xmlns:w="{W}" xmlns:m="{M}"><w:body><w:p><w:r><w:t>1. 已知</w:t></w:r><m:oMath>{body}</m:oMath><w:r><w:t>{suffix}</w:t></w:r></w:p></w:body></w:document>')
    return buffer.getvalue()


@pytest.mark.parametrize("body", [
    nary('<m:subHide/>', '1', 'n'),
    radical('<m:degHide/>', '3'),
    group_character('<m:chr m:val="←"/>'),
])
def test_unrepresentable_physics_formula_retains_original_docx_evidence(tmp_path, body):
    result = extract_docx_markdown(docx(body), output_dir=tmp_path, include_source_review_evidence=True)
    diagnostics = result["diagnostics"]
    assert result["success"] and diagnostics["review_required"] == 1
    assert diagnostics["omml_unsupported"] == 1
    source = ET.fromstring(diagnostics["unsupported_formula_sources"][0]["source"])
    assert ET.tostring(source[0]) == ET.tostring(ET.fromstring(f'<m:oMath xmlns:m="{M}">{body}</m:oMath>')[0])
    proof = verify_source_review_evidence(result["markdown"], diagnostics, result["_source_review_evidence"])
    assert proof["status"] == "ready" and proof["blocks"][0]["has_risk"]


def test_potential_difference_keeps_unit_case_sign_and_significant_figures(tmp_path):
    formula = nary('<m:chr m:val="∮"/>').replace(">x<", ">E<")
    result = extract_docx_markdown(docx(formula, "，电势差为 −2.50 mV。"), output_dir=tmp_path)
    assert result["success"] and r"\oint E" in result["markdown"]
    assert "−2.50 mV" in result["markdown"] and result["diagnostics"]["review_required"] == 0
