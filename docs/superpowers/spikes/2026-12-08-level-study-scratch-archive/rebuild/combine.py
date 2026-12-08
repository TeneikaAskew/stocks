from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parent
for kind in ('ladders','parity','attribution','parameter_receipts'):
    data=pd.concat([pd.read_csv(root/f'{sym}_{kind}.csv') for sym in ('IWM','SPY','QQQ')],ignore_index=True)
    keys=['calibration','symbol','key'] if kind=='parameter_receipts' else ['day','symbol','side']
    data.sort_values(keys).to_csv(root/f'{kind}.csv',index=False)
