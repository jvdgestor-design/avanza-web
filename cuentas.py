# IRPF 2027 y cuotas, desde las escalas leídas hoy en el BOE. Base máxima de 2027: 5.101,20 × 1,047 (RDL 46/2026, 3.1 y 2.1; LGSS 19.3 y DT 38.ª); tipos de 2027 (LGSS DT 42.ª y 43.ª).
def esc(b,t): return sum((min(b,(t[i+1][0] if i+1<len(t) else 1e18))-d)*r/100 for i,(d,r) in enumerate(t) if b>d)
E=[(0,9.5),(12450,12),(20200,15),(35200,18.5),(60000,22.5),(300000,24.5)]
V=[(0,8.7),(12000,11.6),(22000,14.5),(32000,16.9),(42000,19.3),(52000,21.8),(62000,24.3),(72000,26),(100000,27.25),(150000,28.25),(200000,29.25)]
TOPE=5340.96*12
def irpf(b): return esc(b,E)-esc(5550,E)+esc(b,V)-esc(6105,V)
def cot(s,mei=.17,sol=(.23,.25,.29),tope=TOPE):
    x=max(0,s-tope); return min(s,tope)*(4.70+1.55+.10+mei)/100+(min(x,.1*tope)*sol[0]+max(0,min(x,.5*tope)-.1*tope)*sol[1]+max(0,x-.5*tope)*sol[2])/100
def ordi(s,**k): return irpf(s-cot(s,**k)-2000)
if __name__=='__main__':
    for s in (40000,60000,80000,100000,150000): print(s,round(.24*s),round(ordi(s),2),'| con tipos 2026:',round(ordi(s,mei=.15,sol=(.19,.21,.24)),2),'| tope +4 %:',round(ordi(s,tope=TOPE*1.04)))
    print('igualdad',next(s for s in range(40000,90000,10) if ordi(s)>.24*s),' 60/40:',round(.6*round(ordi(60000))),round(.4*round(ordi(60000))))
