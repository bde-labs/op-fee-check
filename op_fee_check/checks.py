from typing import List

from .fees import (at_least, footprint, l1_fee, l1_fee_unscaled, l1_gas_used, operator_fee, other_formula, upper_bound)
from .model import Block, Finding, Receipt


def operator(b: Block, r: Receipt) -> List[Finding]:
    want = 0 if r.deposit else operator_fee(b.fork, b.l1, r.gas_used)
    out = [Finding(r.rid, "operator-fee", "info", "operator fee %d" % want)]
    if r.stated_op != want:
        if not r.deposit and at_least(b.fork, "isthmus") and r.stated_op == other_formula(b.fork, b.l1, r.gas_used):
            name = "Isthmus formula after Jovian" if at_least(b.fork, "jovian") else "Jovian formula before Jovian"
            out.append(Finding(r.rid, "operator-fee", "error", "%s: expected %d, stated %d" % (name, want, r.stated_op)))
        else:
            out.append(Finding(r.rid, "operator-fee", "error", "operator fee: expected %d, stated %d" % (want, r.stated_op)))
    return out


def refund(b: Block, r: Receipt) -> List[Finding]:
    if r.deposit or not at_least(b.fork, "isthmus"):
        if r.stated_refund is None:
            return []
        out = [Finding(r.rid, "operator-refund-and-da", "info", "refund 0")]
        if r.stated_refund != 0:
            out.append(Finding(r.rid, "operator-refund-and-da", "error", "refund: expected 0, stated %d" % r.stated_refund))
        return out
    want = operator_fee(b.fork, b.l1, r.gas_limit) - operator_fee(b.fork, b.l1, r.gas_used)
    out = [Finding(r.rid, "operator-refund-and-da", "info", "refund %d (gas_limit fee minus gas_used fee)" % want)]
    if r.stated_refund is not None and r.stated_refund != want:
        literal = operator_fee(b.fork, b.l1, r.gas_limit - r.gas_used)
        if r.stated_refund == literal:
            out.append(Finding(r.rid, "operator-refund-and-da", "warn", "refund %d follows the spec wording f(gas_limit - gas_used); op-geth gives %d" % (r.stated_refund, want)))
        else:
            out.append(Finding(r.rid, "operator-refund-and-da", "error", "refund: expected %d, stated %d" % (want, r.stated_refund)))
    return out


def l1(b: Block, r: Receipt) -> List[Finding]:
    want = 0 if r.deposit else l1_fee(b.fork, b.l1, r.zero, r.nonzero, r.flz)
    out = [Finding(r.rid, "l1-fee", "info", "l1 fee %d%s" % (want, " (deposit pays nothing)" if r.deposit else ""))]
    if r.stated_l1 != want:
        if not r.deposit and at_least(b.fork, "fjord") and r.stated_l1 == l1_fee_unscaled(b.l1, r.flz):
            out.append(Finding(r.rid, "l1-fee", "error", "minimum-size clamp applied unscaled (100 instead of 100000000): expected %d, stated %d" % (want, r.stated_l1)))
        else:
            out.append(Finding(r.rid, "l1-fee", "error", "l1 fee: expected %d, stated %d" % (want, r.stated_l1)))
    return out


def oracles(b: Block) -> List[Finding]:
    out: List[Finding] = []
    for i, o in enumerate(b.oracles, 1):
        rid = "oracle-%d" % i
        if not at_least(b.fork, "fjord"):
            out.append(Finding(rid, "oracle-views", "error", "%s is modelled from Fjord on; the fork is %s" % (o.fn, b.fork)))
            continue
        want = upper_bound(b.l1, o.size) if o.fn == "getL1FeeUpperBound" else l1_gas_used(o.size)
        out.append(Finding(rid, "oracle-views", "info", "%s expected %d" % (o.fn, want)))
        if o.stated != want:
            out.append(Finding(rid, "oracle-views", "error", "%s: expected %d, stated %d" % (o.fn, want, o.stated)))
    return out


def da(b: Block) -> List[Finding]:
    if not at_least(b.fork, "jovian"):
        return []
    want = footprint(b.l1, [r.flz for r in b.receipts if not r.deposit])
    out = [Finding("block", "operator-refund-and-da", "info", "DA footprint %d, gas_limit %d" % (want, b.gas_limit))]
    if want != b.blob_gas_used:
        out.append(Finding("block", "operator-refund-and-da", "error", "blob_gas_used: expected DA footprint %d, stated %d" % (want, b.blob_gas_used)))
    if want > b.gas_limit:
        out.append(Finding("block", "operator-refund-and-da", "error", "DA footprint %d is above gas_limit %d" % (want, b.gas_limit)))
    return out


def evaluate(b: Block) -> List[Finding]:
    out: List[Finding] = []
    for r in b.receipts:
        out += l1(b, r) + operator(b, r) + refund(b, r)
    return out + oracles(b) + da(b)
