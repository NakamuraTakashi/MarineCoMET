#!/usr/bin/env python3
"""Colour-blind safety check for a categorical / ordinal palette.

    python3 bin/validate_palette.py "#2a78d6,#eb6834,#1baf7a" [--surface "#fcfcfb"]
                                    [--pairs adjacent|all]

Reports, for every pair on the chosen pairlist, the OKLab distance (x100) under
normal vision and under the three dichromacies, plus each colour's WCAG contrast
against the chart surface.

Gates (from the dataviz skill):
    CVD dE >= 8      target; 6-8 is a floor that is legal ONLY with a secondary
                     encoding (line style, marker, direct label)
    normal dE >= 15  hard floor - full-colour readers must tell the pair apart
    contrast >= 3:1  below this the "relief rule" applies: ship visible direct
                     labels or a table view alongside the figure

This is a Python port of the skill's validate_palette.js, written because no JS
runtime is installed here.  Dichromacy simulation follows Vienot, Brettel &
Mollon (1999); OKLab follows Ottosson (2020).
"""
import argparse
import math
import sys

# ----------------------------------------------------------------- colour maths

def hex_to_lin(h):
    h = h.strip().lstrip('#')
    v = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v]


def lin_to_oklab(rgb):
    r, g, b = rgb
    l = 0.4122214708*r + 0.5363325363*g + 0.0514459929*b
    m = 0.2119034982*r + 0.6806995451*g + 0.1073969566*b
    s = 0.0883024619*r + 0.2817188376*g + 0.6299787005*b
    l_, m_, s_ = (math.copysign(abs(x) ** (1/3), x) for x in (l, m, s))
    return (0.2104542553*l_ + 0.7936177850*m_ - 0.0040720468*s_,
            1.9779984951*l_ - 2.4285922050*m_ + 0.4505937099*s_,
            0.0259040371*l_ + 0.7827717662*m_ - 0.8086757660*s_)


# Hunt-Pointer-Estevez LMS, as used by Vienot et al. (1999)
_RGB2LMS = ((17.8824,   43.5161,  4.11935),
            (3.45565,   27.1554,  3.86714),
            (0.0299566, 0.184309, 1.46709))
_LMS2RGB = (( 0.0809444479, -0.130504409,  0.116721066),
            (-0.0102485335,  0.0540193266, -0.113614708),
            (-0.000365296938, -0.00412161469, 0.693511405))


def _mul(M, v):
    return [sum(M[i][j]*v[j] for j in range(3)) for i in range(3)]


def simulate(rgb, kind):
    """Dichromacy simulation on linear RGB."""
    if kind == 'normal':
        return rgb
    L, M, S = _mul(_RGB2LMS, rgb)
    if kind == 'protan':
        L = 2.02344*M - 2.52581*S
    elif kind == 'deutan':
        M = 0.494207*L + 1.24827*S
    elif kind == 'tritan':
        S = -0.395913*L + 0.801109*M
    out = _mul(_LMS2RGB, [L, M, S])
    return [min(1.0, max(0.0, c)) for c in out]


def dE(c1, c2, kind):
    a = lin_to_oklab(simulate(c1, kind))
    b = lin_to_oklab(simulate(c2, kind))
    return 100.0 * math.dist(a, b)


def luminance(rgb):
    return 0.2126*rgb[0] + 0.7152*rgb[1] + 0.0722*rgb[2]


def contrast(c1, c2):
    a, b = luminance(c1) + 0.05, luminance(c2) + 0.05
    return max(a, b) / min(a, b)


# ----------------------------------------------------------------------- report

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('palette', help='comma-separated hex colours, in slot order')
    ap.add_argument('--surface', default='#fcfcfb', help='chart surface colour')
    ap.add_argument('--pairs', default='adjacent', choices=['adjacent', 'all'],
                    help='adjacent (lines/bars/stacks) or all (scatter, small multiples)')
    ap.add_argument('--labels', help='comma-separated names, one per colour')
    a = ap.parse_args()

    hexes = [h.strip() for h in a.palette.split(',')]
    cols = [hex_to_lin(h) for h in hexes]
    names = a.labels.split(',') if a.labels else ['slot %d' % (i+1) for i in range(len(cols))]
    surf = hex_to_lin(a.surface)
    n = len(cols)

    pairs = ([(i, i+1) for i in range(n-1)] if a.pairs == 'adjacent'
             else [(i, j) for i in range(n) for j in range(i+1, n)])

    print('surface %s   pairlist=%s   %d colours' % (a.surface, a.pairs, n))
    print()
    print('%-26s %8s %8s %8s %8s' % ('pair', 'normal', 'protan', 'deutan', 'tritan'))
    print('-' * 62)
    worst_cvd, worst_norm, fails = 1e9, 1e9, []
    for i, j in pairs:
        d = {k: dE(cols[i], cols[j], k) for k in
             ('normal', 'protan', 'deutan', 'tritan')}
        cvd = min(d['protan'], d['deutan'], d['tritan'])
        worst_cvd = min(worst_cvd, cvd)
        worst_norm = min(worst_norm, d['normal'])
        flag = ''
        if d['normal'] < 15:
            flag = '  <-- FAIL normal<15'; fails.append((names[i], names[j], 'normal'))
        elif cvd < 6:
            flag = '  <-- FAIL cvd<6'; fails.append((names[i], names[j], 'cvd'))
        elif cvd < 8:
            flag = '  <-- WARN cvd 6-8 (needs secondary encoding)'
        print('%-26s %8.1f %8.1f %8.1f %8.1f%s' %
              ('%s / %s' % (names[i], names[j]), d['normal'],
               d['protan'], d['deutan'], d['tritan'], flag))

    print()
    print('%-26s %10s' % ('colour', 'contrast'))
    print('-' * 38)
    relief = []
    for h, c, nm in zip(hexes, cols, names):
        r = contrast(c, surf)
        note = ''
        if r < 3.0:
            note = '  <-- relief rule: direct labels or table view'
            relief.append(nm)
        print('%-26s %9.2f%s' % ('%s (%s)' % (nm, h), r, note))

    print()
    print('worst pair: normal dE %.1f (floor 15) | CVD dE %.1f (target 8)'
          % (worst_norm, worst_cvd))
    if fails:
        print('RESULT: FAIL -', ', '.join('%s/%s (%s)' % f for f in fails))
    elif worst_cvd < 8:
        print('RESULT: PASS with secondary encoding required (CVD in 6-8 band)')
    else:
        print('RESULT: PASS')
    if relief:
        print('relief rule applies to: %s' % ', '.join(relief))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
