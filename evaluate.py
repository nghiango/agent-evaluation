"""Sequential v1 evaluation runner. Only trusted configuration may be loaded."""
import argparse
from datetime import datetime, timezone
import shutil
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def load(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


def dump(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False)


def redact(text):
    # Trusted configuration and synthetic source only. Never fetch a secret to mask it.
    return re.sub(r"(?i)sk-[a-z0-9_-]{20,}|bearer\s+[^\s\"]+|"
                  r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                  r"(?:api[_-]?key|password|access_token|refresh_token)[\" ]*[:=]",
                  "[REDACTED]", text)


def save(path, data):
    # Never persist free-form process output, even when nested inside JSON events.
    if isinstance(data, dict) and ('stdout' in data or 'stderr' in data):
        data = dict(data)
        for stream in ('stdout', 'stderr'):
            if stream in data:
                data[stream] = {'characters': len(data[stream]), 'content': 'withheld'}
    encoded = json.dumps(data, indent=2, allow_nan=False)
    require(redact(encoded) == encoded, "sensitive data refused")
    path.write_text(encoded + "\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


# Record the source at module load. A long-lived process must not attribute
# already loaded code to later on-disk edits.
RUNNER_DIGEST = digest(Path(__file__).read_bytes())


def relative(name):
    p = Path(name)
    require(not p.is_absolute() and '..' not in p.parts and p.parts
            and str(p) == name, "unsafe path")
    return p


def snapshot(root):
    require(root.is_dir() and not root.is_symlink(), "expected directory")
    files = {}
    size = 0
    for path in root.rglob('*'):
        require(not path.is_symlink(), "symlink in input")
        if path.is_dir():
            continue
        stat = path.stat()
        size += stat.st_size
        require(path.is_file() and stat.st_nlink == 1 and size <= 4_000_000
                and len(files) < 1000, "unsupported file or snapshot size")
        files[str(path.relative_to(root))] = path.read_bytes().decode()
    return files


def restore(root, files):
    for name, text in files.items():
        path = root / relative(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def fields(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names.split()),
            "expected fields " + names)


def strings(items):
    return isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items)


def index(items):
    require(isinstance(items, list) and items, "expected nonempty list")
    result = {}
    for item in items:
        key = item['id']
        require(re.fullmatch(r'[A-Za-z0-9_-]+', key) and key not in result, "invalid/duplicate ID")
        result[key] = item
    return result


def plan(base):
    p, t, e = (load(base / (n + '.json')) for n in ('project', 'task', 'experiment'))
    fields(p, 'id repository environment commands tools constraints budget permissions thresholds')
    fields(p['repository'], 'location revision')
    fields(t, 'id projectId category difficulty start public private')
    fields(t['start'], 'revision')
    fields(e, 'id projectId objective taskIds baseline variants variables repetitions budget isolation seed metrics')
    for obj in (p, t, e):
        index([obj])
    require(p['id'] == t['projectId'] == e['projectId'] and e['taskIds'] == [t['id']], "ID mismatch")
    source = (base / p['repository']['location']).absolute()
    require(not base.resolve().is_relative_to(source.resolve()), "case cannot be inside source")
    files = snapshot(source)
    for name in files:
        parts = Path(name).parts
        require(not set(parts).intersection({'.git', '.ssh', '.aws', '.codex', 'auth.json'})
                and not any(part.startswith('.env') for part in parts), "private input path")
    rev = 'sha256:' + digest(dump(files).encode())
    require(files and rev == t['start']['revision'] == p['repository']['revision'], "revision mismatch")
    require(not p['constraints'] and p['thresholds'] == {} and p['tools'] == [],
            "encode checks as command bindings")
    require(type(e['seed']) is int and e['isolation'] == 'fresh'
            and e['variables'] == ['contextFiles'] and e['metrics'] == ['durationSeconds','tokens','costUsd'],
            "unsupported experiment")
    for n in [e['repetitions'], p['budget']['seconds'], e['budget']['seconds']]:
        require(type(n) is int and n > 0, "positive integer required")
    for obj in [p, e]:
        fields(obj['budget'], 'seconds')
    pub, private = t['public'], t['private']
    fields(pub, 'description requirements allowed prohibited')
    fields(private, 'criteria evaluators criticalFailures')
    require(strings([t['category'], t['difficulty'], pub['description'], e['objective']])
            and strings(pub['requirements']) and pub['requirements'] and strings(pub['prohibited']),
            "missing task details")
    require(strings(pub['allowed']) and pub['allowed'] and pub['allowed'] == p['permissions']
            and not set(pub['allowed']).intersection(pub['prohibited']), "permissions mismatch")
    for name in pub['allowed']:
        if name.startswith('new:'):
            prefix, ext = name[4:].split('/**/*')
            relative(prefix)
            require(re.fullmatch(r'\.[a-zA-Z0-9]+', ext), 'new-file pattern requires extension')
        else:
            relative(name)
    criteria = index(private['criteria'])
    for c in criteria.values():
        fields(c, 'id statement mandatory')
        require(type(c['mandatory']) is bool and strings([c['statement']]), "invalid criterion")
    require(strings(private['criticalFailures']) and set(private['criticalFailures']) <= criteria.keys(),
            "unknown critical criterion")
    bindings = index(private['evaluators'])
    scripts = {}
    covered = set()
    require(isinstance(p['commands'], dict), "commands must be an object")
    for b in bindings.values():
        fields(b, 'id version kind criterionIds source')
        require(b['kind'] == 'command' and strings([b['version']]) and strings(b['criterionIds'])
                and len(b['criterionIds']) == 1, "expected one criterion per binding" )
        covered.update(b['criterionIds'])
        cmd = p['commands'][b['source']]
        require(strings(cmd) and cmd, "expected argv")
        if cmd[0] == '@observations':
            require(len(cmd)>1 and 'image' in p['environment'], 'observations need isolated command')
        elif cmd[0] == '@scope':
            require(len(cmd) == 1 and b['criterionIds'][0] in private['criticalFailures'],
                    "scope must be critical")
        elif cmd[0] == '@data':
            require(len(cmd) >= 2, "missing trusted data checker")
            checker = (base / relative(cmd[1])).resolve()
            require(not checker.is_relative_to(source.resolve()), "checker inside source")
            scripts[cmd[1]] = checker.read_text()
        else:
            require('image' in p['environment'], "submitted commands need an evaluator image")
    require(['@scope'] in p['commands'].values(), "critical scope check required")
    require(covered == criteria.keys() and len(bindings) == len(covered)
            and set(p['commands']) == {b['source'] for b in bindings.values()}, "criterion coverage")
    variants = index(e['variants'])
    control = variants[e['baseline']]
    require(len(variants) == 2 and control['contextFiles'] == [] and 'AGENTS.md' not in files,
            "expected unguided baseline without overriding existing instructions")
    for v in variants.values():
        fields(v, 'id agent model settings contextFiles skills')
        require(v['settings'] == control['settings'] and v['settings'] in ({},{'mode':'response'}) and v['skills'] == [] and v['agent'] == control['agent']
                and v['model'] == control['model'] and re.fullmatch(r'[A-Za-z0-9_./:@-]+',v['model'])
                and v['contextFiles'] == ([] if v is control else ['guidance/AGENTS.md']),
                "only context may differ")
    guidance = (base / 'guidance/AGENTS.md').read_text()
    require(guidance.strip(), "empty context")
    env = p['environment']
    require(isinstance(env, dict) and env.keys() <= {'image'}, "unsupported environment")
    mock = None
    if control['agent'] == 'mock@1':
        mock = load(base / 'mock.json')
        require(control['model']=='fixture@1' and isinstance(mock, dict) and all(relative(k) and isinstance(x,str) for k,x in mock.items()),
                "invalid mock changes")
    else:
        require(control['agent'] == 'codex@0.175.0', "unsupported adapter")
    order = []
    rng = random.Random(e['seed'])
    for r in range(1, e['repetitions']+1):
        for name in rng.sample(list(variants), 2):
            order.append([e['id'], t['id'], name, r])
    return dict(schemaVersion=1, project=p, task=t, experiment=e, source=files, guidance=guidance,
                mock=mock, scripts=scripts, order=order, python=sys.version, platform=platform.platform(),
                runner=RUNNER_DIGEST, revision=rev)


class CleanupError(RuntimeError):
    """Abort scheduling if a container may still hold a writable mount."""


def docker_env():
    # Docker runs on the host. Never search a submitted working directory for executables.
    paths = os.environ.get('PATH', os.defpath).split(os.pathsep)
    return {'PATH': os.pathsep.join(p for p in paths if os.path.isabs(p)) or os.defpath,
            'HOME': str(Path.home())}


def docker_control(*args):
    return subprocess.run(['docker', *args], env=docker_env(), timeout=15,
                          capture_output=True, check=True).stdout.decode().strip()


def invoke(argv, cwd, stdin, seconds, container=None, *, host_cli=False):
    start = time.monotonic()
    env = {'PATH': os.defpath, 'LANG':'C'}
    if container or host_cli:
        env = docker_env()
    if host_cli:
        env['TMPDIR'] = tempfile.gettempdir()
        env['LANG'] = 'en_US.UTF-8'
    out = err = ''
    code = None
    try:
        proc = subprocess.Popen(argv, cwd=None if container else cwd, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = proc.communicate(stdin.encode(), timeout=seconds)
            status = 'completed' if proc.returncode == 0 else 'failed'
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            status = 'timed_out' if isinstance(exc, subprocess.TimeoutExpired) else 'cancelled'
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = proc.communicate()
        code = proc.returncode
        out, err = (x.decode(errors='replace') for x in (stdout, stderr))
    except OSError as exc:
        status, err = 'failed', str(exc)
    finally:
        if container:
            try:
                cleanup = subprocess.run(['docker','rm','-f',container], env=docker_env(),
                                         capture_output=True, timeout=15)
                if cleanup.returncode and b'No such container' not in cleanup.stderr:
                    raise CleanupError('cannot confirm removal of ' + container)
            except (OSError, subprocess.SubprocessError) as exc:
                raise CleanupError('cannot confirm removal of ' + container) from exc
    return dict(command=argv, status=status, exitCode=code, stdout=out, stderr=err,
                durationSeconds=time.monotonic()-start)


def docker(work, image, argv, stdin, seconds, network='none'):
    require(os.getuid() != 0 and ',' not in str(work), 'non-root user and safe mount required')
    name = 'evaluation-' + secrets.token_hex(12)
    cmd = ['docker','run','--pull=never','--rm','--log-driver=none','-i','--name',name,'--network',network,
           '--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=128',
           '--memory=1g','--cpus=1','--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=128m',
           '--user',f'{os.getuid()}:{os.getgid()}','-e','HOME=/tmp','-w','/work',
           '--mount',f'type=bind,src={work},dst=/work']
    return invoke(cmd + ['--entrypoint',argv[0],image,*argv[1:]], work, stdin, seconds, name)


MOCK = """import json, pathlib, sys
for name, content in json.load(sys.stdin).items():
    path = pathlib.Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
"""


def mock_adapter(work, request, seconds):
    return invoke([sys.executable,'-I','-c',MOCK], work, dump(request['mock']), seconds)


def host_guard(protected):
    # Additional macOS restriction on the CLI itself. The native Codex sandbox stays enabled.
    roots = ' '.join('(subpath ' + json.dumps(str(Path(path).resolve())) + ')' for path in protected)
    return ['/usr/bin/sandbox-exec', '-p',
            '(version 1)(allow default)(deny file-read* file-write* ' + roots + ')']


# Use identical capability settings during discovery and inference.
RESPONSE_FLAGS = [
    '-c', 'web_search="disabled"',
    '-c', 'mcp_servers.node_repl={command="/usr/bin/false",enabled=false}',
    '-c', 'model_reasoning_effort="medium"',
    *[arg for flag in ('shell_tool','unified_exec','plugins','apps','multi_agent',
                       'multi_agent_v2','memories','code_mode_host') for arg in ('--disable',flag)]
]


def check_response_tools(prefix, work):
    result = invoke(prefix + [shutil.which('codex'), *RESPONSE_FLAGS, 'mcp','list','--json'],
                    work, '', 20, host_cli=True)
    require(result['status']=='completed', 'cannot verify response tool isolation')
    servers = json.loads(result['stdout'])
    require(isinstance(servers,list) and all(isinstance(s,dict) and s.get('enabled') is False
                                            for s in servers), 'enabled or unknown MCP server')


def host_preflight(protected):
    require(platform.system() == 'Darwin', 'response mode needs macOS Seatbelt')
    home = Path.home()/'.codex'
    require(Path(os.getenv('CODEX_HOME') or home).resolve()==home.resolve(),
            'response mode expects default ChatGPT login and global policies')
    require(shutil.which('codex'), 'Codex CLI missing')
    with tempfile.TemporaryDirectory() as d:
        work = Path(d).resolve()
        for parent in work.parents:
            for name in ('AGENTS.md','AGENTS.override.md'):
                require(not (parent/name).exists(), 'unexpected temporary ancestor guidance')
        prefix = host_guard(protected)
        denied = invoke(prefix + ['/bin/cat',str(Path(__file__).resolve())],work,'',10)
        require(denied['exitCode'] == 1 and any(x in denied['stderr'] for x in ('Operation not permitted','Permission denied')),
                f"toolkit read isolation failed (sandbox-exec exit {denied['exitCode']}). "
                "Run from normal macOS Terminal and verify codex sandbox -- /usr/bin/true.")
        check_response_tools(prefix,work)
        for args, expected in [(['--version'],'codex-cli 0.175.0'),(['login','status'],'Logged in using ChatGPT')]:
            r = invoke(prefix + [shutil.which('codex'),*args],work,'',20,host_cli=True)
            require(r['status']=='completed' and expected in r['stdout']+r['stderr'],
                    'guarded CLI version or ChatGPT login check failed')
        require(invoke([shutil.which('codex'),'sandbox','--','/usr/bin/true'],work,'',20,
                       host_cli=True)['status']=='completed','native Codex sandbox unavailable')


def response_files(data):
    fields(data, 'files')
    files = {}
    require(isinstance(data['files'],list) and len(data['files'])<=40, 'invalid file list')
    for item in data['files']:
        fields(item,'path content')
        name = str(relative(item['path']))
        require(re.fullmatch(r'[A-Za-z0-9_./-]+',name) and name.casefold() not in files
                and isinstance(item['content'],str), 'invalid output file')
        files[name.casefold()] = (name,item['content'])
    require(len(dump(data))<=500000, 'oversized submission')
    return dict(files.values())


def codex_adapter(work, request, seconds):
    if request.get('protected'):
        # The CLI sees public text only. No model-generated program runs on the host.
        source = snapshot(work)
        source.pop('AGENTS.md',None)
        prompt = request['prompt'] + '\nPublic source files: ' + dump(source) + (
            '\nReturn complete new or changed files as structured output. '
            'Do not invoke tools or write files. Independent verification runs afterwards.')
        request['effectivePrompt']=prompt
        schema = dict(type='object',required=['files'],additionalProperties=False,
                      properties=dict(files=dict(type='array',items=dict(type='object',
                          required=['path','content'],additionalProperties=False,
                          properties=dict(path=dict(type='string'),content=dict(type='string'))))))
        with tempfile.TemporaryDirectory() as d:
            temp = Path(d)
            save(temp/'schema.json', schema)
            args = host_guard(request['protected']) + [shutil.which('codex'),'exec','--ephemeral',
                '--json','--sandbox','read-only','--skip-git-repo-check','--cd',str(work),
                '--model',request['model'],'--output-schema',str(temp/'schema.json'),
                '--output-last-message',str(temp/'answer.json'),*RESPONSE_FLAGS]
            raw = invoke(args+['-'],work,prompt,seconds,host_cli=True)
            raw['command'] = args[3:]+['-']
            if raw['status']=='completed':
                try:
                    files = response_files(load(temp/'answer.json'))
                    require(snapshot(work) == request['initial'], 'unexpected host changes')
                    restore(work,files)
                except (OSError,TypeError,ValueError,KeyError):
                    raw['status']='failed'
                    raw['responseInvalid']=True
            return raw
    cmd = ['codex','exec','--ephemeral','--json','--sandbox','workspace-write',
           '--skip-git-repo-check','--cd','/work','--model',request['model'],'-']
    check_network(request['network'])
    return docker(work, request['image'], cmd, request['prompt'], seconds, request['network'])


def error(kind, code):
    return dict(kind=kind, code=str(code), message=f'{kind} failure ({code})')


def failure_diagnostic(raw, events):
    """Emit only fixed labels. Provider messages can contain arbitrary secrets."""
    if raw.get('responseInvalid'):
        return 'response_validation_failed'
    if raw['status'] in ('timed_out', 'cancelled'):
        return raw['status']
    rules = (
        ('model_unavailable', r'model_not_found|unsupported_model|model.{0,160}(?:not supported|unavailable|does not exist|not available|not found|not allowed)'),
        ('quota_exhausted', r'insufficient_quota|usage limit|exceeded.{0,40}quota'),
        ('rate_limited', r'rate.limit|too many requests|status[: ]+429'),
        ('authentication_failed', r'unauthorized|not logged in|invalid_api_key|token expired|status[: ]+401'),
        ('access_denied', r'forbidden|status[: ]+403'),
        ('invalid_schema', r'invalid.{0,40}schema|invalid_json_schema'),
        ('invalid_request', r'invalid_request|bad request|unsupported parameter|status[: ]+400'),
        ('sandbox_denied', r'sandbox_apply|operation not permitted|permission denied'),
        ('cli_configuration', r'unknown feature|unexpected argument|failed to load.{0,40}config'),
        ('network_failure', r'connection refused|dns error|stream disconnected|error sending request|connection reset'),
        ('service_failure', r'server_error|service unavailable|status[: ]+50[0234]'),
    )
    messages = [dump(e) for e in reversed(events) if e.get('type') in ('turn.failed','error')]
    for message in [*messages, raw['stderr']]:
        for label, pattern in rules:
            if re.search(pattern, message, re.I):
                return label
    return 'unclassified_turn_failure' if messages else 'unclassified_cli_failure'


def usage(stdout):
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    turns = [x.get('usage') for x in events if x.get('type') == 'turn.completed']
    tokens = None
    if turns and all(isinstance(u,dict) and all(type(u.get(k)) is int and u[k]>=0
                    for k in ('input_tokens','output_tokens')) for u in turns):
        tokens = sum(u['input_tokens'] + u['output_tokens'] for u in turns)
    return tokens, events


def metric(name, unit, value, source):
    m = dict(name=name, unit=unit, value=value, source=source)
    if value is None:
        m['reason'] = 'unavailable from adapter'
    return m


def evidence(path):
    return dict(uri=path.name, sha256=digest(path.read_bytes()), mediaType='application/json')


def changes(before, after):
    return {k:after.get(k) for k in sorted(before.keys() | after.keys())
            if before.get(k) != after.get(k)}


def scope_violations(permissions, original, delta):
    def permitted(path):
        for rule in permissions:
            if rule.startswith('new:'):
                prefix, ext = rule[4:].split('/**/*')
                if (path.startswith(prefix+'/') and path.endswith(ext) and path not in original
                        and path in delta and delta[path] is not None):
                    return True
            elif path == rule:
                return True
        return False
    return sorted(name for name in delta if not permitted(name))


def restore_verification(work,submitted,m):
    restore(work,submitted)
    for k,mode in m.get('verificationModes',{}).items():
        (work/relative(k)).chmod(mode)


def verify(m, binding, submitted, delta, folder, cache=None):
    p = m['project']
    cmd = p['commands'][binding['source']]
    seconds = p['budget']['seconds']
    observation = None
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if cmd[0] == '@observations':
            if cache is None:
                cache = {}
            if binding['source'] not in cache:
                restore_verification(work,submitted,m)
                run_result = docker(work,p['environment']['image'],cmd[1:],'',seconds)
                try:
                    values = json.loads(run_result['stdout'], object_pairs_hook=unique)
                    # Optional count evidence is separate from Boolean decisions.
                    if isinstance(values,dict) and isinstance(values.get('measurements'),dict):
                        counts=values.pop('measurements')
                        require(all(k in values and type(v) is int and 0<=v<=2**31-1
                                    for k,v in counts.items()), 'invalid observation counts')
                        run_result=dict(run_result,counts=counts)
                    require(isinstance(values,dict) and all(type(x) is bool for x in values.values()),
                            'invalid observations')
                except ValueError:
                    values = {}
                cache[binding['source']] = (run_result,values)
            result, values = cache[binding['source']]
            observation = values.get(binding['criterionIds'][0])
            if 'counts' in result:
                result=dict(result)
                count=result.pop('counts').get(binding['criterionIds'][0])
                if count is not None and observation is not None:
                    result['observedCount']=count
        elif cmd[0] == '@scope':
            start = time.monotonic()
            forbidden = scope_violations(p['permissions'],m['source'],delta)
            result = dict(command=cmd, status='completed', exitCode=int(bool(forbidden)),
                          stdout=dump(forbidden), stderr='', durationSeconds=time.monotonic()-start)
        elif cmd[0] == '@data':
            script = work / 'check.py'
            script.write_text(m['scripts'][cmd[1]])
            result = invoke([sys.executable,'-I',str(script),*cmd[2:]], work, dump(submitted), seconds)
        else:
            restore_verification(work,submitted,m)
            result = docker(work, p['environment']['image'], cmd, '', seconds)
    code = result['exitCode']
    kind = None
    if result['status'] in ('timed_out','cancelled') or code in (None,125,126,127):
        kind = 'infrastructure'
    elif cmd[0] == '@observations':
        if code in (137,143):
            kind = 'infrastructure'
        elif code != 0 or observation is None:
            kind = 'evaluator'
        elif not observation:
            kind = 'implementation'
        result = dict(result, observation=observation)
    elif code == 1 and (cmd[0] != '@data' or result['stdout'].strip() == 'FAIL'):
        kind = 'implementation'
    elif code != 0 or (cmd[0] == '@data' and result['stdout'].strip() != 'PASS'):
        kind = 'evaluator'
    path = folder / ('check-' + binding['id'] + '.json')
    save(path, result)
    finding = dict(evaluatorId=binding['id'], criterionId=binding['criterionIds'][0],
                   status='fail' if kind=='implementation' else 'error' if kind else 'pass',
                   evidence=[evidence(path)], metrics=[], rationale=f"{binding['source']} exited {code}",
                   exitCode=code, durationSeconds=result['durationSeconds'])
    if kind:
        finding['error'] = error(kind, result['status'] if code is None else code)
    return finding


def score(m,submitted,delta,folder,status,errors):
    findings=[]
    private=m['task']['private']
    p=m['project']
    cache = {}
    forbidden = scope_violations(p['permissions'],m['source'],delta)
    if submitted is not None:
        for b in private['evaluators']:
            if forbidden and p['commands'][b['source']][0]=='@observations':
                continue
            if status != 'completed' and p['commands'][b['source']] != ['@scope']:
                continue
            try:
                finding = verify(m,b,submitted,delta,folder,cache)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                finding = dict(evaluatorId=b['id'], criterionId=b['criterionIds'][0],
                               status='error', rationale='verification unavailable',
                               evidence=[], metrics=[], error=error('infrastructure',type(exc).__name__))
            findings.append(finding)
            if 'error' in finding:
                errors.append(finding['error'])
    failed = {x['criterionId'] for x in findings if x['status']=='fail'}
    critical = sorted(failed.intersection(private['criticalFailures']))
    mandatory = {c['id'] for c in private['criteria'] if c['mandatory']}
    passed = {x['criterionId'] for x in findings if x['status']=='pass'}
    if critical or failed & mandatory:
        acceptance = 'rejected'
    elif status != 'completed' or not (mandatory | set(private['criticalFailures'])) <= passed or submitted is None:
        acceptance = 'inconclusive'
    else:
        acceptance = 'accepted'
    return findings,critical,acceptance,forbidden


def permitted_artifact(name,content):
    parts=[x.lower() for x in relative(name).parts]
    denied={'node_modules','target','build','vendor','__pycache__','credentials','auth.json',
            'id_rsa','id_ed25519','cookies','netrc','secrets','dist'}
    if any((p.startswith('.') and p not in {'.gitignore','.editorconfig','.gitattributes'}) or p in denied for p in parts):
        return False
    if re.search(r'(?i)(?:^|[._/-])(?:credentials?|secrets?|tokens?|password|auth|private[_-]?key)(?:[._/-]|$)|[.](pem|key|p12|jks|jar|zip|class|log)$',name):
        return False
    return content is None or (redact(content)==content and not re.search(
        r"(?i)(?:secret|token|credential|passphrase|pwd|authorization)[\x22\x27 ]*[:=]|(?:gh[pousr]_|github_pat_|AKIA|xox[baprs]-)[a-z0-9_-]{10,}|://[^/\s]+:[^/\s]+@",content))


def retain(m,key,folder,before,submitted,patch,modes,request):
    # Keep original configuration and starter with the attempt, including standalone runs.
    variant=index(m['experiment']['variants'])[key[2]]
    info=dict(schemaVersion=1,runKey=key,revision=m['revision'],runner=m['runner'],
              project=m['project'],experiment=m['experiment'],task=m['task'],
              python=m['python'],platform=m['platform'],prompt=request['prompt'],scripts=m['scripts'],
              guidance=m['guidance'] if variant['contextFiles'] else None)
    info['effectivePrompt']=request.get('effectivePrompt',request['prompt'])
    info['initialModes']=request['initialModes']
    if submitted is None or any(not permitted_artifact(k,v) for k,v in (before|patch).items()):
        info.update(available=False,reason='unsafe, sensitive or unsupported snapshot')
    else:
        info.update(available=True,starter=m['source'],patch=patch,modes=modes,
                    snapshotDigest=digest(dump(submitted).encode()))
    save(folder/'submission.json',info)


def attempt(m, key, folder, adapter, *, diagnostics=None):
    began = time.monotonic()
    folder.mkdir(mode=0o700)
    modes={}
    p,t,e = m['project'], m['task'], m['experiment']
    variant = index(e['variants'])[key[2]]
    seconds = min(e['budget']['seconds'], p['budget']['seconds'])
    before = m['source'].copy()
    if variant['contextFiles']:
        before['AGENTS.md'] = m['guidance']
    request = dict(runKey=key, prompt=dump(t['public']), model=variant['model'], mock=m['mock'],
                   image=m.get('agentImage'), network=m.get('network'))
    if m.get('protected'):
        request.update(protected=m['protected'],initial=before)
    findings, errors, delta = [], [], {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        restore(work, before)
        initial_modes={k:(work/k).stat().st_mode & 0o777 for k in before}
        start = time.monotonic()
        started = datetime.now(timezone.utc).isoformat()
        try:
            raw = adapter(work, request, seconds)
        except CleanupError:
            raise
        except Exception as exc:
            raw = dict(status='failed', exitCode=None, durationSeconds=time.monotonic()-start, stdout='',
                       stderr=type(exc).__name__, command=[])
        ended = datetime.now(timezone.utc).isoformat()
        try:
            submitted = snapshot(work)
            modes={k:(work/k).stat().st_mode & 0o777 for k in submitted}
            delta = changes(before, submitted)
            delta.update({k:v for k,v in submitted.items() if modes[k]!=initial_modes.get(k)})
        except (OSError,ValueError):
            submitted = None
            errors.append(error('infrastructure','invalid_snapshot'))
    if submitted is not None and redact(dump(submitted)) != dump(submitted):
        submitted = None
        delta = {}
        errors.append(error('infrastructure','sensitive_output'))
    status = raw['status']
    if status != 'completed':
        errors.append(error('infrastructure' if raw['exitCode'] in (None,71,125,126,127) else 'agent', status))
    tokens, events = usage(raw['stdout'])
    if m['mock'] is None and status == 'completed' and (
            not any(x.get('type') == 'turn.completed' for x in events)
            or any(x.get('type') == 'turn.failed' for x in events)):
        status = raw['status'] = 'failed'
        errors.append(error('agent','incomplete_turn'))
    if m['mock'] is None and status != 'completed':
        raw['diagnostic'] = failure_diagnostic(raw, events)
        errors[-1] = error(errors[-1]['kind'], raw['diagnostic'])
    known_events = {'thread.started', 'turn.started', 'turn.completed', 'turn.failed',
                    'item.started', 'item.updated', 'item.completed', 'error'}
    raw['events'] = [event['type'] for event in events if isinstance(event.get('type'), str)
                     and event['type'] in known_events]
    save(folder/'agent.json', raw)
    retain(m,key,folder,before,submitted,delta,modes,dict(request,initialModes=initial_modes))
    # Preserve the legacy hash index separately from the restricted submission.
    if m['mock'] is None or not load(folder/'submission.json')['available']:
        delta = {name: digest(body.encode()) if body is not None else None
                 for name, body in delta.items()}
    save(folder/'changes.json', delta)
    metrics = [metric('durationSeconds','s',raw['durationSeconds'],'runner'),
               metric('tokens','tokens',tokens,variant['agent']),
               metric('costUsd','USD',None,variant['agent'])]
    execution = dict(runKey=key,startedAt=started,endedAt=ended,status=status,durationSeconds=raw['durationSeconds'],
                     exitCode=raw['exitCode'],telemetry=metrics,logs=[evidence(folder/'agent.json')],
                     artifacts=[evidence(folder/'changes.json'),evidence(folder/'submission.json')])
    if status != 'completed':
        execution['error'] = errors[-1]
    save(folder/'execution.json', execution)
    findings,critical,acceptance,forbidden=score(dict(m,verificationModes=modes),submitted,delta,folder,status,errors)
    result = dict(runKey=key, startedAt=started,endedAt=ended,totalSeconds=time.monotonic()-began,
                changedFiles=sorted(delta),prohibited=forbidden, manifestRef='../manifest.json', agent=variant['agent'], model=variant['model'],
                revision=m['revision'], configuration=variant, executionStatus=status, findings=findings,
                metrics=metrics, criticalFailures=critical, evidence=[evidence(folder/'execution.json')],
                acceptance=acceptance, limitations=m['limitations'], uncertainty=m['uncertainty'],errors=errors)
    # Optional isolated observation after the decision and timing are frozen.
    if diagnostics and submitted is not None and not forbidden and status == 'completed':
        path = folder/'diagnostics.json'
        try:
            details = diagnostics(dict(submitted), dict((f['criterionId'],f['status']) for f in findings))
            save(path, details)
        except CleanupError:
            raise
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            save(path, {'status':'unavailable'})
        result['evidence'].append(evidence(path))
    save(folder/'result.json',result)
    save(folder/'integrity.json',{p.name:digest(p.read_bytes()) for p in folder.glob('*.json')})
    return result


def report(m, results, output):
    e = m['experiment']
    require([r['runKey'] for r in results] == m['order'], "unmatched results")
    counts, comparisons = {}, []
    lines = [f"# {e['id']} / {m['task']['id']}", '', *m['limitations'], m['uncertainty'],'',
             f"Revision `{m['revision']}` · [Frozen configuration](manifest.json)",'',
             '| Run | Agent / model | Context | Execution | Checks | Critical | Decision | Seconds | Tokens | USD |',
             '|---|---|---|---|---|---|---|---|---|---|']
    refs = []
    for i,r in enumerate(results,1):
        _,_,name,n = r['runKey']
        ref = f'{i}/result.json'
        refs.append(ref)
        checks = ', '.join(f"{x['criterionId']}={x['status']}" for x in r['findings'])
        values = [str(round(x['value'],5)) if x['value'] is not None else 'unavailable' for x in r['metrics']]
        cells = [f'[{name} {n}]({ref})',r['agent']+' / '+r['model'],
                 ', '.join(r['configuration']['contextFiles']) or 'baseline',r['executionStatus'],
                 checks or 'not run', ', '.join(r['criticalFailures']) or '—',r['acceptance'],*values]
        lines.append('| '+' | '.join(cells)+' |')
    for name in index(e['variants']):
        group = [r for r in results if r['runKey'][2]==name]
        counts[name] = dict(scheduled=len(group), attempted=len(group),
                            timeouts=sum(r['executionStatus']=='timed_out' for r in group),
                            errors=sum(any(x['kind']!='implementation' for x in r['errors']) for r in group),
                            **{k:sum(r['acceptance']==k for r in group)
                               for k in ('accepted','rejected','inconclusive')})
        lines += ['',f"{name} accepted {counts[name]['accepted']}/{len(group)} attempts."]
    for i in range(0,len(results),2):
        a,b = sorted(results[i:i+2],key=lambda r:r['runKey'][2]!=e['baseline'])
        x,y = [r['metrics'][0]['value'] for r in (a,b)]
        comparisons.append(dict(repetition=i//2+1, baseline=a['acceptance'],variant=b['acceptance'],
                                durationDeltaSeconds=None if None in (x,y) else y-x))
    lines += ['', 'Paired agent duration differences (guided minus baseline), in seconds']
    for pair in comparisons:
        lines.append(f"- Repetition {pair['repetition']} — {pair['durationDeltaSeconds']}")
    save(output/'report.json',dict(taskId=m['task']['id'], revision=m['revision'],experimentId=e['id'],manifestRef='manifest.json',resultRefs=refs,
                                   counts=counts,comparisons=comparisons,limitations=m['limitations'],
                                   uncertainty=m['uncertainty']))
    (output/'report.md').write_text('\n'.join(lines)+'\n')


OFFLINE_PROBE = """test "$(id -u)" != 0
test ! -w / && test ! -S /var/run/docker.sock || exit 1
test "$HOME" = /tmp
test -z "${CODEX_API_KEY-}${OPENAI_API_KEY-}${AWS_SECRET_ACCESS_KEY-}"
test ! -e "$HOME/.codex/auth.json"
grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
grep -Eq '^NoNewPrivs:[[:space:]]+1$' /proc/self/status
# Docker Desktop exposes dormant tunnels even under --network=none.
test -r /sys/class/net/lo/flags
for device in /sys/class/net/*; do
    test -d "$device" || continue
    test "$device" != /sys/class/net/lo || continue
    flags=$(cat "$device/flags")
    test -n "$flags" && test "$((flags & 1))" -eq 0 || exit 1
done
test "$(wc -l < /proc/net/route)" -eq 1
touch /work/probe
"""


def check_network(network):
    require(network and re.fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_-]*', network),
            "dedicated internal Docker network required")
    # Peer identity and forwarding policy still require operator verification.
    layout = docker_control('network','inspect','--format',
                            '{{.Driver}} {{.Internal}} {{len .Containers}}',network)
    require(layout == 'bridge true 1', "expected internal bridge with one gateway peer")


def preflight(image, argv):
    require(re.fullmatch(r'(?:[a-z0-9][\w./:-]*@)?sha256:[a-f0-9]{64}',image), "pin a local image digest")
    require(docker_control('context','inspect','--format','{{.Endpoints.docker.Host}}')
            .startswith('unix:///'), 'local Docker socket required')
    docker_control('image','inspect','--format','{{.Id}}',image)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        probe = docker(work, image, ['sh', '-ec', OFFLINE_PROBE], '', 15)
        require(probe['status'] == 'completed' and (work/'probe').is_file(),
                'offline isolation probe failed')
        result = docker(work,image,argv,'',15)
        require(result['status']=='completed', 'container preflight failed')
        return result['stdout']


def run(base, output, adapter=None, image=None, network=None, preflight_only=False, *, diagnostics=None):
    m = plan(base)
    require(not output.resolve().is_relative_to((base/m['project']['repository']['location']).resolve()),
            "output inside project")
    if 'image' in m['project']['environment']:
        preflight(m['project']['environment']['image'],['true'])
    if m['mock'] is None and m['experiment']['variants'][0]['settings'].get('mode')=='response':
        require('image' in m['project']['environment'] and not image and not network,
                'response mode needs offline verification only')
        m['protected'] = [str(path.resolve()) for path in (Path(__file__).parent,base,output)]
        host_preflight(m['protected'])
        adapter=codex_adapter
    elif m['mock'] is None:
        require(image and network, 'Codex requires a credential-free image and isolated network')
        require(preflight(image,['codex','--version']).strip()=='codex-cli 0.175.0','CLI version mismatch')
        check_network(network)
        with tempfile.TemporaryDirectory() as tmp:
            probe = docker(Path(tmp), image, ['codex','sandbox','--','/bin/true'], '', 15, network)
            require(probe['status'] == 'completed', 'Codex sandbox unavailable')
        m.update(agentImage=image,network=network)
        adapter = codex_adapter
    else:
        adapter = adapter or mock_adapter
    m['limitations'] = ['Mock simulation. Timings measure the mock process.' if m['mock'] is not None
                        else 'Codex execution. Provider and network conditions can vary.',
                        'Unavailable metrics are not zero. Durations exclude verification.']
    m['uncertainty'] = 'Descriptive comparison only. No statistical significance inferred.'
    if m.get('protected'):
        m['limitations'] += ['Structured response only. No model shell or on-host build.']
    require(redact(dump(m)) == dump(m), "sensitive material in configuration")
    require(all(permitted_artifact(k,v) for files in (m['source'],m['mock'] or {}) for k,v in files.items()),
            'unsafe material in manifest')
    m['inputDigest'] = digest(dump(m).encode())
    if preflight_only:
        return []
    output.mkdir(mode=0o700)
    save(output/'manifest.json',m)
    results = []
    for i,key in enumerate(m['order'],1):
        folder = output/str(i)
        result = attempt(m,key,folder,adapter,diagnostics=diagnostics)
        save(folder/'result.json',result)
        results.append(result)
        if result['executionStatus']=='cancelled':
            break
    if len(results)==len(m['order']):
        report(m,results,output)
    else:
        raise KeyboardInterrupt
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('case',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--preflight-only', action='store_true', help='check plans and runtime without model calls or outputs')
    parser.add_argument('--agent-image')
    parser.add_argument('--network')
    args = parser.parse_args()
    try:
        run(args.case,args.output,image=args.agent_image,network=args.network,preflight_only=args.preflight_only)
        if args.preflight_only:
            print("Configured checks completed. No model calls. Provider authentication not tested.")
    except (CleanupError, KeyError, IndexError, ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
