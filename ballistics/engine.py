"""Approximate point-mass ballistics engine; not an exact Tarkov simulation."""
from dataclasses import dataclass
import math

GRAVITY=9.80665

def apply_velocity_modifiers(base_velocity_mps, *modifiers_pct):
    """Apply additive in-game muzzle-velocity percentage modifiers to ammo velocity."""
    values=(base_velocity_mps,)+tuple(modifiers_pct)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Velocity and modifiers must be finite numbers.")
    if base_velocity_mps<=0:
        raise ValueError("Base muzzle velocity must be greater than zero.")
    total_modifier=sum(modifiers_pct)
    if total_modifier<=-100:
        raise ValueError("Combined muzzle-velocity modifier must be greater than -100%.")
    return base_velocity_mps*(1+total_modifier/100)

@dataclass(frozen=True)
class Shot:
    muzzle_velocity_mps: float
    ballistic_coefficient: float=.35
    zero_m: int=100
    height_over_bore_mm: float=35.0
    range_step_m: int=25
    max_range_m: int=1000
    wind_mps: float=0.0
    wind_angle_deg: float=90.0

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

def _drag(speed,bc):
    if speed<=0:return 0.0
    coefficient=(.00000042 if speed>1200 else .00000048 if speed>900 else .00000058 if speed>600 else .00000072 if speed>300 else .00000095)
    return coefficient*speed*speed/max(bc,.05)

def _integrate(shot,elevation,distances):
    x,y,z=0.0,-shot.height_over_bore_mm/1000.0,0.0
    vx=shot.muzzle_velocity_mps*math.cos(elevation); vy=shot.muzzle_velocity_mps*math.sin(elevation); vz=0.0
    crosswind=shot.wind_mps*math.sin(math.radians(shot.wind_angle_deg))
    dt=.001; t=0.0; wanted=sorted(set(distances)); result={}; index=0
    previous=(x,y,z,t,shot.muzzle_velocity_mps)
    while x<wanted[-1]+1 and vx>1 and t<20:
        relative=math.sqrt(vx*vx+vy*vy+(vz-crosswind)**2)
        drag=_drag(relative,shot.ballistic_coefficient)
        vx+=(-drag*vx/relative)*dt
        vy+=(-GRAVITY-drag*vy/relative)*dt
        vz+=(-drag*(vz-crosswind)/relative)*dt
        x+=vx*dt; y+=vy*dt; z+=vz*dt; t+=dt
        current=(x,y,z,t,math.sqrt(vx*vx+vy*vy+vz*vz))
        while index<len(wanted) and x>=wanted[index]:
            target=wanted[index]; span=current[0]-previous[0]
            f=0 if span<=0 else (target-previous[0])/span
            result[target]=tuple(a+(b-a)*f for a,b in zip(previous[1:],current[1:]))
            index+=1
        previous=current
        if index>=len(wanted):break
    return result

def calculate_dope(shot):
    if not math.isfinite(shot.muzzle_velocity_mps) or shot.muzzle_velocity_mps<=0:raise ValueError("Muzzle velocity must be greater than zero.")
    if not math.isfinite(shot.ballistic_coefficient) or shot.ballistic_coefficient<=0:raise ValueError("Ballistic coefficient must be greater than zero.")
    if shot.range_step_m<=0 or shot.max_range_m<shot.range_step_m:raise ValueError("Maximum range must be at least one range step.")
    if shot.zero_m<=0 or shot.zero_m>shot.max_range_m:raise ValueError("Zero distance must be between 1 m and maximum range.")
    if shot.height_over_bore_mm<0 or shot.wind_mps<0:raise ValueError("Height over bore and wind speed cannot be negative.")
    distances=list(range(shot.range_step_m,shot.max_range_m+1,shot.range_step_m))
    if shot.zero_m not in distances:distances.append(shot.zero_m)
    distances.sort()
    low,high=-.02,.20
    for _ in range(36):
        mid=(low+high)/2; probe=_integrate(shot,mid,[shot.zero_m])
        if shot.zero_m not in probe:raise ValueError("Projectile did not reach the selected zero distance.")
        if probe[shot.zero_m][0]<0:low=mid
        else:high=mid
    path=_integrate(shot,(low+high)/2,distances); rows=[]
    for distance in distances:
        if distance not in path:continue
        y,z,time_s,velocity=path[distance]
        angle=math.atan2(-y,distance); wind_angle=math.atan2(-z,distance)
        rows.append(DopeRow(distance,-y*100,angle*1000,angle*180*60/math.pi,z*100,wind_angle*1000,velocity,time_s))
    return rows
