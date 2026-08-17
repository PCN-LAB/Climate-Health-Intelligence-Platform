"""RFC-7807-flavored error responses, matching API-CONTRACT.md's error shape
exactly: { "title": string, "status": number, "detail"?: string }.
"""
from __future__ import annotations

from fastapi import HTTPException


class ApiProblem(HTTPException):
    def __init__(self, status: int, title: str, detail: str | None = None):
        body = {"title": title, "status": status}
        if detail is not None:
            body["detail"] = detail
        super().__init__(status_code=status, detail=body)
