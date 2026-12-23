"""HTTP transport to a Cognee REST API.

Sends requests and maps transport failures and error responses to
`MemoryAPIError`; what each request means is the adapter's concern.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from memcp.types import MemoryAPIError


class CogneeClient:
    """An authenticated HTTP client for one Cognee server."""

    def __init__(self, base_url: str, api_key: str, *, timeout: float = 120.0):
        # The base URL may carry a path prefix behind a reverse proxy, so join paths
        # onto it ourselves instead of letting httpx replace the prefix.
        self._base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(
            headers={"X-Api-Key": api_key},
            timeout=httpx.Timeout(timeout),
            transport=httpx.AsyncHTTPTransport(retries=3),
        )

    def _url(self, path: str) -> str:
        return f"{self._base_url}/{path.lstrip('/')}"

    async def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Mapping[str, Any] | None = None,
        data: Mapping[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            resp = await self._http.request(
                method, self._url(path), params=params, json=json, data=data
            )
        except httpx.TimeoutException as e:
            raise MemoryAPIError(408, f"Timeout: {e}") from e
        except httpx.RequestError as e:
            raise MemoryAPIError(503, f"Network error: {e}") from e
        if resp.status_code >= 400:
            raise MemoryAPIError(resp.status_code, resp.text)
        return resp

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Mapping[str, Any] | None = None,
        data: Mapping[str, Any] | None = None,
    ) -> Any:
        """Send one request; return its JSON body, or None for an empty one."""
        resp = await self._send(method, path, params=params, json=json, data=data)
        if not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            # A proxy page or a cut-off body: a bad gateway, not a caller's mistake.
            raise MemoryAPIError(502, resp.text) from None

    async def get_text(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
    ) -> str:
        """Send a GET and return its text body, such as raw stored content."""
        resp = await self._send("GET", path, params=params)
        return resp.text

    async def close(self) -> None:
        await self._http.aclose()
