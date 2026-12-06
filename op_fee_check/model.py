import json
from typing import Any, Dict, List, NamedTuple, Optional

MAX_BYTES = 1000000
FORKS = ("bedrock", "ecotone", "fjord", "isthmus", "jovian", "karst")
DIGITS = "0123456789"
L1_REQUIRED = ["basefee", "blob_base_fee", "base_fee_scalar", "blob_base_fee_scalar"]
L1_OPTIONAL = ["overhead", "scalar", "operator_fee_scalar", "operator_fee_constant", "da_footprint_gas_scalar"]
RECEIPT_KEYS = ["id", "is_deposit", "zero_bytes", "nonzero_bytes", "fastlz_size", "gas_limit", "gas_used", "stated_l1_fee", "stated_operator_fee"]
ORACLE_FNS = ("getL1FeeUpperBound", "getL1GasUsed")


class InputError(Exception):
    pass


class Finding(NamedTuple):
    receipt: str
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %s %s %s: %s" % (name, self.receipt, self.check, self.severity, self.message)


class Receipt(NamedTuple):
    rid: str
    deposit: bool
    zero: int
    nonzero: int
    flz: int
    gas_limit: int
    gas_used: int
    stated_l1: int
    stated_op: int
    stated_refund: Optional[int]


class Oracle(NamedTuple):
    fn: str
    size: int
    stated: int


class Block(NamedTuple):
    fork: str
    l1: Dict[str, int]
    gas_limit: int
    blob_gas_used: int
    receipts: List[Receipt]
    oracles: List[Oracle]


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def parse_bytes(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than 1000000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    try:
        return json.loads(text, parse_float=_no_float, parse_constant=_no_const)
    except ValueError:
        raise InputError("invalid JSON")
    except RecursionError:
        raise InputError("invalid JSON")


def keys(obj: Any, names: List[str], where: str, optional: Optional[List[str]] = None) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError(where + " must be an object")
    allowed = set(names) | set(optional or [])
    for k in obj:
        if k not in allowed:
            raise InputError(where + ": unknown key " + str(k))
    for k in names:
        if k not in obj:
            raise InputError(where + ": missing key " + k)
    return obj


def num(v: Any, where: str) -> int:
    """A non-negative integer written as a decimal string of at most 36 digits."""
    if not isinstance(v, str) or not 1 <= len(v) <= 36 or not all(c in DIGITS for c in v):
        raise InputError(where + " must be a decimal string of digits")
    return int(v)


def load_receipt(raw: Any, n: int) -> Receipt:
    w = "receipts[%d]" % n
    r = keys(raw, RECEIPT_KEYS, w, ["stated_operator_refund"])
    rid = r["id"]
    if not isinstance(rid, str) or not 1 <= len(rid) <= 30 or not all(33 <= ord(c) < 127 for c in rid):
        raise InputError(w + ".id must be 1 to 30 printable characters without spaces")
    if not isinstance(r["is_deposit"], bool):
        raise InputError(w + ".is_deposit must be true or false")
    gas_limit, gas_used = num(r["gas_limit"], w + ".gas_limit"), num(r["gas_used"], w + ".gas_used")
    if gas_used > gas_limit:
        raise InputError(w + ".gas_used must not be above gas_limit")
    refund = None if "stated_operator_refund" not in r else num(r["stated_operator_refund"], w + ".stated_operator_refund")
    return Receipt(rid, r["is_deposit"], num(r["zero_bytes"], w + ".zero_bytes"), num(r["nonzero_bytes"], w + ".nonzero_bytes"), num(r["fastlz_size"], w + ".fastlz_size"),
                   gas_limit, gas_used, num(r["stated_l1_fee"], w + ".stated_l1_fee"), num(r["stated_operator_fee"], w + ".stated_operator_fee"), refund)


def load_oracle(raw: Any, n: int) -> Oracle:
    w = "oracle_calls[%d]" % n
    if not isinstance(raw, dict) or raw.get("fn") not in ORACLE_FNS:
        raise InputError(w + ".fn must be one of " + ", ".join(ORACLE_FNS))
    field = "unsigned_size" if raw["fn"] == "getL1FeeUpperBound" else "flz_plus_68"
    o = keys(raw, ["fn", field, "stated"], w)
    return Oracle(o["fn"], num(o[field], w + "." + field), num(o["stated"], w + ".stated"))


def load_block(data: bytes) -> Block:
    r = keys(parse_bytes(data), ["fork", "l1block", "gas_limit", "blob_gas_used", "receipts"], "block", ["oracle_calls"])
    fork = r["fork"]
    if fork == "lagoon":
        raise InputError("fork lagoon is out of scope: its post-exec transactions are not modelled")
    if fork not in FORKS:
        raise InputError("fork must be one of " + ", ".join(FORKS))
    raw = keys(r["l1block"], L1_REQUIRED, "l1block", L1_OPTIONAL)
    l1 = {k: num(v, "l1block." + k) for k, v in raw.items()}
    if fork == "bedrock" and ("overhead" not in l1 or "scalar" not in l1):
        raise InputError("l1block needs overhead and scalar for bedrock")
    for k in L1_OPTIONAL:
        l1.setdefault(k, 0)
    rx, oc = r["receipts"], r.get("oracle_calls", [])
    if not isinstance(rx, list) or not isinstance(oc, list) or len(rx) > 200 or len(oc) > 100:
        raise InputError("receipts must be a list of at most 200 and oracle_calls a list of at most 100")
    receipts = [load_receipt(x, i) for i, x in enumerate(rx)]
    if len(set(x.rid for x in receipts)) != len(receipts):
        raise InputError("receipt ids must be different")
    return Block(fork, l1, num(r["gas_limit"], "gas_limit"), num(r["blob_gas_used"], "blob_gas_used"), receipts, [load_oracle(x, i) for i, x in enumerate(oc)])
