import sys, pypdf
r = pypdf.PdfReader(sys.argv[1])
print("PAGES", len(r.pages), file=sys.stderr)
print("META", dict(r.metadata or {}), file=sys.stderr)
for i, p in enumerate(r.pages):
    print(f"\n===== PAGE {i+1} =====")
    try: print(p.extract_text())
    except Exception as e: print("ERR", e)
