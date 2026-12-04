# FILE:                  backend/app/voice_rag/__init__.py
# PURPOSE:               Public exports for the voice assistant (STT/TTS/translation), intent classifier, and grounded official-document RAG engine.
# FEATURES:              Voice assistant (F5), Grounded RAG chatbot (F6), WhatsApp safety Q&A (F23)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `router`, `VoiceRagAssistantService`, `SpeechPipeline`, `IntentClassifier`, `GroundedRagService`
#   - `__all__` list
# INPUTS:                Submodules in `app/voice_rag/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/whatsapp/state_machine.py`, `app/whatsapp/flows_safety.py`, and `app/admin/router.py`.
# CONNECTS TO:           app/voice_rag/*.py.
# DATA NOTES:            Strict isolation: `voice_rag/` NEVER computes or overrides sea-safety status (`GO`/`CAUTION`/`NO_GO`).
# GOTCHAS:               Keep `sentence-transformers` model loading lazy so FastAPI startup remains fast during tests/migrations.
# TODO:                  1) Export `router` and Track 4 assistant services.

from app.voice_rag.intent import IntentClassifier
from app.voice_rag.rag import GroundedRagService
from app.voice_rag.router import router
from app.voice_rag.service import VoiceRagAssistantService
from app.voice_rag.speech import SpeechPipeline

__all__ = [
    "router",
    "VoiceRagAssistantService",
    "SpeechPipeline",
    "IntentClassifier",
    "GroundedRagService",
]

