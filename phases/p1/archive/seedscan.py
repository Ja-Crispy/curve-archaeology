"""Scan text files for 160-bit hex seeds (printed as 5 x 8 hex groups or 40 contiguous hex digits),
compare against (a) the frozen census seeds in data/candidates/*.jsonl and (b) pinned published seeds."""
import sys, re, json, glob, os
repo = '/home/user/curve-archaeology'
census = {}
for f in sorted(glob.glob(repo + '/data/candidates/*.jsonl')):
    run = os.path.basename(f)[:-6]
    with open(f) as fh:
        for line in fh:
            d = json.loads(line)
            s = d.get('seed') or d.get('seed_hex')
            if s is None:
                print('NO SEED FIELD; keys:', list(d)[:20]); sys.exit(1)
            s = s.lower().replace('0x', '')
            census[s] = (run, d.get('index'), d.get('published'), d.get('viable'), d.get('n_prime'))
print('census seeds:', len(census))
pub = {}
oss = json.load(open(repo + '/data/params/prime_curves_openssl.json'))
for name, c in oss['curves'].items():
    v = c.get('seed') if isinstance(c.get('seed'), str) else (c.get('seed') or {}).get('hex')
    if v: pub[v.lower().replace('0x', '')] = name
print('published seeds pinned:', len(pub))
pat = re.compile(r'(?<![0-9A-Fa-f])((?:[0-9A-F]{8}[ \n]+){4}[0-9A-F]{8}|[0-9A-Fa-f]{40})(?![0-9A-Fa-f])')
for path in sys.argv[1:]:
    txt = open(path, encoding='utf-8', errors='replace').read()
    found = []
    for m in pat.finditer(txt):
        s = re.sub(r'\s+', '', m.group(1)).lower()
        found.append((s, txt.count('\n', 0, m.start()) + 1))
    print(f'\n== {path}: {len(found)} 40-hex tokens')
    seen = set()
    for s, ln in found:
        if s in seen: continue
        seen.add(s)
        tag = []
        if s in census: tag.append('CENSUS ' + str(census[s]))
        if s in pub: tag.append('PUBLISHED ' + pub[s])
        if tag: print(f'  line {ln}: {s}  -> ' + '; '.join(tag))
    print('  distinct tokens:', len(seen), '| in census:', sum(1 for s in seen if s in census), '| published:', sum(1 for s in seen if s in pub))
