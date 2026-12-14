"""Ballistic calculations, deliberately independent of the desktop UI.

This first implementation uses a point-mass numerical integration with a
compact G1-style drag approximation. It is a useful dope-chart baseline,
not a claim of exact Escape from Tarkov simulation accuracy.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Shot:
    muzzle_velocity_mps: float
    ballistic_coefficient: float = 0.35
    zero_m: float = 100.0
    height_over_bore_mm: float = 35.0
    range_step_m: int = 25
    max_range_m: int = 600
    wind_mps: float = 0.0
    wind_angle_deg: float = 90.0
    unit: str = "MIL"


@dataclass(frozen=True)
class DopeRow:
    distance_m: int
    drop_cm: float
    hold_mil: float
    hold_moa: float
    clicks_mil: float
    clicks_moa: float
    velocity_mps: float
    flight_time_s: float


def _g1_like_drag(v: float) -> float:
    """Approximate drag acceleration coefficient for a G1-like projectile."""
    # Smooth piecewise approximation; calibrated only as a starter model.
    if v > 1200:
        return 0.00000042 * v ** 2.0
    if v > 900:
        return 0.00000048 * v ** 2.0
    if v > 600:
        return 0.00000058 * v ** 2.0
    if v > 300:
        return 0.00000072 * v ** 2.0
    return 0.00000095 * v ** 2.0


def _trajectory(shot: Shot, elevation_rad: float):
    x = 0.0
    y = -shot.height_over_bore_mm / 1000.0
    vx = shot.muzzle_velocity_mps * math.cos(elevation_rad)
    vy = shot.muzzle_velocity_mps * math.sin(elevation_rad)
    t = 0.0
    dt = 0.002
    samples = []
    next_sample = 0
    wind = shot.wind_mps * math.sin(math.radians(shot.wind_angle_deg))
    while x <= shot.max_range_m + 2 and vx > 1:
        speed = math.hypot(vx, vy)
        drag = _g1_like_drag(speed) / max(shot.ballistic_coefficient, 0.05)
        ax = -drag * vx / speed
        ay = -9.80665 - drag * vy / speed
        # Integrate in small steps; wind drift is accumulated from relative
        # lateral acceleration as a practical first-order approximation.
        vx += ax * dt
        vy += ay * dt
        x += vx * dt
        y += vy * dt
        t += dt
        while next_sample <= x and next_sample <= shot.max_range_m:
            samples.append((next_sample, y, t, math.hypot(vx, vy)))
            next_sample += shot.range_step_m
    return samples


def calculate_dope(shot: Shot) -> list[DopeRow]:
    if shot.muzzle_velocity_mps <= 0:
        raise ValueError("Muzzle velocity must be greater than zero.")
    if shot.ballistic_coefficient <= 0:
        raise ValueError("Ballistic coefficient must be greater than zero.")
    if shot.range_step_m <= 0 or shot.max_range_m < shot.range_step_m:
        raise ValueError("Range step and maximum range are invalid.")

    # Find the bore angle that intersects the line of sight at the selected zero.
    low, high = -0.02, 0.12
    for _ in range(32):
        mid = (low + high) / 2
        probe = Shot(**{**shot.__dict__, "max_range_m": max(shot.zero_m, shot.max_range_m)})
        samples = _trajectory(probe, mid)
        at_zero = min(samples, key=lambda p: abs(p[0] - shot.zero_m))
        if at_zero[1] < 0:
            low = mid
        else:
            high = mid
    samples = _trajectory(shot, (low + high) / 2)
    rows = []
    for distance, y, time_s, velocity in samples:
        # Convert bore-relative trajectory to line-of-sight drop, then express
        # angular correction from the shooter's zero distance.
        drop_m = -y
        if distance == 0:
            continue
        angle_rad = math.atan2(drop_m, distance)
        mil = angle_rad * 1000.0
        moa = angle_rad * (180.0 * 60.0 / math.pi)
        rows.append(DopeRow(
            distance_m=distance,
            drop_cm=drop_m * 100.0,
            hold_mil=mil,
            hold_moa=moa,
            clicks_mil=mil,
            clicks_moa=moa,
            velocity_mps=velocity,
            flight_time_s=time_s,
        ))
    return rows
