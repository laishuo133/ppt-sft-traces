from common import *
from vision import observe
import pymupdf as fitz
from PIL import Image
import numpy as np
scan="""python3 - <<'PY'
import fitz,re
doc=fitz.open('paper.pdf')
print('Pages:',len(doc))
for n,page in enumerate(doc,1):
    for block in page.get_text('blocks'):
        lines=block[4].splitlines()
        for j,line in enumerate(lines):
            if re.match(r'^\\s*(?:Figure|Fig\\.)\\s*[A-Z]?\\d+[a-z]?[.:\\s]', line, re.I):
                print(f'p.{n}', ' '.join(lines[j:])[:330])
PY"""
def crop(k,draft,s):
 z=rd(real(k)/'box.json');n=z['page'];box=z['draft'] if draft else z['final'];src='fig_draft' if draft else 'fig_main'
 cmd=f"""mkdir -p assets
python3 - <<'PY'
from PIL import Image
im=Image.open('pages/p{n}.png')
figure=im.crop({tuple(box)})
figure.save('assets/{src}.png')
print('assets/{src}.png', *figure.size)
PY"""
 return bash(k,cmd,'裁出主图并核对像素尺寸',s,not draft)
def recrop(k,s):return crop(k,False,s)
def make(k):
 if (real(k)/'03-figure.json').exists():return
 ev=[bash(k,scan,'扫描整篇论文并列出 Figure / Fig. 图注与页码')]
 caps=re.findall(r'^p\.(\d+) ((?:Figure|Fig\.)\s*\d+[.:][^\n]*)',ev[0]['out'],re.M|re.I)
 if not caps:raise ValueError('no caption')
 n,cap=next(((n,cap) for n,cap in caps if re.match(r'(Figure|Fig\.)\s*1[.:]',cap,re.I)),caps[0]);n=int(n)
 path=f'pages/p{n}.png'
 ev.append(bash(k,f"""mkdir -p pages
pdftoppm -r 144 -png -singlefile -f {n} -l {n} paper.pdf pages/p{n}
python3 -c "from PIL import Image; print('{path}', Image.open('{path}').size)" """,f'渲染图注所在的第 {n} 页'))
 p=case(k)/path;im=Image.open(p).convert('L');w,h=im.size
 with fitz.open(case(k)/'paper.pdf') as doc:
  pg=doc[n-1];blocks=pg.get_text('blocks');b=next((b for b in blocks if cap[:8].lower() in b[4].lower()),None)
  if not b:raise ValueError('caption coords')
  b=[int(x*2) for x in b[:4]]
 x,y,r,_=b
 # Caption anchors and horizontal whitespace give the vision model a candidate.
 if x>w*.46:left=w//2
 else:left=max(0,x-10)
 right=min(w-4,max(r+12,int(w*.91) if x>w*.46 else int(w*.48) if r<w*.56 else r+12))
 a=np.asarray(im)[:,left:right]<215
 rows=np.where(a.any(axis=1))[0];rows=rows[rows<y-2]
 if len(rows)==0:raise ValueError('no ink above caption')
 bot=rows[-1];gaps=np.where((np.diff(rows)>12)&(rows[1:]<bot-72))[0];top=int(rows[gaps[-1]+1]) if len(gaps) else max(0,int(bot)-350)
 hint=[left,max(0,top-5),right,min(y-1,int(bot)+6)]
 prompt=f'这是 {w}×{h} 像素的完整论文第 {n} 页。目标是图注「{cap[:130]}」对应的主图。依据图注与空白带估算的像素框为 {hint}，请看整页校正它，包含所有子图、轴标签与图例，排除正文、图注及页眉。输出 JSON，box 为原图像素 [左,上,右,下]，speech 为一句中文第一人称，说明从哪些可见元素判断裁边。'
 obs,o=observe(k,path,'page',prompt);ev.append(obs);coords=o.get('box',o.get('box_2d',o.get('bbox')));coords=list(map(float,re.findall(r'-?\d+(?:\.\d+)?',str(coords))))
 if len(coords)!=4:raise ValueError('invalid model box '+str(o)[:150])
 box=[round(v*(scale/1000 if 'box_2d' in o else 1)) for v,scale in zip(coords,(w,h,w,h))];l,t,r,bottom=box
 if not (0<=l<r<=w and 0<=t<bottom<=h and (r-l)>60 and bottom-t>35):raise ValueError('invalid visual box '+str(box))
 # Exclude caption ink at the matched caption when it lies below the figure.
 if t<y and y-1-t>35:bottom=min(bottom,y-1)
 final=[l,t,r,bottom];draft=[l,t,r,min(h,max(bottom+10,y+18))] if bottom<y+10 else [l,t,r,max(t+20,bottom-18)]
 save(real(k)/'box.json',dict(page=n,caption=cap,final=final,draft=draft))
 ev.append(crop(k,M[k]['mode']=='crop',o['speech']));events(k,'03-figure',ev)
if __name__=='__main__':parallel(make,[k for k in M if k not in P and M[k]['group'] in ('B','C2')],4)
