"""Research-only, lossless source-order normalization. Raw time is NOT UTC."""
import csv
from dataclasses import dataclass
from decimal import Decimal
@dataclass(frozen=True)
class RawTick:
    time_msc_raw: int
    ordinal: int
    bid: str
    ask: str
    flags: int
    @property
    def executable_candidate(self):
        return Decimal(self.ask) > Decimal(self.bid)
def read_ticks(stream):
    reader=csv.reader(stream)
    if next(reader,None)!=['time_msc_raw','bid','ask','flags']:
        raise ValueError('invalid raw schema')
    prev=None
    ordinal=0
    for row in reader:
        if len(row)!=4: raise ValueError('bad row')
        t,b,a,f=row
        t,f=int(t),int(f)
        bd,ad=Decimal(b),Decimal(a)
        if t<0 or f<0 or not bd.is_finite() or not ad.is_finite() or not 0<bd<=ad:
            raise ValueError('invalid raw quote')
        if prev is not None and t<prev: raise ValueError('time regression')
        ordinal=ordinal+1 if t==prev else 0
        yield RawTick(t,ordinal,b,a,f)
        prev=t
def normalize(source,destination):
    writer=csv.writer(destination,lineterminator='\n')
    writer.writerow(['time_msc_raw','ordinal','bid','ask','flags'])
    for tick in read_ticks(source):
        writer.writerow([tick.time_msc_raw,tick.ordinal,tick.bid,tick.ask,tick.flags])
if __name__=='__main__':
    import sys
    normalize(sys.stdin,sys.stdout)
