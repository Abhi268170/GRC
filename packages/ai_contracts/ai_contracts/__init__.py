"""Request and response models of the AI service API, shared by the backend and the AI service."""

from ai_contracts import noga  # noqa: F401
from ai_contracts.cards import *  # noqa: F403
from ai_contracts.common import *  # noqa: F403
from ai_contracts.guide import *  # noqa: F403
from ai_contracts.tasks import *  # noqa: F403

API_VERSION = "v1"
