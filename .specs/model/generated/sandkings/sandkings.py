"""Definition of meta model 'sandkings'."""
from functools import partial
import pyecore.ecore as Ecore
from pyecore.ecore import *


name = 'sandkings'
nsURI = 'https://sandkings.local/model/1.0'
nsPrefix = 'sandkings'

eClass = EPackage(name=name, nsURI=nsURI, nsPrefix=nsPrefix)

eClassifiers = {}
getEClassifier = partial(Ecore.getEClassifier, searchspace=eClassifiers)
UnitType = EEnum('UnitType', literals=['worker', 'scout', 'soldier'])


class World(EObject, metaclass=MetaEClass):

    step = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    voxelArrays = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    colonies = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)
    pheromoneLayers = EReference(ordered=True, unique=True,
                                 containment=True, derived=False, upper=-1)
    keeperActions = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)

    def __init__(self, *, step=None, voxelArrays=None, colonies=None, pheromoneLayers=None, keeperActions=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if step is not None:
            self.step = step

        if voxelArrays is not None:
            self.voxelArrays = voxelArrays

        if colonies:
            self.colonies.extend(colonies)

        if pheromoneLayers:
            self.pheromoneLayers.extend(pheromoneLayers)

        if keeperActions:
            self.keeperActions.extend(keeperActions)


class Colony(EObject, metaclass=MetaEClass):

    colony_id = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    house = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    generation = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    founded_step = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    currency = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    keeper_sentiment = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    breached = EAttribute(eType=EBoolean, unique=True, derived=False, changeable=True)
    stage = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    maw = EReference(ordered=True, unique=True, containment=True, derived=False)
    units = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)
    genome = EReference(ordered=True, unique=True, containment=True, derived=False)
    dynasty = EReference(ordered=True, unique=True, containment=False, derived=False)
    policies = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)

    def __init__(self, *, colony_id=None, house=None, generation=None, founded_step=None, currency=None, keeper_sentiment=None, breached=None, stage=None, maw=None, units=None, genome=None, dynasty=None, policies=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if colony_id is not None:
            self.colony_id = colony_id

        if house is not None:
            self.house = house

        if generation is not None:
            self.generation = generation

        if founded_step is not None:
            self.founded_step = founded_step

        if currency is not None:
            self.currency = currency

        if keeper_sentiment is not None:
            self.keeper_sentiment = keeper_sentiment

        if breached is not None:
            self.breached = breached

        if stage is not None:
            self.stage = stage

        if maw is not None:
            self.maw = maw

        if units:
            self.units.extend(units)

        if genome is not None:
            self.genome = genome

        if dynasty is not None:
            self.dynasty = dynasty

        if policies:
            self.policies.extend(policies)


class Maw(EObject, metaclass=MetaEClass):

    colony_id = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    health = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    food_stored = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    alive = EAttribute(eType=EBoolean, unique=True, derived=False, changeable=True)
    position = EAttribute(eType=EInt, unique=True, derived=False, changeable=True, upper=-1)
    genome = EReference(ordered=True, unique=True, containment=False, derived=False)

    def __init__(self, *, colony_id=None, health=None, food_stored=None, alive=None, position=None, genome=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if colony_id is not None:
            self.colony_id = colony_id

        if health is not None:
            self.health = health

        if food_stored is not None:
            self.food_stored = food_stored

        if alive is not None:
            self.alive = alive

        if position:
            self.position.extend(position)

        if genome is not None:
            self.genome = genome


class Unit(EObject, metaclass=MetaEClass):

    unit_id = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    colony_id = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    unit_type = EAttribute(eType=UnitType, unique=True, derived=False, changeable=True)
    health = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    carrying = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    laboring_for = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    wage_ratio = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    position = EAttribute(eType=EInt, unique=True, derived=False, changeable=True, upper=-1)

    def __init__(self, *, unit_id=None, colony_id=None, unit_type=None, health=None, carrying=None, laboring_for=None, wage_ratio=None, position=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if unit_id is not None:
            self.unit_id = unit_id

        if colony_id is not None:
            self.colony_id = colony_id

        if unit_type is not None:
            self.unit_type = unit_type

        if health is not None:
            self.health = health

        if carrying is not None:
            self.carrying = carrying

        if laboring_for is not None:
            self.laboring_for = laboring_for

        if wage_ratio is not None:
            self.wage_ratio = wage_ratio

        if position:
            self.position.extend(position)


class Genome(EObject, metaclass=MetaEClass):

    aggression = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    fertility = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    resilience = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    brain_hidden = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    brain_depth = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    read_reach = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)

    def __init__(self, *, aggression=None, fertility=None, resilience=None, brain_hidden=None, brain_depth=None, read_reach=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if aggression is not None:
            self.aggression = aggression

        if fertility is not None:
            self.fertility = fertility

        if resilience is not None:
            self.resilience = resilience

        if brain_hidden is not None:
            self.brain_hidden = brain_hidden

        if brain_depth is not None:
            self.brain_depth = brain_depth

        if read_reach is not None:
            self.read_reach = read_reach


class PheromoneGrid(EObject, metaclass=MetaEClass):

    def __init__(self):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()


class RelationPair(EObject, metaclass=MetaEClass):

    a = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    b = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    trust = EAttribute(eType=EDouble, unique=True, derived=False, changeable=True)
    source = EReference(ordered=True, unique=True, containment=False, derived=False)
    target = EReference(ordered=True, unique=True, containment=False, derived=False)

    def __init__(self, *, a=None, b=None, trust=None, source=None, target=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if a is not None:
            self.a = a

        if b is not None:
            self.b = b

        if trust is not None:
            self.trust = trust

        if source is not None:
            self.source = source

        if target is not None:
            self.target = target


class Dynasty(EObject, metaclass=MetaEClass):

    house = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    generation = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    founded_step = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    entries = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)

    def __init__(self, *, house=None, generation=None, founded_step=None, entries=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if house is not None:
            self.house = house

        if generation is not None:
            self.generation = generation

        if founded_step is not None:
            self.founded_step = founded_step

        if entries:
            self.entries.extend(entries)


class ChronicleEntry(EObject, metaclass=MetaEClass):

    step = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)
    text = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    salience = EAttribute(eType=EInt, unique=True, derived=False, changeable=True)

    def __init__(self, *, step=None, text=None, salience=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if step is not None:
            self.step = step

        if text is not None:
            self.text = text

        if salience is not None:
            self.salience = salience


class KeeperAction(EObject, metaclass=MetaEClass):

    kind = EAttribute(eType=EString, unique=True, derived=False, changeable=True)
    target = EReference(ordered=True, unique=True, containment=False, derived=False)

    def __init__(self, *, kind=None, target=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if kind is not None:
            self.kind = kind

        if target is not None:
            self.target = target


class Policy(EObject, metaclass=MetaEClass):

    directives = EReference(ordered=True, unique=True, containment=True, derived=False, upper=-1)

    def __init__(self, *, directives=None):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()

        if directives:
            self.directives.extend(directives)


class Directive(EObject, metaclass=MetaEClass):

    def __init__(self):
        # if kwargs:
        #    raise AttributeError('unexpected arguments: {}'.format(kwargs))

        super().__init__()
