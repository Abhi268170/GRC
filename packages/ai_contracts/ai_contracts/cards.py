"""Question cards: a domain's question shown as a card to fill in instead of a conversation.

The card has the question, its help, a box for the answer in the person's own words, and documents.
One task, POST /v1/card/rate, rates every requirement the question covers from that answer and
those documents, in one call. Nothing is asked afterwards.

The field descriptions on output models are part of the prompt: the model sees them."""

from pydantic import BaseModel, Field

from ai_contracts.common import Company, DomainScope, EvidenceFile
from ai_contracts.tasks import CrossRating, ExistingSuggestion


class CardRateIn(BaseModel):
    company: Company
    domain: DomainScope             # only the domain being answered
    question: str
    requirement_keys: list[str]     # the requirements to rate: every one the question covers that a person hasn't rated
    text: str | None = None         # the answer in the person's own words
    evidence: list[EvidenceFile] = Field(default_factory=list)
    # Suggestions the AI already made for some of those requirements, by key: from the documents
    # uploaded before the start, or from answers in other domains. The card starts from them.
    existing: dict[str, ExistingSuggestion] = Field(default_factory=dict)


class CardRating(BaseModel):
    ratings: list[CrossRating] = Field(description="Exactly one rating for each requirement you were asked to rate.")


__all__ = ["CardRateIn", "CardRating"]
