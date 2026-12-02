"""Assemble inspectable OfficeCLI SFT rows from sourced prefix, executed suffix and visual inspection."""
import argparse
import copy
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parent
REAL=REPO/'real-001-030'
SYSTEM=json.loads((ROOT/'resources/dsh-tools.json').read_text())
RENDER='mcp__officecli_ppt__render_slide'
PATCH='mcp__officecli_ppt__patch_commands'

def load(p):return json.loads(p.read_text())
def compact(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def save(p,t):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(t)
    tmp.replace(p)

def bounded(text,limit):
    if len(text)<=limit:return text
    return text[:limit*2//3]+'\n[…工具正文中段省略，完整返回见 prefix.json…]\n'+text[-limit//3:]

def render_prefix(case,prefix,limit):
    messages=[{'role':'system','content':SYSTEM['system']}]; images=[]
    images_iter=iter(prefix['images'])
    proof=prefix['provenance']
    failed={x.get('call_id') for x in proof['message_sources'] if x.get('tool_is_error') or x.get('command_exit_code') not in (None,0)}
    failed.update(x['call_id'] for x in proof.get('empty_probes',[]) if 'call_id' in x)
    observed=[]
    def flush():
        if observed:
            messages.append({'role':'user','content':'Attached image(s) from tool result:'+'<image>'*len(observed)})
            images.extend(observed)
            observed.clear()
    for original in prefix['messages']:
        msg=copy.deepcopy(original)
        if msg['role']!='tool':flush()
        if msg['role']=='assistant':
            msg['loss']=not any(c['id'] in failed for c in msg.get('tool_calls',[]))
        if msg['role']=='tool':
            count=msg['content'].count('<image>')
            msg['content']=bounded(msg['content'].replace('<image>','').rstrip(),limit)
            for _ in range(count): observed.append((case/next(images_iter)).relative_to(ROOT).as_posix())
        # Absolute run-directory prefixes become the workspace-local path, preserving other arguments.
        work=proof.get('workspace','')
        if work:
            if isinstance(msg.get('content'),str):
                msg['content']=msg['content'].replace(work+'/', './').replace(work,'/workspace/paper-cover')
            for c in msg.get('tool_calls',[]):
                arg=c['function']['arguments']
                arg=compact(arg) if isinstance(arg,dict) else arg
                c['function']['arguments']=arg.replace(work+'/','./').replace(work,'/workspace/paper-cover')
        messages.append(msg)
    flush()
    if next(images_iter,None) is not None:raise ValueError(f'{case.name}: prefix image count differs')
    return messages,images

def render_suffix(case,suffix,review,messages,images):
    def add(note,name,args,result,learn=True):
        callid='splice_'+case.name+'_'+str(len(messages))
        messages.append({'role':'assistant','content':note,'loss':bool(learn),'tool_calls':[{'id':callid,'type':'function','function':{'name':name,'arguments':compact(args)}}]})
        text=result if isinstance(result,str) else compact(result)
        text=text.replace(str(case.resolve())+'/', './').replace(str(case.resolve()), '/workspace/paper-cover')
        messages.append({'role':'tool','tool_call_id':callid,'content':text})
    for turn in suffix['turns']:
        name=turn['tool']
        note=turn.get('assistant_text','')
        result=turn.get('result','')
        if name==RENDER and not suffix.get('assets'):
            note='用 OfficeCLI 排版论文题名和署名，生成可编辑封面。'
        if name==PATCH and note in ('修正 OfficeCLI 检查指出的文字尺寸或元素位置。','根据离线复核进行针对性的版面调整。'):
            edits=turn['arguments'].get('updates',[])
            if edits:
                edit=edits[0]
                fields='、'.join(list(edit.get('props',{}))[:4])
                note='调整 '+edit['name']+' 的 '+fields+('，并修正其余受影响的元素' if len(edits)>1 else '')+'，然后重新查看版面。'
        add(note,name,turn['arguments'],result,turn.get('loss',True))
        im=turn.get('image')
        if im:
            path=(case/im).resolve()
            if not path.is_file():raise FileNotFoundError(path)
            images.append(path.relative_to(ROOT).as_posix())
            messages.append({'role':'user','content':'Attached image(s) from tool result:<image>'})

def build(case,limit):
    prefix=load(case/'prefix.json');suffix=load(case/'suffix.json');review=load(case/'visual_review.json')
    messages,images=render_prefix(case,prefix,limit)
    render_suffix(case,suffix,review,messages,images)
    decision=review.get('decision') or review.get('status')
    if decision not in ('pass','passed','approved','通过'):raise ValueError(f'{case.name}: visual review {decision!r}')
    visual=review.get('review') or review.get('observation') or review.get('comment') or review.get('summary')
    if not visual:raise ValueError('Missing actual visual observation')
    im_path=ROOT/images[-1]
    if hashlib.sha256(im_path.read_bytes()).hexdigest()!=review['sha256']:raise ValueError(f'{case.name}: review differs from last supplied image')
    messages.append({'role':'assistant','loss':True,'content':visual+' 已完成[可编辑封面](cover.pptx)。'})
    row=dict(tools=SYSTEM['tools'],messages=messages,images=images)
    calls,results={},[]
    for m in messages:
        for c in m.get('tool_calls',[]):
            if c['id'] in calls:raise ValueError('Duplicate tool call ID')
            json.loads(c['function']['arguments'])
            calls[c['id']]=c['function']['name']
        if m['role']=='tool':
            if m['tool_call_id'] not in calls:raise ValueError('Tool result before invocation')
            results.append(m['tool_call_id'])
    if Counter(results)!=Counter(calls.keys()):raise ValueError(f'{case.name}: unpaired tool calls')
    if not any(n==RENDER for n in calls.values()):raise ValueError('No actual OfficeCLI render')
    if sum(m.get('content','').count('<image>') for m in messages)!=len(images):raise ValueError('Image count')
    if not all((ROOT/im).is_file() for im in images):raise ValueError('Missing referenced image')
    return row

def markdown(case,row):
    side=case/'轨迹.md'
    lines=[f'# {case.name} 拼接训练轨迹','', '每一轮展示交给模型的信息、助手输出和工具返回。前缀取自本篇 DSH 会话，后缀包含按原封面命令执行的 OfficeCLI 示范。完整、未折叠的检索回执见 [prefix.json](prefix.json)。','']
    imgs=iter(row['images']);n=0
    for m in row['messages']:
        role=m['role'];content=m.get('content','')
        if role=='system':
            lines+=['系统提示与工具定义见 [DSH 配置](../../resources/dsh-tools.json)。',''];continue
        if role=='user' and '<image>' in content:
            for _ in range(content.count('<image>')):
                img=ROOT/next(imgs);lines+=['![工具实际返回的图片](<'+os.path.relpath(img,case)+'>)','']
        elif role=='user':lines+=['## 用户输入','',content,'']
        elif role=='assistant':
            n+=1; lines+=[f'## 第 {n} 轮助手输出','',('参与训练。' if m.get('loss',True) else '该条输出的训练损失已屏蔽。'),'',content,'']
            for c in m.get('tool_calls',[]):
                f=c['function'];a=json.loads(f['arguments'])
                lines+=['工具调用：`'+f['name']+'`','','```json',json.dumps(a,ensure_ascii=False,indent=2),'```','']
        elif role=='tool':lines+=['工具返回，作为下一轮输入。','','```text',content,'```','']
    save(side,'\n'.join(lines)+'\n')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ids',nargs='*',type=int)
    ap.add_argument('--limit',type=int,help='Maximum characters per prefix tool return; by default use the recorded per-paper budget')
    ap.add_argument('--available',action='store_true')
    a=ap.parse_args()
    budgets=load(ROOT/'resources/tool_result_budgets.json')
    for n in a.ids or range(1,31):
        case=ROOT/'cases'/f'{n:03d}'
        if a.available and not all((case/f).exists() for f in ('prefix.json','suffix.json','visual_review.json')):continue
        r=build(case,a.limit or budgets.get(case.name,budgets['default']));p=ROOT/'dataset/rows'/(case.name+'.json')
        save(p,compact(r)+'\n');markdown(case,r)
        print(case.name,len(r['messages']),len(r['images']))
if __name__=='__main__':
    main()
