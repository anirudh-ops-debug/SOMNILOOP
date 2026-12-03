"""Participant-disjoint five-stage experiment; never replaces the V1 model."""
import argparse
import hashlib
import inspect
import json
import re
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import (accuracy_score, balanced_accuracy_score,
                             classification_report, cohen_kappa_score,
                             confusion_matrix, f1_score)
from .data import records, REPORTS, config, ROOT
from .five_state import LABELS, MODEL, sample_record, features

OUT = REPORTS / 'v2_staging'
SEED = 42
CAP = 300  # max training epochs per class per participant; never cap eval
SCORE_CUTOFF = 0.65  # fixed engineering score threshold, not calibrated confidence

def digest_file(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def write_json(p, obj):
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(p)

def read_json(p):
    return json.loads(p.read_text(encoding='utf-8'))

def participant(name):
    m = re.fullmatch(r'SC4(\d{2})\d.*-PSG\.edf', name)
    if not m:
        raise ValueError(f'Unsupported Sleep Cassette filename: {name}')
    return m.group(1)

def split_subjects(ids):
    ids = sorted(set(ids))
    if len(ids) < 20 or '00' not in ids:
        raise ValueError('Expected the full Sleep Cassette cohort, including demo participant 00')
    previously_seen = {'00', '01', '02', '03', '04'}
    eligible = np.array([s for s in ids if s not in previously_seen])
    rng = np.random.default_rng(SEED)
    rng.shuffle(eligible)
    n = round((len(ids) - 1) * .15)
    test = sorted(eligible[:n].tolist())
    remaining = np.array([s for s in ids if s not in set(test) | {'00'}])
    rng.shuffle(remaining)
    val = sorted(remaining[:n].tolist())
    train = sorted(set(ids) - set(test) - set(val) - {'00'})
    return dict(train=train, validation=val, test=test, demo=['00'])

def inventory():
    found = records()
    if not found:
        raise ValueError('No compatible recordings found')
    groups = {}
    signature = []
    for name, p in sorted(found.items()):
        s = participant(name)
        if p.resolve() == (ROOT / config()['recording']).resolve():
            hyp = ROOT / config()['reference']
            if not hyp.is_file():
                raise FileNotFoundError(hyp)
        else:
            matches = list(p.parent.glob(name[:6] + '*-Hypnogram.edf'))
            if len(matches) != 1:
                raise ValueError(f'{name}: expected one hypnogram, got {len(matches)}')
            hyp = matches[0]
        groups.setdefault(s, []).append(name)
        signature.append([name, p.stat().st_size, p.stat().st_mtime_ns,
                          hyp.name, hyp.stat().st_size, hyp.stat().st_mtime_ns])
    return found, groups, signature

def make_plan():
    found, groups, sig = inventory()
    if len(groups) != 78 or len(found) != 153:
        raise ValueError(f'Expected 78 participants / 153 PSGs, found {len(groups)} / {len(found)}. Check dataset before training.')
    split = split_subjects(groups)
    plan = dict(seed=SEED, training_cap_per_class_per_participant=CAP,
                score_cutoff=SCORE_CUTOFF, split=split,
                recordings={k: [r for s in v for r in groups[s]] for k,v in split.items()},
                inventory_signature=sig,
                feature_code_sha256=hashlib.sha256((inspect.getsource(features)+inspect.getsource(sample_record)).encode()).hexdigest())
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'split.json'
    if path.exists() and read_json(path) != plan:
        raise RuntimeError('Dataset or experiment plan changed. Existing split preserved; investigate before proceeding.')
    if not path.exists():
        write_json(path, plan)
    for role, subjects in split.items():
        print(f'{role}: {len(subjects)} participants / {len(plan["recordings"][role])} PSGs', flush=True)
    print('Saved split:', path, flush=True)
    return plan, found

def cached_record(name, path, plan):
    row = next(r for r in plan['inventory_signature'] if r[0] == name)
    key = hashlib.sha256(json.dumps([row, plan['feature_code_sha256']]).encode()).hexdigest()[:16]
    cache = OUT / 'features'
    cache.mkdir(exist_ok=True)
    dest = cache / f'{Path(name).stem}-{key}.npz'
    if not dest.exists():
        print('Extracting:', name, flush=True)
        x, y, total = sample_record(path)
        tmp = dest.with_suffix('.tmp.npz')
        np.savez_compressed(tmp, x=x.astype(np.float32), y=np.asarray(y,dtype='U5'), total=np.int64(total))
        tmp.replace(dest)
    else:
        print('Cached:', name, flush=True)
    with np.load(dest, allow_pickle=False) as data:
        x, y, total = data['x'], data['y'], int(data['total'])
    if len(y) == 0 or len(x) != len(y) or not np.isfinite(x).all():
        raise ValueError(f'Invalid features for {name}')
    return x, y, total

def cap_indices(y, rng, cap=CAP):
    idx = []
    for label in LABELS:
        candidates = np.flatnonzero(y == label)
        if len(candidates) > cap:
            candidates = rng.choice(candidates, cap, replace=False)
        idx.extend(candidates.tolist())
    return np.array(sorted(idx), dtype=int)

def load_role(role, plan, found):
    rng = np.random.default_rng(SEED)
    xall, yall, sall = [], [], []
    total = 0
    for subject in plan['split'][role]:
        parts = [cached_record(n, found[n], plan) for n in plan['recordings'][role] if participant(n) == subject]
        x = np.concatenate([p[0] for p in parts]); y = np.concatenate([p[1] for p in parts])
        total += sum(p[2] for p in parts)
        if role == 'train':
            keep = cap_indices(y, rng); x, y = x[keep], y[keep]
        xall.append(x); yall.append(y); sall.extend([subject] * len(y))
    return np.concatenate(xall), np.concatenate(yall), np.asarray(sall), total

def counts(y):
    return {label: int(np.sum(y == label)) for label in LABELS}

def safe_float(v):
    return float(v) if np.isfinite(v) else None

def evaluate(model, data):
    x, y, subjects, total = data
    pred = model.predict(x)
    score = model.predict_proba(x).max(axis=1)
    accepted = score >= SCORE_CUTOFF
    per_subject = []
    for subject in sorted(set(subjects)):
        mask = subjects == subject
        present = sorted(set(y[mask]) | set(pred[mask]))
        per_subject.append(dict(participant=subject, epochs=int(mask.sum()),
                                accuracy=float(accuracy_score(y[mask], pred[mask])),
                                macro_f1_present_classes=float(f1_score(y[mask], pred[mask], labels=present, average='macro', zero_division=0)),
                                reference_support=counts(y[mask])))
    return dict(evaluated_epochs=len(y), scored_epochs=int(total), coverage=len(y)/total,
                stage_order=LABELS, reference_support=counts(y),
                accuracy=float(accuracy_score(y,pred)), balanced_accuracy=float(balanced_accuracy_score(y,pred)),
                macro_f1=float(f1_score(y,pred,labels=LABELS,average='macro',zero_division=0)),
                kappa=safe_float(cohen_kappa_score(y,pred,labels=LABELS)),
                confusion_matrix=confusion_matrix(y,pred,labels=LABELS).tolist(),
                scores=classification_report(y,pred,labels=LABELS,output_dict=True,zero_division=0),
                score_gate=dict(cutoff=SCORE_CUTOFF, coverage=float(accepted.mean()),
                                accuracy=float(accuracy_score(y[accepted],pred[accepted])) if accepted.any() else None,
                                note='Uncalibrated maximum class probability; engineering abstention threshold'),
                per_participant=per_subject)

def show(name, report):
    print(f'{name}: macro F1={report["macro_f1"]:.4f}, balanced accuracy={report["balanced_accuracy"]:.4f}, accuracy={report["accuracy"]:.4f}, kappa={report["kappa"]}, epochs={report["evaluated_epochs"]}', flush=True)

def train():
    plan, found = make_plan()
    lock = OUT / 'frozen.json'
    if lock.exists() or (OUT/'test.json').exists():
        raise RuntimeError('Model selection already frozen. Do not retrain this experiment.')
    if not MODEL.is_file():
        raise FileNotFoundError(f'V1 model missing: {MODEL}. Restore it before comparison.')
    baseline_hash = digest_file(MODEL)
    baseline = joblib.load(MODEL)
    x, y, _, _ = load_role('train', plan, found)
    if not all(counts(y).values()):
        raise ValueError(f'Missing training classes: {counts(y)}')
    print('Training sample counts:', counts(y), flush=True)
    val = load_role('validation', plan, found)
    if not all(counts(val[1]).values()):
        raise ValueError('Validation cohort missing a class')
    results = {'V1': evaluate(baseline, val)}
    show('V1 validation', results['V1'])
    params = dict(n_estimators=64, max_depth=18, min_samples_leaf=5,
                  class_weight='balanced', random_state=SEED, n_jobs=1)
    best_name, best_score = None, -1
    selected_path = OUT / 'selected.joblib'
    for name, cls in [('ExtraTrees', ExtraTreesClassifier), ('RandomForest', RandomForestClassifier)]:
        print('Fitting', name, flush=True)
        model = cls(**params).fit(x,y)
        report = evaluate(model,val)
        results[name] = report
        show(name+' validation', report)
        if report['macro_f1'] > best_score:
            best_name, best_score = name, report['macro_f1']
            tmp = selected_path.with_suffix('.tmp'); joblib.dump(model,tmp,compress=3); tmp.replace(selected_path)
        del model
    report = dict(training_counts=counts(y), selected=best_name, selection_metric='validation macro F1',
                  parameters=params, split=plan['split'], results=results)
    write_json(OUT/'validation.json',report)
    write_json(lock,dict(selected=best_name, model_sha256=digest_file(selected_path), baseline_sha256=baseline_hash,
                         split_sha256=digest_file(OUT/'split.json'), validation_sha256=digest_file(OUT/'validation.json'),
                         experiment_code_sha256=digest_file(Path(__file__))))
    print('FROZEN:',best_name,'; final test not opened. V1 model unchanged.',flush=True)

def test():
    plan, found = make_plan()
    dest = OUT/'test.json'
    if dest.exists():
        raise RuntimeError('Final test already exists. Read it instead of rerunning or tuning on it.')
    lock = read_json(OUT/'frozen.json')
    selected = OUT/'selected.joblib'
    for path, field in [(selected,'model_sha256'),(MODEL,'baseline_sha256'),(OUT/'split.json','split_sha256'),(OUT/'validation.json','validation_sha256'),(Path(__file__),'experiment_code_sha256')]:
        if digest_file(path)!=lock[field]:
            raise RuntimeError(f'Frozen experiment changed: {path}')
    data = load_role('test', plan, found)
    if not all(counts(data[1]).values()):
        raise ValueError('Final test cohort missing a class')
    results = {'V1':evaluate(joblib.load(MODEL),data), 'V2':evaluate(joblib.load(selected),data)}
    write_json(dest,dict(selected=lock['selected'], split=plan['split'], results=results))
    for name,r in results.items(): show(name+' final test',r)
    print('FINAL TEST SAVED:',dest,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['plan','train','test'])
    action=parser.parse_args().action
    {'plan':make_plan,'train':train,'test':test}[action]()
