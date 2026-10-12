"""Small helpers so each test states the right answer, and fails with a clear message when the app gives another."""
import math
import re

PRESCRIBING = re.compile(r"\b(fix|fixes|fixed|fixing|should|recommend|recommends|recommended|recommendation)\b", re.I)


def same(label, got, want):
    assert got == want, f"{label}: expected {want!r}, got {got!r}"


def near(label, got, want, tolerance):
    assert got is not None and abs(got - want) <= tolerance, \
        f"{label}: expected {want!r}, give or take {tolerance}, got {got!r}"


def has(label, text, part):
    assert part in (text or ""), f"{label}: expected {part!r} in {text!r}"


def identifies_only(label, text):
    """Intrycks audit wording identifies, it doesn't prescribe."""
    words = PRESCRIBING.findall(text or "")
    assert not words, f"{label}: audit wording tells the reader what to do ({', '.join(words)}): {text!r}"


def geodesic_km(a, b):
    """Distance between two {"lat", "lng"} points on the WGS84 ellipsoid, in km (Vincenty's inverse formula).
    Used to check the grid's spacing without relying on the code that builds the grid."""
    major, flat = 6378137.0, 1 / 298.257223563
    minor = (1 - flat) * major
    u1 = math.atan((1 - flat) * math.tan(math.radians(a["lat"])))
    u2 = math.atan((1 - flat) * math.tan(math.radians(b["lat"])))
    diff = math.radians(b["lng"] - a["lng"])
    lam = diff
    for _ in range(200):
        sin_lam, cos_lam = math.sin(lam), math.cos(lam)
        sin_sigma = math.hypot(math.cos(u2) * sin_lam,
                               math.cos(u1) * math.sin(u2) - math.sin(u1) * math.cos(u2) * cos_lam)
        if sin_sigma == 0:
            return 0.0
        cos_sigma = math.sin(u1) * math.sin(u2) + math.cos(u1) * math.cos(u2) * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = math.cos(u1) * math.cos(u2) * sin_lam / sin_sigma
        cos2_alpha = 1 - sin_alpha ** 2
        cos_2sm = cos_sigma - 2 * math.sin(u1) * math.sin(u2) / cos2_alpha if cos2_alpha else 0.0
        c = flat / 16 * cos2_alpha * (4 + flat * (4 - 3 * cos2_alpha))
        previous = lam
        lam = diff + (1 - c) * flat * sin_alpha * (
            sigma + c * sin_sigma * (cos_2sm + c * cos_sigma * (-1 + 2 * cos_2sm ** 2)))
        if abs(lam - previous) < 1e-12:
            break
    u_sq = cos2_alpha * (major ** 2 - minor ** 2) / minor ** 2
    big_a = 1 + u_sq / 16384 * (4096 + u_sq * (-768 + u_sq * (320 - 175 * u_sq)))
    big_b = u_sq / 1024 * (256 + u_sq * (-128 + u_sq * (74 - 47 * u_sq)))
    delta = big_b * sin_sigma * (cos_2sm + big_b / 4 * (
        cos_sigma * (-1 + 2 * cos_2sm ** 2) - big_b / 6 * cos_2sm * (-3 + 4 * sin_sigma ** 2) * (-3 + 4 * cos_2sm ** 2)))
    return minor * big_a * (sigma - delta) / 1000
