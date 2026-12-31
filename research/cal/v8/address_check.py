"""Audit padding and verify identity of non-address firmware and reference words."""
import csv,sys,io
from control import odd, address, RV
from firmware import addi
out=odd.OUT.parents[1]/'v8/address.csv'
def words(value):
    load=RV()
    load.li(25,value)
    return load.code
buf=io.StringIO()
w=csv.writer(buf,lineterminator='\n')
w.writerow(['n','job','pointer','even_address','odd_address','even_instructions','odd_instructions','padded_instructions'])
for n in (80,128,160):
    for job in range(4):
        for mode,base in [('device',8192+4*(job%2)*3*n),('host',4*job*3*n)]:
            other=base+8*n
            budget=max(len(words(base)),len(words(other)))
            for a,b in ((base,other),(other,base)):
                load=RV()
                address(load,25,a,b)
                assert load.code==words(a)+[addi(25,25,0)]*(budget-len(words(a)))
            w.writerow([n,job,mode,base,other,len(words(base)),len(words(other)),budget])
    for b in [2,6,10]:
        for r in [1,2,3,4,67,68,69]:
            for split in [False,True]:
                def raw(fn):return fn('flux',n,4,r,b,split,'stride')
                x=raw(odd.firmware.program)
                y=raw(odd.program_original)
                assert x[1:]==y[1:]
                assert y[0].split()==[z for z in x[0].split() if z!=f'{addi(25,25,0):08x}']
                if not split:assert x==y
if '--save' in sys.argv:out.write_text(buf.getvalue())
else:assert out.read_text()==buf.getvalue()
print('Verified 24 address pairs and 126 generated firmware comparisons')
