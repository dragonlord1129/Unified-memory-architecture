"""Retrospective one-point recurrence diagnostic. Read diagnostic.md for the design.
Run with --save to generate the tables. Default mode verifies them without writing.
"""
import argparse
import csv
import io
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / 'results/cal'
OUT = ROOT / 'v10'
KEY = 'kernel n jobs blocks pattern gap pace'.split()
PROFILE = 'study candidates kernel n jobs blocks pattern gap pace'.split()
LONG = (11,12,13,16,19,23,29,34,40)


def load(*paths):
    data = defaultdict(dict)
    for name in paths:
        with (ROOT / name).open() as source:
            for row in csv.DictReader(source):
                key = tuple(row[k] if k in ('kernel','pattern') else int(row[k]) for k in KEY)
                idx = (int(row['reuse']),int(row['mode']))
                assert idx not in data[key], (key,idx)
                data[key][idx] = int(row['cycles'])
    return data


def score(data, study, candidates='GPD', subset=False):
    modes = ['GPD'.index(a) for a in candidates]
    summaries = []
    for profile, observations in sorted(data.items()):
        kernel,n,jobs,blocks,pattern,gap,pace = profile
        targets = sorted(r for r,m in observations if m == 2)
        if not targets or (subset and (gap,pace)!=(2,0)):
            continue
        name = study
        if study == 'image':
            name += '_' + ('irregular' if pattern.startswith('rng') else pattern)
            p = math.ceil((n//16)/blocks) if pattern == 'bands' else 2
        else:
            p = {'alternate':2, 'triple':3}[pattern]
        length = math.lcm(p,2)
        probe = length+3
        later = [r for r in targets if r>probe]
        if study == 'image':
            assert set(LONG) <= set(later)
            later = LONG
        else:
            assert len(later) == (7 if length==2 else 8)
        assert later and min(later)>probe
        def t(r):
            return tuple(data[(*profile[:-1], pace if m==2 else 0)][r,m] for m in modes)
        calibration = {r:t(r) for r in range(2,length+3)}
        delta = tuple(b-a for a,b in zip(calibration[2],calibration[length+2]))
        def predict(r):
            copies,residue = divmod(r-3,length)
            return tuple(a+copies*d for a,d in zip(calibration[3+residue],delta))
        def residual(r):
            return max(abs(a-b) for a,b in zip(predict(r),t(r)))
        error = residual(probe)
        ok = int(error==0)
        rows = []
        for r in later:
            y = predict(r)
            times = t(r)
            pick = y.index(min(y))
            loss = times[pick]-min(times)
            lead = sorted(y)[1]-min(y)
            rows.append(dict(R=r,pick=candidates[pick],lead=lead,error=residual(r),loss=loss,
                             penalty_pct=100*loss/min(times)))
        summaries.append(dict(zip(PROFILE,[name,candidates,*profile]),
                              span=length,probe=probe,probe_error=error,accepted=ok,
                              later=len(rows),timing_errors=sum(x['error']>0 for x in rows),
                              misses=sum(x['loss']>0 for x in rows),
                              max_error=max(x['error'] for x in rows),
                              max_penalty_pct=round(max(x['penalty_pct'] for x in rows),6),
                              first_timing_error=next((x['R'] for x in rows if x['error']), ''),
                              first_miss=next((x['R'] for x in rows if x['loss']), ''),
                              max_lead_when_wrong=max((x['lead'] for x in rows if x['loss']),default='')))
    return summaries


def aggregate(profiles):
    groups = defaultdict(list)
    for row in profiles:
        groups[row['study']].append(row)
    results = []
    for study,rows in groups.items():
        for flag in (1,0):
            part = [x for x in rows if x['accepted']==flag]
            results.append(dict(study=study,decision='accept' if flag else 'reject',
                                profiles=len(part),
                                profiles_with_timing_error=sum(x['timing_errors']>0 for x in part),
                                profiles_with_miss=sum(x['misses']>0 for x in part),
                                later=sum(x['later'] for x in part),
                                timing_errors=sum(x['timing_errors'] for x in part),
                                misses=sum(x['misses'] for x in part),
                                max_error=max((x['max_error'] for x in part),default=''),
                                max_penalty_pct=max((x['max_penalty_pct'] for x in part),default='')))
    return results


def emit(rows,name,save):
    text = io.StringIO()
    w = csv.DictWriter(text,fieldnames=rows[0].keys(),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    path = OUT / ('diagnostic_'+name+'.csv')
    if save:
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(text.getvalue())
    elif path.read_text() != text.getvalue():
        raise ValueError('Archive mismatch in '+str(path))
    if name=='summary':
        print(text.getvalue(),end='')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true')
    save = parser.parse_args().save
    original = load('rtl/alternate.csv','rtl/triple.csv')
    profiles = score(original,'alternating')
    profiles += score(load('v5/priority.csv'),'cpu_first')
    profiles += score(load('v8/processor.csv'),'serial','PD')
    profiles += score(original,'fixed_4_2','PD',True)
    for kind in ('periodic','burst','seeded'):
        profiles += score(load('v8/'+kind+'.csv'),kind+'_4_2','PD',True)
    profiles += score(load('v5/short.csv','v5/targets.csv'),'image')
    assert len(profiles)==3*96+4*12+408
    emit(profiles,'profiles',save)
    emit(aggregate(profiles),'summary',save)


if __name__=='__main__':
    main()
