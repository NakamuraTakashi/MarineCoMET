"""Seasonal harmonic of Pg, R and P/R in the light-frozen runs.

If the sign flip of the temperature component is driven by the Sharpe-
Schoolfield deactivation boundaries (T_L_pht = 15.0 degC, T_H_pht = 33.13),
then P/R should swing one way when the band touches the cold boundary and the
other way when it touches the warm one, and barely at all in between.
"""
import io, math
from collections import defaultdict
OM=2*math.pi/365.; SPIN,END=365,1095
def daily(case, cols):
    f=io.open('cases/%s/output/run-crl01_his.csv'%case)
    hdr=[h.strip() for h in f.readline().split(',')]; ix={h:i for i,h in enumerate(hdr)}
    acc=defaultdict(lambda: defaultdict(list))
    for ln in f:
        v=ln.split(',')
        try: t=float(v[ix['time']])
        except ValueError: continue
        if not (SPIN<=t<END): continue
        for c in cols:
            try: acc[c][int(t)].append(float(v[ix[c]]))
            except (ValueError,KeyError): pass
    return {c:{k:sum(x)/len(x) for k,x in dd.items()} for c,dd in acc.items()}
def fit(days,vals):
    n=len(days)
    X=[[1.,math.cos(OM*d),math.sin(OM*d)] for d in days]
    A=[[sum(X[k][p]*X[k][q] for k in range(n)) for q in range(3)] for p in range(3)]
    b=[sum(X[k][p]*vals[k] for k in range(n)) for p in range(3)]
    M=[A[p][:]+[b[p]] for p in range(3)]
    for c in range(3):
        pv=max(range(c,3),key=lambda r:abs(M[r][c])); M[c],M[pv]=M[pv],M[c]
        for r in range(3):
            if r!=c:
                f=M[r][c]/M[c][c]
                for q in range(c,4): M[r][q]-=f*M[c][q]
    m,C,S=[M[p][3]/M[p][p] for p in range(3)]
    return m, 2*math.hypot(C,S), (math.atan2(S,C)/OM)%365
BANDS=[('Lfix_T15-23','15-23'),('Lfix_T17-25','17-25'),('Lfix_T19-27','19-27'),
       ('Lfix_T21-29','21-29'),('Lfix_T23-31','23-31'),('Lfix_T25-33','25-33')]
print('%-8s | %-22s | %-22s | %-22s' % ('水温帯','Pg 年周','R 年周','P/R 年周'))
print('%-8s | %7s %7s %6s | %7s %7s %6s | %7s %7s %6s' %
      ('','平均','振幅','極大日','平均','振幅','極大日','平均','振幅','極大日'))
print('-'*82)
for case,band in BANDS:
    D=daily(case,['Pg','R'])
    ks=sorted(set(D['Pg'])&set(D['R']))
    pg=fit(ks,[D['Pg'][k] for k in ks])
    r =fit(ks,[D['R'][k]  for k in ks])
    pr=fit(ks,[D['Pg'][k]/D['R'][k] for k in ks])
    print('%-8s | %7.4f %7.4f %6.1f | %7.4f %7.4f %6.1f | %7.4f %7.4f %6.1f' %
          (band,pg[0],pg[1],pg[2],r[0],r[1],r[2],pr[0],pr[1],pr[2]))
