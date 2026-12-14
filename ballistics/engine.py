"""RK4 point-mass trajectory approximation; not BSG's proprietary simulation."""
from dataclasses import dataclass, replace
import math

GRAVITY = 9.80665
DT = 0.002


def apply_velocity_modifiers(base_velocity_mps, *modifiers_pct):
    if any(isinstance(value, bool) for value in (base_velocity_mps,) + tuple(modifiers_pct)):
        raise ValueError("Velocity and modifiers must be numeric values, not booleans.")
    try:
        values = tuple(float(value) for value in (base_velocity_mps,) + tuple(modifiers_pct))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Velocity and modifiers must be numeric.") from exc
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Velocity and modifiers must be finite numbers.")
    base_velocity, *modifiers = values
    combined_modifier = sum(modifiers)
    if not math.isfinite(combined_modifier):
        raise ValueError("Combined velocity modifier must be finite.")
    if base_velocity <= 0 or combined_modifier <= -100:
        raise ValueError("Invalid base velocity or combined velocity modifier.")
    result = base_velocity * (1 + combined_modifier / 100)
    if not math.isfinite(result) or result <= 0:
        raise ValueError("Modified muzzle velocity is outside the supported numeric range.")
    return result


@dataclass(frozen=True)
class Shot:
    muzzle_velocity_mps: float
    ballistic_coefficient: float = .35
    zero_m: int = 100
    height_over_bore_mm: float = 35.0
    range_step_m: int = 25
    max_range_m: int = 1000
    wind_mps: float = 0.0
    wind_angle_deg: float = 90.0
    bullet_mass_g: float | None = None
    base_damage: float | None = None
    base_penetration: float | None = None
    drag_scale: float = 1.0
    damage_falloff_exponent: float = .91
    penetration_falloff_exponent: float = .75
    drag_velocity_exponent: float = 2.0


@dataclass(frozen=True)
class DopeRow:
    distance_m: int
    drop_cm: float
    hold_mil: float
    hold_moa: float
    wind_drift_cm: float
    wind_mil: float
    velocity_mps: float
    flight_time_s: float
    energy_j: float | None
    velocity_retained_pct: float
    damage_at_range: float | None
    penetration_at_range: float | None


def _drag(speed, bc, drag_scale=1.0, velocity_exponent=2.0):
    # Continuous interpolation of the empirical starter profile. These knots
    # are not a verified BSG drag table; measured per-ammo fits must calibrate it.
    anchors = (
        (150.0, .00000095),
        (450.0, .00000072),
        (750.0, .00000058),
        (1050.0, .00000048),
        (1350.0, .00000042),
    )
    if speed <= anchors[0][0]:
        coefficient = anchors[0][1]
    elif speed >= anchors[-1][0]:
        coefficient = anchors[-1][1]
    else:
        coefficient = anchors[-1][1]
        for (low_speed, low_value), (high_speed, high_value) in zip(anchors, anchors[1:]):
            if speed <= high_speed:
                fraction = (speed - low_speed) / (high_speed - low_speed)
                coefficient = low_value + (high_value - low_value) * fraction
                break
    return (drag_scale * coefficient * speed * speed
            * (speed / 900.0) ** (velocity_exponent - 2.0) / max(bc, .05))


def _derivative(s, bc, wind_x, wind_z, drag_scale=1.0, velocity_exponent=2.0):
    """Differentiate ground-relative motion using the full horizontal air velocity."""
    x, y, z, vx, vy, vz = s
    relative_x, relative_y, relative_z = vx - wind_x, vy, vz - wind_z
    speed = math.sqrt(relative_x**2 + relative_y**2 + relative_z**2)
    if speed <= 1e-9:
        return (vx, vy, vz, 0.0, -GRAVITY, 0.0)
    drag = _drag(speed, bc, drag_scale, velocity_exponent)
    return (vx, vy, vz, -drag*relative_x/speed,
            -GRAVITY-drag*relative_y/speed, -drag*relative_z/speed)


def _plus(s, k, scale):
    return tuple(a + b*scale for a, b in zip(s, k))


def _rk4(s, bc, wind_x, wind_z, drag_scale=1.0, velocity_exponent=2.0):
    k1 = _derivative(s, bc, wind_x, wind_z, drag_scale, velocity_exponent)
    k2 = _derivative(_plus(s, k1, DT/2), bc, wind_x, wind_z, drag_scale, velocity_exponent)
    k3 = _derivative(_plus(s, k2, DT/2), bc, wind_x, wind_z, drag_scale, velocity_exponent)
    k4 = _derivative(_plus(s, k3, DT), bc, wind_x, wind_z, drag_scale, velocity_exponent)
    return tuple(a + DT*(b+2*c+2*d+e)/6
                 for a,b,c,d,e in zip(s,k1,k2,k3,k4))


def _integrate(shot, elevation, distances):
    s = (0.0, -shot.height_over_bore_mm/1000, 0.0,
         shot.muzzle_velocity_mps*math.cos(elevation),
         shot.muzzle_velocity_mps*math.sin(elevation), 0.0)
    # Angle is the direction wind comes FROM: 0° headwind, 90° crosswind,
    # 180° tailwind, 270° crosswind from the opposite side.
    wind_angle = math.radians(shot.wind_angle_deg)
    wind_x = -shot.wind_mps * math.cos(wind_angle)
    wind_z = -shot.wind_mps * math.sin(wind_angle)
    targets, result, index, t = sorted(set(distances)), {}, 0, 0.0
    prev = (s[0],s[1],s[2],t,math.sqrt(s[3]**2+s[4]**2+s[5]**2))
    while s[0] < targets[-1]+1 and s[3] > 1 and t < 30:
        s = _rk4(s, shot.ballistic_coefficient, wind_x, wind_z,
                 shot.drag_scale, shot.drag_velocity_exponent)
        t += DT
        speed = math.sqrt(s[3]**2+s[4]**2+s[5]**2)
        cur = (s[0],s[1],s[2],t,speed)
        while index < len(targets) and s[0] >= targets[index]:
            d = targets[index]
            fraction = (d-prev[0])/(cur[0]-prev[0]) if cur[0] > prev[0] else 0
            result[d] = tuple(a+(b-a)*fraction for a,b in zip(prev[1:],cur[1:]))
            index += 1
        prev = cur
        if index == len(targets):
            break
    return result


def velocity_at_range(muzzle_velocity_mps, ballistic_coefficient, distance_m,
                      drag_scale=1.0, drag_velocity_exponent=2.0):
    """Return modeled projectile speed interpolated at the exact downrange distance."""
    values = (muzzle_velocity_mps, ballistic_coefficient, distance_m, drag_scale,
              drag_velocity_exponent)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Calibration inputs must be finite.")
    if min(values) <= 0 or not .5 <= drag_velocity_exponent <= 4.0:
        raise ValueError("Calibration inputs must be positive; drag exponent must be between 0.5 and 4.")
    if not .001 <= drag_scale <= 100.0:
        raise ValueError("Drag scale must be between 0.001 and 100.")

    previous = (0.0, 0.0, 0.0, muzzle_velocity_mps, 0.0, 0.0)
    state = previous
    while state[0] < distance_m and state[3] > 1:
        previous = state
        state = _rk4(state, ballistic_coefficient, 0.0, 0.0,
                     drag_scale, drag_velocity_exponent)

    # A shot that falls below the model's minimum forward speed before the
    # requested range has no useful velocity at that range.
    if state[0] < distance_m:
        return 0.0

    dx = state[0] - previous[0]
    fraction = (distance_m - previous[0]) / dx if dx > 0 else 0.0
    at_range = tuple(a + (b - a) * fraction for a, b in zip(previous, state))
    return math.sqrt(at_range[3]**2 + at_range[4]**2 + at_range[5]**2)


def calibrate_drag_scale(muzzle_velocity_mps, ballistic_coefficient, distance_m, measured_velocity_mps):
    """Fit empirical drag multiplier to one measured in-game velocity."""
    values = (muzzle_velocity_mps, ballistic_coefficient, distance_m, measured_velocity_mps)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Calibration inputs must be finite.")
    if min(values) <= 0:
        raise ValueError("Measured velocity and calibration inputs must be positive.")
    low, high = .001, 100.0
    slow = velocity_at_range(muzzle_velocity_mps, ballistic_coefficient, distance_m, high)
    fast = velocity_at_range(muzzle_velocity_mps, ballistic_coefficient, distance_m, low)
    if measured_velocity_mps < slow or measured_velocity_mps > fast:
        raise ValueError("Measurement is outside the model's calibration range.")
    for _ in range(48):
        mid = (low + high) / 2
        modeled = velocity_at_range(muzzle_velocity_mps, ballistic_coefficient, distance_m, mid)
        if modeled > measured_velocity_mps:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def scale_terminal_stats(base_damage, base_penetration, muzzle_velocity, impact_velocity,
                        damage_exponent=.91, penetration_exponent=.75):
    """Empirical distance falloff approximation, not an official BSG formula.

    Coefficients fit a published fan-tool reference profile and require
    controlled in-game validation before being treated as authoritative.
    """
    values = (base_damage, base_penetration, muzzle_velocity, impact_velocity,
              damage_exponent, penetration_exponent)
    if not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError("Terminal stats, velocities and falloff exponents must be finite and nonnegative.")
    if muzzle_velocity <= 0:
        raise ValueError("Muzzle velocity must be positive.")
    ratio = min(1.0, impact_velocity / muzzle_velocity)
    return (base_damage * ratio ** damage_exponent,
            base_penetration * ratio ** penetration_exponent)


def calibrate_terminal_falloff_exponents(
    base_damage, base_penetration, muzzle_velocity_mps, measurements
):
    """Fit damage and penetration velocity exponents to measured in-game results.

    Measurements are (impact_velocity_mps, observed_damage, observed_penetration).
    At least two distinct sub-muzzle impact velocities are required. Speeds at
    or above muzzle velocity are capped at the base-stat reference because
    gravity can slightly increase total impact speed.
    """
    values = (base_damage, base_penetration, muzzle_velocity_mps)
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("Base damage, base penetration and muzzle velocity must be positive and finite.")
    try:
        samples = tuple(
            (float(velocity), float(damage), float(penetration))
            for velocity, damage, penetration in measurements
        )
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Measurements must be (impact velocity, damage, penetration) triples.")
    if len(samples) < 2:
        raise ValueError("At least two terminal-stat measurements are required.")
    if len({velocity for velocity, _, _ in samples}) != len(samples):
        raise ValueError("Terminal-stat measurements need distinct impact velocities.")
    if len({velocity for velocity, _, _ in samples if velocity < muzzle_velocity_mps}) < 2:
        raise ValueError("At least two distinct sub-muzzle impact velocities are required to fit falloff.")
    damage_points, penetration_points = [], []
    for velocity, damage, penetration in samples:
        if (not all(math.isfinite(value) and value > 0
                    for value in (velocity, damage, penetration))
                or damage > base_damage or penetration > base_penetration):
            raise ValueError("Impact velocities and observed terminal stats must be positive; observed stats cannot exceed base stats.")
        x = math.log(min(1.0, velocity / muzzle_velocity_mps))
        damage_points.append((x, math.log(damage / base_damage)))
        penetration_points.append((x, math.log(penetration / base_penetration)))

    def fit(points):
        denominator = sum(x * x for x, _ in points)
        if denominator <= 1e-12:
            raise ValueError("Measurements do not span enough velocity change to fit falloff.")
        exponent = sum(x * y for x, y in points) / denominator
        if not math.isfinite(exponent) or exponent < 0:
            raise ValueError("Measured terminal stats do not support a nonnegative falloff exponent.")
        residuals = [y - exponent * x for x, y in points]
        rmse = math.sqrt(sum(value * value for value in residuals) / len(residuals))
        return exponent, rmse

    damage_exponent, damage_rmse = fit(damage_points)
    penetration_exponent, penetration_rmse = fit(penetration_points)
    return {
        "damage_exponent": damage_exponent,
        "penetration_exponent": penetration_exponent,
        "damage_log_rmse": damage_rmse,
        "penetration_log_rmse": penetration_rmse,
        "sample_count": len(samples),
    }


def calculate_dope(shot):
    vals = (shot.muzzle_velocity_mps, shot.ballistic_coefficient,
            shot.height_over_bore_mm, shot.wind_mps, shot.wind_angle_deg,
            shot.drag_scale, shot.damage_falloff_exponent,
            shot.penetration_falloff_exponent, shot.drag_velocity_exponent)
    if not all(math.isfinite(v) for v in vals):
        raise ValueError("Shot inputs, including terminal and drag exponents, must be finite.")
    if shot.muzzle_velocity_mps <= 0 or shot.ballistic_coefficient <= 0:
        raise ValueError("Velocity and ballistic coefficient must be positive.")
    if not .001 <= shot.drag_scale <= 100.0:
        raise ValueError("Drag scale must be between 0.001 and 100.")
    if shot.damage_falloff_exponent < 0 or shot.penetration_falloff_exponent < 0:
        raise ValueError("Terminal falloff exponents cannot be negative.")
    if not .5 <= shot.drag_velocity_exponent <= 4.0:
        raise ValueError("Drag velocity exponent must be between 0.5 and 4.")
    if shot.range_step_m <= 0 or shot.max_range_m < shot.range_step_m:
        raise ValueError("Maximum range must be at least one range step.")
    if shot.zero_m <= 0 or shot.zero_m > shot.max_range_m:
        raise ValueError("Zero must be within the selected range.")
    if shot.height_over_bore_mm < 0 or shot.wind_mps < 0:
        raise ValueError("HOB and wind cannot be negative.")
    if shot.base_damage is not None and (not math.isfinite(shot.base_damage) or shot.base_damage < 0):
        raise ValueError('Base damage must be nonnegative when supplied.')
    if shot.base_penetration is not None and (not math.isfinite(shot.base_penetration) or shot.base_penetration < 0):
        raise ValueError('Base penetration must be nonnegative when supplied.')
    if shot.bullet_mass_g is not None and (
        not math.isfinite(shot.bullet_mass_g) or shot.bullet_mass_g <= 0
    ):
        raise ValueError("Projectile mass must be positive when supplied.")

    distances = list(range(shot.range_step_m, shot.max_range_m+1, shot.range_step_m))
    if shot.zero_m not in distances:
        distances.append(shot.zero_m)
    distances.sort()
    # Zero is established in calm air. Crosswind changes the shot, not the sight setting.
    calm = replace(shot, wind_mps=0.0)
    low, high = -.02, .20
    for _ in range(42):
        mid = (low+high)/2
        probe = _integrate(calm, mid, [shot.zero_m])
        if shot.zero_m not in probe:
            raise ValueError("Projectile did not reach selected zero.")
        if probe[shot.zero_m][0] < 0:
            low = mid
        else:
            high = mid
    path = _integrate(shot, (low+high)/2, distances)
    rows = []
    for d in distances:
        if d not in path:
            continue
        y,z,t,velocity = path[d]
        angle, wind_angle = math.atan2(-y,d), math.atan2(-z,d)
        energy = None if shot.bullet_mass_g is None else .5*(shot.bullet_mass_g/1000)*velocity**2
        damage, penetration = (None, None)
        if shot.base_damage is not None and shot.base_penetration is not None:
            damage, penetration = scale_terminal_stats(
                shot.base_damage, shot.base_penetration,
                shot.muzzle_velocity_mps, velocity,
                shot.damage_falloff_exponent, shot.penetration_falloff_exponent)
        rows.append(DopeRow(d,-y*100,angle*1000,angle*180*60/math.pi,
            z*100,wind_angle*1000,velocity,t,energy,
            velocity/shot.muzzle_velocity_mps*100,damage,penetration))
    return rows



def drag_fit_diagnostics(muzzle_velocity_mps, ballistic_coefficient, measurements,
                         drag_scale, drag_velocity_exponent=2.0):
    """Report residual quality for a fitted drag scale without hiding model error."""
    values = (muzzle_velocity_mps, ballistic_coefficient, drag_scale,
              drag_velocity_exponent)
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("Muzzle velocity, ballistic coefficient and drag scale must be finite and positive.")
    try:
        samples = tuple((float(distance), float(velocity)) for distance, velocity in measurements)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Measurements must be (distance, velocity) pairs.")
    if not samples:
        raise ValueError("At least one measurement is required for fit diagnostics.")
    if any(not math.isfinite(distance) or not math.isfinite(velocity)
           or distance <= 0 or velocity <= 0
           for distance, velocity in samples):
        raise ValueError("Each range and measured velocity must be finite and positive.")
    residuals = []
    for distance, measured in samples:
        modeled = velocity_at_range(
            muzzle_velocity_mps, ballistic_coefficient, distance, drag_scale,
            drag_velocity_exponent
        )
        if not math.isfinite(modeled) or modeled <= 0:
            raise ValueError(f"The model did not reach {distance:g} m.")
        residuals.append(modeled - measured)
    absolute = [abs(value) for value in residuals]
    return {
        "sample_count": len(samples),
        "rmse_mps": math.sqrt(sum(value * value for value in residuals) / len(residuals)),
        "max_absolute_error_mps": max(absolute),
        "residuals_mps": tuple(residuals),
    }



def calibrate_drag_curve_multi(muzzle_velocity_mps, ballistic_coefficient, measurements):
    """Fit drag scale and speed-shape exponent from at least three measured ranges.

    The exponent changes drag's velocity dependence around a 900 m/s reference.
    It is an empirical correction, not a claimed BSG drag law.
    """
    if (not math.isfinite(muzzle_velocity_mps) or muzzle_velocity_mps<=0
            or not math.isfinite(ballistic_coefficient) or ballistic_coefficient<=0):
        raise ValueError("Muzzle velocity and ballistic coefficient must be positive and finite.")
    try:
        samples=tuple((float(distance),float(velocity)) for distance,velocity in measurements)
    except (TypeError,ValueError):
        raise ValueError("Measurements must be (distance, velocity) pairs.")
    if len(samples)<3 or len({distance for distance,_ in samples})<3:
        raise ValueError("At least three distinct measured ranges are required to fit drag-curve shape.")
    if not all(math.isfinite(value) for pair in samples for value in pair):
        raise ValueError("Drag curve measurements must be finite.")
    if any(distance<=0 or velocity<=0 for distance,velocity in samples):
        raise ValueError("Each measured range and velocity must be positive.")
    if max(distance for distance,_ in samples)-min(distance for distance,_ in samples)<100:
        raise ValueError("Drag-shape fitting needs at least 100 m of measurement range span.")
    if max(velocity for _,velocity in samples)-min(velocity for _,velocity in samples)<2.0:
        raise ValueError("Drag-shape fitting needs at least 2 m/s of measured velocity spread; use a wider range span.")
    best=None
    for index in range(15):
        exponent=.5+index*.25
        try:
            scale=calibrate_drag_scale_multi(
                muzzle_velocity_mps,ballistic_coefficient,samples,exponent
            )
            report=drag_fit_diagnostics(
                muzzle_velocity_mps,ballistic_coefficient,samples,scale,exponent
            )
        except ValueError:
            continue
        score=report["rmse_mps"]**2
        if best is None or score<best[0]:
            best=(score,scale,exponent,report)
    if best is None:
        raise ValueError("No supported drag curve fit could reproduce all measured velocities.")
    _,scale,center,_=best
    refined=[]
    for index in range(-10,11):
        exponent=min(4.0,max(.5,center+index*.0125))
        try:
            fitted_scale=calibrate_drag_scale_multi(
                muzzle_velocity_mps,ballistic_coefficient,samples,exponent
            )
            report=drag_fit_diagnostics(
                muzzle_velocity_mps,ballistic_coefficient,samples,fitted_scale,exponent
            )
        except ValueError:
            continue
        refined.append((report["rmse_mps"]**2,fitted_scale,exponent,report))
    if refined:
        _,scale,center,report=min(refined,key=lambda item:item[0])
    else:
        report=drag_fit_diagnostics(
            muzzle_velocity_mps,ballistic_coefficient,samples,scale,center
        )
    return {
        "drag_scale":scale,
        "drag_velocity_exponent":center,
        "rmse_mps":report["rmse_mps"],
        "max_absolute_error_mps":report["max_absolute_error_mps"],
        "residuals_mps":report["residuals_mps"],
        "sample_count":len(samples),
    }


def calibrate_drag_scale_multi(muzzle_velocity_mps, ballistic_coefficient,
                               measurements, drag_velocity_exponent=2.0):
    """Fit one drag multiplier to multiple (distance_m, measured_velocity_mps) pairs.

    Uses least-squares velocity residuals and a bounded golden-section search
    in log-scale space for a fixed speed-shape exponent. At least two distinct
    downrange measurements are required; use calibrate_drag_curve_multi to fit
    both scale and shape from three or more ranges.
    """
    if not math.isfinite(muzzle_velocity_mps) or not math.isfinite(ballistic_coefficient):
        raise ValueError("Muzzle velocity and ballistic coefficient must be finite.")
    if muzzle_velocity_mps <= 0 or ballistic_coefficient <= 0:
        raise ValueError("Muzzle velocity and ballistic coefficient must be positive.")
    try:
        samples = tuple((float(distance), float(velocity)) for distance, velocity in measurements)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Measurements must be (distance, velocity) pairs.")
    if len(samples) < 2:
        raise ValueError("At least two measured ranges are required.")
    if any(not math.isfinite(d) or not math.isfinite(v) or d <= 0 or v <= 0
           for d, v in samples):
        raise ValueError("Each range and measured velocity must be finite and positive.")
    if len({d for d, _ in samples}) != len(samples):
        raise ValueError("Measurement distances must be unique.")

    # Reject measurements that the current drag model cannot reproduce
    # anywhere inside the supported calibration interval. Without this check,
    # an impossible data point can silently drive the optimizer to a boundary.
    min_scale, max_scale = .001, 100.0
    for distance, measured in samples:
        fastest = velocity_at_range(
            muzzle_velocity_mps, ballistic_coefficient, distance, min_scale,
            drag_velocity_exponent
        )
        slowest = velocity_at_range(
            muzzle_velocity_mps, ballistic_coefficient, distance, max_scale,
            drag_velocity_exponent
        )
        if slowest > measured or measured > fastest or fastest <= 0:
            raise ValueError(
                f"Measurement at {distance:g} m ({measured:g} m/s) is outside "
                f"the model's supported velocity range ({slowest:g}–{fastest:g} m/s)."
            )

    low, high = math.log(min_scale), math.log(max_scale)
    ratio = (math.sqrt(5.0) - 1.0) / 2.0

    def loss(log_scale):
        scale = math.exp(log_scale)
        residuals = []
        for distance, measured in samples:
            modeled = velocity_at_range(
                muzzle_velocity_mps, ballistic_coefficient, distance, scale,
                drag_velocity_exponent
            )
            if not math.isfinite(modeled) or modeled <= 0:
                return math.inf
            residuals.append((modeled - measured) ** 2)
        return sum(residuals)

    x1 = high - ratio * (high - low)
    x2 = low + ratio * (high - low)
    f1, f2 = loss(x1), loss(x2)
    for _ in range(24):
        if f1 <= f2:
            high, x2, f2 = x2, x1, f1
            x1 = high - ratio * (high - low)
            f1 = loss(x1)
        else:
            low, x1, f1 = x1, x2, f2
            x2 = low + ratio * (high - low)
            f2 = loss(x2)
    return math.exp((low + high) / 2.0)
