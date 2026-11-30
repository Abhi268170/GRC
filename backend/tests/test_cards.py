"""Question cards: a domain's question answered once, in writing, and rated by the AI in one call.
The AI service is replaced by `fake_ai`."""

from contextlib import aclosing

import ai_contracts as contracts
from sqlalchemy import select

from app.core.db import session_for
from app.models import AiUsage
from app.services import cards
from tests.conftest import signup
from tests.test_runs import start_run


def rating(key: str, value: int, rationale: str = "As described.") -> contracts.CrossRating:
    return contracts.CrossRating(requirement=key, rating=value, not_applicable=False, na_reason=None,
                                 rationale=rationale, evidence_ids=[], quote=None)


async def open_domain(c, assessment) -> tuple[str, dict]:
    run = await start_run(c, assessment)
    url = f"/runs/{run['id']}/domains/{run['domains'][0]['id']}"
    return url, (await c.get(url)).json()


async def test_one_answer_rates_every_requirement_and_nothing_is_asked_afterwards(assessment, fake_ai):
    c, me = await signup()
    async with aclosing(c):
        url, workspace = await open_domain(c, assessment)
        question = workspace["questions"][0]
        assert question["help"] is None and question["help_text"] == "- Access"  # an assessment built before cards
        # the model rates R1 and leaves R2 out; an unknown key is ignored
        fake_ai.replies["/card/rate"] = contracts.CardRating(ratings=[rating("R1", 3, "Reviewed twice a year."), rating("R99", 4)])
        saved = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "We review access every June and December."})
        assert saved.status_code == 200, saved.text
        sent = next(body for path, body in fake_ai.calls if path == "/card/rate")
        assert sent.requirement_keys == ["R1", "R2"] and sent.text == "We review access every June and December."
        assert len(sent.domain.controls) == 1  # only the domain being answered

        workspace = saved.json()
        ratings = {r["key"]: r["evaluation"] for r in workspace["requirements"]}
        assert (ratings["R1"]["status"], ratings["R1"]["rating"]) == ("ai_suggested", 3)
        # every requirement gets a suggestion: the one the answer didn't cover is rated low, with a note
        assert (ratings["R2"]["status"], ratings["R2"]["rating"], ratings["R2"]["rationale"]) == ("ai_suggested", 0, cards.NOT_COVERED)
        answered = workspace["questions"]
        assert len(answered) == 1 and answered[0]["status"] == "answered"  # no follow-up question
        assert answered[0]["answer"] == "We review access every June and December." and workspace["current_question_id"] is None
        again = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "More"})
        assert again.status_code == 409 and "answered" in again.json()["detail"]
        async with session_for(me["tenant"]["id"]) as db:
            assert (await db.execute(select(AiUsage.feature).where(AiUsage.feature == "card"))).scalars().all() == ["card"]


async def test_a_rating_a_person_gave_is_not_rated_again(assessment, fake_ai):
    c, _ = await signup()
    async with aclosing(c):
        url, workspace = await open_domain(c, assessment)
        question = workspace["questions"][0]
        run_id, first = workspace["run_id"], assessment["requirement_ids"][0]
        assert (await c.put(f"/runs/{run_id}/requirements/{first}", json={"rating": 4})).status_code == 200
        fake_ai.calls.clear()
        fake_ai.replies["/card/rate"] = contracts.CardRating(ratings=[rating("R1", 0), rating("R2", 2)])
        saved = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "Admins are approved by the CTO."})
        assert saved.status_code == 200, saved.text
        sent = next(body for path, body in fake_ai.calls if path == "/card/rate")
        assert sent.requirement_keys == ["R2"]  # R1 has the person's rating
        ratings = {r["key"]: r["evaluation"] for r in saved.json()["requirements"]}
        assert ratings["R1"]["rating"] == 4 and ratings["R1"]["status"] != "ai_suggested"
        assert (ratings["R2"]["status"], ratings["R2"]["rating"]) == ("ai_suggested", 2)


async def test_an_empty_card_is_refused_and_a_failed_rating_saves_nothing(assessment, fake_ai):
    from app.services import ai

    c, me = await signup()
    async with aclosing(c):
        url, workspace = await open_domain(c, assessment)
        question = workspace["questions"][0]
        empty = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "  "})
        assert empty.status_code == 422 and "Write an answer" in empty.json()["detail"]

        def broken(body):
            raise ai.AIError("Could not reach the AI service")

        fake_ai.replies["/card/rate"] = broken
        failed = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "We review access."})
        assert failed.status_code == 502 and "Could not reach" in failed.json()["detail"]
        after = (await c.get(url)).json()
        assert after["questions"][0]["status"] == "pending" and all(r["evaluation"] is None for r in after["requirements"])

        async with session_for(me["tenant"]["id"]) as db:
            db.add(AiUsage(feature="test", model="fake", input_tokens=1, output_tokens=1, cost_usd=500))
            await db.commit()
        over = await c.post(f"{url}/card", json={"question_id": question["id"], "text": "We review access."})
        assert over.status_code == 409 and "reached its limit" in over.json()["detail"]
