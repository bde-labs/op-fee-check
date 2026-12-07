# op-fee-check

Check OP Stack receipt fee arithmetic against synthetic block data.

[![Checks](https://github.com/bde-labs/op-fee-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/op-fee-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![License MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

Run these commands from a checkout containing `samples/block.json`:

```sh
uvx --from git+https://github.com/bde-labs/op-fee-check op-fee-check samples/block.json
pipx install git+https://github.com/bde-labs/op-fee-check
op-fee-check samples/block.json
python3 -B -m op_fee_check samples/block.json
```

Example result:

```text
files: 1, errors: 0, warnings: 0
```

## Contributing

Report problems in [issues](https://github.com/bde-labs/op-fee-check/issues). Discuss ideas in [discussions](https://github.com/bde-labs/op-fee-check/discussions).

An offline engineering checker and teaching aid for **made-up** OP Stack (Optimism-style layer-2) receipts. It is not financial advice and promotes no chain or token. It uses only the Python 3 standard library and integers, reads no network and writes no files.

## Use

    python3 -B -m op_fee_check BLOCK [BLOCK ...]
    bash check

Each file holds one block: `fork`, the `l1block` settings in force, the block `gas_limit`, the header `blob_gas_used`, the `receipts` and optional `oracle_calls` (see `samples/block.json`). Every number is a decimal string of digits; a float literal exits 2. `fork` is `bedrock`, `ecotone`, `fjord`, `isthmus`, `jovian` or `karst` (Karst uses the Jovian formulas); `lagoon` exits 2. FastLZ is not implemented: `fastlz_size` is a recorded input.

Output is one line per finding, `<file> <receipt> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 0 with no `error`, 1 with at least one `error`, 2 for bad input or usage.

## Checks

All fees are integers and the floor division is the last step. Deposits pay nothing.

- `l1-fee`: Bedrock `(data gas + overhead) * basefee * scalar // 10^6`. Ecotone `(zero * 4 + nonzero * 16) * W // (16 * 10^6)`. Fjord and later `max(100 * 10^6, -42585600 + 836500 * flz) * W // 10^12`. Here `W = 16 * basefee * base_fee_scalar + blob_base_fee * blob_base_fee_scalar`. A stated fee that used a floor of 100 instead of 100 * 10^6 gets a specific `error`.
- `oracle-views` (Fjord and later, an `error` before): `getL1FeeUpperBound` takes `t = size + 68`, `flz = t + t // 255 + 16`, then the Fjord formula. `getL1GasUsed` is `regression(flz + 68) * 16 // 10^6`, where `flz_plus_68` is already the sum.
- `operator-fee`: Isthmus `gas_used * scalar // 10^6 + constant`, Jovian and Karst `gas_used * scalar * 100 + constant`, earlier forks and deposits 0. A stated fee that follows the other era's formula gets a specific `error`.
- `operator-refund-and-da`: the refund is `f(gas_limit) - f(gas_used)` as op-geth does it, and the fee charged is `f(gas_used)`. A stated refund equal to the spec wording `f(gas_limit - gas_used)` is a `warn`. From Jovian the block DA footprint is the sum over non-deposit receipts of `max(100, (-42585600 + 836500 * flz) // 10^6) * scalar` (scalar 0 means 400); it must equal `blob_gas_used` and be at most the block `gas_limit`.
