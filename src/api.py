"""JSON API for the handbook and website assistant. Run with: python -m uvicorn src.api:app"""

import logging
import hmac
import os
from typing import Annotated

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from src.rag import ModelError, SetupError, answer_question
from src.read_pdf import REPO_ROOT

app = FastAPI(title="ZAIO Knowledge Assistant", version="0.2.0")
logger = logging.getLogger(__name__)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=2000
    )]


class AskResponse(BaseModel):
    answer: str
    source: str | None


def get_api_token():
    """Read the optional API access key privately from the environment or local .env."""
    token = os.getenv("RAG_API_TOKEN")
    if token is None:
        token = dotenv_values(REPO_ROOT / ".env").get("RAG_API_TOKEN")
    return (token or "").strip()


def require_api_key(x_rag_api_key: str | None = Header(default=None)):
    """Reject missing or incorrect access keys before retrieval or Gemini is called."""
    expected = get_api_token()
    if expected and not hmac.compare_digest(expected.encode(), (x_rag_api_key or "").encode()):
        raise HTTPException(status_code=401, detail="Missing or invalid API access key.")


@app.get("/health")
def health():
    """Tell a caller that the API process is running.
    This does not check the knowledge base or contact Gemini."""
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(require_api_key)])
def ask(request: AskRequest):
    """Receive a JSON question and return a JSON answer with handbook pages or website URLs.
    Turn setup and service problems into clear HTTP error responses."""
    try:
        return answer_question(request.question)
    except SetupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        # Keep unexpected failure details (and potential local data) out of responses.
        logger.error("Request failed with %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="The request could not be processed.") from exc
