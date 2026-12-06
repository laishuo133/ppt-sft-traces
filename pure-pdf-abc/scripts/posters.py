from papers import *
def poster(k):
 m=meta(k);host=m['venue'].lower()+'.cc';y=m['year'];u=f'https://{host}/virtual/{y}/events/poster';ls=catalog(u);v,t=next((v,t) for v,t in ls.items() if norm(t)==norm(m['title']))
 ev=query(m['title']+' '+m['venue'],[(t,v,f'{m["venue"]} {y} poster')]);h,r=soup(v);tt=' '.join(h.stripped_strings);i=tt.casefold().find(t.casefold());assert i>=0
 (real(k)/'paper.html').write_bytes(r.content);save(real(k)/'paper-search.json',dict(catalog=u,query=t,hit=[v,t]))
 events(k,'02-paper',[ev,event('web_fetch',dict(url=v),f'Fetched {v} (HTTP 200)\n\n'+tt[max(0,i-80):i+1900])])
if __name__=='__main__':parallel(poster,[k for k in M if k not in P and not (real(k)/'02-paper.json').exists()],6)
