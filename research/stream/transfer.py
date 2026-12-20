"""Separate five-job test. No five-job timing enters calibration."""
from measure import measure, save
from model import switch

CASES = [('add',128,2), ('fir',96,4), ('fir',160,7), ('xcorr',96,9)]


def validate():
    raw, tests = [], []
    for k,n,b in CASES:
        def gap(j,r):
            values = []
            for mode in ('uma','overlap'):
                row,_ = measure(k,n,j,r,b,mode)
                raw.append(row)
                values.append(row['cycles'])
            return values[1]-values[0]

        saving = 5*(gap(1,1)-gap(1,2))
        intercept = 3*gap(3,1)-2*gap(2,1)
        first = switch(intercept,saving)
        grid = {3,7,15,31,63}
        if first is not None and 1<first<=256:
            grid.update((first-1,first))
        for r in sorted(grid):
            prediction = intercept-(r-1)*saving
            actual = gap(5,r)
            tests.append(dict(kernel=k,size=n,blocks=b,jobs=5,reuse=r,
                predicted_gap=prediction,actual_gap=actual,error=prediction-actual,
                predicted_first=first,correct=int((prediction<0)==(actual<0))))
    save('transfer_runs.csv',raw)
    save('transfer.csv',tests)
    print(f"{sum(t['correct'] for t in tests)}/{len(tests)} five-job decisions, "
          f"MAE {sum(abs(t['error']) for t in tests)/len(tests):.2f} cycles")


if __name__=='__main__':
    validate()
