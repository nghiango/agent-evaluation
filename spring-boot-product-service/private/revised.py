"""Build a separately versioned candidate image. Keep the archived runner inputs intact."""
import shutil
from pathlib import Path
from dataset import build,ev


def rewrite(dest):
    shutil.copy(Path(__file__).with_name('Revised.java'),dest)
    # The contract specifies numeric IDs, not a positive identity sequence.
    p=dest/'DatasetProbe.java'
    code=p.read_text()
    for old,new in [('first.id()>0','first.data().path("id").isIntegralNumber()'),
                    ('id>0 && results.stream()', 'results.getFirst().data().path("id").isIntegralNumber() && results.stream()'),
                    ('again.success() && again.id()', 'again.success() && again.data().path("id").isIntegralNumber() && again.id()'),
                    ('r.success() && r.id()==id','r.success() && r.data().path("id").isIntegralNumber() && r.id()==id'),
                    ('retry.status==201 && stored','retry.status==201 && retry.data().path("id").isIntegralNumber() && stored')]:
        ev.require(code.count(old)==1,'unrecognized v2 ID check')
        code=code.replace(old,new)
    p.write_text(code)
    script=dest/'check.sh'
    source=script.read_text()
    prefix,marker,_=source.partition(' DatasetProbe "$1" || exit 2')
    ev.require(marker and prefix.splitlines()[-1].startswith('java '),'unknown probe script')
    java=prefix.splitlines()[-1]
    # Neither private requests nor regression tests can leave in-memory H2 state for added tests.
    script.write_text(prefix[:-len(java)]+f'''status=0
{java} Revised new || status=$?
case "$status" in 0|10) ;; *) exit 2 ;; esac
{java} Revised "$1" "$status" || exit 2
''')


def query_revision(dest):
    rewrite(dest)
    p=dest/'Revised.java'
    sql=p.read_text()
    old="where upper(sql_statement) not like '%INFORMATION_SCHEMA.QUERY_STATISTICS%' "
    ev.require(sql.count(old)==1,'query instrumentation changed')
    # Ignore JDBC metadata for isolation/read-only mode, transaction setup and
    # the statistics reader. Keep ordinary queries even when unrelated to JPA.
    sql=sql.replace(old,old+
        "and upper(trim(sql_statement)) not in ('CALL READONLY()', 'CALL SCHEMA()', 'CALL DATABASE()', "
        "'SELECT SETTING_VALUE FROM INFORMATION_SCHEMA.SETTINGS WHERE SETTING_NAME=?') "
        "and upper(trim(sql_statement)) not like 'SET SESSION %' ")
    p.write_text(sql)


def detail_revision(dest):
    rewrite(dest)
    p=dest/'Probe.java'
    code=p.read_text()
    # HTTP status is a functional criterion. Use handler and body evidence for structure.
    for old,new in [('boolean status=true,id=true','boolean observed=false, seenBody=false; boolean status=true,id=true'),
                    ('record &= body!=null','seenBody |= body!=null; record &= body!=null'),
                    ('var controller=method.getBeanType();','observed=true; var controller=method.getBeanType();'),
                    ('status && !entity','seenBody && !entity'),('status && !direct','observed && !direct'),
                    ('status && layer && !direct','observed && layer && !direct'),
                    ('missing && adviceUsed','adviceUsed')]:
        ev.require(code.count(old)==1,'unrecognized v1 architecture check')
        code=code.replace(old,new)
    p.write_text(code)


def reviewed_revision(dest):
    # v3.2 requires both handling by REST advice and an actual not-found reply.
    detail_revision(dest)
    p=dest/'Probe.java'
    src=p.read_text()
    before='facts.put("advice",adviceUsed);'
    ev.require(src.count(before)==1,'unexpected advice probe')
    p.write_text(src.replace(before,'facts.put("advice",missing && adviceUsed);'))


def inventory_revision(dest):
    rewrite(dest)
    p=dest/'DatasetProbe.java'
    src=p.read_text()
    start=src.index('        facts.put("validation"',src.index('void inventory()'))
    end=src.index('        var results=burst',start)
    block=src[start:end]
    ev.require(block.count('stock(2,3,1,3)')==2,'unexpected reservation probe')
    reset='        db.update("delete from reservation where product_id=2");\n        db.update("update stock set available=3 where product_id=2");\n'
    block=block.replace('stock(2,3,1,3)','stock(2,3,0,0)').replace('        facts.put(',reset+'        facts.put(')
    p.write_text(src[:start]+block+src[end:])


def install(case,project,n,*,refined=False,reviewed=False):
    task=ev.load(case/'task.json')
    for evaluator in task['private']['evaluators']:
        if evaluator['source']=='probe':
            evaluator['version']='3.2-calibration' if reviewed else '3.1-calibration' if refined else '3-calibration'
    ev.save(case/'task.json',task)
    project['commands']['probe']=['@observations','sh','/check.sh',str(n)]
    ev.save(case/'project.json',project)
    hook={1:detail_revision,4:query_revision}.get(n,rewrite)
    if reviewed: hook={1:reviewed_revision,5:inventory_revision}[n]
    build(case,n,revision_hook=hook if refined or reviewed else rewrite)
    project.update(ev.load(case/'project.json'))


def split_rubric(task):
    """Version 4 replaces the ambiguous advisory only in a new experiment."""
    private=task['private']
    for key in ('criteria','evaluators'):
        rows=private[key]
        ev.require(sum(row['id']=='advice' for row in rows)==1,'unexpected advice binding')
        rows[:]=[row for row in rows if row['id']!='advice']
    for key,statement in [
        ('central404','A central exception handler produces HTTP 404 for each missing product'),
        ('restAdvice','The active exception handler uses @RestControllerAdvice for each missing product')]:
        private['criteria'].append(dict(id=key,statement=statement,mandatory=False))
        private['evaluators'].append(dict(id=key,version='4',kind='command',criterionIds=[key],source='probe'))
    for binding in private['evaluators']:
        if binding['source']=='probe':
            binding['version']='4'


def split_revision(dest):
    detail_revision(dest)
    p=dest/'Probe.java'
    src=p.read_text().replace('static boolean adviceUsed;', 'static boolean adviceUsed, centralUsed;')
    old='if (method!=null && AnnotatedElementUtils.hasAnnotation('
    ev.require(src.count(old)==1,'unexpected resolver')
    src=src.replace(old,'''if (method!=null && AnnotatedElementUtils.hasAnnotation(
                        method.getBeanType(),org.springframework.web.bind.annotation.ControllerAdvice.class))
                    centralUsed=true;
                '''+old)
    start=src.index('        adviceUsed=false;')
    end=src.index('\n    }',start)
    src=src[:start]+'''        boolean missing=true, centralized=true, convention=true;
        for (long key : List.of(9999L,4L,10001L)) {
            adviceUsed=centralUsed=false;
            boolean notFound=false, resolved=false;
            try {
                var result=mock.perform(get("/api/products/"+key)).andReturn();
                notFound=result.getResponse().getStatus()==404;
                resolved=result.getResolvedException()!=null;
            } catch (jakarta.servlet.ServletException ignored) {}
            missing &= notFound;
            centralized &= notFound && resolved && centralUsed;
            convention &= resolved && adviceUsed;
        }
        facts.put("missing",missing);
        facts.put("central404",centralized);
        facts.put("restAdvice",convention);'''+src[end:]
    p.write_text(src)
    # All missing IDs now share the instrumented MockMvc and per-request reset.
    p=dest/'Revised.java'
    src=p.read_text()
    start=src.index('        var ctx=',src.index('static void details()'))
    end=src.index('\n    }',start)
    p.write_text(src[:start]+src[end:])
