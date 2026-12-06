from common import *
from PIL import Image
import requests,base64,threading
lock=threading.Semaphore(2)
def observe(k,path,stage,prompt):
 p=case(k)/path;h=sha(p);obs=case(k)/'observations'/(h+'.png');obs.parent.mkdir(exist_ok=True)
 if not obs.exists():shutil.copyfile(p,obs)
 w,hg=Image.open(p).size;receipt=event('read_image',dict(file_path=path),f'<path>./{path}</path>\n<type>image</type>\n<content>\nimage/png image, {w}x{hg} px, {p.stat().st_size} bytes\n</content>',image=str(obs.relative_to(repo)))
 log=real(k)/(stage+'-vision.json')
 if log.exists():
  prev=rd(log)
  if prev['sha256']==h and prev['prompt']==prompt:return receipt,prev['result']
 req=dict(model='qwen3.5:35b-a3b-q4_K_M',messages=[dict(role='user',content=prompt,images=[base64.b64encode(p.read_bytes()).decode()])],think=False,stream=False,format='json',keep_alive='1h',options=dict(num_ctx=8192,num_predict=230,temperature=0.15))
 with lock:
  resp=requests.post('http://127.0.0.1:11434/api/chat',json=req,timeout=300);resp.raise_for_status()
 raw=resp.json();o=json.loads(raw['message']['content'])
 save(log,dict(model=req['model'],prompt=prompt,image=receipt['image'],sha256=h,response=raw,result=o))
 return receipt,o
