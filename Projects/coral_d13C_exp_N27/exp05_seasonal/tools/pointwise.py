"""Pointwise superposition test on the daily skeletal d13C:

        L_only(t) + T_only(t) - ctrl(t)  ?=  T21-29(t)

The harmonic analysis said superposition holds at w but fails at 2w, so the
pointwise identity should FAIL, with a residual dominated by the semi-annual
component.  This checks that directly, day by day.
"""
import io, math
OM = 2*math.pi/365.
SPIN, END = 365, 1095

def arg(case):
    f = io.open('cases/%s/output/run-crl01_ave.csv' % case)
    hdr = [h.strip() for h in f.readline().split(',')]
    ix = {h: i for i, h in enumerate(hdr)}
    out = {}
    for ln in f:
        v = ln.split(',')
        try: t = float(v[0]); a = float(v[ix['d13Carg']])
        except ValueError: continue
        if SPIN <= t < END: out[int(round(t))] = a
    return out

A = {c: arg(c) for c in ['ctrl', 'L_only', 'T_only', 'T21-29']}
days = sorted(set.intersection(*(set(A[c]) for c in A)))
print('比較日数: %d  (day %d - %d)' % (len(days), days[0], days[-1]))

pred = [A['L_only'][d] + A['T_only'][d] - A['ctrl'][d] for d in days]
obs  = [A['T21-29'][d] for d in days]
res  = [o - p for o, p in zip(obs, pred)]
n = len(res)

mean_r = sum(res)/n
rms = math.sqrt(sum(r*r for r in res)/n)
print()
print('残差 = T21-29 - (L_only + T_only - ctrl)')
print('  平均      %+.4f permil' % mean_r)
print('  RMS       %.4f' % rms)
print('  最大 |残差| %.4f  (day %d)' % (max(abs(r) for r in res),
      days[max(range(n), key=lambda i: abs(res[i]))]))
print('  範囲      %+.4f .. %+.4f' % (min(res), max(res)))
print()
print('比較のため T21-29 の年周振幅(peak-to-peak) = 0.480 permil')
print('  RMS残差 / 年周振幅 = %.1f %%' % (100*rms/0.480))
print('  最大残差 / 年周振幅 = %.1f %%' % (100*max(abs(r) for r in res)/0.480))

# harmonic content of the residual
print()
print('残差の調和成分（peak-to-peak, permil）')
def harm(k):
    c = 2.0/n*sum(r*math.cos(k*OM*d) for r, d in zip(res, days))
    s = 2.0/n*sum(r*math.sin(k*OM*d) for r, d in zip(res, days))
    return 2*math.hypot(c, s), (math.atan2(s, c)/(k*OM)) % (365./k)
print('  平均(0ω)  %+.4f' % mean_r)
for k in (1, 2, 3, 4):
    a, ph = harm(k)
    print('  %dω        %.4f   (極大日 %.1f)' % (k, a, ph))

# how much of the residual variance does each harmonic explain
var = sum((r-mean_r)**2 for r in res)/n
print()
print('残差の分散に占める割合')
tot = 0.0
for k in (1, 2, 3, 4):
    a, _ = harm(k)
    v = (a/2)**2/2
    tot += v
    print('  %dω  %5.1f %%' % (k, 100*v/var))
print('  残り %5.1f %%' % (100*(var-tot)/var))

print()
print('日ごとの例（30日おき）')
print('%6s %9s %9s %9s %9s | %9s %9s' %
      ('day','ctrl','L_only','T_only','予測','T21-29','残差'))
for d in days[::30]:
    p = A['L_only'][d] + A['T_only'][d] - A['ctrl'][d]
    print('%6d %9.3f %9.3f %9.3f %9.3f | %9.3f %+9.4f' %
          (d, A['ctrl'][d], A['L_only'][d], A['T_only'][d], p, A['T21-29'][d],
           A['T21-29'][d]-p))
