"""Offline retrospective verification. Only a separately trusted case supplies commands."""
import argparse
import tempfile
from pathlib import Path
import evaluate as ev


def reconstruct(folder,plan):
    ev.require((folder/'submission.json').is_file(),'missing submission.json; historical hashes cannot reconstruct source')
    seal=ev.load(folder/'integrity.json')
    ev.require({'result.json','execution.json','submission.json','changes.json','agent.json'}<=seal.keys(),'incomplete seal')
    for name,sha in seal.items():
        p=folder/ev.relative(name)
        ev.require(p.parent==folder and not p.is_symlink() and p.is_file() and ev.digest(p.read_bytes())==sha,'artifact integrity failure')
    data=ev.load(folder/'submission.json')
    original=ev.load(folder/'result.json')
    execution=ev.load(folder/'execution.json')
    refs=execution['logs']+execution['artifacts']+original['evidence']+[
        ref for f in original['findings'] for ref in f['evidence']]
    ev.require(all(seal.get(ref['uri'])==ref['sha256'] for ref in refs),'broken evidence chain')
    ev.require(data['schemaVersion']==1 and data['available'],data.get('reason','unsupported submission'))
    ev.require(data['runKey']==original['runKey']==execution['runKey'] and
               data['revision']==plan['revision']==original['revision'] and data['starter']==plan['source']
               and data['task']['id']==plan['task']['id'] and data['task']['public']==plan['task']['public']
               and data['project']['permissions']==plan['project']['permissions'],'incompatible task, scope or revision')
    ev.require(execution['status']==original['executionStatus']=='completed','no completed implementation')
    files=data['starter'].copy()
    if data['guidance'] is not None:
        files['AGENTS.md']=data['guidance']
    ev.require(set(files)==set(data['initialModes']) and sorted(data['patch'])==original['changedFiles'],'patch metadata mismatch')
    changes=ev.load(folder/'changes.json')
    expected={k:ev.digest(v.encode()) if v is not None else None for k,v in data['patch'].items()}
    ev.require(changes==data['patch'] or changes==expected,'patch index mismatch')
    for name,value in data['patch'].items():
        ev.require(ev.permitted_artifact(name,value),'unsafe retained path or value')
        if value is None:
            del files[name]
        else:
            files[name]=value
    ev.require(ev.digest(ev.dump(files).encode())==data['snapshotDigest'] and
               set(data['modes'])==set(files) and all(type(x)==int and 0<=x<=0o777 for x in data['modes'].values()),
               'reconstruction failed')
    return data,original,files,seal


def replay(case,folder,out):
    m=ev.plan(case)
    ev.require(not out.exists() and not out.resolve().is_relative_to(folder.resolve()) and
               not out.resolve().is_relative_to((case/m['project']['repository']['location']).resolve()),'choose a fresh independent output')
    data,original,files,seal=reconstruct(folder,m)
    if 'image' in m['project']['environment']:
        ev.preflight(m['project']['environment']['image'],['true'])
    out.mkdir(mode=0o700)
    errors=[]
    with tempfile.TemporaryDirectory() as d:
        work=Path(d)
        ev.restore(work,files)
        ev.require(ev.snapshot(work)==files,'round trip failed')
        findings,critical,decision,scope=ev.score(dict(m,verificationModes=data['modes']),files,data['patch'],out,'completed',errors)
    def vector(items):
        return {f['criterionId']:f['status'] for f in items}
    result=dict(kind='retrospective',originalRunKey=data['runKey'],originalResultDigest=seal['result.json'],
                revision=m['revision'],snapshotDigest=data['snapshotDigest'],runner=m['runner'],
                evaluators=m['task']['private']['evaluators'],environment=m['project']['environment'],
                sameVerifier=data['task']['private']==m['task']['private'] and data['project']==m['project']
                    and data['runner']==m['runner'] and data.get('scripts')==m['scripts'],
                findings=findings,criticalFailures=critical,acceptance=decision,prohibited=scope,errors=errors,
                matchesOriginal=decision==original['acceptance'] and critical==original['criticalFailures']
                    and scope==original['prohibited'] and vector(findings)==vector(original['findings']))
    ev.save(out/'result.json',result)
    ev.save(out/'integrity.json',{p.name:ev.digest(p.read_bytes()) for p in out.glob('*.json')})
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ['case','attempt','output']:parser.add_argument(key,type=Path)
    args=parser.parse_args()
    try:
        result=replay(args.case,args.attempt,args.output)
        print(result['kind'],result['originalRunKey'],result['acceptance'],'matched',result['matchesOriginal'])
    except (ValueError,OSError,KeyError) as exc:
        parser.error(str(exc))
