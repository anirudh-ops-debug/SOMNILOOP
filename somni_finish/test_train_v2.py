import numpy as np
from .train_v2 import split_subjects, participant, cap_indices, LABELS

def test_subject_split():
    ids = [f'{i:02}' for i in range(78)]
    split = split_subjects(ids)
    assert split == split_subjects(list(reversed(ids)))
    assert [len(split[k]) for k in ('train','validation','test','demo')] == [53,12,12,1]
    all_ids = sum(split.values(), [])
    assert len(all_ids) == len(set(all_ids)) == 78
    assert not set(split['test']) & {'00','01','02','03','04'}
    assert participant('SC4001E0-PSG.edf') == participant('SC4002E0-PSG.edf') == '00'

def test_training_cap():
    y=np.repeat(LABELS, 20)
    a=cap_indices(y,np.random.default_rng(42),cap=7)
    b=cap_indices(y,np.random.default_rng(42),cap=7)
    np.testing.assert_array_equal(a,b)
    assert len(set(a))==35
    assert all(np.sum(y[a]==label)==7 for label in LABELS)
