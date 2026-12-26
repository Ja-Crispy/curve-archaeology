#!/usr/bin/env python3
"""Parse the example curves of the ANSI X9.62 working draft of 1997-11-17 (archive.org item
`x962-11-17-97`, sha256 0c231d5176fcf0b2...) from its pypdf text layer, write
phases/p1/archive/x962-1997-11-17_curves.json, and compare the prime-field curves with the
pinned 1998-09-20 values in data/params/x962_examples.json and the frozen census seeds.

Usage (the text layer is produced from the untrusted download with
  python3 -I phases/p1/archive/pdftext.py <download>/x962-11-17-97.pdf > <scratch>/x962_1997.txt
and this script is run with python3 -I as well):
  python3 -I phases/p1/archive/parse_1997_draft.py <scratch>/x962_1997.txt [--write]
"""
import sys, re, json, glob, os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
HEX5 = r'((?:[0-9A-F]{8}[ \n]+){4}[0-9A-F]{8})'

def pages(txt):
    parts = re.split(r'\n===== PAGE (\d+) =====\n', '\n' + txt)
    out = {}
    for i in range(1, len(parts), 2):
        out[int(parts[i])] = parts[i + 1]
    return out

def hexjoin(s):
    return '0x' + re.sub(r'@@PAGE \d+@@|[\s,.]', '', s).lower()

def parse_prime_examples(txt):
    """H.5: returns list of dicts for the seven prime-field examples."""
    pg = pages(txt)
    joined = ''.join(f'\n@@PAGE {n}@@\n' + t for n, t in sorted(pg.items()))
    # drop running headers / page numbers that interrupt multi-line values
    joined = re.sub(r'\n© 1997 America Bankers Association[^\n]*\n-\s+\d+\s+-\n', '\n', joined)
    h5 = joined[joined.index('H.5. Sample Elliptic Curves over the Field Fp'):joined.index('Appendix I Small Example')]
    curves = []
    # split by field setup
    for sec, nbits in [('H.5.1', 192), ('H.5.2', 239), ('H.5.3', 256)]:
        start = h5.index(sec + '.')
        nxt = [h5.index(s + '.') for s in ('H.5.2', 'H.5.3') if s > sec and (s + '.') in h5]
        block = h5[start:min(nxt) if nxt else len(h5)]
        pm = re.search(r'p = ([\d\n ]+?)\n2\.', block)
        p = int(re.sub(r'\s', '', pm.group(1)))
        for ex in re.finditer(r'Example (\d)\.\n(.*?)(?=Example \d\.\n|$)', block, re.S):
            body = ex.group(2)
            before = re.findall(r'@@PAGE (\d+)@@', h5[:start + ex.start()])
            inside = re.findall(r'@@PAGE (\d+)@@', body)
            page_first = int(before[-1]) if before else None
            page_last = int(inside[-1]) if inside else page_first
            def field(label):
                m = re.search(label + r'\s*=\s*((?:[0-9A-F]{4,8}[ \n,]*)+)', body)
                return hexjoin(m.group(1)) if m else None
            g = None
            m = re.search(r'Generating\s+point P\s+\(with point compression\)\s*(?:@@PAGE \d+@@\s*)?((?:[0-9A-F]{2,8}[ \n]*)+?)\s*(?:@@PAGE \d+@@\s*)?Order of P', body)
            if m:
                g = {'compressed': hexjoin(m.group(1))}
            else:
                mx = re.search(r'\nx = ((?:[0-9A-F]{8}[ \n]*)+?)\s*(?:@@PAGE \d+@@\s*)?y =', body)
                my = re.search(r'\ny = ((?:[0-9A-F]{8}[ \n]*)+?)\s*(?:@@PAGE \d+@@\s*)?Order', body)
                g = {'x': hexjoin(mx.group(1)), 'y': hexjoin(my.group(1))}
            n_m = re.search(r'Order of P\s*(?:@@PAGE \d+@@\s*)?n =\s*((?:[0-9A-F]{2,8}[ \n]*)+?)\s*(?:@@PAGE \d+@@\s*)?h', body)
            h_m = re.search(r'\nh =\s*([0-9A-F]+)', body)
            curves.append({
                'section': f'{sec} example {ex.group(1)}', 'bits': nbits,
                'pdf_page_first': page_first, 'pdf_page_last': page_last,
                'p': hex(p), 'seed': field('seed'), 'r': field('r'), 'a': field('a'), 'b': field('b'),
                'G': g, 'n': hexjoin(n_m.group(1)) if n_m else None, 'h': int(h_m.group(1), 16) if h_m else None,
            })
    return curves

def parse_binary_seeds(txt):
    """H.4: (section, m, example, seed-or-None) in document order."""
    out = []
    cur = None
    body = txt[txt.index('H.4. Sample Elliptic Curves  over the Field F2m'):txt.index('H.5. Sample Elliptic Curves over the Field Fp')]
    for line in body.splitlines():
        m = re.match(r'H\.4\.(\d+)\.\s+.*m = (\d+)', line)
        if m:
            cur = (f'H.4.{m.group(1)}', int(m.group(2)))
            continue
        if cur and line.startswith('seed = '):
            v = line[len('seed = '):].strip()
            out.append({'section': cur[0], 'm': cur[1], 'seed': None if v == 'NO' else hexjoin(v)})
    return out

def main():
    txt = open(sys.argv[1], encoding='utf-8', errors='replace').read()
    prime = parse_prime_examples(txt)
    binary = parse_binary_seeds(txt)
    pinned = json.load(open(os.path.join(REPO, 'data/params/x962_examples.json')))['x962-1998-draft']
    names = {192: ['prime192v1', 'prime192v2', 'prime192v3'], 239: ['prime239v1', 'prime239v2', 'prime239v3'], 256: ['prime256v1']}
    report = []
    ok = True
    for c in prime:
        idx = int(c['section'][-1]) - 1
        name = names[c['bits']][idx]
        ref = pinned[name]
        cmp = {}
        for k in ('p', 'seed', 'r', 'a', 'b', 'n'):
            rv = ref[k]['hex'] if isinstance(ref.get(k), dict) else ref.get(k)
            cmp[k] = (int(c[k], 16) == int(rv, 16)) if (c[k] and rv) else None
        c['matches_1998_pinned'] = name
        c['agree'] = cmp
        if not all(v for v in cmp.values() if v is not None):
            ok = False
        report.append((name, cmp))
    # census
    census = {}
    for f in sorted(glob.glob(os.path.join(REPO, 'data/candidates/*.jsonl'))):
        run = os.path.basename(f)[:-6]
        for line in open(f):
            d = json.loads(line)
            census[d['seed'].lower().replace('0x', '')] = (run, d['index'], d.get('published'))
    hits = {}
    for c in prime:
        s = c['seed'][2:]
        hits[c['section']] = census.get(s)
    for b in binary:
        if b['seed'] and b['seed'][2:] in census:
            hits[b['section'] + ' m=' + str(b['m'])] = census[b['seed'][2:]]
    out = {
        'document': 'ANSI X9.62 working draft, cover date 1997-11-17 (archive.org item x962-11-17-97)',
        'sha256_pdf': '0c231d5176fcf0b239b44732213d281b518a0e16cc6f13f7bd4039ec99807b6e',
        'prime_field_examples_H5': prime,
        'binary_field_examples_H4_seeds': binary,
        'census_hits': hits,
        'all_prime_examples_equal_1998_pinned': ok,
    }
    for name, cmp in report:
        print(name, cmp)
    print('binary examples:', len(binary), 'seeded:', sum(1 for b in binary if b['seed']))
    print('census hits:', hits)
    print('ALL PRIME EXAMPLES EQUAL 1998 PINNED:', ok)
    if '--write' in sys.argv:
        with open(os.path.join(REPO, 'phases/p1/archive/x962-1997-11-17_curves.json'), 'w') as fh:
            json.dump(out, fh, indent=1)
        print('written')

if __name__ == '__main__':
    main()
