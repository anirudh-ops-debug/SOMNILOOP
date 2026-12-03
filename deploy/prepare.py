"""Run on the Windows training machine, from the repository root."""
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
import hashlib, json, shutil, sys
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'reports/somniloop'
ASSETS = ROOT / 'deploy/assets'
FILES = ['somniloop_five_state/model.joblib', 'v2_staging/selected.joblib',
         'v2_staging/frozen.json', 'v2_staging/split.json', 'v2_staging/validation.json',
         'v2_staging/test.json', 'v2_cue/SC4001E0-PSG_30600_900_v2/summary.json',
         'v2_cue/SC4001E0-PSG_30600_900_v2/cues.csv']
NAMES = ['SC4001E0-PSG.edf','SC4001EC-Hypnogram.edf']
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def main():
    for rel in FILES:
        p=BASE/rel
        if not p.is_file(): raise FileNotFoundError(p)
        if p.stat().st_size >= 95*1024**2: raise RuntimeError(f'{rel} exceeds 95 MiB; use release assets instead of Git.')
    lock=json.loads((BASE/'v2_staging/frozen.json').read_text(encoding='utf-8'))
    for rel,key in [(FILES[0],'baseline_sha256'),(FILES[1],'model_sha256'),(FILES[3],'split_sha256'),(FILES[4],'validation_sha256')]:
        if digest(BASE/rel)!=lock[key]: raise RuntimeError(f'Frozen artifact mismatch: {rel}')
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8-sig'))
    folder=(ROOT/cfg['recording']).resolve().parent
    manifest={n:{'sha256':digest(folder/n),'bytes':(folder/n).stat().st_size} for n in NAMES}
    for rel in FILES:
        dst=ASSETS/rel; dst.parent.mkdir(parents=True,exist_ok=True)
        if rel.endswith('/summary.json'):
            doc=json.loads((BASE/rel).read_text(encoding='utf-8'))
            if 'path' in doc.get('model',{}): doc['model']['path']='v2_staging/selected.joblib'
            dst.write_text(json.dumps(doc,indent=2),encoding='utf-8')
        else: shutil.copyfile(BASE/rel,dst)
        print(f'{rel}: {dst.stat().st_size/1024**2:.2f} MiB')
    (ROOT/'deploy/recordings.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    packages=['numpy','scipy','scikit-learn','joblib','threadpoolctl','psutil','fastapi','starlette','pydantic','uvicorn','plotly','anyio','h11','click','packaging','typing-extensions','pydantic-core','annotated-types','websockets','wsproto','narwhals']
    required=set(packages[:11]); packages += ['mne','httpx']; required.update(('mne','httpx')); lines=[]
    for name in packages:
        try: lines.append(f'{name}=={version(name)}')
        except PackageNotFoundError:
            if name in required: raise
    if not any(x.startswith(('websockets==','wsproto==')) for x in lines): lines.append('websockets>=13,<17')
    (ROOT/'requirements-cloud.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (ROOT/'.python-version').write_text(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}\n',encoding='ascii')
    print('Prepared verified artifacts. No EDF or local config copied into Git.')
if __name__=='__main__': main()
