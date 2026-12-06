from typing import Dict, List

from .model import FORKS

MILLION = 1000000
MIN_SIZE = 100 * MILLION
INTERCEPT = -42585600
SLOPE = 836500
DEFAULT_FOOTPRINT_SCALAR = 400


def at_least(fork: str, other: str) -> bool:
    return FORKS.index(fork) >= FORKS.index(other)


def weighted(l1: Dict[str, int]) -> int:
    return 16 * l1["basefee"] * l1["base_fee_scalar"] + l1["blob_base_fee"] * l1["blob_base_fee_scalar"]


def data_gas(zero: int, nonzero: int) -> int:
    return zero * 4 + nonzero * 16


def regression(flz: int) -> int:
    return max(MIN_SIZE, INTERCEPT + SLOPE * flz)


def l1_fee(fork: str, l1: Dict[str, int], zero: int, nonzero: int, flz: int) -> int:
    if fork == "bedrock":
        return (data_gas(zero, nonzero) + l1["overhead"]) * l1["basefee"] * l1["scalar"] // MILLION
    if fork == "ecotone":
        return data_gas(zero, nonzero) * weighted(l1) // (16 * MILLION)
    return regression(flz) * weighted(l1) // (MILLION * MILLION)


def l1_fee_unscaled(l1: Dict[str, int], flz: int) -> int:
    return max(100, INTERCEPT + SLOPE * flz) * weighted(l1) // (MILLION * MILLION)


def upper_bound_flz(size: int) -> int:
    t = size + 68
    return t + t // 255 + 16


def upper_bound(l1: Dict[str, int], size: int) -> int:
    return regression(upper_bound_flz(size)) * weighted(l1) // (MILLION * MILLION)


def l1_gas_used(flz_plus_68: int) -> int:
    return regression(flz_plus_68) * 16 // MILLION


def operator_fee(fork: str, l1: Dict[str, int], gas: int) -> int:
    s, c = l1["operator_fee_scalar"], l1["operator_fee_constant"]
    if not at_least(fork, "isthmus"):
        return 0
    if at_least(fork, "jovian"):
        return gas * s * 100 + c
    return gas * s // MILLION + c


def other_formula(fork: str, l1: Dict[str, int], gas: int) -> int:
    s, c = l1["operator_fee_scalar"], l1["operator_fee_constant"]
    return gas * s // MILLION + c if at_least(fork, "jovian") else gas * s * 100 + c


def footprint(l1: Dict[str, int], flz_sizes: List[int]) -> int:
    scalar = l1["da_footprint_gas_scalar"] or DEFAULT_FOOTPRINT_SCALAR
    return sum(max(100, (INTERCEPT + SLOPE * f) // MILLION) * scalar for f in flz_sizes)
