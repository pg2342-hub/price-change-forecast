"""What a member pays for an e-bike ride under each price schedule.

Sources: the operator's published prices as reported at each change, and the city's
November 2026 announcement of the $3.65 cap that starts on January 19, 2027.
"""

from __future__ import annotations

from dataclasses import dataclass

CAP_MINUTES = 45.0


@dataclass(frozen=True)
class Schedule:
    rate: float  # dollars per minute
    cap: float | None  # most a ride of 45 minutes or less can cost
    cap_everywhere: bool  # False: the cap covers only rides that enter or leave Manhattan


SCHEDULES = {
    "early_2024": Schedule(0.20, 4.00, False),
    "july_2024": Schedule(0.24, 4.80, False),
    "2026": Schedule(0.27, 5.40, False),
    "2027": Schedule(0.27, 3.65, True),
}


def fee(minutes: float, crosses: bool, s: Schedule) -> float:
    """E-bike fee for one member ride. Taxes and the reduced-fare rate are left out."""
    full = minutes * s.rate
    capped = s.cap is not None and minutes <= CAP_MINUTES and (s.cap_everywhere or crosses)
    return min(full, s.cap) if capped else full
