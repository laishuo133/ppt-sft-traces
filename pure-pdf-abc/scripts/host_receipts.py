"""Extract only stamped image results and matching public model tool calls."""
from common import *
import base64,sys
def archive(logpath):
 images={};calls=[];model=''
 for line in Path(logpath).open():
  r=json.loads(line);o=r['payload'];ty=o.get('type')
  if r['type']=='turn_context':model=o.get('model',model)
  if ty=='custom_tool_call':calls.append((r['timestamp'],o))
  if ty!='custom_tool_call_output' or not isinstance(o['output'],list):continue
  for b in o['output']:
   if b.get('type')!='input_image':continue
   buf=base64.b64decode(b['image_url'].split(',',1)[1]);images[hashlib.sha256(buf).hexdigest()]=(r['timestamp'],o['call_id'])
 keys=[k for k in M if M[k]['group'] in ('B','C2') and k not in P]
 for j,k in enumerate(keys):
  b=rd(real(k)/'box.json');path=R/'reports'/f'pages-{j//6*6:02}.jpg';h=sha(path);ts,cid=images[h];f=next((t,a) for t,a in calls if t>ts and b['host_review'] in a['input'])
  save(real(k)/'host-crop-review.json',dict(model=model,montage=str(path.relative_to(repo)),sha256=h,tile=j%6,viewer_call=cid,viewed_at=ts,reply_at=f[0],reply_call=f[1]['call_id'],raw_assistant_input=f[1]['input'],speech=b['host_review'],final_box=b['final']))
if __name__=='__main__':archive(sys.argv[1])
