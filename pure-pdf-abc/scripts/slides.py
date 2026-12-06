from common import *
from vision import observe
from PIL import Image
import sys,copy
sys.path.insert(0,str(repo.parent/'pptsft'))
from officecli_ppt_mcp import server
def run(k,name,args,speech,loss):
 r=getattr(server,name)(**args,workspace_dir=str(case(k)));out=json.dumps(r,ensure_ascii=False).replace(str(case(k))+'/','./')
 if not r['ok']:raise RuntimeError(out[:450])
 return event('mcp__officecli_ppt__'+name,args,out,speech,loss)
def assemble(k,draft):
 cmds=template(k);assets=rd(real(k)/'logo-map.json') if (real(k)/'logo-map.json').exists() else {}
 adjusted=[];fig='assets/fig_draft.png' if draft and M[k]['mode']=='crop' else 'assets/fig_main.png'
 for x in cmds:
  p=x['props']
  if k=='208' and p.get('name')=='title':p['text']=p['text'].replace('M$^3$GPT','M³GPT')
  if x.get('type')=='picture':
   src=fig if 'figure' in p['src'] else assets[p['src']]
   if not src:continue
   if isinstance(src,dict):
    x.update(type='shape');p.pop('src');p.update(src);adjusted.append(x);continue
   p['src']=src;iw,ih=Image.open(case(k)/src).size
   xx,yy,w,h=[float(p[n][:-2]) for n in ('x','y','width','height')]
   f=min(w/iw,h/ih)
   for n,v in zip(('x','y','width','height'),(xx+(w-iw*f)/2,yy+(h-ih*f)/2,iw*f,ih*f)):p[n]=f'{v:.4f}pt'
  adjusted.append(x)
 creditpath=real(k)/'extra-credit.json'
 if creditpath.exists() and (credit:=rd(creditpath)):
  origp=next(y['props'] for y in template(k) if y['props'].get('src')==credit['slot'])
  photo=next(y['props'] for y in adjusted if y['props'].get('name')==origp['name'])
  # Reserve a small line in the same slot or directly below it.
  xx,yy,w,h=[float(origp[z][:-2]) for z in ('x','y','width','height')]
  left=max(8,min(960-max(156,w),xx+w/2-max(156,w)/2))
  ty=min(521,yy+h+2)
  if ty<yy+h+1:
   # Fit the image in the remaining slot above the affiliation.
   ox,oy,ow,oh=[float(photo[z][:-2]) for z in ('x','y','width','height')]
   scale=min(1,(ty-yy-5)/oh)
   for a,b in zip(('x','y','width','height'),(ox+ow*(1-scale)/2,yy,ow*scale,oh*scale)):photo[a]=f'{b:.4f}pt'
  adjusted.append(dict(command='add',parent='/slide[1]',type='shape',props=dict(name='institution_credit',x=f'{left:.3f}pt',y=f'{ty:.3f}pt',width=f'{max(156,w):.3f}pt',height='17pt',geometry='rect',font='Arial',size='10pt',color='#405468',text=credit['name'],align='center',valign='center',margin='0pt',fill='none',line='none',wrap='false')))
 return adjusted
def make(k):
 folder=real(k);mode=M[k]['mode'];draft=mode!='single'
 if (folder/'06-slide.json').exists():return
 cmds=assemble(k,draft);updates=[]
 if mode=='patch':
  target=next(x['props'] for x in cmds if x['props'].get('name','').startswith('author'))
  key='color';old=target[key];bg=cmds[1]['props'].get('background','#FFFFFF').lstrip('#')
  bg=bg if len(bg)==6 else 'FFFFFF';fc=old.lstrip('#');target[key]='#'+''.join(f'{round(.34*int(fc[j:j+2],16)+.66*int(bg[j:j+2],16)):02X}' for j in (0,2,4))
  updates=[dict(name=target['name'],props={key:old})]
 fields=[x['props'] for x in cmds if x['props'].get('name')=='title'];title=meta(k)['title'];lines=fields[0].get('text','').count('\n')+1 if fields else 1
 group=M[k]['group'];plans={'A':'我把英文题名放在画面中心区域，会议名和署名用较小字号分出层次。','B':'我把原文插图独立放入图区，让题名与作者在文字区保持共同的对齐线。','C1':'我把会议和机构信息留在标识区，题名与作者组成单独的文字层次。','C2':'我把论文插图与标识分别等比放入图框，题名和署名沿文字区排齐。'}
 e=[run(k,'render_slide',dict(output_path='cover.pptx',commands=cmds),plans[group],not draft)]
 if draft:
  shutil.copyfile(case(k)/'cover_preview.png',case(k)/'draft_preview.png')
  issue='检查作者署名相对题名与背景的字色对比。' if mode=='patch' else '重点检查插图的底边，注意是否留有图注文字或切到图的边缘。'
  prompt='请看这张实际封面。'+issue+'用第一人称中文点明看见的具体问题以及对应修改。仅返回 JSON {"speech":"一到两句"}。'
  img,o=observe(k,'cover_preview.png','draft',prompt);s=o['speech'];e.append(img)
  if mode=='patch':e.append(run(k,'patch_commands',dict(output_path='cover.pptx',updates=updates),s,True))
  else:
   from figures import recrop
   e.append(recrop(k,s));e.append(run(k,'render_slide',dict(output_path='cover.pptx',commands=assemble(k,False)),'',True))
 prompt='你正在交付这页可编辑封面。请查看实际画面，核对题名、署名以及图片边缘。若有严重遮挡、明显错图、图注残行、明显裁断、低对比无法阅读，返回 {"pass":false,"speech":"具体位置与问题"}。通过则返回 {"pass":true,"speech":"第一人称中文一至两句，说明画面上你实际核对的一两处细节"}。只输出 JSON。'
 im,o=observe(k,'cover_preview.png','final',prompt)
 if not o.get('pass'):raise ValueError('review '+str(o))
 e.extend([im,event('delivery',{},'',o['speech']+' [下载可编辑封面](cover.pptx)')]);events(k,'06-slide',e)
if __name__=='__main__':parallel(make,[k for k in M if k not in P and M[k]['group'] in sys.argv[1:]],5)
