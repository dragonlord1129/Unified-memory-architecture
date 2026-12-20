"""Predict reuse crossover from short calibration runs. Validate on fresh RTL."""
import csv
from collections import defaultdict
from statistics import mean
from measure import OUT, MODES, measure, save


def switch(gap, saving):
    """First integer reuse count where overlap is strictly faster."""
    if gap < 0:
        return 1
    return 1 + gap//saving + 1 if saving > 0 else None


def validate():
    groups = defaultdict(dict)
    with (OUT/'runs.csv').open() as f:
        for row in csv.DictReader(f):
            key = row['kernel'], int(row['size']), int(row['blocks'])
            pos = int(row['jobs']), int(row['reuse']), row['mode']
            assert pos not in groups[key]
            groups[key][pos] = int(row['cycles'])
    predictions, crossings, probes = [], [], []
    for (k,n,blocks), data in groups.items():
        jobs = max(j for j,r,m in data)
        # The resident loop has a one-off prologue. Subtract the isolated
        # UMA and split costs before scaling so shared loop overhead cancels.
        def gap(j,r):
            return data[j,r,'overlap']-data[j,r,'uma']
        saving = jobs*(gap(1,1)-gap(1,2))
        base = gap(jobs,1)
        first = switch(base,saving)
        # For four jobs, also withhold the batch intercept and extrapolate
        # one more interior job from two and three job fill/drain runs.
        blind = 2*gap(3,1)-gap(2,1) if jobs==4 else None
        key = dict(kernel=k,size=n,jobs=jobs,blocks=blocks)
        crossings.append(dict(**key,gap1=base,saved_per_repeat=saving,
                              first_dma_win=first,extrapolated_gap1=blind,
                              extrapolated_win=switch(blind,saving) if blind is not None else None))
        for r in (2,4,8,16,32,64):
            for mode in MODES:
                marginal = data[1,3,mode]-data[1,2,mode]
                first_extra = data[1,2,mode]-data[1,1,mode]
                pred = data[jobs,1,mode]+jobs*(first_extra+(r-2)*marginal)
                actual = data[jobs,r,mode]
                predictions.append(dict(**key,reuse=r,mode=mode,predicted=pred,
                    actual=actual,error=pred-actual,actual_gap=gap(jobs,r),
                    predicted_gap=base-(r-1)*saving,
                    extrapolated_gap=blind-(r-1)*saving if blind is not None else None))
        if first is not None:
            for r in (first-1,first):
                measured = {}
                for mode in ('uma','overlap'):
                    row,_ = measure(k,n,jobs,r,blocks,mode)
                    probes.append(row)
                    measured[mode] = row['cycles']
                observed = measured['overlap']-measured['uma']
                assert (observed<0)==(r==first), (key,r,observed)
    save('predictions.csv',predictions)
    save('crossovers.csv',crossings)
    save('boundary.csv',probes)
    errors = [abs(p['error'])/p['actual']*100 for p in predictions]
    print(f'{len(errors)} held-out times: MAPE {mean(errors):.4f}%, max {max(errors):.4f}%')
    for name in ('predicted_gap','extrapolated_gap'):
        pairs = [(p[name],p['actual_gap']) for p in predictions
                 if p['mode']=='overlap' and p[name] is not None]
        print(name,len(pairs),'pairs, MAE',mean(abs(a-b) for a,b in pairs),
              'cycles, correct winners',sum((a<0)==(b<0) for a,b in pairs))
    print(len(probes),'boundary runs passed')


if __name__=='__main__':
    validate()
