"""Superposition at the annual (w) AND semi-annual (2w) harmonic.

A bilinear light x temperature interaction between two annual-period forcings
produces cos*cos = 1/2 cos(2wt - ...) + const : it lands on the MEAN and the
SEMI-ANNUAL harmonic, and contributes nothing at the annual harmonic.  So
linear superposition at w is guaranteed by trigonometry however strong the
interaction is.  The test that can actually see the interaction is at 2w.
"""
import io, math
from collections import defaultdict
OM = 2*math.pi/365.
SPIN, END = 365, 1095
CASES = ['ctrl','L_only','T_only','T21-29']

def daily(case, cols):
    f = io.open('cases/%s/output/run-crl01_his.csv' % case)
    hdr=[h.strip() for h in f.readline().split(',')]; ix={h:i for i,h in enumerate(hdr)}
    want=[(c,ix[c]) for c in cols if c in ix]
    acc=defaultdict(lambda: defaultdict(list))
    for ln in f:
        v=ln.split(',')
        try: t=float(v[ix['time']])
        except ValueError: continue
        if not (SPIN<=t<END): continue
        for c,i in want:
            try: acc[c][int(t)].append(float(v[i]))
            except ValueError: pass
    out={}
    for c,dd in acc.items():
        ks=sorted(dd); out[c]=(ks,[sum(dd[k])/len(dd[k]) for k in ks])
    return out

def arg(case):
    f=io.open('cases/%s/output/run-crl01_ave.csv' % case)
    hdr=[h.strip() for h in f.readline().split(',')]; ix={h:i for i,h in enumerate(hdr)}
    ds,vs=[],[]
    for ln in f:
        v=ln.split(',')
        try: t=float(v[0]); a=float(v[ix['d13Carg']])
        except ValueError: continue
        if SPIN<=t<END: ds.append(t); vs.append(a)
    return ds,vs

def fit5(days, vals):
    """mean + annual (cos,sin) + semi-annual (cos,sin)  -- 5 parameters."""
    B=[lambda d:1., lambda d:math.cos(OM*d), lambda d:math.sin(OM*d),
       lambda d:math.cos(2*OM*d), lambda d:math.sin(2*OM*d)]
    n,p=len(days),5
    A=[[sum(B[i](d)*B[j](d) for d in days) for j in range(p)] for i in range(p)]
    b=[sum(B[i](d)*v for d,v in zip(days,vals)) for i in range(p)]
    M=[A[i][:]+[b[i]] for i in range(p)]
    for c in range(p):
        pv=max(range(c,p),key=lambda r:abs(M[r][c])); M[c],M[pv]=M[pv],M[c]
        for r in range(p):
            if r!=c:
                f=M[r][c]/M[c][c]
                for q in range(c,p+1): M[r][q]-=f*M[c][q]
    return [M[i][p]/M[i][i] for i in range(p)]

COLS=['time','Pg','R','G','QCe','DICcoe','DICcal','pHcoe','d13C_DICcal','d13C_QCe']
D={c: daily(c,COLS) for c in CASES}
for c in CASES: D[c]['d13C_arg']=arg(c)
VARS=['Pg','R','G','QCe','DICcoe','DICcal','pHcoe','d13C_QCe','d13C_DICcal','d13C_arg']

print('%-13s | %-26s | %-26s' % ('','年周成分 (ω)','半年周成分 (2ω)'))
print('%-13s | %8s %8s %7s | %8s %8s %7s' %
      ('変数','振幅LT','和(予測)','残差%','振幅LT','和(予測)','残差%'))
print('-'*74)
for v in VARS:
    F={c: fit5(*D[c][v]) for c in CASES}
    r={}
    for h,(i,j) in (('w',(1,2)), ('2w',(3,4))):
        P={c:(F[c][i]-F['ctrl'][i], F[c][j]-F['ctrl'][j]) for c in CASES}
        pred=(P['L_only'][0]+P['T_only'][0], P['L_only'][1]+P['T_only'][1])
        obs=P['T21-29']
        A=lambda p:2*math.hypot(*p)
        res=2*math.hypot(obs[0]-pred[0], obs[1]-pred[1])
        r[h]=(A(obs), A(pred), 100*res/A(obs) if A(obs)>1e-14 else float('nan'))
    print('%-13s | %8.4g %8.4g %6.1f%% | %8.4g %8.4g %6.1f%%' %
          (v, r['w'][0], r['w'][1], r['w'][2], r['2w'][0], r['2w'][1], r['2w'][2]))
