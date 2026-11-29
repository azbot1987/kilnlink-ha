"""Small async client for the KilnLink cloud API (read-only).

Kept free of Home Assistant imports so it can be tested on its own.
"""
from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import APP_INFO, CLAIM_API, KILN_API


AUTH_FAILURE_CODES = (400, 401, 403)


class KilnLinkError(Exception):
    """Generic API failure."""


class KilnLinkAuthError(KilnLinkError):
    """Bad credentials or expired session."""


class KilnLinkClient:
    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._token: str | None = None
        self.kiln_info: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()

    async def login(self) -> dict[str, Any]:
        status, data = await self._request(
            "POST", CLAIM_API + "/users/login",
            {"email": self._email.strip(), "password": self._password}, auth=False,
        )
        if status in (400, 401, 403) or not isinstance(data, dict) or not data.get("token"):
            raise KilnLinkAuthError(f"login failed (HTTP {status})")
        self._token = data["token"]
        self.kiln_info = data.get("kiln_info") or []
        return data

    @property
    def kiln_ids(self) -> list[str]:
        return [str(k["id"]) for k in self.kiln_info if k.get("id") is not None]

    async def get_kilns(self) -> list[dict[str, Any]]:
        """Full kiln records, including live status and current program."""
        data = await self._kiln_post("/kilns/view", {"ids": self.kiln_ids})
        kilns = data.get("kilns", []) if isinstance(data, dict) else data
        return kilns or []

    async def get_history(self, mac: str, serial: str, page: int = 0) -> dict[str, Any]:
        return await self._kiln_post(
            "/kilns/history",
            {"mac_address": mac, "serial_number": serial, "page": page,
             "limit": True, "start_date": None, "end_date": None},
        )

    async def _kiln_post(self, path: str, body: dict[str, Any]) -> Any:
        async with self._lock:
            if not self._token:
                await self.login()
        status, data = await self._request("POST", KILN_API + path, body)
        # An expired token comes back as HTTP 400 "Invalid authentication",
        # not 401, so treat 400 as a reason to log in again too.
        if status in AUTH_FAILURE_CODES:
            # Token expired: log in again once and retry.
            async with self._lock:
                await self.login()
            status, data = await self._request("POST", KILN_API + path, body)
        if status in AUTH_FAILURE_CODES:
            raise KilnLinkAuthError(f"{path} rejected (HTTP {status})")
        if status != 200:
            raise KilnLinkError(f"{path} failed (HTTP {status})")
        return data

    async def _request(self, method: str, url: str, body: Any, auth: bool = True):
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if url.startswith(KILN_API):
            headers["x-app-info"] = APP_INFO
        if auth and self._token:
            headers["x-access-token"] = self._token
            headers["x-app-name-token"] = "kiln-link"
            if url.startswith(KILN_API):
                headers["x-app-auth"] = "token"
        try:
            async with self._session.request(
                method, url, json=body, headers=headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                try:
                    data = await resp.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError):
                    data = None
                return resp.status, data
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise KilnLinkError(f"cannot reach {url}: {err}") from err
