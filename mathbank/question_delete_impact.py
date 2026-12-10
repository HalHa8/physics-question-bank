"""Calculate the impact of manual question deletion.

The impact preview adapts WSJ-Ray's reviewed deletion design in PR #23.
https://github.com/JudgePeach/math-question-bank/pull/23
"""

from collections import defaultdict
import hashlib
import json

from fastapi import HTTPException
from sqlalchemy import and_, func, select

from mathbank.database import Paper, PaperQuestion, Question, QuestionReference
from mathbank.question_types import EXAM_19_STARTS, paper_type_order


def question_or_404(db, question_id):
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="未找到对应的题目")
    return question


def affected_paper_totals(db, question_id):
    affected = select(PaperQuestion.paper_id).where(PaperQuestion.question_id == question_id)
    return (
        db.query(Paper, func.coalesce(func.sum(PaperQuestion.score), 0))
        .outerjoin(PaperQuestion, and_(
            PaperQuestion.paper_id == Paper.id,
            PaperQuestion.question_id != question_id,
        ))
        .filter(Paper.id.in_(affected))
        .group_by(Paper.id)
        .order_by(Paper.id)
        .all()
    )


def _paper_question_numbers(paper, items, question_types):
    sections = defaultdict(list)
    for slot, question_type, has_stem in items:
        if has_stem:
            sections[question_type or "single_choice"].append(slot.id)

    order = paper_type_order(
        sections, paper.paper_type, question_types, paper.to_dict()["section_order"],
    )
    numbers = {}
    next_number = 1
    for question_type in order:
        if paper.paper_type == "exam_19":
            next_number = EXAM_19_STARTS[question_type]
        for slot_id in sections.get(question_type, ()):
            numbers[slot_id] = next_number
            next_number += 1
    return numbers


def _paper_impacts(db, question_id, paper_totals, question_types):
    if not paper_totals:
        return []

    # Read the other items to account for saved section order, fixed Gaokao
    # numbering and gaps in order_index left by an earlier deletion.
    affected = select(PaperQuestion.paper_id).where(PaperQuestion.question_id == question_id)
    has_stem = func.trim(Question.content, " \t\n\r\f\v\u00a0\u3000\ufeff") != ""
    slots = (
        db.query(PaperQuestion, Question.question_type, has_stem)
        .join(Question, Question.id == PaperQuestion.question_id)
        .filter(PaperQuestion.paper_id.in_(affected))
        .order_by(PaperQuestion.paper_id, PaperQuestion.order_index, PaperQuestion.id)
    )
    items_by_paper = defaultdict(list)
    for slot, question_type, has_stem in slots:
        items_by_paper[slot.paper_id].append((slot, question_type, has_stem))

    impacts = []
    for paper, total_after in paper_totals:
        items = items_by_paper[paper.id]
        numbers = _paper_question_numbers(paper, items, question_types)
        impacts.append({
            "paper_id": paper.id,
            "title": paper.title,
            "total_before": paper.total_score,
            "total_after": int(total_after),
            "questions": [
                {"number": numbers.get(slot.id), "position": position, "score": slot.score or 0}
                for position, (slot, _, _) in enumerate(items, 1)
                if slot.question_id == question_id
            ],
        })
    return impacts


def delete_impact(db, question, paper_totals, question_types, seq_num):
    papers = _paper_impacts(db, question.id, paper_totals, question_types)
    references = (
        db.query(QuestionReference.source_question_id, QuestionReference.field,
                 QuestionReference.start, QuestionReference.end, QuestionReference.field_sha256)
        .filter(QuestionReference.target_question_id == question.id,
                QuestionReference.source_question_id != question.id)
        .order_by(QuestionReference.id)
        .all()
    )
    # Only the digest leaves the service. Include diagrams, knowledge points
    # and every textbook mapping so concurrent changes invalidate the preview.
    curricula = {row.version_code: row.sub_knowledge for row in question.curriculum_mappings}
    revision_data = [
        question.to_dict(sub_knowledge=curricula), seq_num, papers, [tuple(row) for row in references],
    ]
    revision = hashlib.sha256(
        json.dumps(revision_data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "seq_num": seq_num,
        "papers": papers,
        "reference_count": len(references),
        "referencing_question_count": len({row.source_question_id for row in references}),
        "revision": revision,
    }
