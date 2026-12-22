from pathlib import Path
from pyecore.ecore import EPackage, EClass, EAttribute, EReference, EString, EInt, EDouble, EBoolean, EEnum, EEnumLiteral
from pyecore.resources import ResourceSet, URI
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
root=Path('.specs/model')
for d in ['ecore','generated','diagrams/functional','diagrams/architecture']: (root/d).mkdir(parents=True, exist_ok=True)
p=EPackage('sandkings', nsURI='https://sandkings.local/model/1.0', nsPrefix='sandkings')
classes={name:EClass(name) for name in ['World','Colony','Maw','Unit','Genome','PheromoneGrid','RelationPair','Dynasty','ChronicleEntry','KeeperAction','Policy','Directive']}
p.eClassifiers.extend(classes.values())
enum=EEnum('UnitType', literals=['worker','scout','soldier']); p.eClassifiers.append(enum)
def attrs(c, items):
 for n,t in items: classes[c].eStructuralFeatures.append(EAttribute(n,t))
attrs('World',[('step',EInt),('voxelArrays',EString)])
attrs('Colony',[(n,t) for n,t in [('colony_id',EInt),('house',EString),('generation',EInt),('founded_step',EInt),('currency',EDouble),('keeper_sentiment',EDouble),('breached',EBoolean),('stage',EInt)]])
attrs('Maw',[('colony_id',EInt),('health',EInt),('food_stored',EInt),('alive',EBoolean)])
attrs('Unit',[('unit_id',EInt),('colony_id',EInt),('unit_type',enum),('health',EDouble),('carrying',EString),('laboring_for',EInt),('wage_ratio',EDouble)])
for c in ['Maw','Unit']:
 a=EAttribute('position',EInt,upper=3); classes[c].eStructuralFeatures.append(a)
attrs('Genome',[('aggression',EDouble),('fertility',EDouble),('resilience',EDouble),('brain_hidden',EInt),('brain_depth',EInt),('read_reach',EInt)])
attrs('RelationPair',[('a',EInt),('b',EInt),('trust',EDouble)])
attrs('Dynasty',[('house',EString),('generation',EInt),('founded_step',EInt)])
attrs('ChronicleEntry',[('step',EInt),('text',EString),('salience',EInt)])
attrs('KeeperAction',[('kind',EString)])
def ref(owner,name,target,many=False,contain=False): classes[owner].eStructuralFeatures.append(EReference(name,classes[target],upper=-1 if many else 1,containment=contain))
for x in [('World','colonies','Colony',True,True),('World','pheromoneLayers','PheromoneGrid',True,True),('World','keeperActions','KeeperAction',True,True),('Colony','maw','Maw',False,True),('Colony','units','Unit',True,True),('Colony','genome','Genome',False,True),('Maw','genome','Genome',False,False),('RelationPair','source','Colony',False,False),('RelationPair','target','Colony',False,False),('Colony','dynasty','Dynasty',False,False),('Dynasty','entries','ChronicleEntry',True,True),('Colony','policies','Policy',True,True),('Policy','directives','Directive',True,True),('KeeperAction','target','Colony',False,False)]: ref(*x)
r=ResourceSet().create_resource(URI(str(root/'ecore/sandkings.ecore'))); r.append(p); r.save()
functional='''flowchart TD
 K[Keeper / Researcher / Developer] -->|request| S[Configure or advance run]
 S --> W[World ecology: terrain, feeding, conflict<br/>UC-101 REQ-001–004, 021–022]
 K --> I[Hands, gifts and escape<br/>UC-102 REQ-005–008]
 I --> W
 W --> P[Exchange, labor and relations<br/>UC-104 REQ-014–019]
 W --> M[Fitness and observations]
 M --> T[Train and evolve policies<br/>UC-103 REQ-009–013]
 T -->|directives| W
 P --> H[House history and communication<br/>UC-105 REQ-020–026]
 W --> H
 H --> V[Console and baseline comparison<br/>UC-106 REQ-027–030]
 W --> V
 V --> K
'''
architecture='''flowchart TD
 UI[Keeper / Console UI<br/>REQ-027–029]
 EP[Economy and Politics<br/>REQ-014–019]
 M[Mind: RL + GA<br/>REQ-009–013]
 W[World and Ecology<br/>REQ-001–008, 021–022]
 P[Persistence / Placebo Gate<br/>REQ-030]
 UI -->|interventions| W
 W -->|observations| UI
 W -->|encounters| EP
 EP -->|settlements| W
 W -->|fitness / observations| M
 M -->|directives| W
 W -->|state / comparison inputs| P
 P -->|history / comparison results| UI
'''
(root/'diagrams/functional/functional_flow.mmd').write_text(functional,encoding='utf-8'); (root/'diagrams/architecture/sandkings_architecture.mmd').write_text(architecture,encoding='utf-8')
def render(path,title,boxes,arrows):
 fig,ax=plt.subplots(figsize=(13,8)); ax.set_xlim(0,12); ax.set_ylim(0,10); ax.axis('off'); ax.set_title(title,fontsize=16,weight='bold')
 for x,y,w,h,label in boxes:
  ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.12',facecolor='#e8f1fa',edgecolor='#234a6b',linewidth=1.5)); ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=10,wrap=True)
 for start,end,label in arrows:
  rad = -0.15 if label == 'results → UI' else 0.08
  ax.add_patch(FancyArrowPatch(start,end,arrowstyle='-|>',mutation_scale=15,color='#364b5c',connectionstyle=f'arc3,rad={rad}')); ax.text((start[0]+end[0])/2 - (0.45 if label == 'results → UI' else 0),(start[1]+end[1])/2+0.13,label,fontsize=8,ha='center',bbox=dict(facecolor='white',edgecolor='none',alpha=.8))
 fig.tight_layout(); fig.savefig(path,dpi=160); plt.close(fig)
render(root/'diagrams/architecture/sandkings_architecture.png','Sandkings architecture — conceptual producer → consumer',[(4.2,8.5,3.8,0.8,'Keeper / Console UI\nREQ-027–029'),(.3,6.3,3.1,1,'Economy & Politics\nREQ-014–019'),(8.6,6.3,3.1,1,'Mind: RL + GA\nREQ-009–013'),(4.2,4,3.8,1,'World / Ecology\nREQ-001–008, 021–022'),(4.2,1.4,3.8,1,'Persistence / Placebo Gate\nREQ-030')],[((5.2,8.5),(5.2,5),'interventions'),((7.0,5),(7.0,8.5),'observations'),((4.2,4.8),(2.0,6.3),'encounters'),((3.0,6.3),(4.2,4.3),'settlements'),((8.0,4.8),(10.0,6.3),'fitness'),((9.0,6.3),(8.0,4.3),'directives'),((6.1,4),(6.1,2.4),'state / comparison'),((4.2,1.9),(4.2,8.9),'results → UI')])
render(root/'diagrams/functional/functional_flow.png','Functional flow — UC-101 through UC-106',[(.3,8,3,1,'Keeper / Researcher / Developer'),(4.4,8,3.2,1,'Configure / advance'),(.3,5.5,3.4,1.2,'Intervene / escape\nUC-102 · REQ-005–008'),(4.4,5.5,3.2,1.2,'World ecology\nUC-101 · REQ-001–004'),(8.4,5.5,3.2,1.2,'Train / evolve\nUC-103 · REQ-009–013'),(.3,2.7,3.4,1.2,'Economy / relations\nUC-104 · REQ-014–019'),(4.4,2.7,3.2,1.2,'Houses / communication\nUC-105 · REQ-020–026'),(8.4,2.7,3.2,1.2,'Console / comparison\nUC-106 · REQ-027–030')],[((3.3,8.5),(4.4,8.5),'request'),((6,8),(6,6.7),'advance'),((2,8),(2,6.7),'action'),((3.7,6),(4.4,6),'effects'),((7.6,6.2),(8.4,6.2),'fitness'),((8.4,5.8),(7.6,5.8),'directives'),((4.4,5.5),(3.7,3.9),'encounters'),((4.8,5.5),(5,3.9),'history'),((3.7,3.3),(4.4,3.3),'relations'),((7.6,3.3),(8.4,3.3),'state')])
print('ARTIFACTS_WRITTEN')

