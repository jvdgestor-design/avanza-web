# Monta las cinco fichas 444 sobre las de main. Uso: python3 monta.py <copia>
import re,sys,json,html,subprocess,importlib
W=sys.argv[1]; FECHA='2027-01-04'
def git(ref): return subprocess.check_output(['git','-C',W,'show',ref]).decode('utf-8')
MOD=git('origin/claude/443:autonomo-registration-service-spain.html')
STYLE=re.search(r'<style>.*?</style>\n',MOD,re.S)[0]
def T(cls,cap,heads,rows):
    h=''.join(f'<th scope="col">{x}</th>' for x in heads)
    b='\n'.join('          <tr>'+''.join(f'<td>{c}</td>' for c in r)+'</tr>' for r in rows)
    return f'''    <div class="tablewrap" role="region" aria-label="{cap}" tabindex="0">
      <table class="{cls}">
        <caption class="skip">{cap}</caption>
        <thead><tr>{h}</tr></thead>
        <tbody>
{b}
        </tbody>
      </table>
    </div>'''
def P(*x): return '\n'.join(f'    <p>{i}</p>' for i in x)
def N(x): return f'    <p class="tnote">{x}</p>'
def L(tag,xs): return f'    <{tag}>\n'+'\n'.join(f'      <li>{i}</li>' for i in xs)+f'\n    </{tag}>'
def plano(x): return html.unescape(re.sub(r'\s+',' ',re.sub(r'<[^>]+>','',x))).strip()
def nb(s):
    f=lambda t: re.sub(r'(?<=\d) (?=\d{3}(?!\d))','&nbsp;',re.sub(r'(?<=\d) (?=[€%])','&nbsp;',t))
    return ''.join(x if x.startswith('<') else f(x) for x in re.split(r'(<[^>]+>)',s))
def uno(s,pat,rep,n=1):
    s,k=re.subn(pat,lambda m:rep,s,flags=re.S); assert k==n,(pat[:60],k); return s
def main():
    for l in ('en','es','de','fr','ru'):
        m=importlib.import_module('t_'+l); F=m.FICHERO
        s=git('origin/main:'+F); crlf='\r\n' in s; s=s.replace('\r\n','\n')
        t0=re.search(r'<title>(.*?)</title>',s)[1]; d0=re.search(r'name="description" content="(.*?)"',s)[1]
        s=s.replace(html.unescape(t0),m.TITULO).replace(html.unescape(d0),m.DESC).replace(t0,m.TITULO).replace(d0,m.DESC)
        s=uno(s,r'"dateModified": "[\d-]+"',f'"dateModified": "{FECHA}"')
        s=s.replace('</head>','</head>'); s=uno(s,r'(?=<script type="application/ld\+json">\{"@context": "https://schema.org", "@type": "WebPage")',STYLE)
        faq={"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":plano(q),"acceptedAnswer":{"@type":"Answer","text":plano(a)}} for q,a in m.FAQ]}
        s=uno(s,r'<script type="application/ld\+json">\{"@context": "https://schema.org", "@type": "FAQPage".*?</script>','<script type="application/ld+json">'+json.dumps(faq,ensure_ascii=False)+'</script>')
        nav=re.search(r'(<nav class="topnav" id="topnav" aria-label="[^"]*">).*?</nav>',s,re.S)
        s=s.replace(nav[0],nav[1]+''.join(f'<a href="#{i}">{t}</a>' for i,t in m.NAV)+'</nav>')
        h1=re.search(r'<h1>.*?</h1>',s)[0]; logo=re.search(r'    <div class="hero__logo">.*?</div>\n      <p>.*?</p>\n    </div>',s,re.S)[0]
        eye=re.search(r'<p class="eyebrow">.*?</p>',s)[0]
        o=[f'''<main id="contenido" class="fiscal">
<section class="hero">
  <div class="wrap hero__grid">
    <div>
      {eye}
      {h1}
      <div class="ctas">{m.CTA1}</div>
      <p class="lead">{m.LEAD}</p>
'''+'\n'.join(f'      <p>{x}</p>' for x in m.HERO)+f'''
    </div>
{logo}
  </div>
</section>''']
        for k,(i,h,c) in enumerate(m.SEC):
            o.append(f'''<section class="band{' band--surface' if k%2 else ''}" id="{i}">
  <div class="wrap--narrow prose">
    <hr class="rule">
    <h2>{h}</h2>
{c}
  </div>
</section>''')
        k=len(m.SEC)
        det='\n'.join(f'      <details><summary>{q}</summary><p>{a}</p></details>' for q,a in m.FAQ)
        o.append(f'''<section class="band{' band--surface' if k%2 else ''}" id="{m.IDFAQ}">
  <div class="wrap--narrow">
    <hr class="rule">
    <h2>{m.HFAQ}</h2>
    <div class="faq">
{det}
    </div>
  </div>
</section>
<section class="cta-final" id="{m.IDCTA}">
  <div class="wrap">
    <h2>{m.HCTA}</h2>
    <p class="lead">{m.PCTA}</p>
    <div class="ctas">{m.CTA2}</div>
  </div>
</section>
</main>''')
        s=uno(s,r'<main id="contenido">.*?</main>',nb('\n'.join(o)))
        open(f'{W}/{F}','w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
        txt=plano(re.search(r'<main.*?</main>',s,re.S)[0]); print(F,len(txt.split()),'palabras · título',len(m.TITULO),'· desc',len(m.DESC))
if __name__=='__main__': main()
