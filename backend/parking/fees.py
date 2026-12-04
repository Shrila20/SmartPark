import math


def fee_breakdown(duration_s, fees):
    """Every started billing unit is charged once the free (grace) minutes are used up.

    Example (20/hour, 15 minute unit, 1 minute grace): 50 minutes -> 4 units -> 20.00
    """
    minutes = max(0.0, duration_s) / 60.0
    if minutes <= fees["grace_minutes"]:
        return {"minutes": minutes, "free": True, "units": 0, "billed_minutes": 0, "amount": 0.0}
    units = math.ceil(minutes / fees["unit_minutes"])
    raw = units * fees["rate_per_hour"] * fees["unit_minutes"] / 60.0
    return {"minutes": minutes, "free": False, "units": units,
            "billed_minutes": units * fees["unit_minutes"],
            "amount": round(max(fees["min_fee"], raw), 2)}


def compute_fee(duration_s, fees):
    return fee_breakdown(duration_s, fees)["amount"]
