from common import *
from searchfmt import clean
from migrate import legacy_search
from PIL import Image
import shlex
ref=json.loads((repo/'dataset/train.jsonl').open().readline())
def user(k):
 m=meta(k);hint=m['title'].split(':')[0]
 if len(hint)>60:hint=m['venue']+' '+str(m['year'])
 group=M[k]['group']
 ask={'A':'只用文字和几何元素，题名要醒目。','B':'希望封面上放一幅能说明论文内容的原文图。','C1':'请把能核实的会议或机构标识放在合适的位置。','C2':'请在封面上同时安排原文插图和经核实的标识。'}[group]
 requests=[f'我要在组会上讲 {hint}。请根据 paper.pdf 做一张英文开场页。',f'请把 paper.pdf 做成单页学术报告封面，保留英文题名和署名。',f'这次读书会要介绍 {hint}，请从 paper.pdf 制作一页可编辑封面。',f'麻烦用 paper.pdf 做一张适合投影的英文标题页，作者按论文顺序排列。',f'我需要一张 {m["venue"]} 论文分享的首页，内容以 paper.pdf 为准。']
 return requests[int(k)%len(requests)]+ask+['交付 cover.pptx。','完成后给我可编辑的 cover.pptx。','请保存为 cover.pptx。'][int(k)%3]
def trim_logo(k,ev):
 needed=set(v for v in rd(real(k)/'logo-map.json').values() if isinstance(v,str));keep=[]
 for z in reversed(ev):
  if z['name']!='bash':keep.append(z);continue
  cmd=z['args']['command'];paths=set(re.findall(r'assets/[A-Za-z0-9_.-]+',cmd))
  if not needed&paths:continue
  keep.append(z);needed.update(paths)
 return list(reversed(keep))
def assemble(k):
 e=real(k);ev=rd(e/'01-header.json')+rd(e/'09-paper-verification.json')
 if M[k]['group'] in ('B','C2'):ev+=rd(e/'03-figure.json')
 if M[k]['group'].startswith('C'):
  ev+=rd(e/'08-logo-provenance.json')
 render=rd(e/'06-slide.json')
 if M[k]['mode']=='crop':
  lines=dict(line.split(' ',1) for line in (R/'scripts/crop-edit-observations.txt').read_text().splitlines())
  next(z for z in render if z['name']=='bash' and '.crop(' in z['args']['command'])['speech']=lines[k]
 if M[k]['mode']=='patch':
  next(z for z in render if z['name'].endswith('patch_commands'))['speech']=rd(e/'07-edit-language.json')['speech']
 if M[k]['group'].startswith('C'):
  replaced=rd(e/'logo-map.json');credits=[x['text'] for x in replaced.values() if isinstance(x,dict)]
  if (e/'extra-credit.json').exists() and (credit:=rd(e/'extra-credit.json')):credits.append(credit['name'])
  if credits:render[0]['speech']+=' '+ '、'.join(dict.fromkeys(credits))+' 保留为可编辑的机构署名。'
 ev+=render
 ms=[ref['messages'][0],dict(role='user',content=user(k))];images=[]
 for seq,z in enumerate(ev,1):
  name=z['name'];say=z['speech'];out=z['out']
  if name=='delivery':ms.append(dict(role='assistant',content=say,loss=True));continue
  if name=='web_search':out=legacy_search(out)
  cid=f'call_{seq:02}_1';args=z['args']
  ms.append(dict(role='assistant',content=say,loss=z['loss'],tool_calls=[dict(id=cid,type='function',function=dict(name=name,arguments=json.dumps(args,ensure_ascii=False,separators=(',',':'))))]))
  ms.append(dict(role='tool',tool_call_id=cid,content=out))
  if 'image' in z:images.append(z['image']);ms.append(dict(role='user',content='Attached image(s) from tool result:<image>'))
 return dict(tools=ref['tools'],messages=ms,images=images)
def docs(k,row):
 msgs=row['messages'];imgs=iter(row['images']);lines=[f'# {k} 纯 PDF 封面轨迹'];guide=[f'# {k} 逐步讲解',msgs[1]['content']];i=0
 for m in msgs:
  s=m['content'];role=m['role']
  if role=='system':continue
  if role=='assistant' and m.get('tool_calls'):
   i+=1;t=m['tool_calls'][0]['function'];n=t['name'];a=json.loads(t['arguments'])
   lines.extend([f'## {i}. {n}',s,'```json\n'+json.dumps(a,ensure_ascii=False,indent=2)+'\n```'])
   desc=a.get('description') or a.get('url') or '，'.join(a.get('queries',[])) or a.get('file_path') or ('局部修订' if 'patch' in n else '生成封面')
   guide.extend([f'## {i}. {desc}',s])
  elif role=='user' and '<image>' in s:
   p=repo/next(imgs);link='![观察图]('+str(p.relative_to(case(k)))+')';lines.append(link);guide.append(link)
  elif role=='tool':lines.append('```text\n'+s+'\n```')
  else:lines.append(s)
 guide.append(msgs[-1]['content'])
 for file,l in [('轨迹.md',lines),('逐步讲解.md',guide)]:(case(k)/file).write_text('\n\n'.join(x for x in l if x)+'\n')
def savecase(k):
 row=rd(R/'dataset/rows'/(k+'.json')) if k in P else assemble(k)
 if k in P:
  for j,m in enumerate(row['messages']):
   if m.get('tool_calls') and m['tool_calls'][0]['function']['name']=='web_search':
    row['messages'][j+1]['content']=legacy_search(row['messages'][j+1]['content'])
 docs(k,row);save(R/'dataset/rows'/(k+'.json'),row)
if __name__=='__main__':parallel(savecase,[k for k in M if k in P or (real(k)/'06-slide.json').exists()],5)
