"""Offline supervision edits to the historical search arguments. Keep observed outputs intact."""
from pathlib import Path
import json,re,random
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent
NAMES={'www.ubc.ca':'University of British Columbia','www.etsmtl.ca':'École de technologie supérieure Montréal',
'www.ucf.edu':'University of Central Florida','www.caltech.edu':'California Institute of Technology','www.gist.ac.kr':'Gwangju Institute of Science and Technology',
'www.csiro.au':'Commonwealth Scientific and Industrial Research Organisation','www.isct.ac.jp':'Institute of Science Tokyo',
'www.llnl.gov':'Lawrence Livermore National Laboratory','www.brown.edu':'Brown University'}
def rewritelink(q):
    url=re.search(r'https?://[^\s]+',q)[0];host=urlsplit(url).hostname
    if host in NAMES:return NAMES[host]+' official logo brand guidelines'
    if host=='www.cs.cmu.edu':return 'Carnegie Mellon University School of Computer Science official homepage wordmark'
    if host=='neurips.cc':return 'NeurIPS official media kit conference logo'
    v={'iclr.cc':'ICLR','icml.cc':'ICML','cvpr.thecvf.com':'CVPR'}[host]
    return v+' '+re.search(r'20\d\d',url)[0]+' official conference logo '+('poster guidelines' if v=='CVPR' else 'branding')
def iterate(rows):
    for i,r in enumerate(rows):
        first=True
        for j,m in enumerate(r['messages']):
            for call in m.get('tool_calls',[]):
                f=call['function']
                if f['name']!='web_search':continue
                for n,q in enumerate(json.loads(f['arguments'])['queries']):yield (i,j,n),first,q
                first=False
def stats(rows):
    qs=[q for _,_,q in iterate(rows)]
    return dict(queries=len(qs),url=sum(bool(re.search(r'https?://',q,re.I)) for q in qs),site=sum('site:' in q.lower() for q in qs),site_percent=100*sum('site:' in q.lower() for q in qs)/len(qs))
def clean():
    rows=[json.loads(l) for l in (REPO/'dataset/train-pure-pdf.jsonl').read_text().splitlines()]
    assert len(rows)==265
    before=stats(rows);rng=random.Random(42);old=list(iterate(rows))
    first=[key for key,f,q in old if key[0]>=30 and f and 'site:' in q]
    later=[key for key,f,q in old if key[0]>=30 and not f and 'site:' in q]
    selected=set(rng.sample(first,len(first)//2)+rng.sample(later,len(later)//2));edits=[]
    previous={}
    for key,f,q in old:
        i,j,n=key;v=q
        if re.search(r'https?://',q):v=rewritelink(q)
        if key in selected:
            v=' '.join(re.sub(r'(?i)\bsite:\S+','',v).split())
            if f and 'official' not in v.lower():v+=' official paper'
        if previous.get(i)==v:
            org=v.split(' official logo')[0]
            v=f'{org} visual identity official wordmark media kit'
        previous[i]=v
        if v!=q:
            a=rows[i]['messages'][j]['tool_calls'][0]['function'];args=json.loads(a['arguments']);args['queries'][n]=v
            a['arguments']=json.dumps(args,ensure_ascii=False,separators=(',',':'))
            edits.append(dict(row=i+1,turn=j,index=n,original=q,revised=v))
    assert stats(rows)['url']==0
    return rows,dict(mode='Offline edits to historical query arguments; original tool responses retained byte-for-byte.',before=before,after=stats(rows),edits=edits)
if __name__=='__main__':
    rows,audit=clean()
    out=ROOT/'reports/query-edits.json';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(audit,ensure_ascii=False,indent=2))
    print(audit['before'],audit['after'])

