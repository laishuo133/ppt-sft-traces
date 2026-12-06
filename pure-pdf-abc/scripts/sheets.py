from common import *
from PIL import Image,ImageDraw
def bg(k,x):
 cmds=template(k);xx,yy=[float(x['props'][z][:-2]) for z in ('x','y')]
 col=cmds[1]['props'].get('background','#ffffff')
 for b in cmds:
  if b==x:break
  p=b['props']
  if b.get('type')=='shape' and re.fullmatch('#[a-fA-F0-9]{6}',p.get('fill','')):
   l,t,w,h=[float(p[z][:-2]) for z in ('x','y','width','height')]
   if l<=xx+1<l+w and t<=yy+1<t+h:col=p['fill']
 return col
def sheet(kind,items,w,h,ncol,nrow):
 for idx in range(0,len(items),ncol*nrow):
  subset=items[idx:idx+ncol*nrow];im=Image.new('RGB',(ncol*w,((len(subset)+ncol-1)//ncol)*(h+21)),'#ddd');d=ImageDraw.Draw(im)
  for j,(label,path,col) in enumerate(subset):
   x=(j%ncol)*w;y=(j//ncol)*(h+21)
   if path.exists():
    pic=Image.open(path).convert('RGBA');pic.thumbnail((w-4,h-2));d.rectangle([x,y,x+w-1,y+h-1],fill=col);im.paste(pic,(x+(w-pic.width)//2,y+(h-pic.height)//2),pic)
   d.text((x+3,y+h+2),label,fill='black')
  im.save(R/'reports'/f'{kind}-{idx:03}.jpg',quality=90)
if __name__=='__main__':
 items=[]
 for k in M:
  p=real(k)/'logo-map.json'
  if not p.exists():continue
  assets=rd(p)
  for x in template(k):
   src=x['props'].get('src','');v=assets.get(src)
   if isinstance(v,str):items.append((k+' '+v.split('/')[-1],case(k)/v,bg(k,x)))
 sheet('marks',items,165,80,6,8)
