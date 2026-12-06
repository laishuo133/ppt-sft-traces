from provenance import *
from slides import make
from edits import review
from finish_marks import word
def fix(k):
 e=real(k);a=rd(e/'logo-map.json');target=next(s for s,f in a.items() if isinstance(f,str))
 q=rd(e/'cmu-cs-search.json');hh=hits(q['raw']);t,u,s=next(x for x in hh if x[1]=='https://www.cs.cmu.edu/');ev=[form(q['queries'],[(t,u,s)])]
 h,r=soup(u);img=next(v for v in links(h,r) if 'scs-2026-skinny-cmu.svg' in v);ev.append(event('web_fetch',dict(url=u),f'Fetched {u} (HTTP {r.status_code})\n\n{h.title.get_text(strip=True)}\n- [CMU wordmark]({img})'))
 (e/'logo-sources/cmu-school.html').write_bytes(r.content)
 cmd="curl -fsSL "+shlex.quote(img)+" -o assets/cmu-official.svg"+"""
python3 - <<'PY'
import xml.etree.ElementTree as ET
doc=ET.parse('assets/cmu-official.svg')
root=doc.getroot()
red=next(el for el in root if el.tag.endswith('rect') and el.get('class')=='cls-3')
root.set('viewBox','0 0 '+red.get('width')+' '+red.get('height'))
root.set('width','588')
root.set('height','334')
ET.register_namespace('', 'http://www.w3.org/2000/svg')
doc.write('assets/cmu-monogram.svg',encoding='utf-8')
PY
sips -s format png assets/cmu-monogram.svg --out assets/cmu-monogram.png >/dev/null
python3 -c "from PIL import Image; im=Image.open('assets/cmu-monogram.png'); im.verify(); print('assets/cmu-monogram.png', *im.size)"
"""
 ev.append(bash(k,cmd,'从学院官网组合标识取出红色 CMU 字标并核实尺寸'))
 a[target]='assets/cmu-monogram.png'
 if k=='161':
  a[list(a)[-1]]=word('Meta AI Research');q=rd(e/'institution-review-search.json');hs=hits(q['raw']);ev.append(form(q['queries'],hs[:4]))
  note=rd(e/'degradation.json');note.append([list(a)[-1],'Meta AI Research','检索结果是产品品牌或登录页，保留论文首页的机构署名。']);save(e/'degradation.json',note)
 if (e/'05c-institutions.json').exists():ev+=rd(e/'05c-institutions.json')
 events(k,'08-logo-provenance',ev);save(e/'logo-map.json',a)
 backup=e/'previous-cmu-mark';backup.mkdir(exist_ok=True)
 for f in ['06-slide.json','final-vision.json','draft-vision.json','edit-review-vision.json','07-edit-language.json']:
  if (e/f).exists():shutil.move(e/f,backup/f)
 make(k)
 if M[k]['mode']!='single':review(k)
if __name__=='__main__':parallel(fix,['148','153','161'],3)
