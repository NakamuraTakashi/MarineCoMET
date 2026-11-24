"""2x2 factorial: does each variable superpose linearly, or does it interact?

For every variable X we fit the annual sinusoid to the daily means over the
evaluation window (days 365-1094) and represent it as a phasor
    X(t) = mean + Re{ A e^{i(wt - phi)} }
Then, for the four factorial cells (ctrl / L_only / T_only / T21-29):

    mean interaction  I_mean = X_LT - X_L - X_T + X_ctrl
    phasor residual   I_amp  = |P_LT - (P_L + P_T)|      (P measured vs ctrl)

I ~ 0 means the two drivers act independently on that variable.
"""
import io, math, sys
from collections import defaultdict

OM = 2*math.pi/365.
SPIN, END = 365, 1095

def load(case, cols):
    f = io.open('cases/%s/output/run-crl01_his.csv' % case)
    hdr = [h.strip() for h in f.readline().split(',')]
    ix = {h: i for i, h in enumerate(hdr)}
    want = [(c, ix[c]) for c in cols if c in ix]
    acc = defaultdict(lambda: defaultdict(list))
    for ln in f:
        v = ln.split(',')
        try: t = float(v[ix['time']])
        except ValueError: continue
        if not (SPIN <= t < END): continue
        d = int(t)
        for c, i in want:
            try: acc[c][d].append(float(v[i]))
            except ValueError: pass
    # daily means
    return {c: (sorted(dd), [sum(dd[k])/len(dd[k]) for k in sorted(dd)])
            for c, dd in acc.items()}

def fit(days, vals):
    n = len(days)
    X = [[1., math.cos(OM*d), math.sin(OM*d)] for d in days]
    A = [[sum(X[k][p]*X[k][q] for k in range(n)) for q in range(3)] for p in range(3)]
    b = [sum(X[k][p]*vals[k] for k in range(n)) for p in range(3)]
    M = [A[p][:]+[b[p]] for p in range(3)]
    for c in range(3):
        pv = max(range(c,3), key=lambda r: abs(M[r][c])); M[c],M[pv] = M[pv],M[c]
        for r in range(3):
            if r != c:
                f = M[r][c]/M[c][c]
                for q in range(c,4): M[r][q] -= f*M[c][q]
    m, C, S = [M[p][3]/M[p][p] for p in range(3)]
    return m, C, S            # mean and the two phasor components

COLS = ['time','PFD','Pg','R','G','QCe','DICcoe','DICcal','pHcoe','pHcal',
        'd13C_DICcoe','d13C_DICcal','d13C_QCe','Si_DIC','E_ca','F_Cdec']
CASES = ['ctrl','L_only','T_only','T21-29']
data = {c: load(c, COLS) for c in CASES}

# skeletal d13C comes from the daily file (flux-weighted)
def load_arg(case):
    f = io.open('cases/%s/output/run-crl01_ave.csv' % case)
    hdr = [h.strip() for h in f.readline().split(',')]
    ix = {h: i for i, h in enumerate(hdr)}
    ds, vs = [], []
    for ln in f:
        v = ln.split(',')
        try: t = float(v[0]); a = float(v[ix['d13Carg']])
        except (ValueError, KeyError): continue
        if SPIN <= t < END: ds.append(t); vs.append(a)
    return ds, vs
for c in CASES:
    data[c]['d13C_arg'] = load_arg(c)

VARS = ['PFD','Pg','R','G','QCe','DICcoe','DICcal','pHcoe','pHcal','F_Cdec',
        'd13C_QCe','d13C_DICcoe','d13C_DICcal','d13C_arg']

print('%-13s | %9s %9s %9s | %8s %8s  %6s' %
      ('変数','振幅 L','振幅 T','振幅 LT','和(予測)','残差','残差%'))
print('-'*76)
for v in VARS:
    try:
        fits = {c: fit(*data[c][v]) for c in CASES}
    except Exception as e:
        print('%-13s | (skip: %s)' % (v, e)); continue
    m0, C0, S0 = fits['ctrl']
    P = {c: (fits[c][1]-C0, fits[c][2]-S0) for c in CASES}   # phasor vs ctrl
    amp = lambda p: 2*math.hypot(*p)                         # peak-to-peak
    pred = (P['L_only'][0]+P['T_only'][0], P['L_only'][1]+P['T_only'][1])
    resid = math.hypot(P['T21-29'][0]-pred[0], P['T21-29'][1]-pred[1])*2
    a_obs = amp(P['T21-29'])
    pct = 100*resid/a_obs if a_obs > 1e-12 else float('nan')
    print('%-13s | %9.4g %9.4g %9.4g | %8.4g %8.3g  %5.1f%%' %
          (v, amp(P['L_only']), amp(P['T_only']), a_obs, amp(pred), resid, pct))

print()
print('平均値の交互作用  I = X(LT) - X(L) - X(T) + X(ctrl)')
print('%-13s | %10s %10s | %8s' % ('変数','平均(LT)','I','I/振幅'))
print('-'*52)
for v in VARS:
    try: fits = {c: fit(*data[c][v]) for c in CASES}
    except Exception: continue
    mm = {c: fits[c][0] for c in CASES}
    I = mm['T21-29'] - mm['L_only'] - mm['T_only'] + mm['ctrl']
    m0,C0,S0 = fits['ctrl']
    a = 2*math.hypot(fits['T21-29'][1]-C0, fits['T21-29'][2]-S0)
    print('%-13s | %10.5g %10.3g | %7.2f%%' %
          (v, mm['T21-29'], I, 100*abs(I)/a if a > 1e-12 else float('nan')))
