# brief-stops: is stop distance the problem, and is there a better stop than the structural one?

**Short answer: no and no.** On ten years of the briefing's setups (production rules, 3,591 trades on 1,957 sessions,
2017-01-03 to 2026-11-18) no one of 59 alternative stops beats the brief's own structural stop by more than 0.001 ATR
a trade in sample (none significant), and on the two exits that make money (ratchet, hold) every walk-forward-chosen
alternative is at or below it out of sample. Wider stops do cut stop-outs, but they give back more on each loss than
they rescue. Several alternatives are measurably worse.

How to read the tables: `mean_atr` is money per trade in units of the prior-session ATR, one share, no costs;
`mean_atr_net_1c` takes 1 cent a share off every trade; `mean_R` is in units of the trade's own stop distance (a tighter
stop inflates R, so compare ATR first). `d_vs_struct_atr` and `d_z` are the paired, trade-by-trade difference against the
structural stop, with the standard error clustered by calendar day (the three tickers share a day). |z| under 2 is noise.

## Setup (what was run)

- `build.py`: production rules from `lib/playbook_rules.py` only: `confirmed-close-v1` entry (first 5-minute close beyond
  the trigger, fill at the next bar's open, no entry after 11:30), `day-type-v1` filter, `brief-v1` ladder, touches from
  `lib.bar_prints` (`touch-extremes-v1`). Sides not traded: {'no_trigger_both': 280, 'opposite_printed_first': 1424, 'opened_through': 785, 'no_cross': 5174, 'late_and_flat': 309, 'late_cross': 1453, 'no_targets': 700, 'no_trigger': 17, 'opposite_trigger_unavailable': 3}.
- `score.py`: one vectorised scorer for any stop distance. It is checked against production's own bar walk under the
  structural stop: maximum difference in R over all 3,591 trades and all three exits is 5.5e-08, zero mismatches.
- Exits scored: all out at T1 (`t1`), `ratchet` (stop to entry at T1, then to the previous target), `hold` to the close.
- 60 stop rules x 3 exits. Walk-forward: pick the best rule of a family on years before Y by mean ATR per trade, score
  year Y untouched, Y = 2019..2026 (3,013 trades, 1,625 sessions out of sample); plus train 2017-2021, test 2022-2025 and 2026.
- Not the prior study's ledger: that one (4,128 trades) used the 5-minute stop and clipped bars, and its script
  (`prior/exp3.py`) has no opening-gap exclusion (production skips 785 such sides here). The closest rule here, `fivemin_floor0.10`, gives ratchet R 0.076 and hold R 0.094 on 3,591
  trades against the prior ledger's 0.097 and 0.118; mean risk 0.176 ATR against 0.172.

## Baseline: the structural stop as the brief publishes it

```
   window    exit  n_trades  n_sessions  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  se_atr   z_atr  mean_atr_net_1c
2017-2026      t1      3591        1957         0.3807    0.3473  0.0208         0.0132    0.0051  0.0075  0.6756           0.0024
2017-2026 ratchet      3591        1957         0.3807    0.3473  0.0577         0.0500    0.0198  0.0096  2.0671           0.0172
2017-2026    hold      3591        1957         0.4127    0.3473  0.0683         0.0607    0.0259  0.0107  2.4275           0.0233
2017-2021      t1      1633         929         0.3956    0.3588  0.0005        -0.0103   -0.0009  0.0105 -0.0846          -0.0045
2017-2021 ratchet      1633         929         0.3956    0.3588  0.0379         0.0271    0.0126  0.0134  0.9394           0.0090
2017-2021    hold      1633         929         0.4323    0.3588  0.0526         0.0419    0.0201  0.0156  1.2898           0.0165
2022-2025      t1      1599         841         0.3784    0.3315  0.0431         0.0378    0.0139  0.0116  1.1962           0.0119
2022-2025 ratchet      1599         841         0.3784    0.3315  0.0718         0.0664    0.0256  0.0140  1.8334           0.0237
2022-2025    hold      1599         841         0.4084    0.3315  0.0769         0.0716    0.0290  0.0153  1.9031           0.0271
     2026      t1       359         187         0.3231    0.3649  0.0140         0.0104   -0.0071  0.0261 -0.2706          -0.0085
     2026 ratchet       359         187         0.3231    0.3649  0.0846         0.0810    0.0273  0.0407  0.6699           0.0258
     2026    hold       359         187         0.3426    0.3649  0.1014         0.0978    0.0387  0.0424  0.9137           0.0372
```

The structural stop sits a median 0.38 ATR from the fill (5th to 95th percentile 0.18 to 0.81). It is stopped before T1
on 38% of trades, not the 65% of the tight 5-minute stop. Exit at T1 makes nothing (0.005 ATR, z 0.7); ratchet makes
0.020 ATR a trade (z 2.1; 0.017 after 1 cent); hold makes 0.026 (z 2.4). That edge is thin and uneven: SPY and QQQ carry
it, IWM is flat (table at the end).

## H1. A minimum stop distance: NOT supported for the structural stop; helps only a nearest-level stop

Floors on the structural stop (ratchet exit, full sample):

```
         variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
          struct         0.4262         0.3807    0.3473  0.0577         0.0500    0.0198 2.0671           0.0172           0.0000     NaN
struct_floor0.10         0.4263         0.3807    0.3473  0.0577         0.0500    0.0198 2.0653           0.0172          -0.0000 -2.3043
struct_floor0.15         0.4267         0.3801    0.3475  0.0578         0.0503    0.0197 2.0522           0.0171          -0.0001 -0.7251
struct_floor0.20         0.4291         0.3762    0.3478  0.0549         0.0476    0.0193 2.0055           0.0167          -0.0006 -1.2299
struct_floor0.25         0.4354         0.3681    0.3492  0.0516         0.0446    0.0188 1.9408           0.0161          -0.0011 -1.1183
struct_floor0.35         0.4650         0.3356    0.3545  0.0376         0.0315    0.0160 1.6190           0.0133          -0.0039 -2.3328
struct_floor0.50         0.5524         0.2607    0.3598  0.0221         0.0172    0.0118 1.1598           0.0091          -0.0081 -3.0351
```

A floor does lower stop-outs (38.1% to 26.1% at 0.50 ATR, lower in 10 of 10 years) but it lowers money per trade as
well, and the loss grows with the floor: -0.001 ATR at 0.25 (z -1.1), -0.004 at 0.35 (z -2.3), -0.008 at 0.50 (z -3.0).
Floors of 0.10 to 0.20 change almost nothing because only about 8% of structural stops are closer than 0.20 ATR.
Walk-forward, choosing among the structural stop and its six floors:

```
                       scheme    exit  n_oos  sessions  in_sample  oos_picked  oos_struct  oos_diff  diff_se  diff_z  oos_stop_rate  struct_stop_rate
       walk-forward 2019-2026      t1   3013      1625     0.0022      0.0061      0.0061    0.0000   0.0000     NaN         0.3727            0.3727
train 2017-21, test 2022-2025      t1   1599       841    -0.0009      0.0139      0.0139    0.0000   0.0000     NaN         0.3784            0.3784
     train 2017-21, test 2026      t1    359       187    -0.0009     -0.0071     -0.0071    0.0000   0.0000     NaN         0.3231            0.3231
       walk-forward 2019-2026 ratchet   3013      1625     0.0180      0.0186      0.0187   -0.0001   0.0000 -2.9619         0.3727            0.3727
train 2017-21, test 2022-2025 ratchet   1599       841     0.0126      0.0256      0.0256    0.0000   0.0000     NaN         0.3784            0.3784
     train 2017-21, test 2026 ratchet    359       187     0.0126      0.0273      0.0273    0.0000   0.0000     NaN         0.3231            0.3231
       walk-forward 2019-2026    hold   3013      1625     0.0263      0.0234      0.0235   -0.0001   0.0000 -2.9619         0.4042            0.4042
train 2017-21, test 2022-2025    hold   1599       841     0.0201      0.0290      0.0290    0.0000   0.0000     NaN         0.4084            0.4084
     train 2017-21, test 2026    hold    359       187     0.0201      0.0387      0.0387    0.0000   0.0000     NaN         0.3426            0.3426
```

The walk-forward picks the un-floored structural stop in 6 of 8 years on ratchet and hold (the 0.15 floor in the other two) and in 8 of 8 on the T1 exit; out of sample it equals the baseline.

Floors on a NEAREST-LEVEL stop (nearest map level behind the fill; ratchet exit, full sample):

```
          variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
             near         0.0553         0.8588    0.1150  0.2193         0.0326    0.0081 1.8629           0.0054          -0.0118 -1.4875
   near_floor0.10         0.1079         0.7399    0.2011  0.1579         0.1328    0.0163 2.5919           0.0136          -0.0036 -0.5305
   near_floor0.15         0.1530         0.6678    0.2456  0.1121         0.0947    0.0169 2.3975           0.0143          -0.0029 -0.4934
   near_floor0.20         0.2012         0.5984    0.2790  0.0852         0.0721    0.0171 2.1942           0.0144          -0.0028 -0.5342
   near_floor0.25         0.2505         0.5299    0.3069  0.0695         0.0590    0.0175 2.0903           0.0149          -0.0023 -0.5137
   near_floor0.35         0.3501         0.4202    0.3383  0.0388         0.0313    0.0136 1.4836           0.0110          -0.0062 -1.7359
   near_floor0.50         0.5000         0.2918    0.3542  0.0203         0.0150    0.0102 1.0232           0.0075          -0.0097 -2.9536
fivemin_floor0.10         0.1757         0.6605    0.2537  0.0764         0.0591    0.0105 1.4476           0.0079          -0.0093 -1.6364
fivemin_floor0.25         0.2621         0.5221    0.3116  0.0605         0.0504    0.0156 1.8432           0.0129          -0.0043 -0.9543
```

Here a floor matters. The bare nearest-level stop is 0.055 ATR away on average and is stopped 86% of the time. A 0.10 ATR
floor takes that to 74% and doubles the money (0.008 to 0.016 ATR; paired +0.008, z 2.3, same sign in all three
windows); 0.25 takes it to 53%. Walk-forward choice of the floor against the bare nearest-level stop (`h1_near.py`):

```
   exit  n_oos  sessions  oos_atr_picked  oos_atr_near  oos_atr_struct  diff_vs_near  diff_vs_near_z  diff_vs_struct  diff_vs_struct_z  oos_stop_rate  near_stop_rate                                                                                                                   picks
     t1   3013      1625          0.0089        0.0042          0.0061        0.0047          1.5503          0.0028            0.4348         0.7395          0.8599 near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10
ratchet   3013      1625          0.0117        0.0074          0.0187        0.0042          0.8073         -0.0070           -1.0774         0.6475          0.8599 near_floor0.15|near_floor0.10|near_floor0.25|near_floor0.10|near_floor0.10|near_floor0.15|near_floor0.25|near_floor0.25
   hold   3013      1625          0.0136        0.0081          0.0235        0.0056          0.8259         -0.0098           -1.4707         0.5692          0.8599 near_floor0.15|near_floor0.15|near_floor0.25|near_floor0.20|near_floor0.25|near_floor0.25|near_floor0.25|near_floor0.25
```

Out of sample the floored nearest-level stop is better than the bare one by 0.004 to 0.006 ATR (z 0.8 to 1.6: right
direction, not significant) and still worse than the structural stop (-0.007 ATR ratchet, z -1.1). Choosing across all
level stops and floors (structural, nearest, next-level, 5-minute) walk-forward is worse than just using the structural stop:

```
                       scheme    exit  n_oos  sessions  in_sample  oos_picked  oos_struct  oos_diff  diff_se  diff_z  oos_stop_rate  struct_stop_rate
       walk-forward 2019-2026      t1   3013      1625     0.0088      0.0063      0.0061    0.0001   0.0063  0.0176         0.7274            0.3727
train 2017-21, test 2022-2025      t1   1599       841     0.0084      0.0067      0.0139   -0.0072   0.0092 -0.7847         0.7498            0.3784
     train 2017-21, test 2026      t1    359       187     0.0084      0.0129     -0.0071    0.0199   0.0194  1.0275         0.7382            0.3231
       walk-forward 2019-2026 ratchet   3013      1625     0.0213      0.0078      0.0187   -0.0109   0.0059 -1.8471         0.5999            0.3727
train 2017-21, test 2022-2025 ratchet   1599       841     0.0176      0.0075      0.0256   -0.0181   0.0107 -1.6903         0.7498            0.3784
     train 2017-21, test 2026 ratchet    359       187     0.0176      0.0490      0.0273    0.0217   0.0212  1.0232         0.7382            0.3231
       walk-forward 2019-2026    hold   3013      1625     0.0290      0.0174      0.0235   -0.0061   0.0046 -1.3292         0.5561            0.4042
train 2017-21, test 2022-2025    hold   1599       841     0.0238      0.0171      0.0290   -0.0119   0.0083 -1.4351         0.6354            0.4084
     train 2017-21, test 2026    hold    359       187     0.0238      0.0356      0.0387   -0.0031   0.0190 -0.1613         0.6156            0.3426
```
```
   exit                                                                                                           picks
     t1 near_t|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10|near_floor0.10
ratchet                 near_t|near_floor0.10|near_floor0.25|near_floor0.10|near_floor0.10|near_floor0.15|struct|struct
   hold           near_t|near_t_floor0.10|near_floor0.25|near_t_floor0.10|near_floor0.25|near_t_floor0.20|struct|struct
```

## H2. A maximum stop distance (cap or skip): NOT supported

```
        variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
         struct         0.4262         0.3807    0.3473  0.0577         0.0500    0.0198 2.0671           0.0172           0.0000     NaN
 struct_cap0.50         0.3738         0.4119    0.3417  0.0559         0.0479    0.0182 1.9463           0.0156          -0.0016 -0.8338
struct_skip0.50         0.3231         0.4412    0.3155  0.0641         0.0551    0.0184 1.9455           0.0158          -0.0067 -1.0917
 struct_cap0.75         0.4130         0.3846    0.3470  0.0573         0.0496    0.0200 2.0946           0.0174           0.0002  0.2903
struct_skip0.75         0.3875         0.3993    0.3412  0.0610         0.0530    0.0210 2.2178           0.0184          -0.0003 -0.0994
 struct_cap1.00         0.4226         0.3812    0.3473  0.0575         0.0499    0.0200 2.0838           0.0174           0.0001  1.3028
struct_skip1.00         0.4128         0.3863    0.3461  0.0591         0.0514    0.0210 2.1835           0.0183           0.0008  0.5843
 struct_cap1.25         0.4249         0.3812    0.3473  0.0575         0.0498    0.0197 2.0524           0.0171          -0.0001 -1.1403
struct_skip1.25         0.4206         0.3824    0.3474  0.0586         0.0510    0.0209 2.1726           0.0182           0.0009  1.2716
```

Only 60 of 3,591 trades (1.7%) have a structural stop beyond 1.0 ATR, so a cap at 1.0 or 1.25 cannot move the total.
Skipping those trades adds 0.001 ATR in sample (z 0.6 to 1.3); walk-forward it is slightly negative:

```
                       scheme    exit  n_oos  sessions  in_sample  oos_picked  oos_struct  oos_diff  diff_se  diff_z  oos_stop_rate  struct_stop_rate
       walk-forward 2019-2026      t1   3013      1625     0.0050      0.0033      0.0061   -0.0028   0.0023 -1.1925         0.3877            0.3727
train 2017-21, test 2022-2025      t1   1599       841     0.0023      0.0121      0.0139   -0.0018   0.0032 -0.5482         0.3965            0.3784
     train 2017-21, test 2026      t1    359       187     0.0023     -0.0025     -0.0071    0.0046   0.0112  0.4068         0.3426            0.3231
       walk-forward 2019-2026 ratchet   3013      1625     0.0205      0.0172      0.0187   -0.0015   0.0020 -0.7590         0.3792            0.3727
train 2017-21, test 2022-2025 ratchet   1599       841     0.0171      0.0207      0.0256   -0.0049   0.0042 -1.1704         0.3965            0.3784
     train 2017-21, test 2026 ratchet    359       187     0.0171      0.0254      0.0273   -0.0019   0.0132 -0.1424         0.3426            0.3231
       walk-forward 2019-2026    hold   3013      1625     0.0289      0.0223      0.0235   -0.0012   0.0022 -0.5381         0.4105            0.4042
train 2017-21, test 2022-2025    hold   1599       841     0.0253      0.0223      0.0290   -0.0067   0.0049 -1.3713         0.4272            0.4084
     train 2017-21, test 2026    hold    359       187     0.0253      0.0331      0.0387   -0.0056   0.0137 -0.4077         0.3642            0.3426
```

## H3. A pure volatility stop (k x ATR): NOT supported

```
variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
 struct         0.4262         0.3807    0.3473  0.0577         0.0500    0.0198 2.0671           0.0172           0.0000     NaN
atr0.15         0.1500         0.6711    0.2437  0.1145         0.0969    0.0172 2.4453           0.0145          -0.0027 -0.4454
atr0.20         0.2000         0.5996    0.2788  0.0860         0.0728    0.0172 2.2120           0.0146          -0.0026 -0.5113
atr0.25         0.2500         0.5299    0.3069  0.0708         0.0602    0.0177 2.1147           0.0151          -0.0021 -0.4704
atr0.30         0.3000         0.4684    0.3280  0.0563         0.0475    0.0169 1.9140           0.0143          -0.0029 -0.7312
atr0.35         0.3500         0.4202    0.3383  0.0390         0.0315    0.0137 1.4860           0.0110          -0.0062 -1.7298
atr0.40         0.4000         0.3698    0.3467  0.0362         0.0296    0.0145 1.5265           0.0118          -0.0054 -1.5778
atr0.50         0.5000         0.2918    0.3542  0.0203         0.0150    0.0102 1.0232           0.0075          -0.0097 -2.9536
atr0.60         0.6000         0.2192    0.3617  0.0197         0.0153    0.0118 1.1507           0.0092          -0.0080 -2.2667
atr0.75         0.7500         0.1367    0.3693  0.0213         0.0177    0.0159 1.5003           0.0133          -0.0039 -0.8915
atr1.00         1.0000         0.0629    0.3706  0.0124         0.0097    0.0124 1.1260           0.0097          -0.0075 -1.5121
atr1.50         1.5000         0.0148    0.3712  0.0071         0.0053    0.0106 0.9453           0.0080          -0.0092 -1.7228
```

No k beats the structural stop in ATR. 0.15 to 0.30 ATR are within noise of it (-0.002 to -0.003, z about -0.5) with far
more stop-outs (47% to 67%); 0.35 to 0.60 are worse (z -1.6 to -3.0). Walk-forward:

```
                       scheme    exit  n_oos  sessions  in_sample  oos_picked  oos_struct  oos_diff  diff_se  diff_z  oos_stop_rate  struct_stop_rate
       walk-forward 2019-2026      t1   3013      1625     0.0072      0.0051      0.0061   -0.0011   0.0054 -0.1999         0.6269            0.3727
train 2017-21, test 2022-2025      t1   1599       841     0.0064      0.0056      0.0139   -0.0083   0.0082 -1.0092         0.6785            0.3784
     train 2017-21, test 2026      t1    359       187     0.0064      0.0075     -0.0071    0.0146   0.0177  0.8236         0.6713            0.3231
       walk-forward 2019-2026 ratchet   3013      1625     0.0203      0.0079      0.0187   -0.0108   0.0052 -2.0695         0.4985            0.3727
train 2017-21, test 2022-2025 ratchet   1599       841     0.0159      0.0107      0.0256   -0.0149   0.0094 -1.5795         0.6785            0.3784
     train 2017-21, test 2026 ratchet    359       187     0.0159      0.0519      0.0273    0.0246   0.0174  1.4166         0.6713            0.3231
       walk-forward 2019-2026    hold   3013      1625     0.0278      0.0181      0.0235   -0.0054   0.0038 -1.4202         0.4368            0.4042
train 2017-21, test 2022-2025    hold   1599       841     0.0226      0.0121      0.0290   -0.0170   0.0094 -1.8031         0.6648            0.4084
     train 2017-21, test 2026    hold    359       187     0.0226      0.0500      0.0387    0.0112   0.0180  0.6261         0.6490            0.3426
```
```
   exit                                                          picks
     t1 atr0.15|atr0.15|atr0.15|atr0.15|atr0.15|atr0.15|atr0.15|struct
ratchet   struct|atr0.15|atr0.75|atr0.15|atr0.15|atr0.15|struct|struct
   hold    struct|atr0.30|atr0.75|atr0.20|atr0.25|struct|struct|struct
```

The picked k x ATR stop loses 0.011 ATR a trade to the structural stop out of sample on the ratchet exit (z -2.1).
In 2026 alone (359 trades, 187 sessions) tight stops did better than structural (+0.01 to +0.02 ATR, z 0.6 to 1.4): one year, not significant.
In R, after 1 cent, a tight stop looks better (0.15 ATR: 0.097 R against 0.050 R) only because R divides by a smaller
risk; the difference is not significant (z 1.5) and assumes stops fill exactly at the stop price. Walk-forward on net R:

```
                       scheme   family    exit  n_oos  oos_R_net_picked  oos_R_net_struct  oos_diff  diff_z  oos_stop_rate
       walk-forward 2019-2026      ALL      t1   3013            0.0189            0.0207   -0.0019 -0.0225         0.7103
train 2017-21, test 2022-2026      ALL      t1   1958           -0.0518            0.0327   -0.0845 -0.6265         0.8703
       walk-forward 2019-2026 H1_floor      t1   3013            0.0355            0.0207    0.0147  0.1789         0.7783
train 2017-21, test 2022-2026 H1_floor      t1   1958           -0.0518            0.0327   -0.0845 -0.6265         0.8703
       walk-forward 2019-2026   H3_atr      t1   3013            0.0135            0.0207   -0.0073 -0.3002         0.6004
train 2017-21, test 2022-2026   H3_atr      t1   1958            0.0273            0.0327   -0.0055 -0.1716         0.6772
       walk-forward 2019-2026      ALL ratchet   3013            0.0354            0.0535   -0.0182 -0.2597         0.7783
train 2017-21, test 2022-2026      ALL ratchet   1958            0.1233            0.0691    0.0542  0.8674         0.7477
       walk-forward 2019-2026 H1_floor ratchet   3013            0.0354            0.0535   -0.0182 -0.2597         0.7783
train 2017-21, test 2022-2026 H1_floor ratchet   1958            0.1233            0.0691    0.0542  0.8674         0.7477
       walk-forward 2019-2026   H3_atr ratchet   3013            0.0946            0.0535    0.0410  1.2035         0.6684
train 2017-21, test 2022-2026   H3_atr ratchet   1958            0.1094            0.0691    0.0403  0.8758         0.6772
       walk-forward 2019-2026      ALL    hold   3013            0.0427            0.0619   -0.0192 -0.2993         0.8244
train 2017-21, test 2022-2026      ALL    hold   1958            0.1309            0.0764    0.0545  0.8366         0.8054
       walk-forward 2019-2026 H1_floor    hold   3013            0.0427            0.0619   -0.0192 -0.2993         0.8244
train 2017-21, test 2022-2026 H1_floor    hold   1958            0.1309            0.0764    0.0545  0.8366         0.8054
       walk-forward 2019-2026   H3_atr    hold   3013            0.0895            0.0619    0.0276  0.7736         0.7222
train 2017-21, test 2022-2026   H3_atr    hold   1958            0.1119            0.0764    0.0355  0.7296         0.7339
```

## H4. A stop that depends on context at entry: NOT supported

Context stops as single rules (reward-to-risk to T1 fixed at 0.5 to 3, session extreme so far, tighter or wider of
structural and session extreme; ratchet exit):

```
               variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
                struct         0.4262         0.3807    0.3473  0.0577         0.0500    0.0198 2.0671           0.0172           0.0000     NaN
           rr0.5_to_t1         1.0688         0.1288    0.3543  0.0178         0.0141    0.0094 0.8709           0.0068          -0.0105 -2.2236
           rr1.0_to_t1         0.5347         0.3222    0.3149  0.0300         0.0228    0.0110 1.1331           0.0083          -0.0089 -2.2441
           rr1.5_to_t1         0.3572         0.4487    0.2780  0.0598         0.0492    0.0157 1.7752           0.0131          -0.0042 -0.9863
           rr2.0_to_t1         0.2691         0.5303    0.2534  0.0846         0.0709    0.0156 1.8744           0.0129          -0.0043 -0.9451
           rr3.0_to_t1         0.1850         0.6404    0.2174  0.0928         0.0744    0.0125 1.6855           0.0099          -0.0074 -1.3602
          sess_extreme         0.2956         0.5091    0.3088  0.0773         0.0657    0.0173 2.0018           0.0146          -0.0026 -0.6508
sess_extreme_floor0.10         0.2965         0.5068    0.3105  0.0832         0.0719    0.0180 2.0782           0.0153          -0.0019 -0.4795
sess_extreme_floor0.25         0.3322         0.4553    0.3292  0.0574         0.0487    0.0162 1.8092           0.0136          -0.0036 -1.0144
tighter_of_struct_sess         0.2840         0.5191    0.3088  0.0881         0.0765    0.0190 2.2196           0.0164          -0.0008 -0.2127
  wider_of_struct_sess         0.4387         0.3684    0.3489  0.0527         0.0454    0.0188 1.9411           0.0161          -0.0011 -1.2074
```
```
                       scheme    exit  n_oos  sessions  in_sample  oos_picked  oos_struct  oos_diff  diff_se  diff_z  oos_stop_rate  struct_stop_rate
       walk-forward 2019-2026      t1   3013      1625     0.0071      0.0083      0.0061    0.0022   0.0037  0.5830         0.5138            0.3727
train 2017-21, test 2022-2025      t1   1599       841     0.0060      0.0109      0.0139   -0.0030   0.0053 -0.5706         0.5266            0.3784
     train 2017-21, test 2026      t1    359       187     0.0060     -0.0046     -0.0071    0.0025   0.0109  0.2266         0.4791            0.3231
       walk-forward 2019-2026 ratchet   3013      1625     0.0207      0.0164      0.0187   -0.0023   0.0035 -0.6462         0.4637            0.3727
train 2017-21, test 2022-2025 ratchet   1599       841     0.0170      0.0187      0.0256   -0.0069   0.0061 -1.1256         0.5266            0.3784
     train 2017-21, test 2026 ratchet    359       187     0.0170      0.0297      0.0273    0.0024   0.0113  0.2140         0.4791            0.3231
       walk-forward 2019-2026    hold   3013      1625     0.0286      0.0206      0.0235   -0.0029   0.0038 -0.7567         0.5068            0.4042
train 2017-21, test 2022-2025    hold   1599       841     0.0239      0.0195      0.0290   -0.0095   0.0065 -1.4587         0.5741            0.4084
     train 2017-21, test 2026    hold    359       187     0.0239      0.0302      0.0387   -0.0085   0.0148 -0.5736         0.5070            0.3426
```

Conditional rule: split trades by one feature known at entry (trigger-to-T1 distance, entry minute, range so far, structural
stop distance; 2 or 3 bins at training quantiles), pick the best of 12 stops per bin on the training years, apply to the test year:

```
                            scheme    exit                  rule  bins  n_oos  is_atr  oos_atr  oos_struct  diff_vs_struct  diff_vs_struct_z  diff_vs_single  diff_vs_single_z
       expanding_by_year_2019-2026      t1 single_best_from_menu     1   3013  0.0049   0.0025      0.0061         -0.0037           -1.0044          0.0000               NaN
       expanding_by_year_2019-2026      t1     by_trig_to_t1_atr     2   3013  0.0068   0.0028      0.0061         -0.0034           -0.8052          0.0003            0.1115
       expanding_by_year_2019-2026      t1     by_trig_to_t1_atr     3   3013  0.0093   0.0044      0.0061         -0.0018           -0.4963          0.0019            0.7019
       expanding_by_year_2019-2026      t1          by_entry_min     2   3013  0.0073   0.0045      0.0061         -0.0016           -0.4033          0.0020            0.6816
       expanding_by_year_2019-2026      t1          by_entry_min     3   3013  0.0076   0.0020      0.0061         -0.0041           -1.0156         -0.0004           -0.1269
       expanding_by_year_2019-2026      t1   by_range_so_far_atr     2   3013  0.0079   0.0035      0.0061         -0.0026           -0.5508          0.0011            0.3365
       expanding_by_year_2019-2026      t1   by_range_so_far_atr     3   3013  0.0087   0.0056      0.0061         -0.0005           -0.1157          0.0031            1.0277
       expanding_by_year_2019-2026      t1    by_struct_stop_atr     2   3013  0.0102   0.0063      0.0061          0.0001            0.0354          0.0038            1.0953
       expanding_by_year_2019-2026      t1    by_struct_stop_atr     3   3013  0.0084   0.0034      0.0061         -0.0028           -0.6711          0.0009            0.2997
fixed_train2017-2021_test2022-2026      t1 single_best_from_menu     1   1958  0.0024   0.0071      0.0100         -0.0029           -0.5224          0.0000               NaN
fixed_train2017-2021_test2022-2026      t1     by_trig_to_t1_atr     2   1958  0.0035   0.0056      0.0100         -0.0044           -0.7292         -0.0015           -0.5917
fixed_train2017-2021_test2022-2026      t1     by_trig_to_t1_atr     3   1958  0.0078   0.0058      0.0100         -0.0042           -0.8319         -0.0013           -0.6372
fixed_train2017-2021_test2022-2026      t1          by_entry_min     2   1958  0.0050   0.0072      0.0100         -0.0028           -0.4823          0.0001            0.0292
fixed_train2017-2021_test2022-2026      t1          by_entry_min     3   1958  0.0047   0.0051      0.0100         -0.0049           -0.7660         -0.0020           -0.6076
fixed_train2017-2021_test2022-2026      t1   by_range_so_far_atr     2   1958  0.0061   0.0052      0.0100         -0.0048           -0.7513         -0.0019           -0.6241
fixed_train2017-2021_test2022-2026      t1   by_range_so_far_atr     3   1958  0.0057   0.0061      0.0100         -0.0039           -0.6463         -0.0010           -0.4084
fixed_train2017-2021_test2022-2026      t1    by_struct_stop_atr     2   1958  0.0076   0.0059      0.0100         -0.0041           -0.6639         -0.0012           -0.4367
fixed_train2017-2021_test2022-2026      t1    by_struct_stop_atr     3   1958  0.0070   0.0062      0.0100         -0.0038           -0.6414         -0.0009           -0.4277
       expanding_by_year_2019-2026 ratchet single_best_from_menu     1   3013  0.0198   0.0124      0.0187         -0.0063           -1.8861          0.0000               NaN
       expanding_by_year_2019-2026 ratchet     by_trig_to_t1_atr     2   3013  0.0215   0.0088      0.0187         -0.0100           -2.5826         -0.0036           -1.1453
       expanding_by_year_2019-2026 ratchet     by_trig_to_t1_atr     3   3013  0.0235   0.0164      0.0187         -0.0023           -0.6116          0.0040            1.1327
       expanding_by_year_2019-2026 ratchet          by_entry_min     2   3013  0.0217   0.0138      0.0187         -0.0049           -1.3073          0.0014            0.4153
       expanding_by_year_2019-2026 ratchet          by_entry_min     3   3013  0.0236   0.0090      0.0187         -0.0097           -2.0247         -0.0034           -0.8605
       expanding_by_year_2019-2026 ratchet   by_range_so_far_atr     2   3013  0.0224   0.0126      0.0187         -0.0061           -1.6232          0.0002            0.0565
       expanding_by_year_2019-2026 ratchet   by_range_so_far_atr     3   3013  0.0236   0.0145      0.0187         -0.0042           -1.0626          0.0021            0.4798
       expanding_by_year_2019-2026 ratchet    by_struct_stop_atr     2   3013  0.0264   0.0187      0.0187         -0.0000           -0.0022          0.0063            1.6676
       expanding_by_year_2019-2026 ratchet    by_struct_stop_atr     3   3013  0.0235   0.0138      0.0187         -0.0049           -1.3140          0.0015            0.4697
fixed_train2017-2021_test2022-2026 ratchet single_best_from_menu     1   1958  0.0140   0.0208      0.0259         -0.0051           -0.8115          0.0000               NaN
fixed_train2017-2021_test2022-2026 ratchet     by_trig_to_t1_atr     2   1958  0.0149   0.0191      0.0259         -0.0068           -1.3814         -0.0017           -0.2915
fixed_train2017-2021_test2022-2026 ratchet     by_trig_to_t1_atr     3   1958  0.0194   0.0205      0.0259         -0.0054           -0.9949         -0.0003           -0.1222
fixed_train2017-2021_test2022-2026 ratchet          by_entry_min     2   1958  0.0166   0.0236      0.0259         -0.0023           -0.4447          0.0028            0.8102
fixed_train2017-2021_test2022-2026 ratchet          by_entry_min     3   1958  0.0175   0.0171      0.0259         -0.0088           -1.1906         -0.0037           -0.6242
fixed_train2017-2021_test2022-2026 ratchet   by_range_so_far_atr     2   1958  0.0169   0.0199      0.0259         -0.0060           -1.2894         -0.0009           -0.1414
fixed_train2017-2021_test2022-2026 ratchet   by_range_so_far_atr     3   1958  0.0178   0.0205      0.0259         -0.0055           -0.9451         -0.0004           -0.0573
fixed_train2017-2021_test2022-2026 ratchet    by_struct_stop_atr     2   1958  0.0219   0.0239      0.0259         -0.0021           -0.3885          0.0030            0.4078
fixed_train2017-2021_test2022-2026 ratchet    by_struct_stop_atr     3   1958  0.0189   0.0213      0.0259         -0.0046           -0.9403          0.0005            0.0720
       expanding_by_year_2019-2026    hold single_best_from_menu     1   3013  0.0279   0.0187      0.0235         -0.0048           -1.5068          0.0000               NaN
       expanding_by_year_2019-2026    hold     by_trig_to_t1_atr     2   3013  0.0291   0.0192      0.0235         -0.0042           -1.2160          0.0005            0.1694
       expanding_by_year_2019-2026    hold     by_trig_to_t1_atr     3   3013  0.0331   0.0217      0.0235         -0.0018           -0.4261          0.0030            0.7664
       expanding_by_year_2019-2026    hold          by_entry_min     2   3013  0.0316   0.0194      0.0235         -0.0041           -0.9417          0.0007            0.1543
       expanding_by_year_2019-2026    hold          by_entry_min     3   3013  0.0329   0.0166      0.0235         -0.0069           -1.4519         -0.0021           -0.4786
       expanding_by_year_2019-2026    hold   by_range_so_far_atr     2   3013  0.0300   0.0170      0.0235         -0.0064           -1.4109         -0.0017           -0.4059
       expanding_by_year_2019-2026    hold   by_range_so_far_atr     3   3013  0.0320   0.0172      0.0235         -0.0063           -1.5736         -0.0015           -0.3724
       expanding_by_year_2019-2026    hold    by_struct_stop_atr     2   3013  0.0342   0.0234      0.0235         -0.0001           -0.0226          0.0047            1.2472
       expanding_by_year_2019-2026    hold    by_struct_stop_atr     3   3013  0.0321   0.0207      0.0235         -0.0028           -0.6980          0.0020            0.4915
fixed_train2017-2021_test2022-2026    hold single_best_from_menu     1   1958  0.0217   0.0208      0.0308         -0.0100           -1.3745          0.0000               NaN
fixed_train2017-2021_test2022-2026    hold     by_trig_to_t1_atr     2   1958  0.0225   0.0135      0.0308         -0.0173           -2.1814         -0.0073           -1.8728
fixed_train2017-2021_test2022-2026    hold     by_trig_to_t1_atr     3   1958  0.0286   0.0230      0.0308         -0.0078           -1.2886          0.0022            0.6404
fixed_train2017-2021_test2022-2026    hold          by_entry_min     2   1958  0.0273   0.0247      0.0308         -0.0061           -0.9771          0.0039            1.0431
fixed_train2017-2021_test2022-2026    hold          by_entry_min     3   1958  0.0260   0.0211      0.0308         -0.0097           -1.2463          0.0003            0.0457
fixed_train2017-2021_test2022-2026    hold   by_range_so_far_atr     2   1958  0.0241   0.0250      0.0308         -0.0058           -0.9164          0.0042            0.4928
fixed_train2017-2021_test2022-2026    hold   by_range_so_far_atr     3   1958  0.0255   0.0237      0.0308         -0.0071           -1.1731          0.0029            0.3978
fixed_train2017-2021_test2022-2026    hold    by_struct_stop_atr     2   1958  0.0301   0.0288      0.0308         -0.0020           -0.4077          0.0080            0.9604
fixed_train2017-2021_test2022-2026    hold    by_struct_stop_atr     3   1958  0.0271   0.0309      0.0308          0.0000            0.0088          0.0101            1.2520
```

In sample every conditional rule looks better than the single best stop (as it must); out of sample none beats the
structural stop (best: 0.0187 against 0.0187 on ratchet) and most are worse.

## H5. Stopped, then right

Share of stopped trades that went on to touch T1 the same session, by stop distance (pure k x ATR stop):

```
 stop_atr    n  stopped_before_t1  stop_out_rate  stopped_then_t1_share  stopped_then_t1_later_bar_share  stopped_then_right_pct_of_all  t1_before_stop_share  sessions  no_stop_t1_reach
   0.0500 3591               3071         0.8552                 0.2947                           0.2921                         0.2520                0.1192      1834            0.3712
   0.1000 3591               2687         0.7483                 0.2360                           0.2352                         0.1766                0.1947      1696            0.3712
   0.1500 3591               2410         0.6711                 0.1900                           0.1896                         0.1275                0.2437      1575            0.3712
   0.2000 3591               2153         0.5996                 0.1542                           0.1537                         0.0925                0.2788      1439            0.3712
   0.2500 3591               1903         0.5299                 0.1214                           0.1214                         0.0643                0.3069      1301            0.3712
   0.3000 3591               1682         0.4684                 0.0922                           0.0922                         0.0432                0.3280      1178            0.3712
   0.3500 3591               1509         0.4202                 0.0782                           0.0782                         0.0329                0.3383      1069            0.3712
   0.4000 3591               1328         0.3698                 0.0663                           0.0663                         0.0245                0.3467       957            0.3712
   0.5000 3591               1048         0.2918                 0.0582                           0.0582                         0.0170                0.3542       787            0.3712
   0.6000 3591                787         0.2192                 0.0432                           0.0432                         0.0095                0.3617       608            0.3712
   0.7500 3591                491         0.1367                 0.0143                           0.0143                         0.0019                0.3693       390            0.3712
   1.0000 3591                226         0.0629                 0.0088                           0.0088                         0.0006                0.3706       185            0.3712
   1.2500 3591                113         0.0315                 0.0000                           0.0000                         0.0000                0.3712        95            0.3712
   1.5000 3591                 53         0.0148                 0.0000                           0.0000                         0.0000                0.3712        43            0.3712
   2.0000 3591                 13         0.0036                 0.0000                           0.0000                         0.0000                0.3712        11            0.3712
```
```
 stop_atr  2017-2021  2022-2025   2026
   0.1000     0.2479     0.2201 0.2528
   0.1500     0.1983     0.1797 0.1992
   0.2500     0.1297     0.1159 0.1088
   0.3500     0.0873     0.0728 0.0616
   0.5000     0.0643     0.0535 0.0505
   0.7500     0.0229     0.0090 0.0000
   1.0000     0.0180     0.0000 0.0000
   1.5000     0.0000     0.0000 0.0000
```

The share falls steadily: 29% at 0.05 ATR, 24% at 0.10, 19% at 0.15, 12% at 0.25, 8% at 0.35, 6% at 0.50, 1% at 0.75,
zero from 1.25. There is no earlier distance at which it stops falling, and the shape is the same in all three windows.
For trades that do reach T1, the adverse move before T1 has a median of 0.09 ATR and a 90th percentile of 0.33 ATR.
Under the structural stop as published, 86 of 1,367 stop-outs (6.3%) later reached T1; the median structural stop-out
comes 66 minutes after the fill and 1% come within 3 minutes. The structural stop binned by its own distance:

```
struct_stop_atr    n  sessions  stop_out_rate  t1_before_stop  stopped_then_t1_share  t1_atr  ratchet_atr  hold_atr  ratchet_R  ratchet_atr_z
        (0,0.1]    6         6         1.0000          0.0000                 0.1667 -0.0900      -0.0900   -0.0900    -1.0000       -55.1232
     (0.1,0.15]   70        68         0.6857          0.1714                 0.0417  0.0104       0.0137    0.0170     0.0705         0.4252
     (0.15,0.2]  210       199         0.6286          0.2095                 0.0606  0.0130       0.0218    0.0151     0.1237         0.9371
     (0.2,0.25]  344       312         0.5494          0.2645                 0.0794  0.0046       0.0173    0.0162     0.0734         0.9071
    (0.25,0.35]  897       744         0.4560          0.3110                 0.0562  0.0073       0.0224    0.0262     0.0789         1.5246
     (0.35,0.5] 1034       829         0.3346          0.3694                 0.0636  0.0077       0.0156    0.0233     0.0419         1.0640
     (0.5,0.75]  777       624         0.2613          0.4260                 0.0739  0.0042       0.0296    0.0410     0.0506         1.3076
     (0.75,1.0]  193       175         0.1606          0.4301                 0.0000 -0.0038       0.0198    0.0287     0.0270         0.4337
      (1.0,1.5]   56        53         0.0536          0.4107                 0.0000 -0.0469      -0.0433   -0.0186    -0.0266        -0.5330
       (1.5,99]    4         4         0.0000          0.5000                 0.0000 -0.1694      -0.0839   -0.0750    -0.0579        -0.2157
```

"Stopped then right" is real for tight stops, but it is not where the money goes: moving a stop from 0.25 to 0.50 ATR
rescues about 5 trades in 100 for T1 and doubles the loss on the 29 in 100 that still stop.

## Extra: can an early drawdown tell you to get out? (stop-out advisory, `advisory.py`)

```
 minute pnl_frac_of_risk    n  sessions  later_stopped  later_t1  cont_ratchet_atr  cont_ratchet_z  cont_hold_atr  cont_hold_z
      5       (-9,-0.75]   21        21         1.0000    0.0000           -0.0492        -11.0313        -0.0492     -11.0313
      5     (-0.75,-0.5]  101        93         0.7030    0.1485            0.0859          2.2792         0.0834       2.1621
      5     (-0.5,-0.25]  362       328         0.6409    0.1823           -0.0282         -1.4752        -0.0238      -1.1409
      5        (-0.25,0] 1276      1018         0.3801    0.3072            0.0288          2.0294         0.0325       2.1356
      5         (0,0.25] 1265       974         0.3004    0.3810            0.0234          1.5882         0.0333       2.0848
      5       (0.25,0.5]  350       316         0.3600    0.4286            0.0006          0.0234        -0.0062      -0.2140
      5          (0.5,9]  110       106         0.2636    0.5364            0.0770          1.5051         0.0589       1.0955
     10       (-9,-0.75]   43        40         0.9070    0.0000           -0.0268         -1.5999        -0.0268      -1.5999
     10     (-0.75,-0.5]  177       166         0.7740    0.0904            0.0072          0.3128         0.0046       0.1982
     10     (-0.5,-0.25]  473       422         0.5877    0.2199            0.0234          1.1441         0.0248       1.1635
     10        (-0.25,0]  989       826         0.3832    0.2730            0.0068          0.4739         0.0134       0.8571
     10         (0,0.25]  973       782         0.2857    0.3762            0.0255          1.5033         0.0271       1.4879
     10       (0.25,0.5]  471       407         0.2611    0.4586            0.0217          0.9812         0.0352       1.4994
     10          (0.5,9]  222       205         0.2432    0.5000            0.0517          1.3917         0.0473       1.2143
     15       (-9,-0.75]   69        67         0.8986    0.0290           -0.0015         -0.0551        -0.0029      -0.1058
     15     (-0.75,-0.5]  223       210         0.7265    0.1345            0.0153          0.7049         0.0115       0.5080
     15     (-0.5,-0.25]  450       408         0.5667    0.2022           -0.0001         -0.0053         0.0059       0.3001
     15        (-0.25,0]  863       719         0.3882    0.2514           -0.0027         -0.1701         0.0004       0.0238
     15         (0,0.25]  834       694         0.2770    0.3669            0.0238          1.3581         0.0207       1.1256
     15       (0.25,0.5]  466       406         0.2468    0.4528            0.0822          3.3921         0.0908       3.5909
     15          (0.5,9]  299       269         0.1906    0.5117            0.0491          1.8754         0.0475       1.7361
     30       (-9,-0.75]   64        63         0.8906    0.0312           -0.0157         -0.6422        -0.0198      -0.8278
     30     (-0.75,-0.5]  258       237         0.7403    0.0814            0.0018          0.0854        -0.0000      -0.0008
     30     (-0.5,-0.25]  408       378         0.5049    0.1936            0.0263          1.2590         0.0333       1.5135
     30        (-0.25,0]  631       542         0.3708    0.2377            0.0008          0.0465         0.0005       0.0287
     30         (0,0.25]  626       535         0.2508    0.3195            0.0074          0.4098         0.0025       0.1311
     30       (0.25,0.5]  405       357         0.2025    0.4519            0.0618          2.5610         0.0701       2.8285
     30          (0.5,9]  422       359         0.1872    0.4645            0.0287          1.2893         0.0341       1.4705
     60       (-9,-0.75]   60        57         0.9167    0.0167           -0.0014         -0.0359        -0.0014      -0.0359
     60     (-0.75,-0.5]  214       195         0.7243    0.0701           -0.0152         -0.6022        -0.0146      -0.5737
     60     (-0.5,-0.25]  376       337         0.4521    0.1330            0.0061          0.3135         0.0111       0.5415
     60        (-0.25,0]  436       397         0.3119    0.1927            0.0050          0.2442         0.0002       0.0111
     60         (0,0.25]  434       377         0.1866    0.3226            0.0426          1.9902         0.0409       1.8522
     60       (0.25,0.5]  357       327         0.2017    0.4062            0.0214          0.9353         0.0251       1.0492
     60          (0.5,9]  447       387         0.1454    0.3982            0.0092          0.4592         0.0060       0.2899
```

A trade that is down more than half its risk ten minutes in is stopped 77% to 91% of the time (base rate 38%), so the
state is a good stop-out warning. But the value of staying in from that price is about zero, not negative, so exiting
early does not make money. Walk-forward over 15 bail rules:

```
   exit  n_oos  sessions  oos_atr_picked  oos_z  oos_atr_struct  oos_diff  diff_se  diff_z                                                                                                                              picks
     t1   3013      1625          0.0061 0.7626          0.0061   -0.0001   0.0021 -0.0460 bail_min5_f0.25|bail_min30_f0.25|bail_min30_f0.25|bail_min30_f0.25|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5
ratchet   3013      1625          0.0176 1.7295          0.0187   -0.0011   0.0021 -0.5119    bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min5_f0.25|bail_min60_f0.5
   hold   3013      1625          0.0224 1.9780          0.0235   -0.0010   0.0020 -0.5165    bail_min5_f0.25|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5|bail_min60_f0.5
```

## Robustness

Raw stored highs and lows instead of the production touch rule (3,592 trades), walk-forward by year:

```
              family    exit  n_oos  oos_atr_picked  oos_atr_struct  oos_diff  diff_z  oos_stop_rate  struct_stop_rate
            H1_floor      t1   3014          0.0059          0.0052    0.0007  0.1076         0.7282            0.3743
            H1_floor ratchet   3014          0.0050          0.0143   -0.0093 -1.5865         0.6011            0.3743
            H1_floor    hold   3014          0.0123          0.0209   -0.0086 -1.6285         0.5729            0.4074
H1_struct_floor_only      t1   3014          0.0052          0.0052    0.0000     NaN         0.3743            0.3743
H1_struct_floor_only ratchet   3014          0.0141          0.0143   -0.0001 -2.9619         0.3743            0.3743
H1_struct_floor_only    hold   3014          0.0208          0.0209   -0.0001 -2.9619         0.4074            0.4074
         H2_cap_skip      t1   3014          0.0025          0.0052   -0.0027 -1.1320         0.3889            0.3743
         H2_cap_skip ratchet   3014          0.0131          0.0143   -0.0011 -0.4455         0.3833            0.3743
         H2_cap_skip    hold   3014          0.0203          0.0209   -0.0006 -0.2882         0.4131            0.4074
              H3_atr      t1   3014          0.0062          0.0052    0.0010  0.1721         0.6699            0.3743
              H3_atr ratchet   3014          0.0083          0.0143   -0.0060 -1.1574         0.5461            0.3743
              H3_atr    hold   3014          0.0165          0.0209   -0.0044 -1.1098         0.4008            0.4074
    H4_context_stops      t1   3014          0.0077          0.0052    0.0025  0.6659         0.5149            0.3743
    H4_context_stops ratchet   3014          0.0147          0.0143    0.0005  0.1120         0.5149            0.3743
    H4_context_stops    hold   3014          0.0180          0.0209   -0.0029 -0.7641         0.5100            0.4074
                 ALL      t1   3014          0.0038          0.0052   -0.0014 -0.2354         0.6973            0.3743
                 ALL ratchet   3014          0.0063          0.0143   -0.0080 -1.4118         0.5689            0.3743
                 ALL    hold   3014          0.0120          0.0209   -0.0090 -2.2424         0.5106            0.4074
```

Live-style entry (fill AT the trigger on the first touch, 3,268 trades; the stop wins on the fill bar), walk-forward by year:

```
              family    exit  n_oos  oos_atr_picked  oos_atr_struct  oos_diff  diff_z  oos_stop_rate  struct_stop_rate
            H1_floor      t1   2739          0.0118          0.0107    0.0011  0.2150         0.6243            0.4440
            H1_floor ratchet   2739          0.0178          0.0202   -0.0024 -0.5068         0.5301            0.4440
            H1_floor    hold   2739          0.0195          0.0235   -0.0040 -0.7514         0.5721            0.4688
H1_struct_floor_only      t1   2739          0.0107          0.0107    0.0001  0.1270         0.4392            0.4440
H1_struct_floor_only ratchet   2739          0.0207          0.0202    0.0005  0.3029         0.4257            0.4440
H1_struct_floor_only    hold   2739          0.0238          0.0235    0.0003  0.1997         0.4498            0.4688
         H2_cap_skip      t1   2739          0.0083          0.0107   -0.0024 -0.7503         0.4669            0.4440
         H2_cap_skip ratchet   2739          0.0200          0.0202   -0.0003 -0.1626         0.4490            0.4440
         H2_cap_skip    hold   2739          0.0236          0.0235    0.0001  0.0544         0.4740            0.4688
              H3_atr      t1   2739          0.0118          0.0107    0.0011  0.2150         0.6243            0.4440
              H3_atr ratchet   2739          0.0208          0.0202    0.0006  0.1219         0.5630            0.4440
              H3_atr    hold   2739          0.0211          0.0235   -0.0024 -0.4441         0.5820            0.4688
    H4_context_stops      t1   2739          0.0094          0.0107   -0.0012 -0.3094         0.5714            0.4440
    H4_context_stops ratchet   2739          0.0151          0.0202   -0.0051 -1.1815         0.5093            0.4440
    H4_context_stops    hold   2739          0.0207          0.0235   -0.0028 -0.6753         0.5305            0.4688
                 ALL      t1   2739          0.0118          0.0107    0.0011  0.2150         0.6243            0.4440
                 ALL ratchet   2739          0.0180          0.0202   -0.0022 -0.4746         0.5305            0.4440
                 ALL    hold   2739          0.0197          0.0235   -0.0038 -0.7227         0.5725            0.4688
```
```
         variant  mean_stop_atr  stop_out_rate  t1_reach  mean_R  mean_R_net_1c  mean_atr  z_atr  mean_atr_net_1c  d_vs_struct_atr     d_z
          struct         0.3691         0.4544    0.2889  0.0654         0.0563    0.0218 2.2937           0.0191           0.0000     NaN
struct_floor0.15         0.3706         0.4507    0.2910  0.0720         0.0632    0.0226 2.3668           0.0199           0.0008  0.9176
struct_floor0.25         0.3871         0.4250    0.2977  0.0674         0.0595    0.0230 2.3700           0.0204           0.0013  0.7188
struct_floor0.35         0.4306         0.3727    0.3051  0.0500         0.0434    0.0210 2.1222           0.0184          -0.0007 -0.2949
struct_floor0.50         0.5353         0.2751    0.3161  0.0360         0.0310    0.0191 1.8485           0.0165          -0.0026 -0.6916
         atr0.25         0.2500         0.5502    0.2662  0.0927         0.0822    0.0232 2.6966           0.0205           0.0014  0.3170
         atr0.50         0.5000         0.3011    0.3136  0.0343         0.0291    0.0172 1.6913           0.0145          -0.0046 -1.1164
  near_floor0.10         0.1863         0.6769    0.2084  0.0888         0.0701    0.0099 1.3674           0.0073          -0.0119 -2.1973
```
```
struct_stop_atr   n  sessions  stop_out_rate  t1_before_stop  stopped_then_t1_share  t1_atr  ratchet_atr  hold_atr  ratchet_R  ratchet_atr_z
        (0,0.1]  28        27         0.8929          0.0714                 0.1600 -0.0293      -0.0447   -0.0447    -0.5069        -1.6432
     (0.1,0.15] 173       158         0.7572          0.1156                 0.1069 -0.0218      -0.0069   -0.0081    -0.0393        -0.3420
     (0.15,0.2] 321       286         0.6355          0.2274                 0.1176  0.0147       0.0277    0.0234     0.1634         1.3983
     (0.2,0.25] 443       394         0.5327          0.2551                 0.0763  0.0250       0.0262    0.0283     0.1149         1.5675
    (0.25,0.35] 876       707         0.4874          0.2900                 0.0703  0.0173       0.0273    0.0334     0.0927         1.7614
     (0.35,0.5] 780       631         0.3846          0.3321                 0.0733  0.0025       0.0050    0.0050     0.0090         0.2842
     (0.5,0.75] 496       406         0.2802          0.3548                 0.0504  0.0142       0.0526    0.0640     0.0895         1.7611
     (0.75,1.0] 117       108         0.1709          0.2991                 0.0000 -0.0426      -0.0005   -0.0057    -0.0046        -0.0089
      (1.0,1.5]  31        30         0.0968          0.3548                 0.0000 -0.0032      -0.0269   -0.0959    -0.0205        -0.2226
       (1.5,99]   3         3         0.0000          0.3333                 0.0000 -0.1158       0.0121    0.0121    -0.0056         0.0224
```

Same answer under both. With the live-style entry the 201 trades (6%) whose structural stop is within 0.15 ATR of the
trigger lose money (-0.007 and -0.045 ATR a trade on ratchet), and a 0.15 to 0.25 ATR floor is slightly positive
(+0.001, z 0.7 to 0.9; walk-forward +0.0005, z 0.3): not distinguishable from zero.

Live legs, 2026 (237 of the 311 filled legs have a map ATR; in-sample description only, different ladder and instant fill):

```
         bin  n  sessions  stop_first  t1_first  stopped_then_t1  stopped  mo_close_R  stopped_then_t1_share
 (0.0, 0.15] 21        15      0.6190    0.3333                5       13     -0.5946                 0.3846
(0.15, 0.25] 48        33      0.5000    0.4583                4       24     -0.1731                 0.1667
(0.25, 0.35] 40        30      0.2500    0.5250                2       10     -0.2639                 0.2000
 (0.35, 0.5] 63        44      0.1587    0.7143                1       10      0.1677                 0.1000
 (0.5, 0.75] 47        37      0.0851    0.6170                1        4      0.0655                 0.2500
(0.75, 99.0] 18        14      0.0556    0.6667                0        1     -0.0068                 0.0000
```

By symbol, side and year (ratchet, ATR per trade):

```
 group value  struct  struct_floor0.25  struct_floor0.50  near_floor0.10  fivemin_floor0.10  atr0.25  atr0.50  atr0.75  struct_skip1.00  tighter_of_struct_sess
  side  CALL  0.0219            0.0205            0.0166          0.0182             0.0137   0.0195   0.0133   0.0243           0.0231                  0.0216
  side   PUT  0.0180            0.0172            0.0075          0.0145             0.0077   0.0161   0.0074   0.0086           0.0184                  0.0168
symbol   IWM -0.0026           -0.0052           -0.0069         -0.0010            -0.0039   0.0032  -0.0096  -0.0096          -0.0002                  0.0021
symbol   QQQ  0.0246            0.0248            0.0159          0.0226             0.0126   0.0220   0.0162   0.0262           0.0250                  0.0188
symbol   SPY  0.0390            0.0380            0.0276          0.0277             0.0240   0.0286   0.0248   0.0319           0.0384                  0.0382
  year  2017  0.0591            0.0528            0.0587          0.0659             0.0472   0.0496   0.0510   0.0757           0.0587                  0.0416
  year  2018  0.0057           -0.0010           -0.0053         -0.0072            -0.0094  -0.0112  -0.0060  -0.0106           0.0065                  0.0132
  year  2019  0.0191            0.0242            0.0208          0.0395             0.0379   0.0388   0.0222   0.0300           0.0262                  0.0343
  year  2020  0.0002            0.0034           -0.0049         -0.0096            -0.0008   0.0145  -0.0005   0.0084           0.0065                  0.0005
  year  2021 -0.0024           -0.0089           -0.0304          0.0174             0.0004  -0.0048  -0.0373  -0.0334           0.0008                  0.0053
  year  2022  0.0145            0.0139            0.0022          0.0313             0.0320   0.0352   0.0090   0.0043           0.0122                  0.0258
  year  2023  0.0368            0.0358            0.0292         -0.0104            -0.0132   0.0037   0.0266   0.0269           0.0295                  0.0254
  year  2024  0.0315            0.0341            0.0242          0.0104            -0.0059   0.0097   0.0135   0.0366           0.0283                  0.0031
  year  2025  0.0214            0.0187            0.0113         -0.0041            -0.0080   0.0084   0.0067   0.0177           0.0234                  0.0187
  year  2026  0.0273            0.0286            0.0331          0.0490             0.0403   0.0468   0.0352   0.0328           0.0305                  0.0297
```

## What to ship, and how sure

Keep the structural stop as the brief publishes it. Do not add a floor, a cap, a volatility stop or a conditional stop:
none is better out of sample on the exits that make money, and floors of 0.35 ATR and up (z -2.3 to -3.0), a 0.50 ATR
volatility stop (z -3.0) and the walk-forward-picked alternatives (z -1.6 to -2.4) are worse. The paired standard errors run up to about 0.007 ATR a trade, so an improvement larger
than about 0.015 ATR a trade from any of these families would have shown up; smaller differences (for example
structural against 0.25 ATR or against a 0.20-floored level stop) cannot be told apart. The edge being protected is
itself thin (ratchet 0.019 ATR a trade out of sample 2019-2026, z 1.8), so stop choice is not where more money is.
If a nearest-level stop is used anywhere (the monitor's fires), floor it at 0.10 to 0.25 ATR: that is the one place a
minimum distance helps.

Variants tried: 60 stop rules x 3 exits, 8 conditional rules + 1 benchmark x 3 exits x 2 schemes, 15 bail rules x 3 exits,
7 nearest-level floors; two robustness reruns of all 60. The one positive in-sample result (the floor on a nearest-level stop, z 2.3, the best of 6 floors) is not significant walk-forward and is exploratory.

Not run: slippage on stop fills (stops are assumed to fill at the stop price, or the open on a gap); stops that move
with time other than the ratchet; option-premium P&L (everything is in underlying ATR).

Files: `build.py`, `score.py`, `h1_near.py`, `advisory.py`, `live_check.py`, `make_result.py`; tables `variants_by_window*.csv`,
`wf_summary*.csv`, `wf_detail*.csv`, `h4_conditional*.csv`, `h5_*.csv`, `h1_near_*.csv`, `advisory_*.csv`, `breakdown_key_variants*.csv`,
`year_consistency*.csv`, `live_legs_by_stop_bin.csv`; trades and paths in `trades*.parquet`, `paths*.npz`.
