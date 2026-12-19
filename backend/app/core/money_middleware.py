"""Hide amounts a person may not see, in every JSON answer (D-124).

`farm_allowed` records the hidden money switches on request.state; this middleware then
rewrites the JSON body with `redact_money`. Answers for the owner, the admin and people
with every money switch on pass through untouched.
"""

from __future__ import annotations

import json

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.access import redact_money


class MoneyRedactionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        hidden = getattr(request.state, "money_hidden", None)
        if not hidden or not response.headers.get("content-type", "").startswith(
            "application/json"
        ):
            return response
        body = b""
        async for chunk in response.body_iterator:  # type: ignore[attr-defined]
            body += chunk if isinstance(chunk, bytes) else chunk.encode()
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        if payload is not None:
            body = json.dumps(redact_money(payload, frozenset(hidden)), ensure_ascii=False).encode()
        headers = {
            k: v for k, v in response.headers.items() if k.lower() not in ("content-length",)
        }
        headers["X-Money-Hidden"] = ",".join(sorted(hidden))
        return Response(
            content=body,
            status_code=response.status_code,
            headers=headers,
            media_type="application/json",
        )
