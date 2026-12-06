from common import *
import base64
def archive(log):
 lines=dict(z.split(' ',1) for z in (R/'scripts/crop-edit-observations.txt').read_text().splitlines())
 sources={f'full-draft-crops-{n:03}':R/'reports'/f'full-draft-crops-{n:03}.jpg' for n in (0,9,18)};sources['208']=case('208')/'draft_preview.png'
 digests={sha(p):name for name,p in sources.items()};observed={};utterances={};model='';seen={}
 for l in Path(log).open():
  z=json.loads(l);o=z['payload'];ty=o.get('type')
  if z['type']=='turn_context':model=o.get('model',model)
  if ty=='custom_tool_call':
   raw=o['input']
   for k,statement in lines.items():
    if statement in raw:utterances.setdefault(k,dict(raw_input=raw,call_id=o['call_id'],timestamp=z['timestamp']))
  if ty=='custom_tool_call_output' and isinstance(o['output'],list):
   for b in o['output']:
    if b.get('type')!='input_image':continue
    v=hashlib.sha256(base64.b64decode(b['image_url'].split(',',1)[1])).hexdigest()
    if v in digests:observed[digests[v]]=dict(sha256=v,timestamp=z['timestamp'],call_id=o['call_id'])
 for j,(k,s) in enumerate(lines.items()):
  tag='208' if k=='208' else f'full-draft-crops-{j//9*9:03}';a=observed[tag];b=utterances[k];assert a['timestamp']<b['timestamp']
  save(real(k)/'host-edit-review.json',dict(model=model,source=str(sources[tag].relative_to(repo)),position=None if k=='208' else j%9,image_result=a,assistant_reply=b,speech=s,draft_sha256=sha(case(k)/'draft_preview.png')))
if __name__=='__main__':
 import sys
 archive(sys.argv[1])
