from common import *
from vision import observe
import time
def review(k):
 e=real(k);p=e/'07-edit-language.json'
 if not (e/'06-slide.json').exists():return
 h=sha(case(k)/'draft_preview.png')
 if p.exists() and rd(p)['sha256']==h:return
 if M[k]['mode']=='crop':
  goal='图框底边多收进了论文的图注或正文。请看实际插图的底边，只描述你能看到的边缘与多余内容，说明你会把裁框底边收回图内文字或图像的下缘，去掉下面多余部分。'
 else:
  z=next(z for z in rd(e/'06-slide.json') if z['name'].endswith('patch_commands'))
  upd=z['args']['updates'][0];target=next(x['props'] for x in rd(e/'06-slide.json')[0]['args']['commands'] if x['props'].get('name')==upd['name'])
  goal='请看作者行「'+target.get('text','署名')+'」和周围底色。修订只把这行作者的字色由 '+target['color']+' 改成 '+upd['props']['color']+' 以提高对比度。请用日常中文说明看到的具体问题和这项修改。只谈实际改动的作者字色。'
 prompt='这是需要修整的封面初稿。'+goal+'用一句短的自然中文第一人称表述，直接说观察和修改。只返回 JSON {"speech":"……"}。'
 _,o=observe(k,'draft_preview.png','edit-review',prompt)
 save(p,dict(speech=o['speech'],sha256=h))
if __name__=='__main__':
 keys=[k for k in M if k not in P and M[k]['mode']!='single']
 while True:
  ready=[k for k in keys if (real(k)/'06-slide.json').exists() and not (real(k)/'07-edit-language.json').exists()]
  parallel(review,ready,2)
  if all((real(k)/'07-edit-language.json').exists() for k in keys):break
  time.sleep(2)
