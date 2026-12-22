"""Compare supplied HOPDIAG-NG contribution exports (zip) with the repository fixtures.
usage: python3 -I p51_verify_exports.py FIXTURES_DIR EXPORT.zip [EXPORT.zip ...]
Reads zips in memory; extracts nothing; runs nothing from them."""
import hashlib, json, os, sys, zipfile

def h(b): return hashlib.sha256(b).hexdigest()

def fixture_files(root):
    out = {}
    for d, _, fs in os.walk(root):
        for n in fs:
            p = os.path.join(d, n)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = h(open(p, "rb").read())
    return out

def main():
    fx = sys.argv[1]
    for zp in sys.argv[2:]:
        z = zipfile.ZipFile(zp)
        names = [i for i in z.infolist() if not i.is_dir()]
        top = names[0].filename.split("/")[0]
        stamp = top.split("-contribution")[0]
        fdir = [d for d in os.listdir(fx) if d.endswith(stamp)]
        print(f"== {os.path.basename(zp)}  sha256 {h(open(zp,'rb').read())}")
        print(f"entries {len(names)}  unpacked {sum(i.file_size for i in names)}  fixture {fdir}")
        if len(fdir) != 1:
            print("no matching fixture"); continue
        ff = fixture_files(os.path.join(fx, fdir[0]))
        zf = {}
        for i in names:
            rel = i.filename.split("/", 1)[1]
            parts = rel.split("/")
            if parts[0] == "sessions" and len(parts) > 2:
                rel = "/".join(parts[2:])
            zf[rel] = h(z.read(i))
        sums = {}
        for line in z.read(top + "/SHA256SUMS.txt").decode().splitlines():
            if line.strip():
                d, p = line.split(None, 1)
                sums[p.strip().lstrip("*")] = d
        bad = [p for p, d in sums.items() if not any(k.endswith(p.split("/")[-1]) for k in zf)]
        same = sorted(k for k in zf if ff.get(k) == zf[k])
        differ = sorted(k for k in zf if k in ff and ff[k] != zf[k])
        only_zip = sorted(k for k in zf if k not in ff)
        only_fix = sorted(k for k in ff if k not in zf)
        exp = json.loads(z.read(top + "/EXPORT.json"))
        print(f"export verify ok={exp['verify']['ok']} captures={exp['verify']['captures']} files={exp['files']}")
        print(f"identical {len(same)}  differ {len(differ)}  only in export {len(only_zip)}  only in fixture {len(only_fix)}")
        print("differ:", differ[:10]); print("only in export:", only_zip[:10]); print("only in fixture:", only_fix[:10])

main()
