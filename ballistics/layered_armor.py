"""Configurable sequential armor model.

Per-layer penetration loss is an explicit calibration input. It defaults to
zero because BSG's exact per-layer loss formula is not public; no hidden
coefficient is fabricated. Probabilities and damage remain community-derived
approximations rather than BSG source behavior.
"""
from dataclasses import dataclass
import math
import random
from .penetration import calculate_armor_interaction, penetration_chance_bounds_pct


@dataclass(frozen=True)
class RepeatedHitRow:
    shot_number: int
    penetration_chance_pct: float
    penetration_chance_range_pct: tuple[float, float]
    expected_health_damage: float
    layer_durability_pct: tuple[float, ...]


@dataclass(frozen=True)
class LayeredArmorResult:
    total_penetration_chance_pct: float
    expected_health_damage: float
    expected_blunt_damage: float
    expected_damage_if_all_layers_penetrated: float
    layer_penetration_chances_pct: tuple[float, ...]
    expected_durability_loss: tuple[float, ...]
    coverage_pct: float
    total_penetration_chance_range_pct: tuple[float, float]
    layer_penetration_chance_ranges_pct: tuple[tuple[float, float], ...]
    layer_penetration_inputs: tuple[float, ...]
    layer_penetration_outputs: tuple[float, ...]


def calculate_layered_armor_interaction(
    penetration, damage, layers, coverage_pct=100.0, blunt_damage_pct=0.0,
    penetration_deviation=0.0
):
    """Estimate a projectile through ordered armor layers.

    Each layer may define penetration_loss_pct: a measured percentage loss
    applied after that layer is penetrated and before the next layer. The
    default is zero/unknown, not a claim that the game has no loss.
    """
    penetration = float(penetration)
    damage = float(damage)
    coverage = float(coverage_pct)
    blunt = float(blunt_damage_pct)
    deviation = float(penetration_deviation)
    values = (penetration, damage, coverage, blunt, deviation)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Armor interaction inputs must be finite.")
    if penetration < 0 or damage <= 0:
        raise ValueError("Ammo damage must be positive and penetration nonnegative.")
    if not 0 <= coverage <= 100:
        raise ValueError("Armor coverage must be between 0 and 100 percent.")
    if not 0 <= blunt <= 100:
        raise ValueError("Blunt damage percentage must be between 0 and 100.")
    if deviation < 0:
        raise ValueError("Penetration deviation must be finite and nonnegative.")
    if not layers:
        return LayeredArmorResult(
            100.0, damage, 0.0, damage, (), (), coverage,
            (100.0, 100.0), (), (), ()
        )

    probabilities, probability_ranges = [], []
    loss_pen, loss_block, damage_factors = [], [], []
    penetration_inputs, penetration_outputs = [], []
    current_penetration = penetration
    current_deviation = deviation
    for layer in layers:
        loss_pct = float(layer.get("penetration_loss_pct", 0.0))
        if not math.isfinite(loss_pct) or not 0 <= loss_pct <= 100:
            raise ValueError("Per-layer penetration loss must be between 0 and 100 percent.")
        penetration_inputs.append(current_penetration)
        result = calculate_armor_interaction(
            current_penetration, damage, layer["armor_class"],
            layer["durability_pct"], layer.get("armor_damage_pct", 100),
            layer["material"]
        )
        probabilities.append(result.penetration_chance_pct / 100.0)
        probability_ranges.append(penetration_chance_bounds_pct(
            current_penetration, current_deviation, layer["armor_class"],
            layer["durability_pct"]))
        loss_pen.append(result.armor_durability_loss_if_penetrates)
        loss_block.append(result.armor_durability_loss_if_blocked)
        damage_factors.append(result.damage_after_penetration / damage)
        loss_factor = 1.0 - loss_pct / 100.0
        current_penetration *= loss_factor
        current_deviation *= loss_factor
        penetration_outputs.append(current_penetration)

    survive = 1.0
    damage_scale = 1.0
    expected_armored_damage = 0.0
    expected_blunt = 0.0
    expected_losses = [0.0] * len(layers)
    for i, probability in enumerate(probabilities):
        reach = survive
        expected_losses[i] += reach * (
            probability * loss_pen[i] + (1.0 - probability) * loss_block[i]
        )
        blocked_blunt = reach * (1.0 - probability) * damage_scale * blunt / 100.0
        expected_blunt += blocked_blunt
        expected_armored_damage += blocked_blunt
        damage_scale *= damage_factors[i]
        survive *= probability
    expected_armored_damage += survive * damage_scale * damage

    coverage_fraction = coverage / 100.0
    uncovered = 1.0 - coverage_fraction
    expected_health = uncovered * damage + coverage_fraction * expected_armored_damage
    expected_blunt *= coverage_fraction
    full_penetration = uncovered + coverage_fraction * survive
    low_survive = math.prod(bounds[0] / 100.0 for bounds in probability_ranges)
    high_survive = math.prod(bounds[1] / 100.0 for bounds in probability_ranges)
    total_range = (
        uncovered + coverage_fraction * low_survive,
        uncovered + coverage_fraction * high_survive,
    )
    expected_losses = [value * coverage_fraction for value in expected_losses]
    return LayeredArmorResult(
        total_penetration_chance_pct=full_penetration * 100.0,
        expected_health_damage=expected_health,
        expected_blunt_damage=expected_blunt,
        expected_damage_if_all_layers_penetrated=damage_scale * damage,
        layer_penetration_chances_pct=tuple(p * 100 for p in probabilities),
        expected_durability_loss=tuple(expected_losses),
        coverage_pct=coverage,
        total_penetration_chance_range_pct=(total_range[0] * 100, total_range[1] * 100),
        layer_penetration_chance_ranges_pct=tuple(probability_ranges),
        layer_penetration_inputs=tuple(penetration_inputs),
        layer_penetration_outputs=tuple(penetration_outputs),
    )



@dataclass(frozen=True)
class MonteCarloArmorResult:
    simulations: int
    shots_per_simulation: int
    mean_damage_per_shot: float
    total_damage_percentiles: tuple[float, float, float]
    full_penetration_rate_pct: float
    mean_final_durability_pct: tuple[float, ...]


def simulate_repeated_hits_monte_carlo(
    penetration, damage, layers, shots=5, simulations=2000,
    coverage_pct=100.0, blunt_damage_pct=0.0, penetration_deviation=0.0,
    seed=1
):
    """Simulate random shot outcomes using the community chance approximation.

    Penetration deviation is sampled uniformly within its supplied +/- range.
    That distribution is an explicit modeling assumption, not a published BSG
    probability distribution. Armor durability and per-layer penetration loss
    are updated after each simulated impact.
    """
    values=(float(penetration),float(damage),float(coverage_pct),
            float(blunt_damage_pct),float(penetration_deviation))
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Monte Carlo armor inputs must be finite.")
    penetration,damage,coverage_pct,blunt_damage_pct,penetration_deviation=values
    if penetration<0 or damage<=0:
        raise ValueError("Penetration must be nonnegative and damage must be positive.")
    if not 0<=coverage_pct<=100 or not 0<=blunt_damage_pct<=100:
        raise ValueError("Coverage and blunt damage must be between 0 and 100 percent.")
    if penetration_deviation<0:
        raise ValueError("Penetration deviation must be nonnegative.")
    if isinstance(shots,bool) or int(shots)!=shots or not 1<=int(shots)<=100:
        raise ValueError("Shot count must be an integer from 1 to 100.")
    if isinstance(simulations,bool) or int(simulations)!=simulations or not 1<=int(simulations)<=100000:
        raise ValueError("Simulation count must be an integer from 1 to 100000.")

    base_layers=[]
    for layer in layers or []:
        if not isinstance(layer,dict):
            raise ValueError("Each armor layer must be a dictionary.")
        maximum=float(layer.get("max_durability",0))
        durability=float(layer.get("durability_pct",0))
        loss=float(layer.get("penetration_loss_pct",0))
        if not math.isfinite(maximum) or maximum<=0:
            raise ValueError("Every simulated armor layer needs verified positive maximum durability.")
        if not math.isfinite(durability) or not 0<=durability<=100:
            raise ValueError("Layer durability must be between 0 and 100 percent.")
        if not math.isfinite(loss) or not 0<=loss<=100:
            raise ValueError("Per-layer penetration loss must be between 0 and 100 percent.")
        base_layers.append(dict(layer))

    rng=random.Random(seed)
    totals=[]
    total_full_penetrations=0
    final_durability=[0.0]*len(base_layers)
    coverage=coverage_pct/100.0
    for _trial in range(int(simulations)):
        current=[dict(layer) for layer in base_layers]
        trial_damage=0.0
        for _shot in range(int(shots)):
            if not current or rng.random()>=coverage:
                trial_damage+=damage
                total_full_penetrations+=1
                continue
            sampled_penetration=max(
                0.0,
                penetration+rng.uniform(-penetration_deviation,penetration_deviation)
            )
            damage_scale=1.0
            passed_all=True
            for layer in current:
                result=calculate_armor_interaction(
                    sampled_penetration,damage,layer["armor_class"],
                    layer["durability_pct"],layer.get("armor_damage_pct",100),
                    layer["material"]
                )
                penetrated=rng.random()<result.penetration_chance_pct/100.0
                durability_loss=(
                    result.armor_durability_loss_if_penetrates if penetrated
                    else result.armor_durability_loss_if_blocked
                )
                maximum=float(layer["max_durability"])
                remaining=max(
                    0.0,float(layer["durability_pct"])-durability_loss/maximum*100.0
                )
                layer["durability_pct"]=remaining
                if not penetrated:
                    trial_damage+=damage*damage_scale*blunt_damage_pct/100.0
                    passed_all=False
                    break
                damage_scale*=result.damage_after_penetration/damage
                sampled_penetration*=1.0-float(layer.get("penetration_loss_pct",0))/100.0
            if passed_all:
                trial_damage+=damage*damage_scale
                total_full_penetrations+=1
        totals.append(trial_damage)
        for index,layer in enumerate(current):
            final_durability[index]+=float(layer["durability_pct"])

    ordered=sorted(totals)
    def percentile(fraction):
        position=(len(ordered)-1)*fraction
        lower=int(position)
        upper=min(lower+1,len(ordered)-1)
        blend=position-lower
        return ordered[lower]*(1-blend)+ordered[upper]*blend
    mean_final=tuple(value/int(simulations) for value in final_durability)
    return MonteCarloArmorResult(
        simulations=int(simulations),
        shots_per_simulation=int(shots),
        mean_damage_per_shot=sum(totals)/(int(simulations)*int(shots)),
        total_damage_percentiles=(percentile(.05),percentile(.50),percentile(.95)),
        full_penetration_rate_pct=total_full_penetrations/(int(simulations)*int(shots))*100.0,
        mean_final_durability_pct=mean_final,
    )



@dataclass(frozen=True)
class ShotOutcomeMonteCarloResult:
    shots_simulated: int
    mean_damage_per_shot: float
    damage_percentiles: tuple[float, float, float]
    all_layer_pass_rate_pct: float
    blocked_rate_pct: float
    uncovered_rate_pct: float
    all_layer_pass_count: int
    blocked_count: int
    uncovered_count: int
    layer_block_counts: tuple[int, ...]
    layer_block_rates_pct: tuple[float, ...]
    mean_durability_loss_pct: tuple[float, ...]
    fragmented_shots_rate_pct: float | None
    mean_fragments_per_shot: float | None
    fragmented_shot_count: int | None
    ricochet_shots_rate_pct: float | None
    mean_ricochets_per_shot: float | None
    ricochet_shot_count: int | None


def simulate_shot_outcomes_monte_carlo(
    penetration, damage, layers, simulations=10000, coverage_pct=100.0,
    blunt_damage_pct=0.0, penetration_deviation=0.0, projectile_count=1,
    fragmentation_probability=None, ricochet_probability=None, seed=2026
):
    """Run independent single-round trials against the supplied starting armor state.

    Armor is not worn down between trials: this estimates the distribution for
    one impact against the selected starting condition. Use
    simulate_repeated_hits_monte_carlo for sequential armor degradation.

    Penetration deviation is sampled uniformly over +/- deviation. Fragmentation
    and ricochet are sampled independently per projectile from supplied source
    probabilities; these event rolls are not converted into extra damage because
    fragment damage and BSG event ordering are not fully known.
    """
    raw_values=(penetration,damage,coverage_pct,blunt_damage_pct,penetration_deviation)
    if any(isinstance(value,bool) for value in raw_values):
        raise ValueError("Monte Carlo inputs must be numeric, not booleans.")
    try:
        values=tuple(float(value) for value in raw_values)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError("Monte Carlo inputs must be numeric.") from exc
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Monte Carlo inputs must be finite.")
    penetration,damage,coverage_pct,blunt_damage_pct,penetration_deviation=values
    if penetration<0 or damage<=0:
        raise ValueError("Penetration must be nonnegative and damage must be positive.")
    if not 0<=coverage_pct<=100 or not 0<=blunt_damage_pct<=100:
        raise ValueError("Coverage and blunt damage must be between 0 and 100 percent.")
    if penetration_deviation<0:
        raise ValueError("Penetration deviation must be nonnegative.")
    def integer_count(value,name,minimum,maximum):
        if isinstance(value,bool):
            raise ValueError(name+" must be an integer.")
        try:
            numeric=float(value)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError(name+" must be an integer.") from exc
        if (not math.isfinite(numeric) or not numeric.is_integer()
                or not minimum<=numeric<=maximum):
            raise ValueError(f"{name} must be an integer from {minimum} to {maximum}.")
        return int(numeric)
    simulations=integer_count(simulations,"Simulation count",1,100000)
    projectile_count=integer_count(projectile_count,"Projectile count",1,100)
    def probability(value,name):
        if value is None:
            return None
        if isinstance(value,bool):
            raise ValueError(name+" probability must be numeric.")
        try:
            result=float(value)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError(name+" probability must be numeric.") from exc
        if not math.isfinite(result) or not 0<=result<=1:
            raise ValueError(name+" probability must be between zero and one.")
        return result
    fragmentation_probability=probability(fragmentation_probability,"Fragmentation")
    ricochet_probability=probability(ricochet_probability,"Ricochet")

    base_layers=[]
    for layer in layers or []:
        if not isinstance(layer,dict):
            raise ValueError("Each armor layer must be a dictionary.")
        numeric_fields=(
            layer.get("max_durability",0),layer.get("durability_pct",0),
            layer.get("penetration_loss_pct",0),layer.get("armor_class"),
            layer.get("armor_damage_pct",100),
        )
        if any(isinstance(value,bool) for value in numeric_fields):
            raise ValueError("Armor layer numeric values cannot be booleans.")
        try:
            maximum,durability,loss,armor_class,armor_damage=(
                float(value) for value in numeric_fields
            )
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError("Armor layer values must be numeric.") from exc
        if (not all(math.isfinite(value) for value in (
                maximum,durability,loss,armor_class,armor_damage
            )) or maximum<=0 or not 0<=durability<=100 or not 0<=loss<=100
                or not armor_class.is_integer() or not 1<=armor_class<=6
                or not 0<=armor_damage<=200):
            raise ValueError("Each armor layer needs a valid class, durability, material and measured modifier values.")
        if not isinstance(layer.get("material"),str) or not layer["material"].strip():
            raise ValueError("Each armor layer needs a supported material name.")
        base_layers.append(dict(layer))

    rng=random.Random(seed)
    damages=[]
    all_pass=blocked=uncovered=fragmented_shots=fragment_count=0
    ricochet_shots=ricochet_count=0
    layer_reached=[0]*len(base_layers)
    layer_blocked=[0]*len(base_layers)
    durability_loss=[0.0]*len(base_layers)
    coverage=coverage_pct/100.0

    for _ in range(int(simulations)):
        if not base_layers or rng.random()>=coverage:
            uncovered+=1
            all_pass+=1
            shot_damage=damage
        else:
            sampled_penetration=max(
                0.0,penetration+rng.uniform(-penetration_deviation,penetration_deviation)
            )
            damage_scale=1.0
            shot_damage=0.0
            passed_all=True
            for index,layer in enumerate(base_layers):
                layer_reached[index]+=1
                result=calculate_armor_interaction(
                    sampled_penetration,damage,layer["armor_class"],
                    layer["durability_pct"],layer.get("armor_damage_pct",100),
                    layer["material"]
                )
                penetrated=rng.random()<result.penetration_chance_pct/100.0
                loss=(result.armor_durability_loss_if_penetrates if penetrated
                      else result.armor_durability_loss_if_blocked)
                durability_loss[index]+=loss/float(layer["max_durability"])*100.0
                if not penetrated:
                    blocked+=1
                    layer_blocked[index]+=1
                    shot_damage=damage*damage_scale*blunt_damage_pct/100.0
                    passed_all=False
                    break
                damage_scale*=result.damage_after_penetration/damage
                sampled_penetration*=1.0-float(layer.get("penetration_loss_pct",0))/100.0
            if passed_all:
                all_pass+=1
                shot_damage=damage*damage_scale
        damages.append(shot_damage)

        if fragmentation_probability is not None:
            fragments=sum(
                1 for _projectile in range(int(projectile_count))
                if rng.random()<fragmentation_probability
            )
            fragment_count+=fragments
            if fragments:
                fragmented_shots+=1
        if ricochet_probability is not None:
            ricochets=sum(
                1 for _projectile in range(int(projectile_count))
                if rng.random()<ricochet_probability
            )
            ricochet_count+=ricochets
            if ricochets:
                ricochet_shots+=1

    ordered=sorted(damages)
    def percentile(fraction):
        position=(len(ordered)-1)*fraction
        lower=int(position)
        upper=min(lower+1,len(ordered)-1)
        blend=position-lower
        return ordered[lower]*(1-blend)+ordered[upper]*blend
    total=float(simulations)
    return ShotOutcomeMonteCarloResult(
        shots_simulated=int(simulations),
        mean_damage_per_shot=sum(damages)/total,
        damage_percentiles=(percentile(.05),percentile(.50),percentile(.95)),
        all_layer_pass_rate_pct=all_pass/total*100.0,
        blocked_rate_pct=blocked/total*100.0,
        uncovered_rate_pct=uncovered/total*100.0,
        all_layer_pass_count=all_pass,
        blocked_count=blocked,
        uncovered_count=uncovered,
        layer_block_counts=tuple(layer_blocked),
        layer_block_rates_pct=tuple(
            layer_blocked[index]/layer_reached[index]*100.0 if layer_reached[index] else 0.0
            for index in range(len(base_layers))
        ),
        mean_durability_loss_pct=tuple(value/total for value in durability_loss),
        fragmented_shots_rate_pct=(
            None if fragmentation_probability is None else fragmented_shots/total*100.0
        ),
        mean_fragments_per_shot=(
            None if fragmentation_probability is None else fragment_count/total
        ),
        fragmented_shot_count=(
            None if fragmentation_probability is None else fragmented_shots
        ),
        ricochet_shots_rate_pct=(
            None if ricochet_probability is None else ricochet_shots/total*100.0
        ),
        mean_ricochets_per_shot=(
            None if ricochet_probability is None else ricochet_count/total
        ),
        ricochet_shot_count=(
            None if ricochet_probability is None else ricochet_shots
        ),
    )

def simulate_repeated_hits(
    penetration, damage, layers, shots=5, coverage_pct=100.0,
    blunt_damage_pct=0.0, penetration_deviation=0.0
):
    """Expected-value repeated-hit model with explicitly calibrated layer loss.

    Each layer needs max_durability in points. Armor penetration power is
    reduced between layers only when a user supplies penetration_loss_pct.
    Durability is updated by expected loss, not randomized shot outcomes.
    """
    if isinstance(shots, bool) or int(shots) != shots or not 1 <= int(shots) <= 100:
        raise ValueError("Shot count must be an integer from 1 to 100.")
    current = []
    for layer in layers:
        maximum = float(layer.get("max_durability", 0))
        if not math.isfinite(maximum) or maximum <= 0:
            raise ValueError("Every layer needs a verified positive maximum durability.")
        item = dict(layer)
        item["durability_pct"] = float(layer["durability_pct"])
        current.append(item)
    history = []
    for number in range(1, int(shots) + 1):
        result = calculate_layered_armor_interaction(
            penetration, damage, current, coverage_pct, blunt_damage_pct,
            penetration_deviation
        )
        history.append(RepeatedHitRow(
            shot_number=number,
            penetration_chance_pct=result.total_penetration_chance_pct,
            penetration_chance_range_pct=result.total_penetration_chance_range_pct,
            expected_health_damage=result.expected_health_damage,
            layer_durability_pct=tuple(layer["durability_pct"] for layer in current),
        ))
        for index, layer in enumerate(current):
            loss = result.expected_durability_loss[index]
            maximum = float(layer["max_durability"])
            layer["durability_pct"] = max(
                0.0, layer["durability_pct"] - loss / maximum * 100.0
            )
    return tuple(history)
