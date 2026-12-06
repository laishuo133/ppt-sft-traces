from slides import *
from finish_marks import word
from crop_review import apply
credits={'151':('The University of Adelaide','当前品牌指南面向合并后的 Adelaide University，与论文署名 The University of Adelaide 不同。'),'153':('Meta AI','公开结果为 Meta 产品品牌入口或登录页，未核实论文署名 Meta AI 对应的图形文件。'),'180':('Université Gustave Eiffel','检索页提供的是 LCS 实验室标识，保留校名。'),'185':('DeepMind','论文发表于 2022 年，当时的署名为 DeepMind，官方页面现用 Google DeepMind 标识。')}
def archive(k):
 e=real(k);d=e/'prior-visual-review';d.mkdir(exist_ok=True)
 for f in ['06-slide.json','final-vision.json','draft-vision.json','edit-review-vision.json','07-edit-language.json']:
  if (e/f).exists():shutil.move(e/f,d/f)
def amend(k):
 e=real(k)
 if k in credits:
  name,reason=credits[k];a=rd(e/'logo-map.json');slot=list(a)[-1];a[slot]=word(name);save(e/'logo-map.json',a)
  notes=rd(e/'degradation.json');notes.append([slot,name,reason]);save(e/'degradation.json',notes)
 elif k=='285':
  path=R/'scripts/visual-boxes-2.txt';line=next(s for s in path.read_text().splitlines() if s.startswith('285 '))
  line=line.replace('74 257 325','74 260 325');path.write_text('\n'.join(line if s.startswith('285 ') else s for s in path.read_text().splitlines())+'\n');apply(k,line)
  if (e/'host-crop-review.json').exists():
   item=rd(e/'host-crop-review.json');item['detail_review']='reports/check-detail-000.jpg';item['final_box']=rd(e/'box.json')['final'];save(e/'host-crop-review.json',item)
 archive(k);make(k)
 if M[k]['mode']!='single':
  from edits import review
  review(k)
if __name__=='__main__':parallel(amend,[*credits,'285'],3)
