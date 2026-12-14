from copy import deepcopy
from typing import Any

import pytest

from bsc_lifecycle.bloom_audit import BlockObservation, address_mask, audit_bloom_slice
from bsc_lifecycle.receipt_audit import ReceiptAuditError

A, B = ("0x" + v * 20 for v in ("dd", "ee"))
ANCHOR = "0x" + "01" * 32


def digest(value: bytes) -> bytes:
    if value == bytes.fromhex(A[2:]):
        return bytes.fromhex("080007ff1234" + "00" * 26)
    return bytes.fromhex("000100020003" + "00" * 26)


def frame(positive: bool, fake_hit: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    block_hash = "0x" + "02" * 32
    tx = "0x" + "ff" * 32
    addr = A if positive else B
    bloom = address_mask(addr, digest)
    if fake_hit:
        bloom |= address_mask(A, digest)
    encoded = f"0x{bloom:0512x}"
    header = {
        "number": "0x2",
        "hash": block_hash,
        "parentHash": ANCHOR,
        "logsBloom": encoded,
        "receiptsRoot": block_hash,
        "transactionsRoot": block_hash,
        "gasUsed": "0x12",
        "timestamp": "0x12345",
        "transactions": [tx],
    }
    member = {"blockNumber": "0x2", "blockHash": block_hash, "transactionHash": tx, "transactionIndex": "0x0"}
    log = {**member, "logIndex": "0x0", "address": addr, "topics": [], "data": "0x"}
    receipts = [{**member, "gasUsed": "0x12", "cumulativeGasUsed": "0x12", "logsBloom": encoded, "logs": [log]}]
    return header, receipts


def test_bit_order_and_address_bytes() -> None:
    assert address_mask(A, digest) == 1 | (1 << 2047) | (1 << 0x234)


def test_negative_can_skip_receipts_and_full_reference_agrees() -> None:
    h, r = frame(False)
    initial = audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h))], {A}, digest)
    reference = audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h), r)], {A}, digest, check_all_receipts=True)
    assert initial == reference
    assert initial.negatives == (2,)


def test_positive_requires_receipts_and_matches() -> None:
    h, r = frame(True)
    assert len(audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h), r)], {A}, digest).logs) == 1
    with pytest.raises(ReceiptAuditError, match="Invalid block receipts"):
        audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h))], {A}, digest)


def test_false_positive_does_not_imply_a_watched_log() -> None:
    h, r = frame(False, fake_hit=True)
    v = audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h), r)], {A}, digest)
    assert v.false_positives == v.candidates == (2,)
    assert not v.logs


def test_reference_detects_a_false_negative_if_both_header_blooms_are_wrong() -> None:
    h, r = frame(True)
    bad, _ = frame(False)
    h["logsBloom"] = r[0]["logsBloom"] = bad["logsBloom"]
    with pytest.raises(ReceiptAuditError, match="Bloom false negative"):
        audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, dict(h), r)], {A}, digest, check_all_receipts=True)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("parentHash", "0x" + "99" * 32),
        ("receiptsRoot", "0x" + "11" * 32),
        ("logsBloom", "0x" + "42" * 256),
        ("transactions", []),
    ],
)
def test_disagreeing_sources_fail_closed(key: str, value: object) -> None:
    h, r = frame(True)
    second = deepcopy(h)
    second[key] = value
    with pytest.raises(ReceiptAuditError, match="sources disagree"):
        audit_bloom_slice(1, ANCHOR, 2, [BlockObservation(h, second, r)], {A}, digest)


def test_missing_last_block_and_wrong_anchor_rejected() -> None:
    h, r = frame(False)
    both = [BlockObservation(h, dict(h), r)]
    with pytest.raises(ReceiptAuditError, match="Missing or extra"):
        audit_bloom_slice(1, ANCHOR, 3, both, {A}, digest)
    with pytest.raises(ReceiptAuditError, match="Non-contiguous"):
        audit_bloom_slice(1, h["hash"], 2, both, {A}, digest)
