from finish_marks import *
def fix(k):
 e=real(k);ev=[];a=rd(e/'logo-map.json');notes=rd(e/'degradation.json')
 for z in rd(e/'05-marks.json'):
  if 'MDV_Logo.svg' in z['args'].get('command',''):
   m=meta(k);home='https://icml.cc/Conferences/'+str(m['year'])
   links=scoped(k,ev,home,'ICML conference logo',lambda u,t:u.endswith('/static/core/img/ICML-logo.svg'));src='assets/icml.download';dst='assets/icml.png'
   ev.append(bash(k,'curl -fsSL '+shlex.quote(links[0][1])+' -o '+src+'\n'+convert.replace('INPUT',repr(src)).replace('OUTPUT',repr(dst)),'取得 ICML 正式标识并验证尺寸'))
   for key in a:
    if a[key]=='assets/conference.png':a[key]=dst
 for j,(src,val) in enumerate(a.copy().items()):
  if (k=='151' and j==0) or (k=='161' and j in [0,1]) or (k=='176' and j==0):
   name=org[k][j][0];a[src]=word(name);notes.append([src,name,'初选文件为品牌应用示例或导航箭头，改为机构文字'])
 if k in ('137','150','162','161','176'):
  j=0 if k in ('137','150','161','176','162') else 1;key=list(a)[j]
  if k in ('137','150','162'):
   host='130.sjtu.edu.cn';home='https://'+host+'/en/service'
   links=scoped(k,ev,home,'上海交通大学 官方校标 PNG',lambda u,t:u.endswith('.rar') and 'Logo' in t)
   u=links[0][1];ev.append(bash(k,'curl -fsSL --retry 2 --max-time 65 '+shlex.quote(u)+" -o assets/school.rar\ntar -xOf assets/school.rar '上海交通大学校标PNG文件/校标-标志英文横版.png' > assets/school.png\npython3 -c \"from PIL import Image; im=Image.open('assets/school.png'); im.verify(); print(im.size)\"",'从交大官方校标包解出英文组合标识'));a[key]='assets/school.png'
  elif k=='161':
   # Use the same official CMU brand page verified for the first author group.
   d=rd(real('148')/'04-logos.json');b=next(z for z in d if z['name']=='bash')
   url=re.search(r'https?://\S+',b['args']['command'])[0];home=next(z['args']['url'] for z in d if z['name']=='web_fetch' and url in z['out'])
   ls=scoped(k,ev,home,'Carnegie Mellon official university mark',lambda u,t:u==url)
   src='assets/cmu.download';dst='assets/cmu.png';ev.append(bash(k,'curl -fsSL '+shlex.quote(url)+' -o '+src+'\n'+convert.replace('INPUT',repr(src)).replace('OUTPUT',repr(dst)),'验证卡内基梅隆大学官方标识'));a[key]=dst
  elif k=='176':a[key]=venue(k,ev);save(e/'extra-credit.json',dict(slot=key,name='Stanford University'))
 if k in ('137','150','162') and a[list(a)[0]]=='assets/school.png' and (e/'extra-credit.json').exists():save(e/'extra-credit.json',{})
 save(e/'logo-map.json',a);save(e/'degradation.json',notes);events(k,'05b-brand',ev)
if __name__=='__main__':parallel(fix,[k for k in M if k not in P and M[k]['group'].startswith('C')],7)
