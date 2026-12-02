"""Audit public raw attempts, spliced boundary and pictures against on-device DSH journals."""
import argparse
import collections
import hashlib
import importlib.util
import json
import posixpath
import xml.etree.ElementTree as ET
import re
import subprocess
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image


def load(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    return digest(path.read_bytes())


def as_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'))


def maybe_parse(v):
    if isinstance(v,str):
        try: return json.loads(v)
        except ValueError: pass
    return v


def load_api(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def path_in(case,s):
    p=(case/s).resolve()
    if not p.is_relative_to(case.resolve()):
        raise ValueError('out_of_tree_artifact_path')
    return p


def image_match(case,file,sha):
    return bool(file and sha and path_in(case,file).is_file() and file_hash(path_in(case,file))==sha)


def block_sig(blocks,raw,clean):
    out=[]
    for b in blocks:
        t=b['type']
        if t=='text':
            out.append(('text',clean(b['text']) if raw else b['text']))
        elif t in ('tool-call','tool_call'):
            args=maybe_parse(b['arguments'])
            out.append(('tool_call',b['id'],b['name'],clean(args) if raw else args))
        elif t=='image':
            sha=(b.get('attachment') or {}).get('attachmentId','').removeprefix('sha256:') if raw else b.get('attachment_sha256')
            out.append(('image',sha))
    return digest(as_json(out).encode())


def raw_public_message(m,clean):
    return (m.get('role'),m.get('toolCallId') or m.get('tool_call_id'),block_sig(m.get('content',[]),True,clean))


def out_message(m,clean):
    return (m.get('role'),m.get('tool_call_id'),block_sig(m.get('content',[]),False,clean))


class Audit:
    def __init__(self,root):
        self.root=root
        self.real=root/'real-001-030'
        self.splice=root/'spliced-001-030'
        self.export=load_api(self.real/'tools/export_sessions.py','dsh_public_export')
        self.extract=load_api(self.splice/'tools/extract_prefix.py','dsh_prefix_extractor')
        self.clean=self.export.Export(Path('.'),None,Path('.')).clean
        self.errors=[]
        self.pending=[]
        self.totals=collections.Counter()
        self.receipts=collections.Counter()

    def check(self,result,where,kind):
        if not result:
            self.errors.append({'location':where,'category':kind})
        return bool(result)

    @lru_cache(maxsize=4)
    def native(self,session_id):
        paths=list((Path.home()/'.dsh/sessions').glob(f'*/{session_id}/session.v4.jsonl.zstd'))
        if len(paths)!=1:
            raise ValueError('native_journal_missing_or_ambiguous')
        path=paths[0]
        lines=subprocess.check_output(['zstd','-dc',str(path)]).splitlines()
        events=[json.loads(l) for l in lines]; index={e['seq']:e for e in events if 'seq' in e}; header=events[0]
        if header.get('id')!=session_id:raise ValueError('native_journal_id_mismatch')
        return header,index,file_hash(path)

    def attempt(self,case,adir):
        where=f'{case.name}/{adir.name}'
        run=load(adir/'run.json');sid=run.get('session_id')
        info={'attempt':adir.name,'kind':run.get('kind'),'session_id':sid}
        if not run.get('finished') or not (adir/'context.json').is_file():
            self.pending.append({'location':where,'category':'raw_attempt_or_export_pending'})
            return info
        self.totals['raw_attempts']+=1
        header,events,current_hash=self.native(sid)
        context=load(adir/'context.json')
        original=(adir/'input.txt').read_text()
        public_file=adir/'events.jsonl'
        self.check(context['source_kind']=='native_session' and context['session_id']==sid,where,'raw_source')
        self.check(context['prompt_file_sha256']==run['prompt_sha256']==file_hash(adir/'input.txt'),where,'input_file_sha256')
        self.check(context['prompt']==self.clean(original),where,'exported_input')
        self.check(context['events_file_sha256']==file_hash(public_file),where,'public_events_digest')
        kinds={'session','status','text','tool_call','tool_result','final','error'}
        private_stdout=Path(run['private_stdout'])
        if private_stdout.is_file():
            public_events=[json.loads(l) for l in public_file.open() if l.strip()]
            original_public=[]
            for rawline in private_stdout.open('rb'):
                try:
                    e=json.loads(rawline)
                except ValueError:
                    continue
                if e.get('type') in kinds:original_public.append(e)
            self.check(public_events==original_public,where,'published_stdout_public_projection')
        else:self.check(False,where,'private_stdout_unavailable')
        self.check(Path(header['cwd']).resolve()==Path(run['working_directory']).resolve(),where,'working_directory')
        rows=[json.loads(l) for l in (adir/'steps.jsonl').open() if l.strip()]
        self.check(len(rows)==context['step_count'],where,'step_count')
        scope=set(context['selected_turns']);lookup={(r['turn'],r['step']):r for r in rows}
        got_user=[];native_steps=set(); checked_input=set(); native_images=[]
        history=[];system=[];turn=1
        for seq,e in events.items():
            kind=e['type'];d=e.get('data',{})
            if kind=='turn/start':turn=d['turn']
            t=d.get('turn',turn);step=d.get('step',1);key=(t,step);row=lookup.get(key)
            if kind=='step/start' and t in scope:native_steps.add(key)
            if kind in ('system/message','user/message'):
                m=d.get('message',d); sig=raw_public_message(m,self.clean)
                if kind=='system/message':system=[sig]
                else:history.append(sig)
                if t in scope and m.get('source',{}).get('kind')=='user':
                    got_user+=[''.join(b.get('text','') for b in m['content'] if b['type']=='text')]
                continue
            if row and key not in checked_input and kind in ('assistant/message','step/end','tool/result'):
                visible=[out_message(m,self.clean) for m in row['input']['messages']]
                self.check(visible==system+history,where,'public_model_input_history')
                checked_input.add(key)
            if kind=='assistant/message':
                m=d['message'];sig=raw_public_message(m,self.clean)
                if row:
                    self.check(row.get('output_source_seq')==seq and row.get('output') and out_message(row['output'],self.clean)==sig,where,'public_model_output')
                history.append(sig)
            if kind=='tool/result':
                m=d['message'];sig=raw_public_message(m,self.clean);history.append(sig)
                if t in scope:
                    for b in m['content']:
                        if b['type']=='image':native_images.append((m['toolCallId'],seq,b['attachment']['attachmentId'].removeprefix('sha256:')))
        self.check(scope and any(t.rstrip('\r\n')==original.rstrip('\r\n') for t in got_user),where,'original_prompt_in_native_turn')
        self.check(native_steps==set(lookup) and checked_input==set(lookup),where,'all_selected_native_steps')
        calls={};returns={}
        for row in rows:
            for c in row['tool_calls_executed']:
                n=events[c['source_seq']];d=n['data'];actual=c['call'];cid=actual['id'];calls[cid]=None
                self.check(n['type']=='tool/call' and d['callId']==cid and d['name']==actual['name'] and self.clean(maybe_parse(d['arguments']))==maybe_parse(actual['arguments']),where,'native_tool_arguments')
            for ret in row['tool_results']:
                n=events[ret['source_seq']];msg=n['data']['message'];sent=ret['message'];cid=sent['tool_call_id']
                self.check(n['type']=='tool/result' and out_message(sent,self.clean)==raw_public_message(msg,self.clean) and ret['status']==('error' if msg.get('isError') else 'returned'),where,'native_tool_return')
                returns[cid]=None
                text=''.join(b['text'] for b in msg['content'] if b['type']=='text').strip()
                if not text and not any(b['type']=='image' for b in msg['content']):self.receipts['native_empty_result']+=1
                elif text=='(no output)':self.receipts['native_no_output_marker']+=1
                if not sent['content'] and msg['content']:self.receipts['export_lost_nonempty_return']+=1
        native_calls={e['data']['callId'] for e in events.values() if e['type']=='tool/call' and e['data']['turn'] in scope}
        native_returns={e['data']['message']['toolCallId'] for e in events.values() if e['type']=='tool/result' and e['data']['turn'] in scope}
        self.check(native_calls==set(calls) and native_returns==set(returns),where,'calls_results_complete')
        self.receipts['native_unreturned_calls']+=len(native_calls-native_returns)
        reported=[(o['call_id'],o['source_seq'],o.get('attachment_sha256')) for o in context['image_observations']]
        self.check(native_images==reported,where,'native_image_order')
        for o in context['image_observations']:
            exact=image_match(adir,o.get('file'),o.get('attachment_sha256'))
            self.check(exact==o['exact_bytes'],where,'raw_image_byte_claim')
            self.totals['raw_exact_images' if exact else 'raw_unavailable_images']+=1
        end={str(e['data']['turn']):self.clean(e['data']['reason']) for e in events.values() if e['type']=='turn/end' and e['data']['turn'] in scope}
        self.check(context['end_reasons']==end,where,'recorded_end_reason')
        self.check(all((adir/f).is_file() for f in ('trace.md','steps.jsonl','input.txt')),where,'readable_artifacts')
        self.check(run.get('final_reason') in {v.get('kind') for v in end.values()},where,'recorded_cli_reason')
        self.totals.update(raw_steps=len(rows),raw_calls=len(calls),raw_returns=len(returns))
        info.update(input_file_sha256=file_hash(adir/'input.txt'),public_events_sha256=file_hash(public_file),
                    steps_sha256=file_hash(adir/'steps.jsonl'),context_sha256=file_hash(adir/'context.json'),
                    steps=len(rows),public_calls=len(calls),returned=len(returns),observations=len(reported),selected_turns=sorted(scope),
                    recorded_end_reasons={k:v.get('kind') for k,v in end.items()},native_journal_appended_since_export=(current_hash!=context['session_file_sha256']))
        return info

    def prefix(self,case):
        loc=case.name;manifest=load(case/'prefix_assets.json');j=load(case/'prefix.json');p=j['provenance']
        _,events,_=self.native(p['session_id'])
        boundary=p['cutoff'];limit=boundary['source_seq']
        real_renders=[k for k,n in events.items() if n['type']=='tool/call' and n['data']['name']==self.extract.RENDER
                      and not self.extract.empty_probe(maybe_parse(n['data']['arguments']))]
        self.check(real_renders and min(real_renders)==limit and events[limit]['data']['callId']==boundary['call_id'],loc,'first_real_render_boundary')
        required={e['data']['callId'] for k,e in events.items() if k<limit and e['type']=='tool/call'}
        calls={};rets={};expected_images=[]
        for s in p['message_sources']:
            m=j['messages'][s['message_index']]
            if m['role']=='assistant':
                self.check(len(s['call_source_seqs'])==len(m['tool_calls']),loc,'prefix_group_size')
                for seq,call in zip(s['call_source_seqs'],m['tool_calls']):
                    row=events[seq]['data'];cid=call['id'];calls[cid]=seq
                    self.check(seq<limit and cid==row['callId'] and row['name']==call['function']['name'] and self.clean(maybe_parse(row['arguments']))==maybe_parse(call['function']['arguments']),loc,'prefix_call_entry')
                if s.get('assistant_source_seq') is not None:
                    original=events[s['assistant_source_seq']]['data']['message']['content']
                    self.check(m['content']=='\n'.join(self.clean(b['text']) for b in original if b['type']=='text'),loc,'prefix_assistant_public_text')
            else:
                seq=s['result_source_seq'];native=events[seq]['data']['message'];cid=s['call_id'];rets[cid]=seq;parts=[]
                self.check(seq<limit and cid==m['tool_call_id']==native['toolCallId'] and native.get('isError',False)==s['tool_is_error'],loc,'prefix_result_entry')
                for block in native['content']:
                    if block['type']=='text':parts.append(self.clean(block['text']))
                    if block['type']=='image':
                        h=block['attachment']['attachmentId'].removeprefix('sha256:')
                        obs=next((o for o in p['reported_image_blocks'] if o['attachment_sha256']==h and o['source_seq']==seq),None)
                        self.check(obs is not None,loc,'source_observed_attachment')
                        if obs and obs['file']:
                            parts.append('<image>');expected_images.append(obs['file'])
                            self.check(image_match(case,obs['file'],h),loc,'prefix_observed_image_bytes')
                self.check(m['content']=='\n'.join(parts),loc,'prefix_result_contents')
        self.check(required==set(calls) and set(calls)-set(rets)==set(p['pending_tool_call_ids']),loc,'prefix_calls_complete')
        self.check(expected_images==j['images'],loc,'prefix_image_order')
        pool={}
        for a in manifest['assets']:
            ev=a['evidence'];cid=ev['call_id'];pool[a['path']]=a
            self.check(calls.get(cid)==ev['source_seq'] and rets.get(cid)==ev['result_seq'] and ev['result_seq']<limit,loc,'asset_precedes_authoring')
            self.check(image_match(case,a['snapshot'],a['sha256']),loc,'frozen_asset_hash')
        if (case/'asset_semantics.json').exists():
            sem=load(case/'asset_semantics.json')
            for a in sem['assets']:
                sig=a['semantic_evidence']
                self.check(a['path'] in pool and pool[a['path']]['sha256']==a['sha256'] and calls.get(sig['call_id'])==sig['source_seq'] and sig['source_seq']<limit,loc,'semantic_attribution')
        self.totals.update(spliced_prefixes=1,prefix_calls=len(calls),prefix_returns=len(rets),prefix_images=len(j['images']),frozen_assets=len(pool))
        return pool,{'session_id':p['session_id'],'cutoff':limit,'empty_probes':len(p['empty_probes']),'calls':len(calls),'returns':len(rets),'observations':len(j['images']),'frozen_assets':len(pool)}

    def suffix(self,case,pool):
        where=case.name
        if not (case/'suffix.json').exists():
            self.pending.append({'location':where,'category':'suffix_missing'})
            return None
        suffix=load(case/'suffix.json')
        self.check(suffix['source_prefix_sha256']==file_hash(case/'prefix_assets.json'),where,'suffix_prefix_hash')
        self.check(suffix['source_session_id']==load(case/'prefix.json')['provenance']['session_id'],where,'suffix_source_session')
        bindings={}
        for a in suffix['assets']:
            target=path_in(case,a['path'])
            source=pool.get(a.get('prefix_path',a['path']))
            self.check(source and source['sha256']==a.get('prefix_sha256',a['sha256']) and source['evidence']['call_id']==a['evidence']['call_id'],where,'bound_source_exists')
            self.check(image_match(case,a['path'],a['sha256']),where,'bound_picture_hash')
            crop=a.get('crop_pixels')
            if source and crop:
                self.check(any(t['tool']=='bash' and t.get('origin','').startswith('real offline crop') and a['path'] in str(t['arguments']) for t in suffix['turns']),where,'recorded_crop_step')
                with Image.open(case/source['snapshot']) as original,Image.open(target) as output:
                    pixels=original.crop(tuple(crop)).convert('RGBA')
                    self.check(pixels.size==output.size and pixels.tobytes()==output.convert('RGBA').tobytes(),where,'reproduced_crop_pixels')
            bindings[a['path']]={'path':a['path'],'source':source['path'] if source else None,'type':'offline_crop' if crop else 'source_bytes',
                                 'crop_pixels':crop}
            self.totals['bound_offline_crops' if crop else 'bound_source_bytes']+=1
        files=['cover.commands.json','draft.commands.json']
        cmd_sets={p:[c.get('props',{}).get('src') for c in load(case/p) if c.get('type')=='picture']
                  if (case/p).exists() else [] for p in files}
        self.check((case/files[0]).exists(),where,'final_commands_required')
        self.check((case/files[1]).is_file()==(case/'draft.pptx').is_file(),where,'draft_artifacts_agree')
        for cmd,deck in zip(files,['cover.pptx','draft.pptx']):
            if not (case/deck).is_file():
                continue
            with zipfile.ZipFile(case/deck) as z:
                slide='ppt/slides/slide1.xml'
                rel='ppt/slides/_rels/slide1.xml.rels'
                relationships={x.get('Id'):x.get('Target') for x in ET.fromstring(z.read(rel))} if rel in z.namelist() else {}
                xml=ET.fromstring(z.read(slide))
                image_el='{http://schemas.openxmlformats.org/drawingml/2006/main}blip'
                rid_key='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed'
                hashes=[]
                for b in xml.iter(image_el):
                    target=relationships.get(b.get(rid_key))
                    if target:
                        loc=target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('ppt/slides',target))
                        hashes.append(digest(z.read(loc)))
                expected=[file_hash(path_in(case,s)) for s in cmd_sets[cmd]]
                self.check(collections.Counter(hashes)==collections.Counter(expected),where,'embedded_slide_picture_bytes')
                self.totals['embedded_pictures_verified']+=len(hashes)
        for src in cmd_sets['cover.commands.json']:
            self.check(src in bindings,where,'final_picture_unbound')
        for src in cmd_sets['draft.commands.json']:
            is_original=src in pool and image_match(case,src,pool[src]['sha256'])
            self.check(src in bindings or is_original,where,'draft_picture_unbound')
        self.totals['spliced_suffixes']+=1
        return {'suffix_sha256':file_hash(case/'suffix.json'),'prefix_manifest_sha256':file_hash(case/'prefix_assets.json'),
                'final_deck_sha256':file_hash(case/'cover.pptx'),'picture_bindings':list(bindings.values()),'draft_pictures':cmd_sets['draft.commands.json'],'final_pictures':cmd_sets['cover.commands.json']}


    def training_row(self,case):
        row_file=self.splice/'dataset/rows'/(case.name+'.json')
        if not row_file.is_file():
            self.pending.append({'location':case.name,'category':'final_training_row_pending'})
            return
        row=load(row_file);messages=row['messages']
        flat=[c['id'] for m in messages for c in m.get('tool_calls',[])]
        returns=[m['tool_call_id'] for m in messages if m.get('role')=='tool']
        self.check(len(flat)==len(set(flat)) and collections.Counter(flat)==collections.Counter(returns),case.name,'training_receipt_pairs')
        empty=sum(not m['content'].strip() for m in messages if m.get('role')=='tool')
        self.receipts['training_empty_result']+=empty
        self.check(not empty,case.name,'training_empty_receipt')
        prefix=load(case/'prefix.json');suffix=load(case/'suffix.json')
        native=[c['id'] for m in prefix['messages'] for c in m.get('tool_calls',[])]
        self.check(flat[:len(native)]==native,case.name,'training_prefix_order')
        expected=[(case/p).relative_to(self.splice).as_posix() for p in prefix['images']]
        expected.extend((case/t['image']).relative_to(self.splice).as_posix() for t in suffix['turns'] if t.get('image'))
        self.check(expected==row['images'],case.name,'training_image_sequence')
        self.check(sum(m.get('content','').count('<image>') for m in messages)==len(expected),case.name,'training_image_placeholders')
        review=load(case/'visual_review.json')
        self.check(expected and file_hash(self.splice/expected[-1])==review['sha256'] and review['review'] in messages[-1]['content'],case.name,'final_visual_review_binding')
        self.totals['training_rows']+=1
        return file_hash(row_file)


PRIVATE={
    'credential_prefix':re.compile(rb'(?<![a-zA-Z0-9_-])(?:sk-(?:proj-)?[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{32,}|AKIA[A-Z0-9]{16})\b'),
    'private_key_material':re.compile(rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\s*[A-Za-z0-9+/=\r\n]{60,}'),
    'literal_bearer':re.compile(rb'(?i)\bBearer\s+[A-Za-z0-9_+=./-]{18,}'),
    'private_reasoning_block':re.compile(rb'(?i)<(?:think|thinking|reasoning)>\s*[^<\s].{1,600}'),
    'private_provider_replay':re.compile(rb'"replayState"\s*:\s*\{'),
    'private_reasoning_event':re.compile(rb'"type"\s*:\s*"(?:thinking|reasoning|redacted[-_]thinking)"\s*,\s*"(?:text|thinking|reasoning|data|signature)"\s*:'),
}


def audit_privacy(root):
    count=collections.Counter();scanned=0;processed=0
    text={'.json','.jsonl','.md','.html','.txt','.diff','.yaml','.yml','.csv','.tsv','.svg','.xml','.log'}
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if '.git' in rel.parts or rel.parts[:1]==('reports',) or not p.is_file() or p.is_symlink():continue
        if p.suffix in ('.zstd','.pem') or p.name in ('.env','.credentials.yaml'):
            count['private_archive_or_credential_filename']+=1
        if p.suffix.lower() not in text:continue
        scanned+=1;b=p.read_bytes();processed+=len(b)
        for key,rx in PRIVATE.items():
            count[key]+=len(rx.findall(b))
    return {'categories':dict(count),'scanned_text_files':scanned,'scanned_bytes':processed,
            'method':'Pattern scan of exported text and data artifacts; excludes source programs, binary images, PDFs, Office binaries and the report itself. Counts only.'}


def main():
    ap=argparse.ArgumentParser(description=__doc__);base=Path(__file__).resolve().parents[1]
    ap.add_argument('--root',type=Path,default=base);ap.add_argument('--out',type=Path);args=ap.parse_args()
    root=args.root;a=Audit(root);rows=[];sys.dont_write_bytecode=True
    for n in range(1,31):
        s=f'{n:03d}'; raw=a.real/'cases'/s;case=a.splice/'cases'/s
        rec={'id':s,'raw_attempts':[]}
        for p in sorted(raw.glob('attempts/[0-9][0-9]/run.json')):
            try:rec['raw_attempts'].append(a.attempt(raw,p.parent))
            except (ValueError,KeyError,OSError,TypeError) as ex:a.errors.append({'location':f'{s}/{p.parent.name}','category':'raw_audit_'+type(ex).__name__})
        try:
            pool,rec['prefix']=a.prefix(case);rec['suffix']=a.suffix(case,pool)
            if rec['suffix']:rec['training_row_sha256']=a.training_row(case)
        except (ValueError,KeyError,OSError,TypeError) as ex:a.errors.append({'location':s,'category':'splice_audit_'+type(ex).__name__})
        rows.append(rec)
    privacy=audit_privacy(root)
    dataset_files={}
    for base in (a.real/'dataset',a.splice/'dataset'):
        for doc in sorted(base.glob('*.jsonl')):
            dataset_files[doc.relative_to(root).as_posix()]=file_hash(doc)
    row_jsons={r['id']:json.loads((a.splice/'dataset/rows'/(r['id']+'.json')).read_text()) for r in rows if r.get('training_row_sha256')}
    blind=set(load(a.splice/'resources/source_splits.json')['test_blind_20'])
    for split,ids in [('all',list(row_jsons)),('train',[k for k in row_jsons if k not in blind]),('test_blind',[k for k in row_jsons if k in blind])]:
        path=a.splice/'dataset'/(split+'.jsonl')
        if not path.is_file():
            a.pending.append({'location':'dataset/'+split,'category':'final_split_export_pending'})
        else:
            a.check([json.loads(line) for line in path.open() if line.strip()]==[row_jsons[k] for k in ids],'dataset/'+split,'export_matches_numbered_training_rows')
    for key in ('native_no_output_marker','native_empty_result','native_unreturned_calls','export_lost_nonempty_return'):
        a.receipts.setdefault(key,0)
    if any(privacy['categories'].values()):a.errors.append({'location':'repository','category':'privacy_pattern_hit'})
    if a.receipts['export_lost_nonempty_return']:a.errors.append({'location':'raw','category':'export_lost_nonempty_return'})
    out={'source':'On-device DSH native journal checks against distributed public data and frozen OfficeCLI image bindings.',
         'complete':not a.errors and not a.pending and a.totals['spliced_suffixes']==30,
         'dataset_sha256':dataset_files,'totals':dict(a.totals),'receipt_checks':dict(a.receipts),'privacy_scan':privacy,
         'pending':a.pending,'problems':a.errors,'samples':rows}
    target=args.out or (root/'reports/provenance.json');target.parent.mkdir(exist_ok=True,parents=True)
    temp=target.with_suffix('.tmp');temp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');temp.replace(target)
    print('complete',out['complete'],'totals',dict(a.totals),'pending',len(a.pending),'problems',collections.Counter(e['category'] for e in a.errors),'privacy',privacy['categories'])
    return int(bool(a.errors or a.pending))


if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.exit(main())
