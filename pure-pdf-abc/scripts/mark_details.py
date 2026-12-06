from slides import *
from edits import review
def correct(k):
 e=real(k);mm=rd(e/'logo-map.json');ev=rd(e/'08-logo-provenance.json')
 slot=next(s for s,v in mm.items() if v==('assets/mark1.png' if k=='139' else 'assets/mark0.png'))
 if k=='138':
  src=mm[slot];im,o=observe(k,src,'mark-detail','请查看这张图片，指出白色校名和校徽在横幅中的位置，以及应该怎样去除空白。只返回 {"speech":"一句简短中文第一人称"}。');ev.append(im)
  cmd="""python3 - <<'PY'
from PIL import Image
im=Image.open('assets/mark0.png')
im.crop((0,0,343,178)).save('assets/brand-detail.png')
print('assets/brand-detail.png',343,178)
PY"""
  text=o['speech']
 else:
  n='1' if k=='139' else '0';cmd=f'cp assets/mark{n}.download assets/brand-detail.svg\nsips -s format png assets/brand-detail.svg --out assets/brand-detail.png >/dev/null\n'
  if k=='117':
   cmd+="""python3 - <<'PY'
from PIL import Image
im=Image.open('assets/brand-detail.png').convert('RGBA')
pixels=im.load()
for x in range(160,im.width):
    for y in range(im.height):
        r,g,b,a=pixels[x,y]
        if min(r,g,b)>220:pixels[x,y]=(1,31,91,a)
im.save('assets/brand-detail.png')
PY
"""
  cmd+='python3 -c "from PIL import Image; im=Image.open(\'assets/brand-detail.png\'); im.verify(); print(im.size)"'
  text=''
 ev.append(bash(k,cmd,'核对标识细节并保存最终 PNG',text));mm[slot]='assets/brand-detail.png';save(e/'logo-map.json',mm);events(k,'08-logo-provenance',ev)
 backup=e/'prior-logo-details';backup.mkdir(exist_ok=True)
 for f in ['06-slide.json','final-vision.json','draft-vision.json','edit-review-vision.json','07-edit-language.json']:
  if (e/f).exists():shutil.move(e/f,backup/f)
 make(k)
 if M[k]['mode']!='single':review(k)
if __name__=='__main__':parallel(correct,['117','138','139'],3)
