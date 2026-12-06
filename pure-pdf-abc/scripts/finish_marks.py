from logos import *
from sheets import bg
from PIL import ImageStat
import zipfile
bad={'038:1','041:1','051:1','054:1','056:1','058:1','071:1','089:1','095:1','096:1','099:0','106:1','110:1','113:0','121:1','122:1','135:0','142:0','158:1','164:1','168:0','174:0','137:0','150:0','162:0'}
def scoped(k,ev,u,phrase,predicate):
 h,r=soup(u);label=h.title.get_text(' ',strip=True) if h.title else phrase
 links=[]
 for a in h.select('a[href],img[src],link[href]'):
  v=urljoin(r.url,a.get('src') or a.get('href'));title=' '.join([a.get('alt',''),a.get_text(' ',strip=True),' '.join(a.get('rel',[]))]).strip()
  if predicate(v,title):links.append((title or v.rsplit('/',1)[-1],v))
 if not links:raise ValueError('no matching official resource '+u)
 ev.append(query(phrase,[(label,u,links[0][0])]))
 h2,r2=soup(u);assert all(v in r2.text or urlsplit(v).path in r2.text for _,v in links)
 ev.append(event('web_fetch',dict(url=u),f'Fetched {u} (HTTP {r2.status_code})\n\n'+label+'\n'+'\n'.join(f'- [{t}]({v})' for t,v in links)))
 return links
def venue(k,ev):
 m=meta(k);v=m['venue'].upper();host=vhost[v];y=str(m['year']);root='https://'+host
 zipped=v=='CVPR'
 if zipped:
  u=root+f'/Conferences/{y}/PosterPrintingInformation'
  links=scoped(k,ev,u,v+' '+y+' poster logo',lambda u,t:'logo' in u.lower() and '.zip' in u.lower())
 elif v=='NEURIPS':
  links=scoped(k,ev,root+'/public/MediaKit',v+' official PNG logo',lambda u,t:u.endswith('/NeurIPS_logo.png'))
 else:
  links=scoped(k,ev,root+f'/Conferences/{y}',v+' official logo',lambda u,t:('logo' in u.lower() and u.lower().endswith('.svg') and v.lower() in u.lower() and ('navbar' not in u if v!='ICCV' else True)))
 url=links[0][1];src='assets/conference.download';dst='assets/conference.png'
 cmd="mkdir -p assets\ncurl -fsSL --retry 1 --connect-timeout 10 --max-time 65 "+shlex.quote(url)+' -o '+src+'\n'
 if zipped:
  cmd+="""python3 - <<'PY'
import zipfile
from PIL import Image
from io import BytesIO
with zipfile.ZipFile('assets/conference.download') as z:
    names=[n for n in z.namelist() if '__MACOSX' not in n and n.lower().endswith(('.png','.jpg','.jpeg'))]
    names.sort(key=lambda n:('white' in n.lower(),'color' not in n.lower(),not n.lower().endswith('.png'),len(n)))
    im=Image.open(BytesIO(z.read(names[0]))).convert('RGBA')
    im.thumbnail((1400,700));im.save('assets/conference.png');print(names[0], *im.size)
PY"""
 else:cmd+=convert.replace('INPUT',repr(src)).replace('OUTPUT',repr(dst))
 ev.append(bash(k,cmd,'下载并核验会议官方标识'));return dst
def word(name):return dict(text=name,font='Arial',size='12pt',bold='true',align='center',valign='center',wrap='true',margin='0pt',fill='none',line='none',color='#273D50')
def finish(k):
 e=real(k)
 if (e/'05-marks.json').exists():return
 origmap=e/'initial-logo-map.json'
 if not origmap.exists():save(origmap,rd(e/'logo-map.json'))
 assets=rd(origmap);notes=rd(e/'logo-notes.json');ev=[];brand=iter(org.get(k,[]));used=set();pics=[x for x in template(k) if 'logo' in x['props'].get('src','')]
 for j,x in enumerate(pics):
  p=x['props'];src=p['src'];val=assets[src];ven='venue' in src;name,host=(meta(k)['venue'],'') if ven else next(brand,('',''))
  if ven:assets[src]=venue(k,ev);continue
  if not name or name in used:assets[src]=None;continue
  used.add(name)
  if f'{k}:{j}' in bad or not isinstance(val,str):
   got=False
   if name and val is not None:
    try:
     home='https://www.'+host+'/';ls=scoped(k,ev,home,'site:'+host+' '+name+' official site icon',lambda u,t:('apple-touch' in (u+t).lower() or 'icon' in t.lower()) and u.lower().split('?')[0].endswith(('.png','.svg')))
     ls.sort(key=lambda x:('apple' not in str(x).lower(),'192' not in str(x)))
     u=ls[0][1];dest=f'assets/institution{j}.png';dl=f'assets/institution{j}.download'
     b=bash(k,'mkdir -p assets\ncurl -fsSL --connect-timeout 8 --max-time 18 '+shlex.quote(u)+' -o '+dl+'\n'+convert.replace('INPUT',repr(dl)).replace('OUTPUT',repr(dest)),'下载机构官网图标并验证尺寸')
     if min(Image.open(case(k)/dest).size)>=64:ev.append(b);assets[src]=dest;got=True
    except Exception as exc:notes.append([src,name,str(exc)[:190]])
   if not got:
    assets[src]=word(name) if name and not any(name.lower() in y['props'].get('text','').lower() for y in template(k)) else None
    notes.append([src,name,'品牌页候选未通过图像或身份核对，保留文字署名'])
  elif isinstance(val,str):
   # Recover light marks on light panels, retaining the original alpha contour.
   col=bg(k,x);im=Image.open(case(k)/val).convert('RGBA')
   import numpy as np
   arr=np.asarray(im);ink=arr[:,:,3]>120
   if ink.any() and (arr[:,:,:3][ink].min(axis=1)>208).mean()>.14 and np.mean([int(col[z:z+2],16) for z in (1,3,5)])>160 and (arr[:,:,3]<20).mean()>.08:
    dest=f'assets/contrast{j}.png'
    cmd=f"""python3 - <<'PY'
from PIL import Image
im=Image.open('{val}').convert('RGBA')
im.putdata([(46,62,77,a) if min(r,g,b)>208 else (r,g,b,a) for r,g,b,a in im.getdata()])
im.save('{dest}');print('{dest}',*im.size)
PY"""
    ev.append(bash(k,cmd,'提高浅色区域中标识文字的对比度'));assets[src]=dest
 if not any(isinstance(v,str) for v in assets.values()):
  # Use the verified meeting mark as the visual and retain institutional credit.
  first=next(iter(assets));other=assets[first];assets[first]=venue(k,ev)
  if isinstance(other,dict):save(e/'extra-credit.json',dict(slot=first,name=other['text']))
  notes.append([first,'','缺少可用机构图像，改用所属会议的官方标识并保留机构文字'])
 save(e/'logo-map.json',assets);save(e/'degradation.json',notes);events(k,'05-marks',ev)
if __name__=='__main__':parallel(finish,[k for k in M if k not in P and M[k]['group'].startswith('C') and (real(k)/'04-logos.json').exists()],8)
