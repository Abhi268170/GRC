"""Question cards of a run domain: submitting the open card."""

import uuid

from fastapi import APIRouter, HTTPException

from app.api.runs.schemas import CardIn, Workspace
from app.api.runs.workspace import _editable_domain, _queue_cross, workspace
from app.core.auth import TenantDB, TenantMember
from app.models import Evidence
from app.services import ai, cards

router = APIRouter(prefix="/runs", tags=["runs"])

PAUSED = "AI assistance for this assessment has reached its limit. Rate the requirements in the panel."


@router.post("/{run_id}/domains/{run_domain_id}/card", response_model=Workspace)
async def submit_card(run_id: uuid.UUID, run_domain_id: uuid.UUID, body: CardIn, db: TenantDB, me: TenantMember) -> Workspace:
    """Submit the open card. The AI suggests a rating for every requirement the question covers, from the
    answer and the documents; nothing is saved unless that succeeds."""
    run, rd = await _editable_domain(db, me, run_id, run_domain_id)
    if run.answer_mode != "cards":
        raise HTTPException(409, "This assessment is answered in the chat, not with question cards")
    if await ai.over_budget(db, run.id):
        raise HTTPException(409, PAUSED)
    evidence = []
    for eid in dict.fromkeys(body.evidence_ids):
        ev = await db.get(Evidence, eid)
        if ev is None or ev.run_id != run.id:
            raise HTTPException(422, "Unknown evidence")
        if ev.processing_status != "ready":
            raise HTTPException(409, f"{ev.filename} is still being processed")
        evidence.append(ev)
    try:
        outcome = await cards.submit(db, run, rd, me, body.question_id, body.text, evidence)
    except ai.AIError as e:
        await db.rollback()
        raise HTTPException(502, str(e)) from e
    await db.commit()
    await _queue_cross(db, run, [outcome.cross])
    return await workspace(run_id, run_domain_id, db, me)
