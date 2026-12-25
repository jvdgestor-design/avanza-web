from monta import T,P,N,L
def B(id_,a,t): return f'<a href="https://www.boe.es/buscar/act.php?id={id_}#{a}">{t}</a>'
def D(id_,t): return f'<a href="https://www.boe.es/buscar/doc.php?id={id_}">{t}</a>'
IRPF='BOE-A-2006-20764'; RIRPF='BOE-A-2007-6820'; VAL='BOE-A-1998-8202'; EMP='BOE-A-2013-10074'; RGA='BOE-A-1996-4447'; CENSO='BOE-A-2007-15984'; LGT='BOE-A-2003-23186'; COT='BOE-A-2026-7296'; LGSS='BOE-A-2015-11724'; RDL46='BOE-A-2026-26373'; RD240='BOE-A-2007-4184'
UE='https://eur-lex.europa.eu/eli/reg/2004/883/oj'
SUELDO=[(40000,9600,7567),(60000,14400,14528),(80000,19200,23341),(100000,24000,33016),(150000,36000,57740)]
AUTO=[(1500,1301,1071),(2000,1711,1414),(3000,2505,2098),(4000,3264,2746),(5000,3973,3330)]
def eur(l):
    def f(n):
        s=f'{n:,}'
        return '€'+s if l=='en' else s.replace(',', '.' if l in('es','de') else ' ')+' €'
    return f
def tabla(l,cls,cap,h,rows):
    f=eur(l); return T(cls,cap,h,[[f(x) for x in r] for r in rows])
