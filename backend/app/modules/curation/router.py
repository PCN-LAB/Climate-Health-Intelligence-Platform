from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel

from app.modules.curation import service
from app.problems import ApiProblem

router = APIRouter(prefix="/api/curation", tags=["curation"])


def reviewer(x_chip_reviewer: str | None = Header(None)) -> str:
    name = " ".join((x_chip_reviewer or "").split())
    if not name:
        raise ApiProblem(400, "Reviewer name required", "Send your name in the X-CHIP-Reviewer header.")
    return name


class ProposalIn(BaseModel):
    kind: Literal["district", "category"]
    key: dict
    resolution: dict
    evidence: dict | None = None
    comment: str | None = None
    province_mismatch_ack: bool = False


class DecisionIn(BaseModel):
    comment: str | None = None


@router.get("/districts")
def districts():
    return service.list_districts()


@router.get("/categories")
def categories():
    return service.list_categories()


@router.get("/proposals")
def proposals(status: Literal["pending", "approved", "rejected", "withdrawn", "all"] = Query("pending")):
    return service.list_proposals(status)


@router.post("/proposals", status_code=201)
def propose(body: ProposalIn, who: str = Depends(reviewer)):
    return service.propose(who, body.model_dump())


@router.post("/proposals/{proposal_id}/approve")
def approve(proposal_id: str, body: DecisionIn | None = None, who: str = Depends(reviewer)):
    return service.approve(who, proposal_id, body.comment if body else None)


@router.post("/proposals/{proposal_id}/reject")
def reject(proposal_id: str, body: DecisionIn | None = None, who: str = Depends(reviewer)):
    return service.reject(who, proposal_id, body.comment if body else None)


@router.post("/proposals/{proposal_id}/withdraw")
def withdraw(proposal_id: str, who: str = Depends(reviewer)):
    return service.withdraw(who, proposal_id)
