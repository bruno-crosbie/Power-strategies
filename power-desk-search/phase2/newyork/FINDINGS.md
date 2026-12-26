# New York congestion-neutral virtuals: second-phase findings (working file)

## Data fault in the first-phase score (found 25 December 2026)
NYISO's hourly real-time archive for July 2026 lacks 19 days (1-18 and 20 July). The first phase scored them as zero gap. The 5-minute archive holds all 31 days. Hourly prices rebuilt from it match the hourly file to $0.0025/MWh on the 12 days present in both.
| 2025-01-01 to 2026-12-23 | Net | t | Passes 3.2 |
|---|---|---|---|
| As scored | $1,745k | 3.53 | yes |
| Frozen orders, prices filled | $1,824k | 3.199 | no, by 0.001 |
| Orders recomputed with filled prices | $1,703k | 3.12 | no |
