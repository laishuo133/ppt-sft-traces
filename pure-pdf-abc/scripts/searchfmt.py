from common import *
def clean(s):
 s=re.sub(r'\ue200[^\ue201]*\ue201|(?<!\w)cite(?=\s+(?:Crawled|Published|#)|\s+\[wordlim)', ' ', s,flags=re.I)
 s=re.sub(r'\b(?:Crawled|Published):\s*[^;\n—]{0,75}(?:;|$)', ' ', s, flags=re.I)
 s=re.sub(r'</?(?:visual_element|source|metadata|cite)\b[^>]*>', ' ', s,flags=re.I)
 s=re.sub(r'[\ue000-\uf8ff]|(?:cite|navlist)?(?:turn\d+(?:search|news|view|fetch|image)\d+)+|\[wordlim:[^\]]*\]|\bCrawled:[^;\n]*?(?:ago|today|yesterday)(?:;\s*)?|\bPublished:[^;\n]*?(?:ago|today|yesterday)(?:;\s*)?', ' ',s,flags=re.I)
 s=re.sub(r'(?i)(^| — )cite\b\s*',r'\1',s)
 s=re.sub(r'(?i)Published:\s*\d{1,2} [A-Za-z]+ \d{4}\s*(?:Publication History)?',' ',s)
 s=re.sub(r'(?i)\s*###\s*Cite(?: this as)?\b.*$','',s)
 return ' '.join(s.split()).strip(' -;')
def hits(raw):
 headers=list(re.finditer(r'(?m)^(.*?) \((https?://[^\s\n]+)\)\s*$',raw));out=[]
 for j,m in enumerate(headers):
  title=clean(m[1]).split('--------')[-1].strip('# -') or m[2].split('/')[2]
  snippet=clean(raw[m.end():headers[j+1].start() if j+1<len(headers) else len(raw)].split('--------')[0]).strip('# ')[:220]
  out.append((title.replace('[','(').replace(']',')'),m[2],snippet or title))
 return out
def form(q,h):return query(q[0],h)|{'args':{'queries':q}}
