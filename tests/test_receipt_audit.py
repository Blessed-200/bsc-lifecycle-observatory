import copy
from typing import Any

import pytest

from bsc_lifecycle.receipt_audit import ReceiptAuditError, reconcile_slice

ANCHOR = "0x" + "00" * 32
BLOCK = "0x" + "aa" * 32
FOLLOWING = "0x" + "ab" * 32
A = "0x" + "dd" * 20
B = "0x" + "ee" * 20
TX = ["0x" + f"{v:02x}" * 32 for v in (1, 2)]
BLOOM = "0x" + "00" * 255 + "0f"
ZERO = "0x" + "00" * 256


def fixture() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    header = {
        "number": "0x2",
        "hash": BLOCK,
        "parentHash": ANCHOR,
        "logsBloom": BLOOM,
        "transactions": TX.copy(),
        "gasUsed": "0x900",
    }
    receipts: list[dict[str, Any]] = []
    for index, address in enumerate((A, B)):
        member = {
            "blockHash": BLOCK,
            "blockNumber": "0x2",
            "transactionHash": TX[index],
            "transactionIndex": hex(index),
        }
        log = {**member, "address": address, "topics": [TX[index]], "logIndex": hex(index), "data": "0x"}
        receipts.append(
            {
                **member,
                "logsBloom": BLOOM,
                "gasUsed": "0x480",
                "cumulativeGasUsed": hex((index + 1) * 0x480),
                "logs": [log],
            }
        )
    return header, receipts


def test_accepts_complete_receipts_in_arbitrary_order_and_keeps_only_watched() -> None:
    header, receipts = fixture()
    empty = {
        "number": "0x3",
        "hash": FOLLOWING,
        "parentHash": BLOCK,
        "transactions": [],
        "gasUsed": "0x0",
        "logsBloom": ZERO,
    }
    assert reconcile_slice(1, ANCHOR, [(header, receipts[::-1]), (empty, [])], {A}) == receipts[0]["logs"]


@pytest.mark.parametrize(
    "mutation",
    [
        "empty",
        "duplicate",
        "wrong_block",
        "wrong_tx",
        "gap",
        "removed",
        "fork",
        "wrong_gas",
        "wrong_bloom",
        "lost_logs",
    ],
)
def test_rejects_inconsistent_observations(mutation: str) -> None:
    header, receipts = fixture()
    if mutation == "empty":
        receipts.clear()
    elif mutation == "duplicate":
        receipts[1] = copy.deepcopy(receipts[0])
    elif mutation == "wrong_block":
        receipts[1]["blockHash"] = FOLLOWING
    elif mutation == "wrong_tx":
        receipts[1]["logs"][0]["transactionHash"] = TX[0]
    elif mutation == "gap":
        receipts[1]["logs"][0]["logIndex"] = "0x2"
    elif mutation == "removed":
        receipts[1]["logs"][0]["removed"] = True
    elif mutation == "fork":
        header["parentHash"] = FOLLOWING
    elif mutation == "wrong_gas":
        receipts[1]["gasUsed"] = "0x0"
    elif mutation == "wrong_bloom":
        header["logsBloom"] = ZERO
    elif mutation == "lost_logs":
        receipts[1]["logs"] = []
    with pytest.raises(ReceiptAuditError):
        reconcile_slice(1, ANCHOR, [(header, receipts)], {A})


def test_rejects_nonconsecutive_headers_even_if_the_parent_hash_matches() -> None:
    h, rs = fixture()
    with pytest.raises(ReceiptAuditError):
        reconcile_slice(0, ANCHOR, [(h, rs)], {A})
