"""Finite, physical answer space can continue across paper pages."""
from io import BytesIO
import os

from docx import Document
from docx.enum.text import WD_LINE_SPACING
import pytest

from mathbank.paper_layout import SOLUTION_LINE_BP, SOLUTION_LINE_CM, item_solution_space_cm, normalize_solution_space_cm
from mathbank.paper_helper import build_latex_document, compile_tex_to_pdf
from mathbank.word_export_helper import build_word_document
from test_paper_pagination_regressions import _node, _section


def question(number, space):
    return {'question': {'id': number, 'question_type': 'detailed_answer',
        'content': f'QUESTIONMARK{number} 小车受到 2.0 N 向右的力，说明加速度方向。', 'image_paths': []},
        'score': 10, 'solution_space': space}


@pytest.mark.parametrize('value,expected', [('30',30),('35',30),('-1',0),('17.5',17.5),
    (float('nan'),0),(float('inf'),0),('invalid',0)])
def test_space_limits_are_finite_and_explicit_zero_overrides_old_question_value(value, expected):
    assert normalize_solution_space_cm(value) == expected
    assert item_solution_space_cm({'solution_space':0}, {'solution_space':7}) == 0


def test_splittable_answer_space_uses_remaining_page_instead_of_expanding_question():
    _node("global.window={};\n" + _section('function paginatePaperBlocksByHeight(', 'function getPaperBlockOuterHeight(') + r'''
const assert=require('node:assert/strict');
const blocks=[{type:'section_title',qType:'detailed_answer',height:40},
 {type:'question',qType:'detailed_answer',questionId:1,height:1234,spaceHeight:1134,minimumFirstSpaceHeight:0},
 {type:'question',qType:'detailed_answer',questionId:2,height:100}];
const pages=paginatePaperBlocksByHeight(blocks,900,1000);
assert.equal(pages.length,2);
assert.deepEqual(pages.flat().filter(x=>x.type==='question').map(x=>x.questionId),[1,2]);
assert.ok(pages.every((p,i)=>p.reduce((h,b)=>h+b.height,0)<=(i?1000:900)));
const first=pages[0][1];assert.equal(first.allocatedSpaceHeight,760);
assert.equal(first.allocatedSpaceHeight+pages[1][0].height,1134);
// A real embedded figure stays intact at the top of the first answer space.
blocks[1].minimumFirstSpaceHeight=300;
const withFigure=paginatePaperBlocksByHeight(blocks,300,1000);
const owner=withFigure.flat().find(x=>x.questionId===1&&x.type==='question');
assert.ok(owner.allocatedSpaceHeight>=300);
assert.equal(withFigure.flat().filter(x=>x.type==='question').length,2);
''')


def test_word_long_space_is_exact_height_paragraphs_without_unbreakable_huge_spacing():
    data, _ = build_word_document('留白验证','','quiz',[question(1,'30'),question(2,'0')],
                                  show_secret=False,show_notice=False)
    doc = Document(BytesIO(data))
    blanks = [p for p in doc.paragraphs if not p.text
        and p.paragraph_format.line_spacing_rule == WD_LINE_SPACING.EXACTLY]
    assert sum(p.paragraph_format.line_spacing.cm for p in blanks) == pytest.approx(30, abs=.02)
    assert all(p.paragraph_format.line_spacing.cm <= 2.01 for p in blanks)
    assert all(not p.paragraph_format.keep_with_next for p in blanks)
    assert all(not p.paragraph_format.space_after for p in blanks)
    assert 'QUESTIONMARK1' in '\n'.join(p.text for p in doc.paragraphs)
    assert 'QUESTIONMARK2' in '\n'.join(p.text for p in doc.paragraphs)


@pytest.mark.skipif(os.environ.get('MATHBANK_TEST_SPACING_NATIVE')!='1',reason='opt-in native XeLaTeX row height')
def test_native_pdf_each_added_line_moves_the_next_question_by_the_shared_height():
    import pymupdf
    positions = []
    for lines in (2, 8):
        first = {**question(1, 30), 'solution_space_lines': lines}
        assert item_solution_space_cm(first, {}) == pytest.approx(lines * SOLUTION_LINE_CM)
        tex = build_latex_document('逐行留白检查', '', 'quiz', [first, question(2, 0)],
                                   show_secret=False, show_notice=False)
        pdf, log = compile_tex_to_pdf(tex)
        assert pdf, log
        with pymupdf.open(stream=pdf, filetype='pdf') as doc:
            assert len(doc) == 1
            positions.append(doc[0].search_for("QUESTIONMARK2")[0].y0)
    assert positions[1] - positions[0] == pytest.approx(6 * SOLUTION_LINE_BP, abs=.05)

def test_experiment_docx_uses_one_exact_paragraph_per_requested_line():
    first = question(1, 30)
    first["question"]["question_type"] = "experiment"
    first["solution_space_lines"] = 4
    data, _ = build_word_document("电流测量", "", "quiz", [first], show_secret=False, show_notice=False)
    doc = Document(BytesIO(data))
    rows = [p for p in doc.paragraphs if not p.text
            and p.paragraph_format.line_spacing_rule == WD_LINE_SPACING.EXACTLY]
    assert len(rows) == 4
    assert all(p.paragraph_format.line_spacing.cm == pytest.approx(SOLUTION_LINE_CM, abs=.01) for p in rows)
