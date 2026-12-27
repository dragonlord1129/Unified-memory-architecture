"""Fixed cells and prediction rules. No long-run timing enters calibration."""
# k,n,J,b,CPU address order. Two separately labelled cohorts.
DEV=[('affine',64,4,0,'seq'),('affine',64,4,2,'seq'),
     ('stencil',96,4,3,'seq'),('fir',128,4,6,'seq'),
     ('quad',64,4,1,'seq'),('mat',256,2,32,'seq')]
TEST=[('affine',48,6,1,'hot'),('affine',80,5,3,'stride'),
      ('quad',96,6,2,'hot'),('quad',64,8,0,'stride'),
      ('stencil',80,6,4,'hot'),('stencil',128,5,7,'stride'),
      ('fir',64,6,3,'stride'),('fir',112,5,8,'hot'),
      ('mix',96,6,4,'seq'),('mix',128,4,5,'hot'),
      ('mat',256,2,12,'hot'),('mat',256,2,48,'stride')]
GAPS=(0,1,2,4)
PACES=(0,5)
GRID=(4,7,12,21,32,49,64,95)
METHODS=('global','precise','dma','isolated','extrapolated','two12','two23','ols','period','parity')
def points(method,j):
    return {'isolated':[(1,1),(1,2)],'extrapolated':[(1,1),(1,2),(2,1),(3,1)],
            'two12':[(j,1),(j,2)],'two23':[(j,2),(j,3)],
            'ols':[(j,1),(j,2),(j,3)],'period':[(j,3)],'parity':[(j,2),(j,3)]}.get(method,[])
def predict(method,j,r,row):
    # row(jobs,reuse) is one architecture's calibration record.
    def t(a,b):return row(a,b)['cycles']
    if method in ('isolated','extrapolated'):
        base=j*t(1,1) if method=='isolated' else t(2,1)+(j-2)*(t(3,1)-t(2,1))
        return base+j*(r-1)*(t(1,2)-t(1,1))
    if method=='two12':return t(j,1)+(r-1)*(t(j,2)-t(j,1))
    if method=='two23':return t(j,2)+(r-2)*(t(j,3)-t(j,2))
    if method=='ols':return sum(t(j,i) for i in (1,2,3))/3+(r-2)*(t(j,3)-t(j,1))/2
    if method in ('period','parity'):
        anchor=2 if method=='parity' and r%2==0 else 3
        return t(j,anchor)+(r-anchor)*row(j,3)['period']
    raise ValueError(method)
