"""Render build: obtain the public demo recording and install frozen artifacts."""
from pathlib import Path
import hashlib, json, shutil, urllib.request, http.client, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'reports/somniloop'
DATA=ROOT/'deploy/demo-data'
URL='https://physionet.org/files/sleep-edfx/1.0.0/sleep-cassette/'
# PhysioNet also publishes this exact version in its open AWS bucket:
# https://physionet.org/content/sleep-edfx/1.0.0/
MIRRORS=(URL,'https://physionet-open.s3.amazonaws.com/sleep-edfx/1.0.0/sleep-cassette/')
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def matches_recording(path,meta):
    return path.is_file() and path.stat().st_size==meta['bytes'] and digest(path)==meta['sha256']

def download_recording(name,meta,target):
    if matches_recording(target,meta):
        print('Using verified cached EDF: '+name,flush=True)
        return
    tmp=target.with_suffix('.part')
    last_error=None
    # Try both official sources before waiting and retrying.
    for attempt in range(3):
        for base in MIRRORS:
            tmp.unlink(missing_ok=True)
            try:
                print(f'Downloading {name} (round {attempt+1}/3) from {base}',flush=True)
                with urllib.request.urlopen(base+name,timeout=60) as src,tmp.open('wb') as dst:
                    shutil.copyfileobj(src,dst)
                if not matches_recording(tmp,meta):
                    raise ValueError('Downloaded EDF does not match the frozen size and SHA-256')
                tmp.replace(target)
                print('Verified EDF: '+name,flush=True)
                return
            except (OSError,http.client.HTTPException,ValueError) as exc:
                last_error=exc
                print(f'Download failed for {name}: {exc}',flush=True)
                tmp.unlink(missing_ok=True)
        if attempt<2:
            time.sleep(2**(attempt+1))
    raise RuntimeError('Unable to obtain verified public EDF after retries: '+name) from last_error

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
        download_recording(name,meta,DATA/name)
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
