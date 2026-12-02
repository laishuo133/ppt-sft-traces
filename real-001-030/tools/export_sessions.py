"""Export recorded public DSH model steps for one paper and attempt. No model calls."""
import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from contextlib import contextmanager
from pathlib import Path


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_text(path, text):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(path)


@contextmanager
def records(path):
    if path.suffix == '.zstd':
        with subprocess.Popen(['zstd', '-dc', str(path)], stdout=subprocess.PIPE) as proc:
            yield (json.loads(line) for line in proc.stdout if line.strip())
            proc.stdout.close()
            if proc.wait():
                raise ValueError(f'Error decompressing {path.name}')
    else:
        with path.open('rb') as handle:
            yield (json.loads(line) for line in handle if line.strip())


SECRET_KEY = re.compile(r'^(?:api[-_]?key|access[-_]?token|refresh[-_]?token|authorization|password|passwd|(?:set-)?cookie|client[-_]?secret|x-amz-signature|private[-_]?key)$', re.I)
PATTERNS = [
    r'(?is)<(?:think|thinking|reasoning)\b[^>]*>.*?(?:</(?:think|thinking|reasoning)>|\Z)',
    r'(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)',
    r'(?i)\bBearer\s+[a-z0-9._~+/=-]{8,}',
    r'(?i)\b(?:sk-[a-zA-Z0-9_-]{16,}|gh[pousr]_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,}|AKIA[A-Z0-9]{16})\b',
    r'(?i)(?<=://)[^/\s:@]+:[^/\s@]+@',
    r'''(?i)\b(?:[a-z0-9_]+_)?(?:api[-_]?key|access[-_]?token|refresh[-_]?token|password|passwd|client[-_]?secret|x-amz-signature)\b["']?\s*[:=]\s*["']?[^\s"';&,}]{5,}''',
    r'''(?im)^\s*(?:set-cookie|cookie|authorization)\s*:\s*[^\r\n]+''',
]


class Export:
    def __init__(self, destination, work, attachment_root):
        self.dest = destination
        self.work = work
        self.objects = attachment_root / 'v1' / 'objects'
        self.messages = []
        self.system = []
        self.rows = []
        self.steps = {}
        self.calls = {}
        self.headers = {}
        self.header = None
        self.model = None
        self.ends = {}
        self.current_turn = 1
        self.user_prompts = []
        self.observations = []
        self.redacted = 0
        self.skipped_parts = Counter()

    def clean(self, value):
        if isinstance(value, dict):
            output = {}
            for key, item in value.items():
                if SECRET_KEY.fullmatch(key):
                    output[key] = '[REDACTED]'
                    self.redacted += 1
                else:
                    output[key] = self.clean(item)
            return output
        if isinstance(value, list):
            return [self.clean(item) for item in value]
        if isinstance(value, str):
            for pattern in PATTERNS:
                value, count = re.subn(pattern, '[REDACTED]', value)
                self.redacted += count
        return value

    def step(self, turn, step, seq=None):
        key = int(turn), int(step)
        if key not in self.steps:
            row = {'turn': key[0], 'step': key[1], 'source_start': seq, 'input': None,
                   'output': None, 'tool_calls_executed': [], 'tool_results': []}
            self.steps[key] = row
            self.rows.append(row)
        return self.steps[key]

    def snapshot(self, row):
        if row['input'] is None:
            row['input'] = {'model': self.model, 'tool_schema_id': self.header,
                            'messages': self.system + self.messages}

    def attachment(self, block, call_id, turn, step, seq):
        meta = block.get('attachment') or {}
        digest = str(meta.get('attachmentId', '')).removeprefix('sha256:')
        known = bool(re.fullmatch(r'[0-9a-f]{64}', digest))
        call = self.calls.get(call_id, {})
        args = call.get('arguments', {})
        requested = args.get('file_path') if isinstance(args, dict) else None
        name = self.clean(str(meta.get('name') or ''))
        obs = {'order': len(self.observations)+1, 'turn': turn, 'step': step, 'source_seq': seq,
               'call_id': call_id, 'requested_path': self.clean(requested), 'original_name': name,
               'attachment_sha256': digest if known else None, 'file': None,
               'evidence': 'recorded_image_block', 'exact_bytes': False}
        if known:
            candidates = [self.objects/digest[:2]/digest]
            if isinstance(requested, str) and self.work:
                file = (self.work / requested).resolve()
                if file.is_relative_to(self.work):
                    candidates.append(file)
            for path in candidates:
                if not path.is_file():
                    continue
                raw = path.read_bytes()
                if sha(raw) != digest:
                    continue
                ext = None
                for magic, ending in ((b'\x89PNG\r\n\x1a\n', 'png'), (b'\xff\xd8\xff', 'jpg'),
                                      (b'GIF8', 'gif')):
                    if raw.startswith(magic):
                        ext = ending
                if raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
                    ext = 'webp'
                if ext:
                    target = self.dest / 'observations' / f'{digest}.{ext}'
                    target.parent.mkdir(exist_ok=True)
                    if not target.exists() or sha(target.read_bytes()) != digest:
                        tmp = target.with_suffix('.tmp')
                        tmp.write_bytes(raw)
                        tmp.replace(target)
                    obs.update(file=target.relative_to(self.dest).as_posix(), exact_bytes=True)
                break
        self.observations.append(obs)
        return {'type': 'image', 'observation_order': obs['order'],
                'attachment_sha256': obs['attachment_sha256'], 'file': obs['file']}

    def blocks(self, content, call_id, turn, step, seq):
        if isinstance(content, str):
            return [{'type':'text', 'text':self.clean(content)}]
        out = []
        for block in content or []:
            kind = block.get('type')
            if kind == 'text':
                out.append({'type':'text', 'text':self.clean(block['text'])})
            elif kind == 'tool-call':
                args = block.get('arguments')
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        pass
                call = {'type':'tool_call', 'id':block.get('id'), 'name':block.get('name'),
                        'arguments':self.clean(args)}
                self.calls[call['id']] = call
                out.append(call)
            elif kind == 'image':
                out.append(self.attachment(block, call_id, turn, step, seq))
            elif kind not in ('reasoning', 'thinking', 'redacted-thinking', 'redacted-reasoning'):
                self.skipped_parts[str(kind)] += 1
        return out

    def append_result(self, row, call_id, content, seq, status):
        tool = self.calls.get(call_id, {}).get('name')
        message = {'role':'tool', 'tool_call_id':call_id, 'name':tool, 'content':content}
        result = {'source_seq':seq, 'status':status, 'message':message}
        if tool == 'bash' and isinstance(content, list):
            text = '\n'.join(b['text'] for b in content if isinstance(b,dict) and b.get('type')=='text')
            code = re.search(r'\[exit code:\s*(-?\d+)\]\s*$', text)
            if code:
                result['command_exit_code'] = int(code[1])
        row['tool_results'].append(result)
        self.messages.append(message)

    def from_session(self, stream, until_turn=None):
        past_attempt = False
        for event in stream:
            kind, seq, data = event['type'], event.get('seq'), event.get('data', {})
            turn = data.get('turn', self.current_turn)
            step = data.get('step', 1)
            if until_turn is not None and kind == 'turn/start' and turn > until_turn:
                past_attempt = True
            if past_attempt:
                continue
            if kind == 'turn/start':
                self.current_turn = turn
            elif kind == 'step/start':
                self.step(turn, step, seq)
            elif kind == 'request/header':
                head = data['header']
                schema = self.clean(head.get('tools', []))
                key = sha(packed(schema).encode())
                self.headers[key] = schema
                self.header = key
                self.model = self.clean(head.get('config', {}).get('model'))
            elif kind == 'request/context':
                self.model = self.clean(data.get('model')) or self.model
            elif kind in ('system/message', 'user/message'):
                msg = data.get('message', data)
                src = msg.get('source',{}).get('kind')
                if kind == 'user/message' and src == 'user':
                    prompt = ''.join(p.get('text','') for p in msg.get('content',[]) if p.get('type')=='text')
                    self.user_prompts.append((turn, prompt))
                content = self.blocks(msg.get('content'), None, turn, step, seq)
                public = {'role':msg['role'],'source_kind':src,'content':content}
                if kind == 'system/message':
                    self.system = [public]
                else:
                    self.messages.append(public)
            elif kind == 'assistant/message':
                row = self.step(turn, step, seq)
                self.snapshot(row)
                content = self.blocks(data['message'].get('content'), None, turn, step, seq)
                row['output'] = {'role':'assistant', 'content':content}
                row['output_source_seq'] = seq
                self.messages.append(row['output'])
            elif kind == 'tool/call':
                row = self.step(turn,step,seq)
                cid = data['callId']
                if cid not in self.calls:
                    self.blocks([{'type':'tool-call','name':data['name'],'id':cid,
                                  'arguments':data.get('arguments')}],cid,turn,step,seq)
                row['tool_calls_executed'].append({'source_seq':seq,'call':self.calls[cid]})
            elif kind == 'tool/result':
                row = self.step(turn, step, seq)
                self.snapshot(row)
                msg = data['message']
                call_id = msg['toolCallId']
                content = self.blocks(msg['content'], call_id, turn, step, seq)
                self.append_result(row, call_id, content, seq, 'error' if msg.get('isError') else 'returned')
            elif kind == 'step/end':
                self.snapshot(self.step(turn, step, seq))
            elif kind == 'turn/end':
                self.ends[turn] = self.clean(data.get('reason', {}))

    def from_stdout(self, events, prompt):
        turn = step = 1
        self.messages.append({'role':'user','source_kind':'attempt_input_file',
                              'content':[{'type':'text','text':self.clean(prompt)}]})
        for seq, event in enumerate(events, 1):
            kind = event['type']
            if kind == 'status':
                turn, step = event.get('turn', turn), event.get('step', step)
                if event.get('phase') == 'step_start':
                    self.snapshot(self.step(turn, step, seq))
                elif event.get('phase') == 'turn_end':
                    self.ends[turn] = self.clean(event.get('reason',{}))
                continue
            if kind == 'final':
                self.ends[turn] = self.clean(event.get('reason',{}))
                continue
            if kind not in ('text','tool_call','tool_result'):
                continue
            row = self.step(turn, step, seq)
            self.snapshot(row)
            if kind == 'tool_result':
                call_id = event['callId']
                status = event.get('status')
                raw = event.get('result')
                if isinstance(raw, list):
                    content = self.blocks(raw, call_id, turn, step, seq)
                else:
                    content = self.clean(raw)
                self.append_result(row,call_id,[{'type':'text','text':content}] if isinstance(content,str) else content,seq,status)
                call = self.calls.get(call_id, {})
                if call.get('name') == 'read_image' and not any(o['call_id']==call_id for o in self.observations):
                    self.observations.append({'order':len(self.observations)+1,'turn':turn,'step':step,
                        'source_seq':seq,'call_id':call_id,'requested_path':call['arguments'].get('file_path'),
                        'evidence':'stdout_read_image_result_only','exact_bytes':False,'file':None})
                continue
            if row['output'] is None:
                row['output'] = {'role':'assistant','content':[]}
                self.messages.append(row['output'])
            if kind == 'text':
                row['output']['content'].append({'type':'text','text':self.clean(event['text'])})
            else:
                call = {'type':'tool_call','id':event['callId'],'name':event['tool'],
                        'arguments':self.clean(event.get('input'))}
                self.calls[event['callId']] = call
                row['output']['content'].append(call)
                row['tool_calls_executed'].append({'source_seq':seq,'call':call})


def locate_session(events, dest, run, explicit, sessions_dir):
    metadata = next((e for e in events if e['type']=='session'), {})
    sid = metadata.get('sessionId') or run.get('session_id')
    work = metadata.get('cwd') or run.get('working_directory')
    if explicit and not explicit.is_file():
        raise ValueError(f'Missing requested session {explicit}')
    session = explicit
    if not session and (dest/'session.v4.jsonl.zstd').is_file():
        session = dest/'session.v4.jsonl.zstd'
    if not session and sid and re.fullmatch(r'(?:session-)?[0-9a-fA-F-]{32,40}', sid):
        candidates = list(sessions_dir.glob(f'*/{sid}/session.v4.jsonl.zstd'))
        if len(candidates)==1:
            session = candidates[0]
        elif len(candidates)>1:
            raise ValueError('Ambiguous session id. Specify --session.')
    return session, sid, Path(work).resolve() if work else None


def as_markdown(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    ticks = max([3]+[len(s)+1 for s in re.findall(r'`+',value)])*'`'
    return f'{ticks}\n{value}\n{ticks}\n'


def readable(info, rows):
    out = [f"# {info['case']} · 第 {info['attempt']} 次运行",
           f"记录来源为 {info['source_kind']}。逐步输入在 steps.jsonl，工具定义在 context.json。",
           f"本次请求的结束原因为 {json.dumps(info['end_reasons'], ensure_ascii=False)}。",
           "## 该次运行的输入", as_markdown(info['prompt']), "## 图像观察"]
    if not info['image_observations']:
        out.append('该次输入后没有记录到图像观察。')
    for ob in info['image_observations']:
        if ob.get('file'):
            out.append(f"{ob['order']}. 第 {ob['step']} 步，已核对原始附件散列。"
                       f" [查看图像]({ob['file']})")
        else:
            out.append(f"{ob['order']}. 第 {ob['step']} 步，无法从这份记录还原图像字节。")
    for row in rows:
        out += [f"## 第 {row['turn']} 轮 · 第 {row['step']} 步",
                f"<details><summary>展开本步完整公开输入（{len(row['input']['messages'])} 条消息）</summary>",
                as_markdown(row['input']), '</details>']
        if row['output'] is None:
            out.append('本步没有记录到模型输出。')
        else:
            out += ['### 模型的公开输出', as_markdown(row['output'])]
        for result in row['tool_results']:
            msg=result['message']
            out += [f"### 工具返回 · {msg['name']} · {result['status']}", as_markdown(msg['content'])]
    return '\n\n'.join(out)+'\n'


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--case',dest='sid',required=True)
    ap.add_argument('--attempt',default='01')
    ap.add_argument('--events',type=Path)
    ap.add_argument('--session',type=Path)
    ap.add_argument('--sessions-dir',type=Path,default=Path.home()/'.dsh/sessions')
    ap.add_argument('--attachments',type=Path,default=Path.home()/'.dsh/attachments')
    args=ap.parse_args()
    if not args.sid.isdecimal() or not args.attempt.isdecimal():
        ap.error('Use a numerical --case and --attempt')
    sid=f'{int(args.sid):03d}'
    attempt=f'{int(args.attempt):02d}'
    dest=args.root/'cases'/sid/'attempts'/attempt
    events_path=args.events or dest/'events.jsonl'
    prompt_path=dest/'input.txt'
    if not prompt_path.is_file():
        prompt_path=args.root/'prompts'/f'{sid}.txt'
    prompt=prompt_path.read_text(encoding='utf-8')
    run=json.loads((dest/'run.json').read_text()) if (dest/'run.json').exists() else {}
    if run.get('prompt_sha256') and run['prompt_sha256']!=sha(prompt_path.read_bytes()):
        raise ValueError('Prompt hash mismatch against run.json')
    events=[]
    if events_path.exists():
        with records(events_path) as stream:
            events=[e for e in stream if e.get('type') in {'session','status','text','tool_call','tool_result','error','final'}]
    session,sess_id,work=locate_session(events,dest,run,args.session,args.sessions_dir)
    if not events and not session and not run.get('finished'):
        raise ValueError('No stdout events or native session to export')
    dest.mkdir(parents=True, exist_ok=True)
    state=Export(dest,work,args.attachments)
    scope={e['turn'] for e in events if e.get('phase')=='turn_start' and 'turn' in e}
    caveats=['Public recorded message history, excluding private model reasoning and provider replay state. '
             'Provider-side tokenization, compaction and exact network request bodies are not reconstructed.']
    if session:
        with records(session) as stream:
            header=next(stream)
            if header.get('type')!='session' or (sess_id and header.get('id')!=sess_id):
                raise ValueError('Native session does not match the public event session ID')
            sess_id=header.get('id')
            state.from_session(stream, until_turn=max(scope) if scope else None)
        matches=[turn for turn,actual in state.user_prompts if actual.rstrip('\r\n')==prompt.rstrip('\r\n')]
        if not matches:
            raise ValueError('Supplied input does not match a recorded user message in this session')
        candidates=set(matches)
        if scope and candidates & scope:
            candidates &= scope
        if len(candidates)!=1:
            raise ValueError('Ambiguous prompt / turn relationship in this attempt')
        scope=candidates
        source_kind='native_session'
    else:
        state.from_stdout(events,prompt)
        source_kind='public_stdout_only'
        caveats.append('The stdout stream does not contain the system prompt, tool definitions, '
                       'binary image blocks, previous-turn context, or runtime-injected messages. '
                       'The prompt is taken from input.txt; no inference about model delivery.')
        if not scope:
            scope={r['turn'] for r in state.rows}
    rows=[r for r in state.rows if r['turn'] in scope]
    stdout_status={e['callId']:e.get('status') for e in events if e.get('type')=='tool_result'}
    for row in rows:
        state.snapshot(row)
        for result in row['tool_results']:
            cid=result['message']['tool_call_id']
            if cid in stdout_status:
                result['stdout_status']=stdout_status[cid]
    ends={str(turn):state.ends.get(turn) for turn in sorted(scope)}
    if not rows and run.get('finished'):
        caveats.append('The process ended before any model step was recorded; consult process_exit_code.')
    observations=[o for o in state.observations if o['turn'] in scope]
    if any(not o['exact_bytes'] for o in observations):
        caveats.append('A missing attachment cannot be reconstructed from a filename. '
                       'Returned tool images do not prove a later model response inspected them.')
    pending=[]
    for row in rows:
        results={x['message']['tool_call_id'] for x in row['tool_results']}
        for part in (row['output'] or {}).get('content',[]):
            if part['type']=='tool_call' and part['id'] not in results:
                pending.append({'turn':row['turn'],'step':row['step'],'tool':part['name'],'call_id':part['id']})
    info={'case':sid,'attempt':attempt,'session_id':sess_id,'source_kind':source_kind,
          'session_file_sha256':sha(session.read_bytes()) if session else None,
          'events_file_sha256':sha(events_path.read_bytes()) if events_path.is_file() else None,
          'prompt':state.clean(prompt),'prompt_file_sha256':sha(prompt_path.read_bytes()),
          'selected_turns':sorted(scope),'end_reasons':ends,'process_exit_code':run.get('exit_code'),
          'step_count':len(rows),'output_steps':sum(r['output'] is not None for r in rows),
          'tool_schemas':state.headers,'image_observations':observations,'unreturned_calls':pending,
          'stdout_final':[state.clean({k:e[k] for k in ('reason','text') if k in e})
                          for e in events if e['type']=='final'],
          'stdout_errors':[state.clean({k:e[k] for k in ('type','code','message','text','error') if k in e})
                           for e in events if e['type']=='error'],
          'unknown_content_parts':dict(state.skipped_parts),'redaction_count':state.redacted,
          'caveats':caveats}
    write_text(dest/'steps.jsonl',''.join(packed(r)+'\n' for r in rows))
    write_text(dest/'context.json',json.dumps(info,indent=2,ensure_ascii=False)+'\n')
    write_text(dest/'trace.md',readable(info,rows))
    print(f"{sid}/{attempt}: {source_kind}, {len(rows)} steps, {len(observations)} observations; {ends}")


if __name__=='__main__':
    main()
