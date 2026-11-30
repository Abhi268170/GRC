"""Pre-assessment intake. The run starts on the documents card: the person uploads up to five
records (the kinds the assessment asks for are listed on the card), or continues without any.
Then, in one background job:
1. the run's questions are tailored (wording, order, proposed N/A) from the company profile and
   the documents' summaries;
2. the documents are rated against every requirement of the assessment (the prefill), so the
   domains open with AI suggestions a person confirms.

Runs started before the documents card may still carry the earlier questionnaire's answers;
tailoring uses them too. Tailoring can never add or remove questions; proposed N/A is only a
suggestion the user confirms."""

import logging
import uuid
from collections import Counter

import ai_contracts as contracts
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import tenant_of
from app.models import AssessmentRun, AssessmentVersion, Evidence, RunDomain, RunQuestion
from app.services import ai, cross_analysis
from app.services.runs import company_contract, load_run_scope

log = logging.getLogger("intake")
MAX_DOCUMENTS = 5
MAX_RECORDS = 8


async def records_for(db: AsyncSession, run: AssessmentRun) -> list[str]:
    """The kinds of records shown on the documents card. An assessment built before the card has
    none written, so the evidence its requirements name most often is used instead."""
    version = await db.get(AssessmentVersion, run.assessment_version_id)
    if version.records:
        return list(version.records)
    scope = await load_run_scope(db, run.assessment_version_id)
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for d in scope.domains:
        for r in d.requirements:
            for e in r.evidence:
                key = " ".join(e.split()).lower()
                if key and len(key) <= 80:
                    counts[key] += 1
                    names.setdefault(key, " ".join(e.split()))
    return [names[k] for k, _ in counts.most_common(MAX_RECORDS)]


async def documents(db: AsyncSession, run: AssessmentRun) -> list[Evidence]:
    """The documents uploaded on the documents card: every file of the run while it is in its intake."""
    return list((await db.execute(select(Evidence).where(Evidence.run_id == run.id).order_by(Evidence.created_at))).scalars())


async def generate_intake(db: AsyncSession, run_id: uuid.UUID) -> dict:
    run = await db.get(AssessmentRun, run_id)
    scope = await load_run_scope(db, run.assessment_version_id)
    result = await ai.call(
        "/intake/questions",
        contracts.IntakeIn(company=await company_contract(db), domains=[d.contract() for d in scope.domains]),
        contracts.IntakeQuestions, ai.UsageTag("intake", tenant_of(db), run.id))
    run.intake_summary = {"status": "ready", "questions": [q.model_dump() for q in result.questions], "answers": {}}
    await db.flush()
    return {"questions": len(result.questions)}


async def tailor(db: AsyncSession, run_id: uuid.UUID) -> dict:
    run = await db.get(AssessmentRun, run_id)
    intake = dict(run.intake_summary or {})
    answers = [contracts.IntakeAnswer(question=q["text"], answer=intake.get("answers", {}).get(q["id"]) or None)
               for q in intake.get("questions", [])]
    docs = [ev for eid in intake.get("document_ids", []) if (ev := await db.get(Evidence, uuid.UUID(eid)))
            and ev.run_id == run.id and ev.processing_status == "ready"]

    domains = (await db.execute(select(RunDomain).where(RunDomain.run_id == run.id))).scalars().all()
    scope = await load_run_scope(db, run.assessment_version_id)
    name_of = {d.avd_id: d.name for d in scope.domains}
    keyed: dict[str, RunQuestion] = {}
    tailor_domains = []
    n = 0
    for rd in sorted(domains, key=lambda x: [d.avd_id for d in scope.domains].index(x.assessment_version_domain_id)):
        qs = (await db.execute(select(RunQuestion).where(RunQuestion.run_domain_id == rd.id, RunQuestion.kind == "base")
                               .order_by(RunQuestion.sort_order))).scalars().all()
        questions = []
        for q in qs:
            n += 1
            keyed[f"Q{n}"] = q
            questions.append(contracts.KeyedQuestion(key=f"Q{n}", text=q.text))
        tailor_domains.append(contracts.TailorDomainIn(name=name_of[rd.assessment_version_domain_id], questions=questions))

    result = await ai.call(
        "/intake/tailor",
        contracts.TailorIn(company=await company_contract(db), intake=answers,
                           documents=[f"{ev.filename}: {ev.summary or ''}" for ev in docs], domains=tailor_domains),
        contracts.Tailoring, ai.UsageTag("tailoring", tenant_of(db), run.id))

    for tq in result.questions:
        q = keyed.get(tq.key)
        if q is None:
            continue
        if tq.text.strip():
            q.text = tq.text.strip()
        q.proposed_na = bool(tq.propose_na and tq.na_reason)
        q.proposed_na_reason = tq.na_reason if q.proposed_na else None
    # Apply order only when a domain's ordering is a permutation of its own questions.
    for td in result.domains:
        own = {k for k, q in keyed.items() if name_of.get(_domain_avd(domains, q.run_domain_id)) == td.domain}
        if set(td.question_keys_in_order) == own and len(td.question_keys_in_order) == len(own):
            for i, k in enumerate(td.question_keys_in_order):
                keyed[k].sort_order = i * 10

    intake["context_summary"] = result.context_summary
    out = {"tailored": len(result.questions), "proposed_na": sum(1 for q in keyed.values() if q.proposed_na)}

    if docs:
        # Saved first, so the page can say the documents are being rated and the rating sees the summary.
        run.intake_summary = {**intake, "status": "prefilling"}
        await db.commit()
        try:
            prefill = await cross_analysis.analyze(db, run.id, {"source": "documents", "evidence_ids": [str(ev.id) for ev in docs]},
                                                   before_start=True)
            out["prefilled"] = len(prefill.get("updated", []))
            intake["prefilled"] = out["prefilled"]
        except ai.AIError as e:  # the assessment can still be answered; the documents stay attached to the run
            await db.rollback()
            run = await db.get(AssessmentRun, run_id)
            log.warning("prefill for run %s failed: %s", run_id, e)
            intake["prefill_error"] = str(e)

    intake["status"] = "tailored"
    run.intake_summary = intake
    run.status = "in_progress"
    await db.flush()
    return out


def _domain_avd(domains: list[RunDomain], run_domain_id: uuid.UUID) -> uuid.UUID | None:
    return next((d.assessment_version_domain_id for d in domains if d.id == run_domain_id), None)
