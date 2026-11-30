"""Question cards: a domain's questions answered on cards instead of in a conversation.

A question's card has the question, its help, a box for the answer in the person's own words, and
documents. One submission settles the question: the AI service rates every requirement the question
covers from that answer and those documents, in one call, and nothing is asked afterwards. Where the
answer says little, the rating is low and its rationale says what was missing.

AI ratings are always `ai_suggested`; people confirm or change them in the panel. A rating a person
has already given or confirmed is never touched."""

import logging
import uuid
from dataclasses import dataclass

import ai_contracts as contracts
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import tenant_of
from app.models import (
    AppUser,
    AssessmentRun,
    Conversation,
    EvaluationCitation,
    Evidence,
    RequirementEvaluation,
    Response,
    ResponseEvidence,
    RunDomain,
    RunQuestion,
)
from app.services import ai
from app.services.runs import company_contract, current_question, evaluations_by_req, load_run_scope, now, question_requirements

log = logging.getLogger("cards")

CONFIRMED = ("verified", "overridden")  # a person rated or confirmed it: the AI never changes it
NOT_COVERED = "The answer didn't cover this, so it is rated as not in place. Add detail to the requirement, or rate it yourself."


@dataclass
class Outcome:
    rated: list[str]  # keys of the requirements that got a suggestion
    cross: dict       # payload for the background check against the rest of the assessment


async def retire_follow_ups(db: AsyncSession, rd: RunDomain) -> bool:
    """Close follow-up questions left open by the earlier conversation: cards don't ask any, and an open
    one would keep the next question from coming up. Returns whether anything changed."""
    left = (await db.execute(select(RunQuestion).where(
        RunQuestion.run_domain_id == rd.id, RunQuestion.kind == "follow_up", RunQuestion.status == "pending"))).scalars().all()
    for rq in left:
        rq.status = "answered"
    await db.flush()
    return bool(left)


async def submit(db: AsyncSession, run: AssessmentRun, rd: RunDomain, user: AppUser, question_id: uuid.UUID,
                 text: str, evidence: list[Evidence]) -> Outcome:
    """Rate the open question from the answer and the documents, save the answer, and close the question.
    Changes are flushed, not committed; the caller commits."""
    # One submission at a time per domain. The conversation row is the domain's lock.
    try:
        (await db.execute(select(Conversation.id).where(Conversation.run_domain_id == rd.id).with_for_update(nowait=True))).first()
    except DBAPIError as e:
        await db.rollback()
        raise HTTPException(409, "Your previous answer is still being read. Wait a moment and try again.") from e

    await retire_follow_ups(db, rd)
    rq = await current_question(db, rd)
    if rq is None:
        raise HTTPException(409, "Every question in this domain is answered. Add detail or change a rating in the panel instead.")
    if rq.id != question_id:
        raise HTTPException(409, "This card has changed. Reload the page and answer it again.")
    text = text.strip()
    if not text and not evidence:
        raise HTTPException(422, "Write an answer or attach a document")

    scope = await load_run_scope(db, run.assessment_version_id)
    req_ids = await question_requirements(db, scope, rq)
    evals = await evaluations_by_req(db, run.id)
    to_rate = [r for r in req_ids if not ((e := evals.get(r)) is not None and e.status in CONFIRMED)]

    by_req: dict[uuid.UUID, contracts.CrossRating] = {}
    if to_rate:
        domain = next(d for d in scope.domains if d.avd_id == rd.assessment_version_domain_id)
        result = await ai.call(
            "/card/rate",
            contracts.CardRateIn(
                company=await company_contract(db, run), domain=domain.contract(), question=rq.text,
                requirement_keys=[scope.by_id[r].key for r in to_rate], text=text or None,
                existing={scope.by_id[r].key: contracts.ExistingSuggestion(rating=e.rating, is_na=e.is_na, rationale=e.rationale or "")
                          for r in to_rate if (e := evals.get(r)) is not None and e.status == "ai_suggested"},
                evidence=[contracts.EvidenceFile(id=str(ev.id), filename=ev.filename, summary=ev.summary, text=ev.extracted_text)
                          for ev in evidence]),
            contracts.CardRating, ai.UsageTag("card", tenant_of(db), run.id))
        for item in result.ratings:
            req = scope.by_key.get(item.requirement)
            na = bool(item.not_applicable)
            valid = (na and (item.na_reason or "").strip()) or (not na and item.rating is not None and 0 <= item.rating <= 4)
            if req is not None and req.id in to_rate and valid:
                by_req[req.id] = item

    # Re-read and lock the ratings: a person may have rated a requirement in the panel while the model worked.
    fresh = {e.requirement_version_id: e for e in (await db.execute(
        select(RequirementEvaluation).where(RequirementEvaluation.run_id == run.id)
        .with_for_update().execution_options(populate_existing=True))).scalars()}
    files = {str(ev.id) for ev in evidence}
    saved: list[RequirementEvaluation] = []
    for rid in to_rate:
        ev = fresh.get(rid)
        if ev is not None and ev.status in CONFIRMED:
            continue
        item = by_req.get(rid)
        if item is None and ev is not None and ev.status == "ai_suggested":
            continue  # left out by the model: the earlier suggestion (from documents or another answer) stands
        if ev is None:
            ev = RequirementEvaluation(run_id=run.id, requirement_version_id=rid, rationale="")
            db.add(ev)
        if item is None:  # every requirement of the card gets a suggestion: the one the model left out is not in place
            ev.rating, ev.is_na, ev.na_reason, ev.rationale = 0, False, None, NOT_COVERED
        else:
            na = bool(item.not_applicable)
            ev.rating, ev.is_na, ev.na_reason, ev.rationale = (None if na else item.rating), na, (item.na_reason if na else None), item.rationale
        ev.ai_rating, ev.ai_is_na, ev.status, ev.verified_by, ev.verified_at = ev.rating, ev.is_na, "ai_suggested", None, None
        await db.flush()
        # Citations of this card's files are written again below; files cited earlier (for example the
        # documents read before the start) stay cited.
        await db.execute(delete(EvaluationCitation).where(EvaluationCitation.evaluation_id == ev.id,
                                                          EvaluationCitation.evidence_id.in_([uuid.UUID(f) for f in files])))
        for eid in dict.fromkeys(item.evidence_ids if item else []):
            if eid in files:
                db.add(EvaluationCitation(evaluation_id=ev.id, evidence_id=uuid.UUID(eid), excerpt=item.quote))
        saved.append(ev)

    resp = (await db.execute(select(Response).where(Response.run_question_id == rq.id))).scalar_one_or_none()
    if resp is None:
        resp = Response(run_id=run.id, run_question_id=rq.id, answered_by=user.id)
        db.add(resp)
    resp.answer_text, resp.is_na, resp.na_reason = text or None, False, None
    resp.answered_by, resp.answered_at, resp.updated_at = user.id, now(), now()
    rq.status = "answered"
    await db.flush()
    for ev in evidence:
        if await db.get(ResponseEvidence, (resp.id, ev.id)) is None:
            db.add(ResponseEvidence(response_id=resp.id, evidence_id=ev.id))
    for ev_row in saved:
        cited = (await db.execute(select(EvaluationCitation.id).where(
            EvaluationCitation.evaluation_id == ev_row.id, EvaluationCitation.response_id == resp.id))).first()
        if not cited:
            db.add(EvaluationCitation(evaluation_id=ev_row.id, response_id=resp.id))
    if rd.status == "not_started":
        rd.status = "in_progress"
    await db.flush()
    keys = [scope.by_id[e.requirement_version_id].key for e in saved]
    log.info("card run=%s domain=%s rated=%s", run.id, rd.id, keys)
    return Outcome(rated=keys, cross={"source": "chat", "text": text, "evidence_ids": [str(ev.id) for ev in evidence]})
