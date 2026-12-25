# KPI catalog

One definition per number. The Python versions are in `src/reporting/kpis.py`; the Power BI measures are generated
from `src/reporting/powerbi_model.py`.

| KPI | Definition | Use it for | Do not use it for |
|---|---|---|---|
| Discuss / Monitor | Athletes in that status on the review morning | Deciding who to check in with | Clearance or participation |
| Team mean score | Mean readiness of scored athletes that morning | Spotting a team-wide shift | Ranking athletes against each other |
| Surveys in | Share of athletes with a complete survey that morning | Judging how much to trust the board | Judging athletes |
| Alert rate | Monitor + Discuss athlete-days ÷ scored athlete-days | Watching staff workload | Measuring team health |
| Alert rate change | Last 7 days minus the 7 days before, in points | Noticing a trend | Attributing a cause |
| Real change rate | Test results outside the prediction interval ÷ evaluated results | Checking the rule; expect about 10% with nothing happening | Praising or flagging a test type |
| Disrupted days caught (recall) | Simulated disrupted days that were flagged | Comparing scoring designs | Any claim about real athletes |
| Flags that were right (precision) | Flags that fell on a disrupted day | Setting expectations with staff | Same |
| False flags per athlete-week | Flags on undisrupted days, per athlete per 7 days | Choosing an alert budget | Same |
| Performance index per 36 | Synthetic composite of box-score output per 36 minutes | Description only | Causal claims |

Days where an athlete is still *Building baseline* are excluded from scores and rates.
