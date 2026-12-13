"""Offline receipt reconciliation. Never writes collector state or submits orders.

Headers must come from a separately trusted source. Structural checks and aggregate
blooms are not a cryptographic recomputation of the receipts trie.
"""

import re
from collections.abc import Mapping, Sequence, Set
from typing import Any

_HEX = re.compile(r"0x[0-9a-fA-F]*")


class ReceiptAuditError(ValueError):
    """A block or receipt is missing, inconsistent or malformed."""


def _field(raw: object, label: str, size: int | None = None) -> str:
    if (
        not isinstance(raw, str)
        or not _HEX.fullmatch(raw)
        or len(raw) % 2
        or (size is not None and len(raw) != 2 + size * 2)
    ):
        raise ReceiptAuditError(f"Invalid {label}")
    return raw.lower()


def _quantity(raw: object, label: str) -> int:
    if not isinstance(raw, str) or len(raw) <= 2 or not _HEX.fullmatch(raw):
        raise ReceiptAuditError(f"Invalid {label}")
    return int(raw, 16)


def _object(raw: object, label: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ReceiptAuditError(f"Invalid {label}")
    return raw


def _list(raw: object, label: str) -> list[Any]:
    if not isinstance(raw, list):
        raise ReceiptAuditError(f"Invalid {label}")
    return raw


def _number(header: Mapping[str, Any]) -> int:
    return _quantity(header.get("number"), "block number")


def _hash(header: Mapping[str, Any]) -> str:
    return _field(header.get("hash"), "block hash", 32)


def _check_block_member(row: Mapping[str, Any], number: int, block_hash: str) -> None:
    if (
        _field(row.get("blockHash"), "member block hash", 32) != block_hash
        or _quantity(row.get("blockNumber"), "member block number") != number
    ):
        raise ReceiptAuditError(f"Member of a different block at {number}")


def reconcile_block(
    header: Mapping[str, Any],
    raw_receipts: object,
    watched_addresses: Set[str],
) -> list[dict[str, Any]]:
    """Return watched logs only after checking the entire block, including unwatched logs."""
    number, block_hash = _number(header), _hash(header)
    txs = [_field(x, "header transaction hash", 32) for x in _list(header.get("transactions"), "header transactions")]
    receipts = _list(raw_receipts, "block receipts")
    if len(receipts) != len(txs) or len(set(txs)) != len(txs):
        raise ReceiptAuditError(f"Receipt/transaction coverage mismatch at {number}")
    indexed = {}
    for raw in receipts:
        receipt = _object(raw, "receipt")
        _check_block_member(receipt, number, block_hash)
        index = _quantity(receipt.get("transactionIndex"), "receipt transaction index")
        if (
            index in indexed
            or index >= len(txs)
            or _field(receipt.get("transactionHash"), "receipt transaction hash", 32) != txs[index]
        ):
            raise ReceiptAuditError(f"Receipt identity mismatch at {number}")
        indexed[index] = receipt

    watched = {_field(address, "watched contract", 20) for address in watched_addresses}
    selected = []
    next_log = 0
    cumulative = 0
    bloom = 0
    for index, tx in enumerate(txs):
        item = indexed[index]
        cumulative += _quantity(item.get("gasUsed"), "receipt gas used")
        if cumulative != _quantity(item.get("cumulativeGasUsed"), "receipt cumulative gas"):
            raise ReceiptAuditError(f"Receipt gas mismatch at {number}")
        receipt_bloom = int(_field(item.get("logsBloom"), "receipt bloom", 256), 16)
        bloom |= receipt_bloom
        logs = _list(item.get("logs"), "receipt logs")
        if bool(receipt_bloom) != bool(logs):
            raise ReceiptAuditError(f"Receipt logs/bloom mismatch at {number}")
        for raw_log in logs:
            log = _object(raw_log, "log")
            _check_block_member(log, number, block_hash)
            if (
                _field(log.get("transactionHash"), "log transaction hash", 32) != tx
                or _quantity(log.get("transactionIndex"), "log transaction index") != index
                or _quantity(log.get("logIndex"), "log index") != next_log
                or log.get("removed", False) is not False
            ):
                raise ReceiptAuditError(f"Log identity, ordering or completeness mismatch at {number}")
            next_log += 1
            address = _field(log.get("address"), "log address", 20)
            _field(log.get("data"), "log data")
            topics = _list(log.get("topics"), "log topics")
            if len(topics) > 4:
                raise ReceiptAuditError(f"Too many event topics at {number}")
            for topic in topics:
                _field(topic, "event topic", 32)
            if address in watched:
                selected.append(log)

    if cumulative != _quantity(header.get("gasUsed"), "block gas used"):
        raise ReceiptAuditError(f"Block gas mismatch at {number}")
    if bloom != int(_field(header.get("logsBloom"), "block bloom", 256), 16):
        raise ReceiptAuditError(f"Block logs bloom mismatch at {number}")
    return selected


def reconcile_slice(
    anchor_number: int,
    anchor_hash: str,
    observations: Sequence[tuple[Mapping[str, Any], object]],
    watched_addresses: Set[str],
) -> list[dict[str, Any]]:
    """Check adjacent independent headers against a pinned predecessor, fail closed."""
    if not observations:
        raise ReceiptAuditError("No blocks to verify")
    previous = _field(anchor_hash, "anchor hash", 32)
    selected = []
    for number, (header, receipts) in enumerate(observations, start=anchor_number + 1):
        if _number(header) != number or _field(header.get("parentHash"), "parent hash", 32) != previous:
            raise ReceiptAuditError(f"Non-contiguous or forked block at {number}")
        selected.extend(reconcile_block(header, receipts, watched_addresses))
        previous = _hash(header)
    return selected
