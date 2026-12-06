from figures import *
def apply(k,line):
 vals=line.split(' ',5);_,l,t,r,b,s=vals;pp=next((case(k)/'pages').glob('p*.png'));n=int(pp.stem[1:]);path=f'pages/p{n}.png'
 ev=[bash(k,scan,'逐页扫描全部图注及页码')]
 cap=next(q for q in ev[0]['out'].splitlines() if q.startswith('p.'+str(n)+' '))
 ev.append(bash(k,f"""mkdir -p pages
pdftoppm -r 144 -png -singlefile -f {n} -l {n} paper.pdf pages/p{n}
python3 -c "from PIL import Image;print('{path}',Image.open('{path}').size)" """,f'根据图注定位第 {n} 页并渲染整页'))
 w,h=Image.open(pp).size
 box=[round(int(v)*scale/base) for v,scale,base in zip((l,t,r,b),(w,h,w,h),(400,518,400,518))]
 dg=sha(pp);obs=case(k)/'observations'/(dg+'.png');obs.parent.mkdir(exist_ok=True);shutil.copyfile(pp,obs)
 prompt='查看这张完整论文页面。用一句简洁中文说明目标图包含什么，确认裁剪应保留的边缘细节。图注是：'+cap[:145]+'。只返回 {"speech":"我……"}。'
 img,ans=observe(k,path,'crop-review',prompt);ev.append(img)
 save(real(k)/'box.json',dict(page=n,caption=cap,final=box,draft=box[:3]+[min(h,box[3]+round(16*h/518))],host_review=s))
 ev.append(crop(k,M[k]['mode']=='crop',s));events(k,'03-figure',ev)
if __name__=='__main__':
 lines={s.split()[0]:s for p in sorted((R/'scripts').glob('visual-boxes*.txt')) for s in p.read_text().splitlines()}
 parallel(lambda k:apply(k,lines[k]),lines,4)
