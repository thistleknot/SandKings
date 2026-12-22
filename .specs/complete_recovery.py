from pathlib import Path
import re,json,hashlib
p=Path('.specs'); (p/'tasks').mkdir(exist_ok=True); (p/'traceability').mkdir(exist_ok=True); (p/'validation').mkdir(exist_ok=True)
tasks=[('L2 survival fitness','REQ-013','DEC-004','sim/evolution.py','tests/test_evolution.py','compare matched survival outcomes and fitness for three varied lineages'),('L3 lineage fitness','REQ-013','DEC-002','sim/evolution.py','tests/test_evolution.py','verify lineage fitness over successive generations with a negative control'),('H1 hive attention','REQ-010','DEC-003','sim/neural_hive.py','tests/test_hive_monitor.py','verify attention changes directives when enabled and baseline remains identical when disabled'),('NEAT status reconciliation','REQ-011','DEC-004','sim/neat.py','tests/test_neat.py','reconcile enabled flags and topology mutation behavior with tests and recovered intent'),('FOL status reconciliation','REQ-026','DEC-004','sim/tongue.py','tests/test_fol_tongue.py','verify proposition and qualifier flow and reconcile implemented versus planned status'),('Slot scrub wiring','REQ-004','DEC-002','sim/terrarium.py','tests/test_population.py','verify reused slots clear prior colony state across three respawns'),('Generated-class consumption boundary','REQ-029','DEC-005','.specs/model/generated/sandkings/sandkings.py','tests/test_spec_index.py','establish actual consumers and decide integration or explicitly documented model-only role; protect handwritten behavior'),('Disabled-feature regression','REQ-030','DEC-006','sim/terrarium.py','tests/test_experiment_procedure.py','compare seeded gate-off outputs byte-for-byte against baseline')]
body='# Implementation and remediation stories\n\nBrownfield recovery 2026-12-21. All stories OPEN; file paths are investigation candidates, not approved edit scopes. Implementation is outside this recovery stage.\n\n'
for i,(title,req,dec,file,test,check) in enumerate(tasks,1): body+=f'## T{i} — {title} [OPEN]\n\nAuthority: {req}, {dec}. Candidate files: `{file}`, `{test}`. Acceptance: {check}. Verify: `C:\\Users\\user\\py310\\Scripts\\python.exe -m pytest {test} -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.\n\n'
(p/'tasks/tasks.md').write_text(body,encoding='utf-8')
req=(p/'reqs/requirements.md').read_text(encoding='utf-8'); stories={}
for match in re.finditer(r'### (US-\d+)(.*?)(?=### US-|\Z)',req,re.S):
 for rid in re.findall(r'REQ-\d+',match.group(2)): stories.setdefault(rid,[]).append(match.group(1))
ucs=list((p/'use_cases').rglob('UC-*.md')); rows=[]
for rid in re.findall(r'^- (REQ-\d+)',req,re.M):
 found=[]
 for f in ucs:
  s=f.read_text(encoding='utf-8')
  if rid in s: found.append(f.stem.split('-')[0]+'-'+f.stem.split('-')[1])
 rows.append(f'| {rid} | {", ".join(stories.get(rid,[])) or "OPEN: no linked story"} | {", ".join(found) or "OPEN: no explicit link"} | [File ontology](../model/file_ontology.md): OPEN — identify input/constants, process and output | OPEN — identify and execute relevant `tests/test_*.py` |')
(p/'traceability/traceability_matrix.md').write_text('# Traceability matrix\n\nBrownfield recovery 2026-12-21. IDs below reflect explicit text links only; missing links and test coverage remain open. Use-case step and symbol-level tracing must be established before claiming coverage.\n\n| Requirement | User story | Use case | Inputs/constants → process → outputs | Test evidence |\n|---|---|---|---|---|\n'+'\n'.join(rows)+'\n',encoding='utf-8')
report='''# Validation report\n\nBrownfield recovery 2026-12-21; human acceptance and application behavior remain OPEN.\n\n| Phase | Source IDs | Objective | Verifiable inputs | Expected output / format | Observed output | Evidence | Bug / disposition |\n|---|---|---|---|---|---|---|\n| Specification | UC-001–005, UC-101–106 | Strict structural validity | 11 current UC Markdown files | zero errors and warnings | 11 files, 0 errors, 0 warnings | strict validator command below | CLOSED for format only |\n| Model | REQ-029, DEC-005 | Load recovered model | sandkings.ecore and generated package | EPackage sandkings and importable Python package | Ecore: sandkings generated: sandkings | loader command below | CLOSED for load/import only |\n| Traceability | REQ-001–030, US-001–010 | establish full chain | requirements, use cases, ontology, tests | explicit steps and symbols linked to test evidence | incomplete links marked OPEN | traceability matrix | OPEN: semantic trace and test execution |\n| Implementation | REQ-013, REQ-011, REQ-026 | survival and optional brain features | representative seeded runs | required outcomes and reproducible artifacts | not executed | tasks T1–T5 | OPEN: implementation and acceptance |\n| Acceptance | REQ-001–030 | user-valued workflows | deployed build and human test cases | accepted outcomes and recorded feedback | not performed | none | OPEN: UAT |\n\n## Executed checks\n\n- `C:\\Users\\user\\py310\\Scripts\\python.exe C:\\Users\\user\\.skills\\use-case-spec\\scripts\\validate_use_case.py --strict <all 11 UC-*.md files>`: exit 0, 0 errors, 0 warnings.\n- `C:\\Users\\user\\py310\\Scripts\\python.exe -c "import sys; from pyecore.resources import ResourceSet, URI; r=ResourceSet().get_resource(URI('.specs/model/ecore/sandkings.ecore')); sys.path.insert(0,'.specs/model/generated'); import sandkings; print('Ecore:',r.contents[0].name,'generated:',sandkings.__name__)"`: exit 0.\n- Manifest integrity command is run after this report is written; see current session output. It verifies hashes and ordering, not semantic completeness.\n\n## Limitations\n\nThe diagrams have not been independently visually inspected in this stage; actual generator execution, application behavior, GUI/executable checks, consumer boundary and human acceptance remain unverified. The generated model is structure, not behavior; handwritten runtime ownership requires confirmation. No claim of outcome improvement is supported.\n'''
(p/'validation/validation_report.md').write_text(report,encoding='utf-8')
# Generate README after all durable artifacts and account for manifest and generator.
files=sorted(x for x in p.rglob('*') if x.is_file() and '__pycache__' not in x.parts and x.name not in ('README.md','deliverables.json'))
readme='# Brownfield recovery — 2026-12-21\n\nCurrent disposition: recovered design artifacts; implementation gaps, complete semantic traceability, behavioral validation, and human acceptance remain OPEN. See the validation report for executed evidence and limits.\n\n## Navigation\n\n| Artifact | Path |\n|---|---|\n'
for f in files: readme+=f'| {f.name} | [{f.as_posix()}]({f.relative_to(p).as_posix()}) |\n'
readme+='| Deliverable manifest | [deliverables.json](deliverables.json) |\n| Navigation | [README.md](README.md) |\n'
(p/'README.md').write_text(readme,encoding='utf-8')
# All required kinds plus all use cases and diagram source/render pairs.
items=[]
def add(id,kind,path,up=(),covers=None):
 f=Path(path); d={'id':id,'kind':kind,'path':f.as_posix(),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'upstream':list(up)}
 if covers:d['covers']=covers
 items.append(d)
add('requirements','requirements',p/'reqs/requirements.md',covers=['user_stories'])
add('decisions','decisions',p/'reqs/decisions.md',['requirements'])
for f in sorted((p/'use_cases/business_use_cases').glob('UC-*.md')): add(f.stem[:6],'business_use_cases',f,['requirements'])
biz=[x['id'] for x in items if x['kind']=='business_use_cases']
add('entity','entity_model',p/'model/entity_model/entity_model.md',biz)
for f in sorted((p/'use_cases/system_use_cases').glob('UC-*.md')): add(f.stem[:6],'system_use_cases',f,['entity'])
sys=[x['id'] for x in items if x['kind']=='system_use_cases']
for name in ['functional/functional_flow','architecture/sandkings_architecture']:
 id=name.split('/')[0]; add(id+'-source','uml_source',p/('model/diagrams/'+name+'.mmd'),sys); add(id+'-render','uml_render',p/('model/diagrams/'+name+'.png'),[id+'-source'])
add('ecore','ecore',p/'model/ecore/sandkings.ecore',['entity'])
add('generated','generated_classes',p/'model/generated/sandkings/sandkings.py',['ecore'])
add('tasks','tasks',p/'tasks/tasks.md',['generated','decisions'])
add('traceability','traceability',p/'traceability/traceability_matrix.md',['tasks'])
add('validation','validation',p/'validation/validation_report.md',['traceability'])
(p/'deliverables.json').write_text(json.dumps({'schema_version':1,'artifacts':items},indent=2)+'\n',encoding='utf-8')
