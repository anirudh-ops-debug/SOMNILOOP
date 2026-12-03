"""Render build: obtain the public demo recording and install frozen artifacts."""
from pathlib import Path
import hashlib, json, shutil, urllib.request, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'reports/somniloop'
DATA=ROOT/'deploy/demo-data'
URL='https://physionet.org/files/sleep-edfx/1.0.0/sleep-cassette/'
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def restore_frozen_json():
    # Git on Windows may normalize CRLF to LF. Recover only the exact frozen bytes.
    lock=json.loads((BASE/'v2_staging/frozen.json').read_text(encoding='utf-8'))
    for name,key in [('split.json','split_sha256'),('validation.json','validation_sha256')]:
        path=BASE/'v2_staging'/name
        raw=path.read_bytes()
        expected=lock[key]
        if hashlib.sha256(raw).hexdigest()==expected:
            print('Verified frozen JSON: '+name,flush=True)
            continue
        lf=raw.replace(b'\r\n',b'\n')
        for candidate in (lf,lf.replace(b'\n',b'\r\n')):
            if hashlib.sha256(candidate).hexdigest()==expected:
                path.write_bytes(candidate)
                print('Restored exact frozen JSON bytes: '+name,flush=True)
                break
        else:
            raise RuntimeError('Frozen JSON mismatch (not a line-ending conversion): '+name)
def main():
    DATA.mkdir(parents=True,exist_ok=True)
    for name,meta in json.loads((ROOT/'deploy/recordings.json').read_text()).items():
        target=DATA/name
        if not target.is_file() or digest(target)!=meta['sha256']:
            tmp=target.with_suffix('.part')
            with urllib.request.urlopen(URL+name,timeout=120) as src,tmp.open('wb') as dst: shutil.copyfileobj(src,dst)
            if tmp.stat().st_size!=meta['bytes'] or digest(tmp)!=meta['sha256']: raise ValueError('Downloaded EDF does not match verified local recording: '+name)
            tmp.replace(target)
    for p in (ROOT/'deploy/assets').rglob('*'):
        if p.is_file():
            dest=BASE/p.relative_to(ROOT/'deploy/assets'); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(p,dest)
    restore_frozen_json()
    (ROOT/'config.json').write_text(json.dumps({'recording':'deploy/demo-data/SC4001E0-PSG.edf','reference':'deploy/demo-data/SC4001EC-Hypnogram.edf'}),encoding='utf-8')
    page=ROOT/'somni_finish/research.html'
    html=page.read_text(encoding='utf-8')
    notice='<footer style="padding:12px 20px;font:12px system-ui;color:inherit">Hosted research demo · one public recording · Source: <a style="color:inherit" href="https://physionet.org/content/sleep-edfx/1.0.0/" target="_blank" rel="noopener">Sleep-EDF Database Expanded, PhysioNet (ODC Attribution 1.0)</a> · Not for clinical use.</footer>'
    if 'Hosted research demo · one public recording' not in html: page.write_text(html.replace('</body>',notice+'</body>'),encoding='utf-8')
    print('Verified demo EDF and installed model/report assets.', flush=True)
    subprocess.run([sys.executable, '-m', 'pip', 'check'], cwd=ROOT, check=True, timeout=120)
    subprocess.run([sys.executable, '-m', 'deploy.preflight'], cwd=ROOT, check=True, timeout=300)
if __name__=='__main__': main()
