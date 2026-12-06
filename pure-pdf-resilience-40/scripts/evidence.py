"""Check raw public results, local model receipts and protected input files."""
from dataflow import *
from html import unescape

def check_public(k):
    e=real(k)
    assert norm(paper_title(k)) in norm(read(e/'header.json')['out'])
    for p in sorted(e.glob('*-query*.json')):
        if p.name.startswith('probe-') or p.name.endswith('-crossref.json'):continue
        z=read(p)
        assert z['name']=='web_search'
        rawxml=p.with_suffix('.xml')
        if rawxml.exists():
            rss=ET.fromstring(rawxml.read_bytes());q=z['args']['queries'][0]
            assert rss.findtext('./channel/title')=='Bing: '+q
            hits=[(it.findtext('title',''),it.findtext('link',''),it.findtext('description','')[:250]) for it in rss.findall('.//item')[:5]]
        else:
            cr=read(p.with_name(p.stem+'-crossref.json'))
            hits=[(v['title'][0],v['URL'],v.get('publisher','')) for v in cr['message']['items'] if v.get('title')]
        assert (sources(hits) if hits else PREFIX+'No relevant results found.')==z['out'],(k,p.name)
    if k in LOGOS:
        s,f=read(e/'paper-verified.json');z=read(e/'catalog.json')
        assert z['url'] in s['out'] and f['args']['url']==z['url']
        html=BeautifulSoup((e/'official.html').read_bytes(),'html.parser')
        assert norm(meta(k)['title']) in norm(html.get_text(' ',strip=True)+' '.join(m.get('content','') for m in html.select('meta')))
    else:
        assert sum(1 for p in e.glob('paper-query-*.json') if not p.name.endswith('-crossref.json'))==1+(PAPERS.index(k)>=10)
def protected():
    result={}
    for name in ['dataset/train.jsonl','dataset/train-pure-pdf.jsonl']:
        source=subprocess.check_output(['git','show','337a254f:'+name],cwd=REPO)
        initial=hashlib.sha256(source).hexdigest();current=sha(REPO/name)
        assert initial==current,name
        result[name]=current
    return result

