
from .sandkings import getEClassifier, eClassifiers
from .sandkings import name, nsURI, nsPrefix, eClass
from .sandkings import World, Colony, Maw, Unit, Genome, PheromoneGrid, RelationPair, Dynasty, ChronicleEntry, KeeperAction, Policy, Directive, UnitType


from . import sandkings

__all__ = ['World', 'Colony', 'Maw', 'Unit', 'Genome', 'PheromoneGrid', 'RelationPair',
           'Dynasty', 'ChronicleEntry', 'KeeperAction', 'Policy', 'Directive', 'UnitType']

eSubpackages = []
eSuperPackage = None
sandkings.eSubpackages = eSubpackages
sandkings.eSuperPackage = eSuperPackage

World.colonies.eType = Colony
World.pheromoneLayers.eType = PheromoneGrid
World.keeperActions.eType = KeeperAction
Colony.maw.eType = Maw
Colony.units.eType = Unit
Colony.genome.eType = Genome
Colony.dynasty.eType = Dynasty
Colony.policies.eType = Policy
Maw.genome.eType = Genome
RelationPair.source.eType = Colony
RelationPair.target.eType = Colony
Dynasty.entries.eType = ChronicleEntry
KeeperAction.target.eType = Colony
Policy.directives.eType = Directive

otherClassifiers = [UnitType]

for classif in otherClassifiers:
    eClassifiers[classif.name] = classif
    classif.ePackage = eClass

for classif in eClassifiers.values():
    eClass.eClassifiers.append(classif.eClass)

for subpack in eSubpackages:
    eClass.eSubpackages.append(subpack.eClass)
