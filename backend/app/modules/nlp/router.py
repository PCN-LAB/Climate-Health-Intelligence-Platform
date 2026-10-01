from typing import Literal

from fastapi import APIRouter, Query

from app.modules.nlp import service

router = APIRouter(tags=["nlp"])


@router.get("/api/nlp/documents")
def nlp_documents_endpoint(
    mode: Literal["real", "synthetic"] = Query("real"),
    q: str | None = Query(None),
):
    return service.list_documents(mode, q)


@router.get("/api/nlp/document")
def nlp_document_endpoint(
    source_file: str = Query(...),
    table_idx: int = Query(...),
    mode: Literal["real", "synthetic"] = Query("real"),
):
    return service.get_document(source_file, table_idx, mode)
