"""Writing an assessment's questions: hand-written questions survive regeneration, and one question
can be regenerated on its own. The AI service is replaced by `fake_ai`."""

import uuid
from contextlib import aclosing

import ai_contracts as contracts
from sqlalchemy import select

from app.core.db import ControlSession
from app.models import (
    Assessment,
    AssessmentVersion,
    AssessmentVersionControl,
    AssessmentVersionDomain,
    Control,
    ControlVersion,
    Domain,
    DomainVersion,
    Question,
    QuestionRequirement,
    Requirement,
    RequirementVersion,
)
from app.services import question_gen
from tests.conftest import super_admin

AI_QUESTION = contracts.DomainQuestion(text="How do you run change management?", what="Changes.", why="Outages.",
                                       how="Say who approves.", documents=["Change log"])


async def draft(questions: list[tuple[str, list[int]]]) -> tuple[uuid.UUID, list[uuid.UUID], list[uuid.UUID]]:
    """A draft assessment with one domain, one control and three requirements, and the given questions
    as (origin, indexes of the requirements linked to it). Returns the version, requirement and question ids."""
    async with ControlSession() as db:
        domain = (await db.execute(select(Domain).where(Domain.abbreviation == "IAM"))).scalar_one()
        domain_version = (await db.execute(select(DomainVersion).where(DomainVersion.domain_id == domain.id))).scalar_one()
        control = Control(code=f"T{uuid.uuid4().hex[:6].upper()}")
        db.add(control)
        await db.flush()
        cv = ControlVersion(control_id=control.id, domain_id=domain.id, version=1, status="published", title="Change control",
                            key_requirement="Changes are controlled.")
        db.add(cv)
        await db.flush()
        reqs = []
        for n in range(3):
            req = Requirement(control_id=control.id, code=f"{control.code}-R0{n + 1}")
            db.add(req)
            await db.flush()
            rv = RequirementVersion(requirement_id=req.id, control_version_id=cv.id, statement=f"Requirement number {n + 1}.",
                                    guidance="Keep a record.", sort_order=n, action_templates=[], risk_templates=[])
            db.add(rv)
            reqs.append(rv)
        a = Assessment(code=f"QG-{uuid.uuid4().hex[:6].upper()}")
        db.add(a)
        await db.flush()
        av = AssessmentVersion(assessment_id=a.id, version=1, status="draft", title="Question test", records=["Change log"])
        db.add(av)
        await db.flush()
        avd = AssessmentVersionDomain(assessment_version_id=av.id, domain_version_id=domain_version.id, sort_order=0)
        db.add(avd)
        await db.flush()
        db.add(AssessmentVersionControl(assessment_version_id=av.id, control_version_id=cv.id, assessment_version_domain_id=avd.id, sort_order=0))
        ids = []
        for i, (origin, linked) in enumerate(questions):
            q = Question(assessment_version_id=av.id, assessment_version_domain_id=avd.id, text=f"{origin} question {i}",
                         sort_order=i, origin=origin)
            db.add(q)
            await db.flush()
            for n in linked:
                db.add(QuestionRequirement(question_id=q.id, requirement_version_id=reqs[n].id, source="manual"))
            ids.append(q.id)
        await db.commit()
        return av.id, [r.id for r in reqs], ids


async def links(question_id: uuid.UUID) -> set[uuid.UUID]:
    async with ControlSession() as db:
        return set((await db.execute(select(QuestionRequirement.requirement_version_id)
                                     .where(QuestionRequirement.question_id == question_id))).scalars())


def answer(fake_ai) -> None:
    fake_ai.replies["/questions/generate"] = AI_QUESTION
    fake_ai.replies["/assessment/records"] = contracts.RecordList(records=["Change log"])


def asked_for(fake_ai) -> list[int]:
    """How many requirements each question generation request was about."""
    return [sum(len(c.requirements) for c in body.domain.controls) for path, body in fake_ai.calls if path == "/questions/generate"]


async def test_regenerate_all_keeps_hand_written_questions_and_replaces_ai_ones(prepared, fake_ai):
    vid, reqs, (manual, ai_written, edited) = await draft([("manual", [0]), ("ai_generated", [0, 1, 2]), ("ai_generated_edited", [1])])
    answer(fake_ai)
    async with ControlSession() as db:
        await question_gen.generate(db, vid, "all")
        await db.commit()
        rows = {q.id: q for q in (await db.execute(select(Question).where(Question.assessment_version_id == vid))).scalars()}

    assert manual in rows and rows[manual].text == "manual question 0" and rows[manual].origin == "manual"
    assert await links(manual) == {reqs[0]}
    assert ai_written not in rows and edited not in rows
    [new] = [q for q in rows.values() if q.origin == "ai_generated"]
    assert new.text == AI_QUESTION.text
    assert await links(new.id) == {reqs[1], reqs[2]}  # what the hand-written question leaves
    assert asked_for(fake_ai) == [2]
    assert [body.part_of_domain for path, body in fake_ai.calls if path == "/questions/generate"] == [True]


async def test_rewriting_uncovered_requirements_never_overwrites_a_hand_written_question(prepared, fake_ai):
    vid, reqs, (manual,) = await draft([("manual", [0])])
    answer(fake_ai)
    async with ControlSession() as db:
        await question_gen.generate(db, vid, "uncovered")
        await db.commit()
        rows = (await db.execute(select(Question).where(Question.assessment_version_id == vid))).scalars().all()

    assert {q.id: q.text for q in rows}[manual] == "manual question 0"
    assert await links(manual) == {reqs[0]}
    [new] = [q for q in rows if q.id != manual]
    assert new.origin == "ai_generated" and await links(new.id) == {reqs[1], reqs[2]}


async def test_a_domain_fully_covered_by_hand_is_left_alone(prepared, fake_ai):
    vid, _, (manual,) = await draft([("manual", [0, 1, 2])])
    answer(fake_ai)
    async with ControlSession() as db:
        await question_gen.generate(db, vid, "all")
        await db.commit()
        rows = (await db.execute(select(Question).where(Question.assessment_version_id == vid))).scalars().all()
    assert [q.id for q in rows] == [manual]
    assert asked_for(fake_ai) == []


async def test_one_question_is_regenerated_for_its_own_requirements(prepared, fake_ai):
    vid, reqs, (manual, other) = await draft([("manual", [0, 2]), ("ai_generated", [1])])
    answer(fake_ai)
    c = await super_admin()
    async with aclosing(c):
        r = await c.post(f"/assessments/questions/{manual}/regenerate")
    assert r.status_code == 200, r.text
    questions = {q["id"]: q for d in r.json()["domains"] for q in d["questions"]}
    assert questions[str(manual)]["text"] == AI_QUESTION.text
    assert questions[str(manual)]["help"]["documents"] == ["Change log"]
    assert questions[str(manual)]["origin"] == "manual"
    assert questions[str(other)]["text"] == "ai_generated question 1"
    assert await links(manual) == {reqs[0], reqs[2]}
    assert asked_for(fake_ai) == [2]
    assert fake_ai.calls[0][1].existing_question is None and fake_ai.calls[0][1].part_of_domain


async def test_a_question_without_requirements_cannot_be_regenerated(prepared, fake_ai):
    _, _, (q,) = await draft([("manual", [])])
    c = await super_admin()
    async with aclosing(c):
        r = await c.post(f"/assessments/questions/{q}/regenerate")
    assert r.status_code == 409
    assert asked_for(fake_ai) == []
