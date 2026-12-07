import contextlib
import copy
import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple

from op_fee_check.checks import evaluate
from op_fee_check.cli import main
from op_fee_check.fees import footprint, l1_fee, l1_gas_used, operator_fee, upper_bound
from op_fee_check.model import InputError, load_block

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L1 = {"basefee": "20000000000", "blob_base_fee": "3", "base_fee_scalar": "2000", "blob_base_fee_scalar": "800000"}


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def rx(rid: str = "tx", deposit: bool = False, z: int = 10, nz: int = 160, flz: int = 200, limit: int = 30000, used: int = 21000, l1: str = "0", op: str = "0",
       refund: Optional[str] = None) -> Dict[str, Any]:
    d: Dict[str, Any] = {"id": rid, "is_deposit": deposit, "zero_bytes": str(z), "nonzero_bytes": str(nz), "fastlz_size": str(flz), "gas_limit": str(limit), "gas_used": str(used),
                         "stated_l1_fee": l1, "stated_operator_fee": op}
    if refund is not None:
        d["stated_operator_refund"] = refund
    return d


def blk(fork: str, receipts: List[Dict[str, Any]], scalar: str = "1000", const: str = "500", **kw: Any) -> Dict[str, Any]:
    l1 = dict(L1, operator_fee_scalar=scalar, operator_fee_constant=const)
    d: Dict[str, Any] = {"fork": fork, "l1block": l1, "gas_limit": "30000000", "blob_gas_used": "0", "receipts": receipts}
    d.update(kw)
    return d


def lines(o: Dict[str, Any]) -> List[str]:
    return [f.line("x") for f in evaluate(load_block(json.dumps(o).encode("utf-8")))]


def has(out: List[str], text: str) -> bool:
    return any(text in x for x in out)


def errors(out: List[str]) -> List[str]:
    return [x for x in out if " error: " in x or " warn: " in x]


def run_cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def params() -> Dict[str, int]:
    return {k: int(v) for k, v in dict(L1, operator_fee_scalar="1000", operator_fee_constant="500", da_footprint_gas_scalar="0").items()}


class OpFeeTests(unittest.TestCase):
    def test_ecotone_2600_gas(self) -> None:
        self.assertEqual(l1_fee("ecotone", params(), 10, 160, 0), 104000000390)
        self.assertEqual(errors(lines(blk("ecotone", [rx(l1="104000000390")]))), [])
        self.assertTrue(has(lines(blk("ecotone", [rx(l1="104000000391")])), "tx l1-fee error: l1 fee: expected 104000000390, stated 104000000391"))

    def test_fjord_clamp_flz_170(self) -> None:
        self.assertEqual(l1_fee("fjord", params(), 0, 0, 170), 64000000240)
        self.assertEqual(errors(lines(blk("fjord", [rx(flz=170, l1="64000000240")]))), [])

    def test_fjord_flz_200(self) -> None:
        self.assertEqual(l1_fee("fjord", params(), 0, 0, 200), 79817216299)
        self.assertEqual(l1_fee("jovian", params(), 0, 0, 200), 79817216299)
        self.assertEqual(l1_fee("karst", params(), 0, 0, 200), 79817216299)
        self.assertEqual(errors(lines(blk("fjord", [rx(l1="79817216299")]))), [])

    def test_unscaled_clamp_flagged(self) -> None:
        out = lines(blk("fjord", [rx(flz=170, l1="63756416239")]))
        self.assertTrue(has(out, "tx l1-fee error: minimum-size clamp applied unscaled (100 instead of 100000000): expected 64000000240, stated 63756416239"))
        self.assertEqual(len(errors(out)), 1)

    def test_upper_bound_200(self) -> None:
        self.assertEqual(upper_bound(params(), 200), 125322816469)
        call = {"fn": "getL1FeeUpperBound", "unsigned_size": "200", "stated": "125322816469"}
        self.assertEqual(errors(lines(blk("fjord", [], oracle_calls=[call]))), [])
        self.assertTrue(has(lines(blk("ecotone", [], oracle_calls=[call])), "oracle-1 oracle-views error: getL1FeeUpperBound is modelled from Fjord on; the fork is ecotone"))
        self.assertTrue(has(lines(blk("fjord", [], oracle_calls=[dict(call, stated="1")])), "oracle-views error: getL1FeeUpperBound: expected 125322816469, stated 1"))

    def test_l1_gas_used_1995(self) -> None:
        self.assertEqual(l1_gas_used(200), 1995)
        call = {"fn": "getL1GasUsed", "flz_plus_68": "200", "stated": "1995"}
        self.assertEqual(errors(lines(blk("fjord", [], oracle_calls=[call]))), [])
        self.assertTrue(has(lines(blk("fjord", [], oracle_calls=[dict(call, stated="1996")])), "getL1GasUsed: expected 1995, stated 1996"))

    def test_operator_isthmus_521(self) -> None:
        self.assertEqual(operator_fee("isthmus", params(), 21000), 521)
        self.assertEqual(errors(lines(blk("isthmus", [rx(l1="79817216299", op="521")]))), [])
        self.assertEqual(operator_fee("fjord", params(), 21000), 0)
        self.assertTrue(has(lines(blk("fjord", [rx(l1="79817216299", op="521")])), "tx operator-fee error: operator fee: expected 0, stated 521"))

    def test_operator_jovian_2100000500(self) -> None:
        self.assertEqual(operator_fee("jovian", params(), 21000), 2100000500)
        self.assertEqual(operator_fee("karst", params(), 21000), 2100000500)
        out = lines(blk("jovian", [rx(l1="79817216299", op="2100000500", refund="900000000")], blob_gas_used="49600"))
        self.assertEqual(errors(out), [])

    def test_isthmus_formula_after_jovian_flagged(self) -> None:
        out = lines(blk("jovian", [rx(l1="79817216299", op="521")], blob_gas_used="49600"))
        self.assertTrue(has(out, "tx operator-fee error: Isthmus formula after Jovian: expected 2100000500, stated 521"))
        back = lines(blk("isthmus", [rx(l1="79817216299", op="2100000500")]))
        self.assertTrue(has(back, "tx operator-fee error: Jovian formula before Jovian: expected 521, stated 2100000500"))

    def test_refund_45_actual_85_vs_spec_52(self) -> None:
        p = dict(params(), operator_fee_scalar=1000000, operator_fee_constant=7)
        self.assertEqual((operator_fee("isthmus", p, 123) - operator_fee("isthmus", p, 78), operator_fee("isthmus", p, 78), operator_fee("isthmus", p, 45)), (45, 85, 52))
        one = rx(limit=123, used=78, l1="79817216299", op="85", refund="45")
        self.assertEqual(errors(lines(blk("isthmus", [one], scalar="1000000", const="7"))), [])
        out = lines(blk("isthmus", [dict(one, stated_operator_refund="52")], scalar="1000000", const="7"))
        self.assertTrue(has(out, "tx operator-refund-and-da warn: refund 52 follows the spec wording f(gas_limit - gas_used); op-geth gives 45"))
        self.assertEqual(len(errors(out)), 1)
        bad = lines(blk("isthmus", [dict(one, stated_operator_refund="46")], scalar="1000000", const="7"))
        self.assertTrue(has(bad, "tx operator-refund-and-da error: refund: expected 45, stated 46"))

    def test_da_footprint_default_400(self) -> None:
        self.assertEqual(footprint(params(), [100, 200]), 89600)
        txs = [rx("a", flz=100, l1="0"), rx("b", flz=200, l1="79817216299"), rx("d", deposit=True, flz=500)]
        self.assertEqual(footprint(params(), [100, 200, 500]), 89600 + 400 * 375)
        out = lines(blk("jovian", txs, blob_gas_used="89600"))
        self.assertTrue(has(out, "block operator-refund-and-da info: DA footprint 89600, gas_limit 30000000"))
        self.assertFalse(has(out, "blob_gas_used"))
        self.assertTrue(has(lines(blk("jovian", txs, blob_gas_used="89000")), "blob_gas_used: expected DA footprint 89600, stated 89000"))
        self.assertTrue(has(lines(blk("jovian", txs, blob_gas_used="89600", gas_limit="89000")), "DA footprint 89600 is above gas_limit 89000"))
        scaled = blk("jovian", txs[:2], blob_gas_used="44800")
        scaled["l1block"]["da_footprint_gas_scalar"] = "200"
        self.assertFalse(has(lines(scaled), "blob_gas_used"))

    def test_deposit_pays_nothing(self) -> None:
        dep = rx("dep", deposit=True, l1="0", op="0")
        self.assertEqual(errors(lines(blk("jovian", [dep]))), [])
        self.assertEqual(errors(lines(blk("jovian", [dict(dep, stated_operator_refund="0")]))), [])
        out = lines(blk("jovian", [dict(dep, stated_l1_fee="5", stated_operator_fee="7", stated_operator_refund="999999999")]))
        self.assertTrue(has(out, "dep l1-fee error: l1 fee: expected 0, stated 5"))
        self.assertTrue(has(out, "dep operator-fee error: operator fee: expected 0, stated 7"))
        self.assertTrue(has(out, "dep operator-refund-and-da error: refund: expected 0, stated 999999999"))
        dep_isthmus = rx("dep", deposit=True, limit=123, used=78, l1="0", op="0", refund="52")
        out_isthmus = lines(blk("isthmus", [dep_isthmus], scalar="1000000", const="7"))
        self.assertTrue(has(out_isthmus, "dep operator-refund-and-da error: refund: expected 0, stated 52"))
        pre_ok = rx("tx", l1="79817216299", op="0", refund="0")
        self.assertEqual(errors(lines(blk("fjord", [pre_ok]))), [])
        pre_bad = rx("tx", l1="79817216299", op="0", refund="45")
        self.assertTrue(has(lines(blk("fjord", [pre_bad])), "tx operator-refund-and-da error: refund: expected 0, stated 45"))

    def test_float_input_exit_2(self) -> None:
        code, out, err = run_cli([path("float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: " + path("float.json") + ": a float literal is not allowed; use a decimal string" + chr(10))
        self.assertEqual(run_cli([])[0], 2)
        self.assertEqual(run_cli(["--bogus"])[2], "error: expected one or more block files" + chr(10))
        for bad in (blk("lagoon", []), blk("nope", [])):
            with self.assertRaises(InputError):
                load_block(json.dumps(bad).encode("utf-8"))
        number = copy.deepcopy(blk("jovian", []))
        number["gas_limit"] = 5
        with self.assertRaises(InputError):
            load_block(json.dumps(number).encode("utf-8"))

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli([path("block.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, errors: 0, warnings: 0" + chr(10)))
        self.assertTrue(all(32 <= ord(ch) < 127 or ch == chr(10) for ch in out))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli([path("bad_block.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, errors: 3, warnings: 1" + chr(10)))
        self.assertTrue(has(out.split(chr(10)), "tx1 operator-fee error: Isthmus formula after Jovian: expected 2100000500, stated 521"))


if __name__ == "__main__":
    unittest.main()
