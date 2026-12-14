"""Research-only address bloom prefilter with cross-checked BSC headers.

A hit is a maybe and always requires receipts. A miss is conditional on the
headers being canonical and both sources supplying the correct bloom.
"""

from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any

from bsc_lifecycle.receipt_audit import (
    ReceiptAuditError,
    _field,
    _hash,
    _list,
    _number,
    _quantity,
    reconcile_block,
)


@dataclass(frozen=True)
class BlockObservation:
    primary: Mapping[str, Any]
    secondary: Mapping[str, Any]
    receipts: object = None


@dataclass(frozen=True)
class BloomAudit:
    checked: int
    negatives: tuple[int, ...]
    candidates: tuple[int, ...]
    false_positives: tuple[int, ...]
    logs: tuple[dict[str, Any], ...]


def address_mask(address: str, keccak256: Callable[[bytes], bytes]) -> int:
    """The EVM hashes address bytes, not the hex text, and uses three 11-bit indices."""
    raw = bytes.fromhex(_field(address, "watched contract", 20)[2:])
    digest = keccak256(raw)
    if len(digest) != 32:
        raise ReceiptAuditError("Expected 32-byte Keccak-256 digest")
    mask = 0
    for i in (0, 2, 4):
        mask |= 1 << (int.from_bytes(digest[i : i + 2], "big") & 2047)
    return mask


def _header_profile(header: Mapping[str, Any]) -> tuple[object, ...]:
    tx_hashes = tuple(_field(v, "transaction hash", 32) for v in _list(header.get("transactions"), "transactions"))
    if len(tx_hashes) != len(set(tx_hashes)):
        raise ReceiptAuditError("Duplicate transaction hashes")
    return (
        _number(header),
        _hash(header),
        _field(header.get("parentHash"), "parent hash", 32),
        _field(header.get("logsBloom"), "block bloom", 256),
        _field(header.get("receiptsRoot"), "receipts root", 32),
        _field(header.get("transactionsRoot"), "transactions root", 32),
        _quantity(header.get("gasUsed"), "block gas used"),
        _quantity(header.get("timestamp"), "block timestamp"),
        tx_hashes,
    )


def audit_bloom_slice(
    anchor_number: int,
    anchor_hash: str,
    through_block: int,
    blocks: Sequence[BlockObservation],
    watched: Set[str],
    keccak256: Callable[[bytes], bytes],
    *,
    check_all_receipts: bool = False,
) -> BloomAudit:
    """Check contiguous paired headers and reconcile all candidate blocks.

    Enable check_all_receipts to independently test whether skipped blocks
    really contained no watched logs. This removes all receipt savings and
    should be used when validating the prefilter.
    """
    if through_block <= anchor_number or len(blocks) != through_block - anchor_number:
        raise ReceiptAuditError("Missing or extra blocks")
    if not watched:
        raise ReceiptAuditError("No watched addresses")
    masks = tuple(address_mask(address, keccak256) for address in sorted(watched))
    previous = _field(anchor_hash, "anchor hash", 32)
    negatives: list[int] = []
    candidates: list[int] = []
    false_positives: list[int] = []
    logs: list[dict[str, Any]] = []
    for n, row in enumerate(blocks, anchor_number + 1):
        primary = row.primary
        if _header_profile(primary) != _header_profile(row.secondary):
            raise ReceiptAuditError(f"Header sources disagree at {n}")
        if _number(primary) != n or _field(primary.get("parentHash"), "parent hash", 32) != previous:
            raise ReceiptAuditError(f"Non-contiguous header at {n}")
        previous = _hash(primary)
        bloom = int(_field(primary.get("logsBloom"), "block bloom", 256), 16)
        possible = any((bloom & mask) == mask for mask in masks)
        if not possible:
            negatives.append(n)
            if check_all_receipts and reconcile_block(primary, row.receipts, watched):
                raise ReceiptAuditError(f"Bloom false negative at {n}")
            continue
        candidates.append(n)
        matches = reconcile_block(primary, row.receipts, watched)
        if not matches:
            false_positives.append(n)
        logs.extend(matches)
    return BloomAudit(len(blocks), tuple(negatives), tuple(candidates), tuple(false_positives), tuple(logs))


def parse_header_batch(raw: object, numbers: Sequence[int]) -> dict[int, dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) != len(numbers):
        raise ValueError("Missing or extra batch rows")
    by_id: dict[int, dict[str, Any]] = {}
    for row in raw:
        if not isinstance(row, dict) or row.get("jsonrpc") != "2.0" or "error" in row:
            raise ValueError("Malformed or failed batch row")
        number = row.get("id")
        h = row.get("result")
        if type(number) is not int or number not in numbers or number in by_id or not isinstance(h, dict):
            raise ValueError("Missing, duplicate or unrequested batch ID or result")
        if h.get("number") != hex(number):
            raise ValueError("Result block number does not match batch ID")
        by_id[number] = h
    return by_id
