import math, json
def N(x): return 0.5*(1+math.erf(x/math.sqrt(2)))
rows=json.load(open('.tmp_opt/rows.json'))
F={'LH2705':10580.0,'LH2707':11645.0,'LH2709':12790.0}
T={'LH2705':174/365,'LH2707':231/365,'LH2709':293/365}
def prob(F,K,s,t,Kt):
    d2=(math.log(F/Kt)-0.5*s*s*t)/(s*math.sqrt(t)) if False else (math.log(F/Kt)-0.5*s*s*t)/(s*math.sqrt(t))
    return N(d2)
out=[]
for r in rows:
    if r['cp']!='C': continue
    m=r['m']; f=F[m]; t=T[m]; s=r['iv']/100
    p13=prob(f,r['K'],s,t,13000); p14=prob(f,r['K'],s,t,14000); p15=prob(f,r['K'],s,t,15000)
    r13=(13000-r['K'])/r['prem'] if 13000>r['K'] else 0
    r14=(14000-r['K'])/r['prem'] if 14000>r['K'] else 0
    r15=(15000-r['K'])/r['prem'] if 15000>r['K'] else 0
    liq=r['vol']+r['oi']/20
    out.append(dict(c=r['contract'],prem=r['prem'],cost=r['prem']*16,iv=r['iv'],delta=r['delta'],
        be=r['be'],p13=p13*100,p14=p14*100,p15=p15*100,r13=r13,r14=r14,r15=r15,
        p_profit=r['p_profit'],liq=liq,vol=r['vol'],oi=r['oi']))
out.sort(key=lambda x:-x['r14'])
print('%-18s %6s %8s %5s %5s %7s %6s %6s %6s %6s %6s %5s'%('合约','权利金','每手成本','IV','Δ','平衡点','P13','P14','R13','R14','R15','流动'))
for o in out:
    print('%-18s %6.1f %8.0f %5.1f %5.2f %7.0f %5.1f%% %5.1f%% %6.2f %6.2f %6.2f %5.0f'%(
        o['c'],o['prem'],o['cost'],o['iv'],o['delta'],o['be'],o['p13'],o['p14'],o['r13'],o['r14'],o['r15'],o['liq']))
json.dump(out,open('.tmp_opt/calls.json','w'))

print()
print('--- 各月平值 IV 与虚值端斜率 ---')
for m in ['LH2705','LH2707','LH2709']:
    cs=[r for r in rows if r['cp']=='C' and r['m']==m]
    cs.sort(key=lambda x:x['K'])
    print(m, ' '.join('%d:%.1f%%'%(c['K'],c['iv']) for c in cs))
print()
print('--- 10手成本(元) ---')
for o in out: print(o['c'], int(o['cost']*10))
