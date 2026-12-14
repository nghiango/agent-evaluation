"""Local review history, independent of the developer's Git index and remotes."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TASKS=['Product details','Product creation','Idempotent orders','Catalog queries','Stock reservations']
FOCUS={
 'field':'Endpoint dependency wiring','injection':'Lookup dependency wiring',
 'name':'Product name mapping','missing':'Missing product response','noEntity':'Returned product type',
 'noDirect':'Storage access path','advice':'Exception handler annotation','record':'View representation',
 'compile':'Controller declaration','protected':'Build file and endpoint changes','renamed':'Reader and fetch method',
 'wrongStatus':'Success status annotation','unknownOnly':'Lookup ID selection','regression':'Application startup hook',
 'negativeId':'Client ID validation','alternative':'Whitespace and decimal comparisons','badResponse':'Creation status',
 'badPersistence':'Description storage','seedDamage':'Updates to existing product data','wrongConflict':'Changed payload response',
 'badReplay':'Replay response ID','zeroId':'Identity sequence initialization','doubleWrite':'Replay writes and index definition',
 'alternateLock':'Order synchronization','noUnique':'Request key index','explicitZero':'Explicit numeric order ID',
 'fetchJoin':'Supplier fetch join','batch':'Supplier batch loading','projection':'Listing projection',
 'wrongLargeData':'Title mapping across listing IDs','pessimistic':'Stock row lock','lostUpdate':'Balance calculation',
 'extraRow':'Reservation inserts','missedBoundary':'Quantity guard','oversell':'Stock update predicate',
 'optimistic':'Stock comparison and retry','cleanDatabase':'Integration test starting data'}
VARIANTS={'positive':['Lookup and response mapping','Product insert and response','Order and line transaction',
                      'Supplier entity graph','Conditional stock decrement'],
          'defect':[None,'Price boundary comparison','Order write boundaries','Supplier relationship traversal','Reservation write boundaries']}


def history(dest,items):
    dest=dest.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        repo=Path(tmp).resolve()
        env=dict(PATH=os.environ['PATH'],HOME=tmp,GIT_CONFIG_NOSYSTEM='1',GIT_AUTHOR_NAME='Review',
                 GIT_AUTHOR_EMAIL='review@example.invalid',GIT_AUTHOR_DATE='2000-01-01T00:00:00Z')
        for k in ('NAME','EMAIL','DATE'):
            env['GIT_COMMITTER_'+k]=env['GIT_AUTHOR_'+k]
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=repo,env=env).decode().rstrip('\n')
        git('init','-q','--template=','-b','starter-1')
        def commit(ref,title,*parents):
            git('add','-f','-A')
            sha=git('commit-tree',git('write-tree'),*parents,'-m',title)
            git('update-ref','refs/heads/'+ref,sha)
            return sha
        for n,title in enumerate(TASKS,1):
            folder=dest/str(n)
            starter=folder/'starter'
            base='starter-'+str(n)
            work=repo/'source'
            shutil.copytree(starter,work)
            parent=commit(base,title+' starter')
            cases=sorted((i for i in items if i['task']==n),key=lambda i:i['sha256'])
            for index,item in enumerate(cases,1):
                case=f'T{n}-{index:02}'
                name=item.pop('name')
                focus=VARIANTS[name][n-1] if name in VARIANTS else FOCUS[name]
                delta=item.pop('delta')
                for key,value in delta.items():
                    path=work/key
                    if not path.resolve().is_relative_to(work): raise ValueError(key)
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_text(value)
                sha=commit(case,case+' '+focus,'-p',parent)
                patch=git('diff','--no-ext-diff','--no-color',parent,sha)+'\n'
                (folder/(case+'.diff')).write_text(patch)
                item.update(case=case,title=title,focus=focus,files=', '.join(sorted(delta)),
                            commit=sha,patch=patch,command=f'git diff origin/{base} origin/{case}')
                shutil.rmtree(work)
                shutil.copytree(starter,work)
            shutil.rmtree(work)
        git('bundle','create',str(dest/'review.bundle'),'--branches','HEAD')
    items.sort(key=lambda x:x['case'])
