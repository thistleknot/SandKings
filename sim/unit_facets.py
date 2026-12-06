"""DF-inspired bounded per-unit facets: Skills, Items, Preferences, Thoughts, Dispositions.

Spec: docs/specs/SPEC_MAW_BRAINS_DF.md (T2 / T4).
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

LABOR_ROLES: Tuple[str, ...] = (
    "mining",
    "masonry",
    "woodcutting",
    "operate_pump",
    "haul_water",
    "farming",
    "foraging",
    "combat",
    "crafting",
)

SKILL_TIERS: Tuple[str, ...] = (
    "Dabbling",
    "Novice",
    "Adequate",
    "Competent",
    "Skilled",
    "Master",
)

PREFERENCE_KEYS: Tuple[str, ...] = (
    "outdoors",
    "waterworks",
    "mining",
    "solitary",
    "combat",
)

DISPOSITION_KEYS: Tuple[str, ...] = (
    "stress_vulnerability",
    "hard_work",
    "bravery",
    "orderliness",
)

_LABOR_TO_PREF = {
    "mining": "mining",
    "masonry": "mining",
    "woodcutting": "outdoors",
    "operate_pump": "waterworks",
    "haul_water": "waterworks",
    "farming": "outdoors",
    "foraging": "outdoors",
    "combat": "combat",
    "crafting": "solitary",
}

_ITEM_LABOR_BONUS = {
    "pick": {"mining": 0.45, "masonry": 0.20},
    "axe": {"woodcutting": 0.50, "foraging": 0.15},
    "bucket": {"haul_water": 0.45, "operate_pump": 0.25},
    "spear": {"combat": 0.50},
    "rations": {"foraging": 0.15, "farming": 0.15},
    "tool": {"crafting": 0.40, "masonry": 0.25, "operate_pump": 0.20},
}


@dataclass
class UnitSkills:
    """Bounded [0.0, 1.0] skill proficiencies across core DF-inspired labors."""

    xp: Dict[str, float] = field(default_factory=lambda: {r: 0.0 for r in LABOR_ROLES})

    def get(self, labor: str) -> float:
        return float(self.xp.get(labor, 0.0))

    def practice(self, labor: str, delta: float = 0.02) -> float:
        if labor not in self.xp:
            self.xp[labor] = 0.0
        self.xp[labor] = max(0.0, min(1.0, float(self.xp[labor]) + float(delta)))
        return self.xp[labor]

    def tier(self, labor: str) -> int:
        val = self.get(labor)
        return min(len(SKILL_TIERS) - 1, int(val * len(SKILL_TIERS)))

    def tier_name(self, labor: str) -> str:
        return SKILL_TIERS[self.tier(labor)]


@dataclass
class UnitItems:
    """Bounded per-unit inventory (max 4 items) compatible with tech.py."""

    items: List[str] = field(default_factory=list)
    max_items: int = 4

    def add(self, item: str) -> bool:
        if len(self.items) >= self.max_items:
            return False
        self.items.append(str(item))
        return True

    def remove(self, item: str) -> bool:
        if item in self.items:
            self.items.remove(item)
            return True
        return False

    def bonus_for(self, labor: str) -> float:
        bonus = 0.0
        for item in self.items:
            bonus += _ITEM_LABOR_BONUS.get(item, {}).get(labor, 0.0)
        return min(1.0, bonus)


@dataclass
class UnitPreferences:
    """Signed [-1.0, 1.0] affinity for environments/tasks."""

    affinities: Dict[str, float] = field(
        default_factory=lambda: {k: 0.0 for k in PREFERENCE_KEYS}
    )

    def affinity_for_labor(self, labor: str) -> float:
        pref_key = _LABOR_TO_PREF.get(labor, "outdoors")
        return max(-1.0, min(1.0, float(self.affinities.get(pref_key, 0.0))))


@dataclass
class UnitThought:
    """Single bounded thought/mood event."""

    tag: str
    valence: float
    step: int


@dataclass
class UnitDisposition:
    """Four normalized personality facets [0, 1] (neutral 0.5) + stress [0, 1]."""

    traits: Dict[str, float] = field(
        default_factory=lambda: {k: 0.5 for k in DISPOSITION_KEYS}
    )
    stress: float = 0.0

    def apply_stress(self, delta: float) -> float:
        vuln = float(self.traits.get("stress_vulnerability", 0.5))
        scale = 0.5 + vuln if delta > 0 else 1.0
        self.stress = max(0.0, min(1.0, self.stress + delta * scale))
        return self.stress


@dataclass
class UnitFacets:
    """Unified DF-inspired facet bundle attached to an individual SandKing."""

    skills: UnitSkills = field(default_factory=UnitSkills)
    items: UnitItems = field(default_factory=UnitItems)
    preferences: UnitPreferences = field(default_factory=UnitPreferences)
    thoughts: deque = field(default_factory=lambda: deque(maxlen=8))
    disposition: UnitDisposition = field(default_factory=UnitDisposition)
    assigned_labor: str = "foraging"

    def add_thought(self, tag: str, valence: float, step: int) -> None:
        val = max(-1.0, min(1.0, float(valence)))
        self.thoughts.append(UnitThought(tag=str(tag), valence=val, step=int(step)))
        self.disposition.apply_stress(-0.08 * val)

    def mean_thought_valence(self) -> float:
        if not self.thoughts:
            return 0.0
        return sum(t.valence for t in self.thoughts) / len(self.thoughts)

    def practice(self, labor: str, delta: float = 0.02) -> float:
        return self.skills.practice(labor, delta=delta)

    def to_vector(self) -> List[float]:
        """Fixed-length numeric feature vector for Box-Cox labor optimization."""
        vec: List[float] = []
        for r in LABOR_ROLES:
            vec.append(self.skills.get(r))
        for r in LABOR_ROLES:
            vec.append(self.items.bonus_for(r))
        for k in PREFERENCE_KEYS:
            vec.append(float(self.preferences.affinities.get(k, 0.0)))
        for k in DISPOSITION_KEYS:
            vec.append(float(self.disposition.traits.get(k, 0.5)))
        vec.append(float(self.disposition.stress))
        vec.append(self.mean_thought_valence())
        return vec

    def to_dict(self) -> dict:
        return {
            "skills": dict(self.skills.xp),
            "items": list(self.items.items),
            "preferences": dict(self.preferences.affinities),
            "thoughts": [(t.tag, t.valence, t.step) for t in self.thoughts],
            "traits": dict(self.disposition.traits),
            "stress": float(self.disposition.stress),
            "assigned_labor": self.assigned_labor,
        }

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> "UnitFacets":
        if not data:
            return cls()
        obj = cls(
            skills=UnitSkills(xp=dict(data.get("skills", {r: 0.0 for r in LABOR_ROLES}))),
            items=UnitItems(items=list(data.get("items", []))[:4]),
            preferences=UnitPreferences(
                affinities=dict(data.get("preferences", {k: 0.0 for k in PREFERENCE_KEYS}))
            ),
            disposition=UnitDisposition(
                traits=dict(data.get("traits", {k: 0.5 for k in DISPOSITION_KEYS})),
                stress=float(data.get("stress", 0.0)),
            ),
            assigned_labor=str(data.get("assigned_labor", "foraging")),
        )
        for tag, val, st in data.get("thoughts", []):
            obj.thoughts.append(UnitThought(tag=tag, valence=float(val), step=int(st)))
        return obj
