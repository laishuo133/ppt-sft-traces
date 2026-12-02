"""Extract the public, pre-render DSH acquisition history. Never runs a model or edits a deck."""
import argparse
import collections
import hashlib
import importlib.util
import json
import re
import shlex
import time
import sys
from pathlib import Path

from PIL import Image


RENDER = 'mcp__officecli_ppt__render_slide'
SHORT = '@"paper.pdf" 依据这个pdf生成ppt的首页'
KNOWN_IMAGES = {'.png','.jpg','.jpeg','.webp','.gif','.tif','.tiff','.bmp','.svg'}


def read_json(path):
    return json.loads(path.read_text())


def load_module(path):
    spec = importlib.util.spec_from_file_location('public_dsh_export',path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def media_candidates(work):
    grouped = {}
    for path in sorted(work.rglob('*')):
        if path.suffix.lower() not in KNOWN_IMAGES or not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(work).as_posix()
        if not path.resolve().is_relative_to(work) or any(x.startswith('.') for x in Path(rel).parts):
            continue
        grouped[rel] = path
    return grouped


def image_size(path):
    if path.suffix.lower()=='.svg':
        from xml.etree import ElementTree as ET
        try:
            svg=ET.parse(path).getroot()
            if not svg.tag.endswith('svg'):
                return None
            vb=svg.get('viewBox', '').replace(',',' ').split()
            if len(vb)==4:
                return [round(float(vb[2])),round(float(vb[3]))]
            return [float(re.match(r'[0-9.]+',svg.get(k,'')).group()) for k in ('width','height')]
        except (ValueError,AttributeError,ET.ParseError):
            return None
    try:
        with Image.open(path) as im:
            return list(im.size)
    except (OSError,ValueError):
        return None


def role_for(name):
    key = name.lower()
    if re.search(r'contact|sheet|montage|grid|候选总览|联系表',key):
        return 'contact_sheet'
    if re.search(r'(?:page|p)[_-]?\d+(?:[-_.]|$)|[-_]page(?:[-_.]|$)',key):
        return 'paper_page'
    if re.search(r'logo|wordmark|seal|crest|校徽',key):
        return 'logo'
    if re.search(r'portrait|avatar|headshot|头像',key):
        return 'avatar'
    if re.search(r'figure|fig[-_ .]?\d|framework|architecture|teaser|pipeline|method|架构|插图',key):
        return 'figure'
    return 'unknown'


def has_path(text, name):
    return bool(re.search(r"""(?<![\w./:~%-])""" + re.escape(name) + r"""(?![\w.%-])""",text))


def write_evidence(command, rel):
    literal = r"""['"](?:\./)?""" + re.escape(rel) + r"""['"]"""
    python_write = r'(?:\.save|\.write_bytes|\.imsave|\.imwrite|\.savefig)\s*\(\s*' + literal
    shell_write = r'(?:\bcurl\b[^\n;&|]*?\s(?:-o|--output)\s+|\bcp\s+[^\n;&|]+?\s+|\bmv\s+[^\n;&|]+?\s+|\bwget\b[^\n;&|]*?\s-O\s+)' 
    quoted = r"""['"]?(?:\./)?""" + re.escape(rel) + r"""(?:['"]|(?=[\s;&|]|$))"""
    if re.search(python_write,command) or re.search(shell_write+quoted,command):
        return True
    # pdftoppm writes PREFIX-<page>.png unless using -singlefile.
    base = re.sub(r'-\d+$','',str(Path(rel).with_suffix('')))
    if re.search(r'(?:^|[;&|\n])\s*pdftoppm\b[^;&|\n]*',command) and has_path(command,base):
        return True
    return False


def page_producer(calls, rel):
    stem=str(Path(rel).with_suffix(''))
    numbered=re.sub(r'-\d+$','',stem)
    for call in calls:
        if call['name']!='bash' or not isinstance(call['args'],dict):
            continue
        commands = re.findall(r'(?:^|[;&|\n])\s*(pdftoppm\s+[^;&|\n]+)',call['args'].get('command',''))
        for command in commands:
            try:
                argv = shlex.split(command.split('>')[0].strip())
            except ValueError:
                continue
            if argv and argv[-1].removeprefix('./')==(stem if '-singlefile' in argv else numbered):
                return call
    return None


def attach_proof(files,successful,cutoff,workspace,calls):
    assets=[]
    name_counts=collections.Counter(path.name for path in files.values())
    for rel,path in files.items():
        if re.search(r'(^|/)(?:cover|slide)[_-]?preview|(^|/)(?:draft|fixed|final)(?:[_.]|$)',rel,re.I):
            continue
        chosen=None
        digest=None
        for call in successful:
            name=call['name']
            req=call['args'] if isinstance(call['args'],dict) else {}
            printed=call['text']
            if name not in ('bash','read_image','glob','read','job_output','write','copy_file'):
                continue
            label=None
            if name=='read_image' and call['images']:
                target=req.get('file_path','')
                if isinstance(target,str) and (workspace/target).resolve()==path.resolve():
                    digest=hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest in call['images']:
                        label='matching_observed_attachment'
                    elif not chosen:
                        label='read_before_render_original_not_byte_identical_to_model_attachment'
            if not label:
                # Web results sometimes echo remote basenames; they are never evidence of a local file.
                local=re.sub(r'https?://[^\s]+','',printed)
                names=[rel,'./'+rel,str(path)]
                if name_counts[path.name]==1 and '/' not in rel:
                    names.append(path.name)
                if any(has_path(local,key) for key in names):
                    label='local_file_reported_in_tool_output'
                elif name=='bash' and write_evidence(str(req.get('command','')),rel):
                    label='explicit_successful_file_write'
            if not label:
                continue
            if path.stat().st_mtime_ns>cutoff*1_000_000 and label!='matching_observed_attachment':
                continue
            prio={'matching_observed_attachment':4,'local_file_reported_in_tool_output':3,
                  'explicit_successful_file_write':2,
                  'read_before_render_original_not_byte_identical_to_model_attachment':1}[label]
            if chosen is None or prio>chosen[0]:
                chosen=(prio,{'turn':call['turn'],'step':call['step'],'call_id':call['id'],
                              'source_seq':call['seq'],'result_seq':call['result_seq'],'kind':label})
        if chosen:
            dims=image_size(path)
            if dims is None:
                continue
            source=page_producer(calls,rel)
            role='paper_page' if source else role_for(path.name)
            assets.append({'path':rel,'workspace':str(workspace),'name':path.name,
                           'role':role,'identity':None,'page_render_call_id':source['id'] if source else None,'width':dims[0],'height':dims[1],
                           'sha256':digest or hashlib.sha256(path.read_bytes()).hexdigest(),'evidence':chosen[1]})
    return assets


def parsed(value):
    if isinstance(value,str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def empty_probe(args):
    if not isinstance(args,dict):
        return False
    if 'commands' in args:
        return args['commands'] in (None, [], '', '[]')
    # Unknown non-empty payloads may already express genuine authoring intent.
    return not (set(args)-{'workspace_dir','output_path','preview_path','workspace','path'})


def collect(sid,real,out,api,allow_unrendered=False):
    case=real/'cases'/sid
    attempts=sorted(case.glob('attempts/[0-9][0-9]/run.json'))
    if not attempts:
        return 'waiting_for_session'
    chosen=read_json(case/'case.json').get('chosen_attempt') if (case/'case.json').is_file() else attempts[-1].parent.name
    current=read_json(case/'attempts'/chosen/'run.json')
    sid_native=current.get('session_id')
    if not sid_native:
        return 'waiting_for_session'
    group=[(p.parent.name,read_json(p)) for p in attempts if read_json(p).get('session_id')==sid_native]
    work=Path(current['working_directory']).resolve()
    dest=out/'cases'/sid
    sessions=Path.home()/'.dsh/sessions'
    candidates=list(sessions.glob(f'*/{sid_native}/session.v4.jsonl.zstd'))
    if len(candidates)!=1:
        return 'waiting_for_session'
    raw=candidates[0]
    # Validate session identity and find the cut before touching any output or reading image objects.
    first=None
    reached_end=False
    events=[]
    with api.records(raw) as stream:
        header=next(stream)
        if header.get('id')!=sid_native or Path(header.get('cwd','')).resolve()!=work:
            raise ValueError(f'{sid}: session/cwd mismatch')
        for event in stream:
            if first:
                continue
            kind=event['type']
            data=event.get('data',{})
            if kind=='tool/call' and data['name']==RENDER and not empty_probe(parsed(data['arguments'])):
                first=event
                continue
            if kind in {'user/message','assistant/message','tool/call','tool/result','turn/end','turn/start'}:
                events.append(event)
            if kind=='turn/start':
                reached_end=False
            if kind=='turn/end':
                reached_end=True
    if not first and not (allow_unrendered and reached_end and current.get('finished')):
        return 'waiting_for_first_content_render'
    dest.mkdir(parents=True,exist_ok=True)
    helper=api.Export(dest,work,Path.home()/'.dsh/attachments')
    messages=[{'role':'user','content':SHORT}]
    tool_map={}
    evidence=[]
    message_sources=[]
    calls=[]
    images=[]
    probes=[]
    turns=[]
    followups=[]
    speaker_text={}
    active_assistant=None
    active_key=None
    cutoff=first['time'] if first else max(e['time'] for e in events)
    for e in events:
        kind=e['type']
        d=e.get('data',{})
        seq=e['seq']
        turn,step=d.get('turn'),d.get('step')
        if kind=='turn/start':
            turns.append(turn)
        elif kind=='user/message' and d.get('source',{}).get('kind')=='user':
            real_prompt=''.join(b['text'] for b in d['content'] if b['type']=='text')
            followups.append({'turn':turns[-1] if turns else None,'source_seq':seq,
                              'input_sha256':api.sha(real_prompt.encode()),'is_initial':not followups})
        elif kind=='assistant/message':
            speaker_text[(turn,step)]=(seq, '\n'.join(helper.clean(b['text']) for b in d['message']['content'] if b['type']=='text'))
        elif kind=='tool/call':
            name=d['name']
            args=helper.clean(parsed(d['arguments']))
            cid=d['callId']
            if name==RENDER:
                probes.append({'turn':turn,'step':step,'call_id':cid,'source_seq':seq,'reason':'empty_commands_or_empty_arguments'})
            if active_assistant is None or active_key!=(turn,step):
                text_seq,visible=speaker_text.get((turn,step),(None,''))
                active_assistant={'role':'assistant','content':visible,'tool_calls':[]}
                messages.append(active_assistant)
                message_sources.append({'message_index':len(messages)-1,'turn':turn,'step':step,
                                        'assistant_source_seq':text_seq,'call_source_seqs':[]})
                active_key=(turn,step)
            call={'id':cid,'type':'function','function':{'name':name,'arguments':json.dumps(args,ensure_ascii=False,separators=(',',':'))}}
            active_assistant['tool_calls'].append(call)
            message_sources[-1]['call_source_seqs'].append(seq)
            helper.calls[cid]={'name':name,'arguments':args}
            record={'id':cid,'name':name,'args':args,'turn':turn,'step':step,'seq':seq,'result_seq':None,
                    'text':'','images':[]}
            tool_map[cid]=record;calls.append(record)
        elif kind=='tool/result':
            m=d['message'];cid=m['toolCallId']
            if cid not in tool_map:
                continue
            record=tool_map[cid]
            blocks=helper.blocks(m.get('content'),cid,turn,step,seq)
            parts=[];text=[]
            for b in blocks:
                if b['type']=='text':
                    text.append(b['text']);parts.append(b['text'])
                if b['type']=='image':
                    if b['file']:
                        images.append(b['file'])
                        parts.append('<image>');record['images'].append(b['attachment_sha256'])
            flag=bool(m.get('isError'))
            rendered='\n'.join(text)
            exit_code=re.search(r'\[exit code:\s*(-?\d+)\]\s*$',rendered)
            ec=int(exit_code[1]) if exit_code else None
            record.update(result_seq=seq,text=rendered,is_error=flag,command_exit_code=ec)
            if not flag and ec in (None,0):
                evidence.append(record)
            messages.append({'role':'tool','tool_call_id':cid,'name':record['name'],'content':'\n'.join(parts)})
            message_sources.append({'message_index':len(messages)-1,'turn':turn,'step':step,'result_source_seq':seq,
                                    'call_id':cid,'tool_is_error':flag,'command_exit_code':ec})
            active_assistant=None;active_key=None
    assets=attach_proof(media_candidates(work),evidence,cutoff,work,calls)
    cutoff_record={'kind':'first_content_render' if first else 'terminal_without_content_render',
                   'time_ms':cutoff,'source_seq':first['seq'] if first else None,
                   'turn':first['data']['turn'] if first else None,'step':first['data']['step'] if first else None,
                   'call_id':first['data']['callId'] if first else None}
    # Freeze the verified bytes so a following DSH turn cannot silently replace this evidence.
    previous_path=dest/'prefix_assets.json'
    previous=read_json(previous_path) if previous_path.is_file() else {}
    frozen={}
    if previous.get('session_id')==sid_native and previous.get('cutoff')==cutoff_record:
        for old in previous.get('assets',[]):
            snap=old.get('snapshot')
            if not snap:
                continue
            saved=(dest/snap).resolve()
            if saved.is_relative_to(dest.resolve()) and saved.is_file() and api.sha(saved.read_bytes())==old['sha256']:
                frozen[old['path']]=old
    for asset in assets:
        src=work/asset['path']
        raw_bytes=src.read_bytes()
        if api.sha(raw_bytes)!=asset['sha256']:
            continue
        media=dest/'prefix_media'/f"{asset['sha256']}{src.suffix.lower()}"
        media.parent.mkdir(exist_ok=True)
        if not media.exists() or api.sha(media.read_bytes())!=asset['sha256']:
            tmp=media.with_suffix('.tmp')
            tmp.write_bytes(raw_bytes)
            tmp.replace(media)
        asset['snapshot']=media.relative_to(dest).as_posix()
        frozen[asset['path']]=asset
    assets=[frozen[key] for key in sorted(frozen)]
    included_attempts=[]
    for attempt_id,meta in group:
        public_file=case/'attempts'/attempt_id/'events.jsonl'
        if not public_file.is_file():
            continue
        with public_file.open() as public:
            seen_turn=next((e.get('turn') for line in public if line.strip() for e in [json.loads(line)]
                            if e.get('type')=='status' and e.get('phase')=='turn_start'),None)
        if seen_turn in turns:
            included_attempts.append(attempt_id)
    provenance={'session_id':sid_native,'workspace':str(work),'source_attempts':included_attempts,
                'source_turns':turns,'original_inputs':followups,'cutoff':cutoff_record,'empty_probes':probes,
                'message_sources':message_sources,'reported_image_blocks':helper.observations,
                'pending_tool_call_ids':[c['id'] for c in calls if c['result_seq'] is None],
                'role_labels':'Full-page rasters are identified from recorded pdftoppm commands; other roles from filenames. Unspecified identity is null.'}
    def write_changed(path,value):
        if not path.exists() or path.read_text()!=value:
            api.write_text(path,value)
    write_changed(dest/'prefix_assets.json',json.dumps({'id':sid,'workspace':str(work),'session_id':sid_native,
                    'cutoff':cutoff_record,'assets':assets},ensure_ascii=False,indent=2)+'\n')
    write_changed(dest/'prefix.json',json.dumps({'id':sid,'messages':messages,'images':images,
                    'provenance':provenance},ensure_ascii=False,indent=2)+'\n')
    return f"ready calls={len(calls)} images={len(images)} assets={len(assets)} cutoff={cutoff_record['kind']}"


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--real-root',type=Path,default=Path(__file__).resolve().parents[2]/'real-001-030')
    ap.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--ids',nargs='+',type=int,default=list(range(1,31)))
    ap.add_argument('--watch',action='store_true',help='Publish each stable prefix as its real run reaches authoring.')
    ap.add_argument('--poll-seconds',type=int,default=25)
    ap.add_argument('--allow-terminal-without-render',action='store_true',help='Use only for a closed case after all continuation attempts.')
    args=ap.parse_args()
    if any(not 1<=n<=30 for n in args.ids):
        ap.error('Expected case IDs 1 through 30.')
    sys.dont_write_bytecode=True
    api=load_module(args.real_root/'tools/export_sessions.py')
    previous_status={}
    while True:
        for n in args.ids:
            sid=f'{n:03d}'
            status=collect(sid,args.real_root,args.out,api,args.allow_terminal_without_render)
            if status!=previous_status.get(sid):
                print(sid,status,flush=True)
                previous_status[sid]=status
        if not args.watch or all(v.startswith('ready ') for v in previous_status.values()):
            break
        time.sleep(max(3,args.poll_seconds))


if __name__=='__main__':
    main()
