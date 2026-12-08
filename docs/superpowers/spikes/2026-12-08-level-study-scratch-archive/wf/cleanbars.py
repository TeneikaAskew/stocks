"""Clip isolated single-bar wicks that extend more than SPIKE_ATR beyond the bar's own body and both neighbouring bars' extremes (bad prints)."""
import numpy as np,pandas as pd
SPIKE_ATR=0.3
def clean(x,atr_by_day):
    x=x.copy(); day=x.index.normalize().strftime('%Y-%m-%d'); atr=pd.Series(day,index=x.index).map(atr_by_day).values
    bh=np.maximum(x.open.values,x.close.values); bl=np.minimum(x.open.values,x.close.values)
    ph=np.r_[np.nan,x.high.values[:-1]]; nh=np.r_[x.high.values[1:],np.nan]; pl=np.r_[np.nan,x.low.values[:-1]]; nl=np.r_[x.low.values[1:],np.nan]
    cap_hi=np.fmax(bh,np.fmax(ph,nh)); cap_lo=np.fmin(bl,np.fmin(pl,nl))
    up=(x.high.values-cap_hi)/atr; dn=(cap_lo-x.low.values)/atr
    hi=x.high.values.copy(); lo=x.low.values.copy(); mu=(up>SPIKE_ATR)&np.isfinite(up); md=(dn>SPIKE_ATR)&np.isfinite(dn)
    hi[mu]=cap_hi[mu]; lo[md]=cap_lo[md]; x['high']=hi; x['low']=lo; x.attrs['clipped']=int(mu.sum()+md.sum()); return x
