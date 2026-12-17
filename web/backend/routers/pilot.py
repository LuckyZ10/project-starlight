"""Feature-gated endpoints for the versioned mobile pilot."""
import os
from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from auth import SECRET_KEY, get_current_user
from database import DB_PATH
from models import User
from pilot_core import Conflict, Missing, Pilot

def enabled():
    if os.getenv("STARLIGHT_PILOT") != "1" or len(SECRET_KEY) < 32 or SECRET_KEY == "starlight-dev-secret":
        raise HTTPException(404, "星光试点未启用。")

router = APIRouter(prefix="/api/pilot", dependencies=[Depends(enabled)])

@lru_cache(maxsize=1)
def service():
    p = Pilot(os.getenv("STARLIGHT_PILOT_DB", DB_PATH + ".pilot"))
    p.init()
    return p

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Located(Input):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9-]{16,64}$")
    version: int = Field(ge=1)
    node_id: str = Field(max_length=32)

class AnswerInput(Located):
    question_id: str = Field(max_length=32)
    choice: int = Field(ge=0,le=2,strict=True)

class FeedbackInput(Located):
    kind: Literal["fact","explanation","example"]
    note: str = Field(min_length=3,max_length=1200)

class Review(Input):
    decision: Literal["publish","reject"]
    reason: str = Field(min_length=4,max_length=1200)
    evidence: str = Field(default="",max_length=1000)
    source_url: str = Field(default="",max_length=1000)
    body: str = Field(default="",max_length=3000)

def reviewer(user: User):
    return str(user.id) in {p.strip() for p in os.getenv("STARLIGHT_PILOT_REVIEWER_IDS","").split(",")}

def run(fn, *args):
    try:
        return fn(*args)
    except Conflict as e:
        raise HTTPException(409,str(e)) from e
    except Missing as e:
        raise HTTPException(404,str(e)) from e
    except ValueError as e:
        raise HTTPException(422,str(e)) from e

@router.get("/state")
def state(user: User = Depends(get_current_user)):
    return {**service().view(user.id),"can_review":reviewer(user)}

@router.post("/answer")
def answer(req: AnswerInput, user: User = Depends(get_current_user)):
    return run(service().answer,user.id,req.request_id,req.version,req.node_id,req.question_id,req.choice)

@router.post("/feedback")
def feedback(req: FeedbackInput, user: User = Depends(get_current_user)):
    return run(service().submit,user.id,req.request_id,req.version,req.node_id,req.kind,req.note)

@router.get("/reviews")
def reviews(user: User = Depends(get_current_user)):
    if not reviewer(user):
        raise HTTPException(403,"仅审核员可以查看。")
    return service().inbox()

@router.post("/reviews/{feedback_id}")
def review(feedback_id: int, req: Review, user: User = Depends(get_current_user)):
    if not reviewer(user):
        raise HTTPException(403,"仅审核员可以处理。")
    evidence = req.evidence
    if req.decision == "publish":
        url = urlparse(req.source_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password or not evidence:
            raise HTTPException(422,"发布需要 HTTPS 来源和证据摘要。")
        evidence = req.source_url + "\n" + evidence
    return run(service().review,feedback_id,user.id,req.decision,req.reason,evidence,req.body)
