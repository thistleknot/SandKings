"""Zerg-style Brood-Organ workshops for DRQ MAW/Spawn (SPEC_MAW_BRAINS_DF T9).

Models living colony organs grown near the MAW:
  - TOOL_GLAND: crafts native tools ('pick', 'axe', 'bucket', 'spear') from ore/wood
  - HYDRO_SIPHON: builds hydraulic lift charge for waterworks
  - MORPH_CHAMBER: biases unit skills/preferences toward the MAW's active goal
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

try:
    from tech import NATIVE_TOOL_RECIPES
except ImportError:
    NATIVE_TOOL_RECIPES = {
        "pick": {"copper": 1, "wood": 1},
        "axe": {"copper": 1, "wood": 1},
        "bucket": {"wood": 1},
        "spear": {"wood": 1, "bone": 1},
    }

ORGAN_TYPES: Tuple[str, ...] = ("tool_gland", "hydro_siphon", "morph_chamber")

_GOAL_TO_TOOL_ORDER = {
    "dig": ("pick", "axe", "bucket", "spear"),
    "water": ("bucket", "pick", "axe", "spear"),
    "food": ("axe", "bucket", "pick", "spear"),
    "defense": ("spear", "axe", "pick", "bucket"),
    "balanced": ("pick", "axe", "bucket", "spear"),
}

_GOAL_TO_MORPH_SKILL = {
    "dig": ("mining", "mining"),
    "water": ("operate_pump", "waterworks"),
    "food": ("woodcutting", "outdoors"),
    "defense": ("combat", "combat"),
    "balanced": ("crafting", "solitary"),
}


@dataclass
class BroodOrgan:
    """A single living Zerg-style workshop organ owned by a colony."""

    organ_type: str
    pos: Tuple[int, int, int]
    charge: float = 0.0
    produced: int = 0
    target_role: str = "balanced"


def place_organ(
    organs: List[BroodOrgan],
    organ_type: str,
    pos: Tuple[int, int, int],
    max_organs: int = 3,
) -> Optional[BroodOrgan]:
    """Grow a new BroodOrgan if under cap and position is unoccupied."""
    if organ_type not in ORGAN_TYPES or len(organs) >= max_organs:
        return None
    if any(o.pos == pos or o.organ_type == organ_type for o in organs):
        return None
    organ = BroodOrgan(organ_type=organ_type, pos=pos)
    organs.append(organ)
    return organ


def _can_afford(recipe: Dict[str, int], ore: Dict[str, int], wood: int, bone: int) -> bool:
    for res, amt in recipe.items():
        if res == "copper" and ore.get("copper", 0) < amt:
            return False
        if res == "wood" and wood < amt:
            return False
        if res == "bone" and bone < amt:
            return False
    return True


def _consume(recipe: Dict[str, int], ore: Dict[str, int], wood: int, bone: int) -> Tuple[int, int]:
    for res, amt in recipe.items():
        if res == "copper":
            ore["copper"] = max(0, ore.get("copper", 0) - amt)
        elif res == "wood":
            wood = max(0, wood - amt)
        elif res == "bone":
            bone = max(0, bone - amt)
    return wood, bone


def tend_organ(
    organ: BroodOrgan,
    facets,
    ore: Dict[str, int],
    wood: int,
    bone: int = 0,
    goal_tag: str = "balanced",
) -> Tuple[Optional[str], int, int, float]:
    """Tend a BroodOrgan with a Spawn unit.

    Returns (crafted_item_or_event, new_wood, new_bone, hydro_lift).
    """
    organ.charge = min(1.0, organ.charge + 0.5)
    if organ.organ_type == "tool_gland" and organ.charge >= 1.0:
        for item in _GOAL_TO_TOOL_ORDER.get(goal_tag, _GOAL_TO_TOOL_ORDER["balanced"]):
            if item in facets.items.items or len(facets.items.items) >= facets.items.max_items:
                continue
            recipe = NATIVE_TOOL_RECIPES.get(item, {})
            if _can_afford(recipe, ore, wood, bone):
                wood, bone = _consume(recipe, ore, wood, bone)
                facets.items.add(item)
                facets.practice("crafting", 0.03)
                organ.charge = 0.0
                organ.produced += 1
                return item, wood, bone, 0.0
        return None, wood, bone, 0.0

    if organ.organ_type == "hydro_siphon" and organ.charge >= 1.0:
        facets.practice("operate_pump", 0.03)
        organ.charge = 0.0
        organ.produced += 1
        return "siphon_pulse", wood, bone, 0.15

    if organ.organ_type == "morph_chamber" and organ.charge >= 1.0:
        skill, pref = _GOAL_TO_MORPH_SKILL.get(goal_tag, ("crafting", "solitary"))
        facets.practice(skill, 0.05)
        cur_pref = float(facets.preferences.affinities.get(pref, 0.0))
        facets.preferences.affinities[pref] = min(1.0, cur_pref + 0.15)
        organ.charge = 0.0
        organ.produced += 1
        organ.target_role = goal_tag
        return f"morph:{skill}", wood, bone, 0.0

    return None, wood, bone, 0.0


def serialize_organs(organs: Optional[List[BroodOrgan]]) -> List[dict]:
    if not organs:
        return []
    return [
        {
            "organ_type": o.organ_type,
            "pos": tuple(o.pos),
            "charge": float(o.charge),
            "produced": int(o.produced),
            "target_role": o.target_role,
        }
        for o in organs
    ]


def deserialize_organs(data: Optional[List[dict]]) -> List[BroodOrgan]:
    if not data:
        return []
    return [
        BroodOrgan(
            organ_type=str(d["organ_type"]),
            pos=tuple(d["pos"]),
            charge=float(d.get("charge", 0.0)),
            produced=int(d.get("produced", 0)),
            target_role=str(d.get("target_role", "balanced")),
        )
        for d in data
    ]
