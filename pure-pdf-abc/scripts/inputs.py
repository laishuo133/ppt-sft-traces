from common import *
def get(k):
 e=real(k);c=case(k);e.mkdir(parents=True,exist_ok=True);c.mkdir(parents=True,exist_ok=True);p=c/'paper.pdf';m=meta(k)
 if (e/'input.json').exists():return
 loc=list((repo.parent/'192篇会议论文原版PDF').glob(k+' *.pdf')) if int(k)<=192 else []
 if loc:shutil.copyfile(loc[0],p)
 else:subprocess.run(['curl','-fsSL','--retry','2','--connect-timeout','12','--max-time','180',m['pdf_url'],'-o',str(p)],check=True,capture_output=True)
 assert sha(p)==m['pdf_sha256'], 'pdf hash mismatch'
 save(e/'input.json',dict(origin=loc[0].name if loc else m['pdf_url'],sha256=sha(p),initial=['paper.pdf']))
 events(k,'01-header',[bash(k,'pdftotext -f 1 -l 1 -layout paper.pdf -','读取完整首页题名、署名、机构与页脚')])
if __name__=='__main__':
 save(R/'reports/manifest.json',M);parallel(get,[k for k in M if k not in P],8)
