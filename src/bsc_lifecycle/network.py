"""Bounded public reads, original response bytes, backoff and explicit provider failures."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from bsc_lifecycle.store import Journal, sha

RPC_URLS = ("https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://bsc-dataseed1.defibit.io")
# An original Sync retained in a SHA-verified repository checkpoint.
CANARY_BLOCK = 138_511_581
CANARY_ADDRESS = "0x4096724aeaa0f52a9a732c3ca581fcbc3a66e10d"
CANARY_BLOCK_HASH = "0xf12bdbe01e3372557e072f262f50c3fd6467833c0d0e6479c5b2e7debf538ce6"
CANARY_TX = "0xe9c6bc44236129b519ef719195ed6ed6e92cc3a6924808fd8c621b9409def42a"
CANARY_INDEX = "0x90"
CANARY_TOPIC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"

READ_METHODS = frozenset(
    {
        "eth_chainId",
        "eth_getBlockByNumber",
        "eth_getLogs",
        "eth_call",
        "eth_getCode",
        "eth_getTransactionByHash",
        "eth_getTransactionReceipt",
    }
)


class ReadError(Exception):
    """A read failed; never advance a cursor or turn an unknown into a zero."""


class Oversize(ReadError):
    """Split log ranges; do not silently accept a capped response."""


class Reader:
    def __init__(self, session: aiohttp.ClientSession, journal: Journal, urls: tuple[str, ...] = RPC_URLS) -> None:
        for url in urls:
            if urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
                raise ValueError("RPC endpoint must use HTTPS")
        if not urls:
            raise ValueError("no RPC endpoints")
        self.session, self.journal, self.urls = session, journal, urls
        self.verified: set[str] = set()
        self.logs_verified_until: dict[str, float] = {}
        self.cooldown: dict[str, float] = {}
        self.next_rpc = 0.0
        self.serial = 0

    async def request(self, source: str, url: str, payload: dict[str, Any] | None = None) -> Any:
        if time.time() < self.cooldown.get(source, 0):
            raise ReadError("provider cooling down")
        started = time.time()
        method = "POST" if payload is not None else "GET"
        record: dict[str, Any] = {
            "source": source,
            "host": urlsplit(url).hostname,
            "request_started_at": started,
            "method": method,
            "request": payload,
            "url": url if payload is None else None,
        }
        try:
            async with self.session.request(method, url, json=payload, allow_redirects=False) as response:
                limit = 16_000_000
                chunks, size = [], 0
                async for chunk in response.content.iter_chunked(65536):
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > limit:
                        break
                body = b"".join(chunks)
                record.update(
                    {
                        "status": response.status,
                        "received_at": time.time(),
                        "body_b64": base64.b64encode(body).decode(),
                        "body_sha256": sha(body),
                        "truncated": size > limit,
                    }
                )
                self.journal.write("http", record)
                if size > limit:
                    raise Oversize("response exceeds raw-body bound; split query")
                if response.status == 429:
                    retry = response.headers.get("Retry-After", "60")
                    delay = max(60, min(3600, int(retry))) if retry.isdigit() else 60
                    self.cooldown[source] = time.time() + delay
                    raise ReadError("HTTP 429; Retry-After respected")
                if response.status in {401, 403}:
                    self.cooldown[source] = time.time() + 3600
                if response.status != 200:
                    raise ReadError(f"HTTP {response.status}")
                try:
                    return json.loads(body)
                except (ValueError, UnicodeError) as exc:
                    raise ReadError("invalid JSON") from exc
        except (aiohttp.ClientError, TimeoutError) as exc:
            self.journal.write("http_failure", {**record, "error_type": type(exc).__name__})
            self.cooldown[source] = time.time() + 10
            raise ReadError("network read failed") from exc

    async def _one(self, url: str, method: str, params: list[Any]) -> Any:
        await asyncio.sleep(max(0, self.next_rpc - time.monotonic()))
        self.next_rpc = time.monotonic() + 0.35
        self.serial += 1
        source = "rpc-" + sha(url.encode())[:12]
        result = await self.request(
            source, url, {"jsonrpc": "2.0", "id": self.serial, "method": method, "params": params}
        )
        if not isinstance(result, dict) or result.get("id") != self.serial:
            raise ReadError("RPC identity mismatch")
        if result.get("error"):
            message = str(result["error"].get("message", "")).lower()
            if any(x in message for x in ("too many results", "response size", "block range")):
                raise Oversize("RPC range limit")
            self.cooldown[source] = time.time() + 60
            raise ReadError("RPC error; original response retained")
        if "result" not in result or result["result"] is None:
            raise ReadError("missing RPC result")
        return result["result"]

    async def verify_logs(self, url: str, source: str) -> None:
        if self.logs_verified_until.get(url, 0) > time.monotonic():
            return
        block = hex(CANARY_BLOCK)
        try:
            logs = await self._one(
                url, "eth_getLogs", [{"fromBlock": block, "toBlock": block, "address": [CANARY_ADDRESS]}]
            )
            ok = isinstance(logs, list) and any(
                isinstance(log, dict)
                and log.get("removed") is False
                and log.get("address") == CANARY_ADDRESS
                and log.get("blockNumber") == block
                and log.get("blockHash") == CANARY_BLOCK_HASH
                and log.get("transactionHash") == CANARY_TX
                and log.get("logIndex") == CANARY_INDEX
                and isinstance(log.get("topics"), list)
                and log["topics"][:1] == [CANARY_TOPIC]
                for log in logs
            )
        except ReadError:
            ok = False
        self.journal.write("rpc_log_control", {"source": source, "block": CANARY_BLOCK, "passed": ok})
        if not ok:
            self.cooldown[source] = max(self.cooldown.get(source, 0), time.time() + 120)
            raise ReadError("known log omitted; provider quarantined")
        self.logs_verified_until[url] = time.monotonic() + 300

    async def rpc(self, method: str, params: list[Any]) -> Any:
        if method not in READ_METHODS:
            raise ValueError("RPC mutation forbidden")
        for url in self.urls:
            source = "rpc-" + sha(url.encode())[:12]
            if self.cooldown.get(source, 0) > time.time():
                continue
            try:
                if url not in self.verified:
                    if await self._one(url, "eth_chainId", []) != "0x38":
                        self.cooldown[source] = time.time() + 3600
                        raise ReadError("wrong chain")
                    self.verified.add(url)
                if method == "eth_getLogs":
                    await self.verify_logs(url, source)
                return await self._one(url, method, params)
            except Oversize:
                raise
            except ReadError:
                continue
        if method == "eth_getLogs":
            raise ReadError("no RPC provider passed the log control and returned the requested range")
        raise ReadError("all RPC providers unavailable or cooling down")

    async def block(self, number: int | str) -> dict[str, Any]:
        value = await self.rpc("eth_getBlockByNumber", [hex(number) if isinstance(number, int) else number, False])
        if not isinstance(value, dict) or not value.get("hash") or not value.get("number"):
            raise ReadError("invalid block header")
        if isinstance(number, int) and int(value["number"], 16) != number:
            raise ReadError("wrong block height")
        return dict(value)
