from typing import Any

import pytest

from bsc_lifecycle.bloom_audit import parse_header_batch


def row(n: int) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": n, "result": {"number": hex(n)}}


def test_batch_result_order_does_not_imply_request_order() -> None:
    assert parse_header_batch([row(17), row(16)], [16, 17]) == {16: {"number": "0x10"}, 17: {"number": "0x11"}}


@pytest.mark.parametrize("case", ["omitted", "duplicate", "extra", "wrong_block", "rpc_error", "null"])
def test_malformed_batch_fails_closed(case: str) -> None:
    rows = [row(16), row(17)]
    if case == "omitted":
        rows.pop()
    elif case == "duplicate":
        rows[0] = row(17)
    elif case == "extra":
        rows.append(row(18))
    elif case == "wrong_block":
        rows[0]["result"]["number"] = "0x11"
    elif case == "rpc_error":
        rows[0]["error"] = {"code": -32603}
    else:
        rows[0]["result"] = None
    with pytest.raises(ValueError, match=r"batch|block number"):
        parse_header_batch(rows, [16, 17])
