# NBA Trader V1.1 research report

No active model was replaced. These are retrospective EXPERIMENTAL challengers, not production-ready promotions.
The existing CLI continues using V1 and the separate V3 benchmark. Research artifacts use a separate format and cannot be activated with the production registry command.

## Evaluation

Whole game dates separate fit, selection, residual estimation, calibration and testing. Target-specific challengers are chosen by selection MAE, never test MAE. Training inputs from learned upstream components are out-of-time predictions. Exact per-stage boundaries are in `chronology.json`.
The two refit origins are retrospective, not a prospective walk-forward deployment. The historical block is playoff-heavy; the current block is only three dates. Neither is enough to establish stable superiority.
Both folds fail the existing minimum 500 test-row and 500 calibration-row requirements: historical 369/270; current 483/450. Prop-specific MAE/Brier/ECE gate outcomes are in `promotion_review.json`. No model is promoted.
New regressors use 60 boosting iterations and 15 leaves. Paired feature/weight experiments use identical settings and rows. Frozen V1 uses its original settings; differences against V1 cannot be attributed solely to refitting.

### historical

| Block | Start | End | Player appearances |
|---|---|---|---:|
| fit | 2023-12-02 | 2026-04-15 | 58997 |
| selection | 2026-04-17 | 2026-04-30 | 933 |
| residual_bank | 2026-05-01 | 2026-05-07 | 293 |
| calibration | 2026-05-08 | 2026-05-15 | 270 |
| test | 2026-05-17 | 2026-06-13 | 369 |
### current

| Block | Start | End | Player appearances |
|---|---|---|---:|
| fit | 2023-12-02 | 2026-10-26 | 61910 |
| selection | 2026-10-27 | 2026-11-02 | 1093 |
| residual_bank | 2026-11-04 | 2026-11-05 | 329 |
| calibration | 2026-11-06 | 2026-11-08 | 450 |
| test | 2026-11-09 | 2026-11-11 | 483 |

## Prop and component comparisons

Lower MAE, Brier and ECE are better. Brier/ECE use the incumbent’s fixed half-point grid on identical rows. Challenger calibration uses only its calibration block; incumbent calibration remains frozen. Current-season high lines outside the grid have not been validated.

### historical

| Target | Selection winner | V1 MAE | Challenger MAE | Δ MAE | V1 Brier | Challenger Brier | V1 ECE | Challenger ECE | Promote? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| points | structural_chain | 4.415 | 4.313 | -0.102 | 0.1122 | 0.1129 | 0.0226 | 0.0134 | No |
| rebounds | pace | 1.772 | 1.743 | -0.029 | 0.1159 | 0.1194 | 0.0261 | 0.0335 | No |
| assists | full | 1.188 | 1.156 | -0.031 | 0.1060 | 0.1077 | 0.0113 | 0.0264 | No |
| threes | structural_chain | 0.894 | 0.888 | -0.007 | 0.1261 | 0.1286 | 0.0239 | 0.0207 | No |
| turnovers | blowout | 0.901 | 0.912 | +0.011 | 0.1277 | 0.1337 | 0.0139 | 0.0386 | No |
| fgm | structural_chain | 1.686 | 1.626 | -0.060 | 0.1175 | 0.1185 | 0.0345 | 0.0250 | No |
| fga | decay_365 | 2.737 | 2.689 | -0.047 | 0.1020 | 0.1025 | 0.0167 | 0.0253 | No |
| minutes | minutes | 4.881 | 4.843 | -0.039 | 0.0918 | 0.0934 | 0.0156 | 0.0227 | No |
| fg3a | minutes | 1.517 | 1.529 | +0.012 | 0.1159 | 0.1181 | 0.0171 | 0.0406 | No |
| fta | structural_chain | 1.606 | 1.622 | +0.016 | 0.1269 | 0.1253 | 0.0447 | 0.0110 | No |
| ftm | structural_chain | 1.293 | 1.256 | -0.037 | 0.1219 | 0.1200 | 0.0439 | 0.0201 | No |
| pra | sum_of_components | 5.652 | 5.594 | -0.059 | 0.1004 | 0.1013 | 0.0213 | 0.0194 | No |
| pr | sum_of_components | 5.257 | 5.177 | -0.080 | 0.1064 | 0.1075 | 0.0214 | 0.0196 | No |
| pa | sum_of_components | 4.808 | 4.691 | -0.117 | 0.1034 | 0.1037 | 0.0235 | 0.0095 | No |
| ra | sum_of_components | 2.415 | 2.389 | -0.025 | 0.1097 | 0.1113 | 0.0141 | 0.0313 | No |

| Target | V1 RMSE | Challenger RMSE | V1 log loss | Challenger log loss | Challenger empirical 80% interval coverage |
|---|---:|---:|---:|---:|---:|
| points | 5.789 | 5.735 | 0.3527 | 0.3577 | 78.9% |
| rebounds | 2.372 | 2.317 | 0.3645 | 0.3728 | 81.0% |
| assists | 1.589 | 1.560 | 0.3287 | 0.3494 | 81.3% |
| threes | 1.225 | 1.225 | 0.3843 | 0.4447 | 79.1% |
| turnovers | 1.230 | 1.224 | 0.3898 | 0.4274 | 78.9% |
| fgm | 2.212 | 2.172 | 0.3709 | 0.3784 | 75.6% |
| fga | 3.656 | 3.642 | 0.3340 | 0.3303 | 77.0% |
| minutes | 6.260 | 6.269 | 0.2880 | 0.3022 | 78.3% |
| fg3a | 2.073 | 2.071 | 0.3672 | 0.3974 | 77.0% |
| fta | 2.220 | 2.221 | 0.3969 | 0.3956 | 81.3% |
| ftm | 1.858 | 1.882 | 0.3850 | 0.3874 | 79.4% |
| pra | 7.351 | 7.230 | 0.3186 | 0.3199 | 78.9% |
| pr | 6.779 | 6.685 | 0.3358 | 0.3401 | 78.3% |
| pa | 6.323 | 6.237 | 0.3322 | 0.3315 | 79.4% |
| ra | 3.126 | 3.064 | 0.3439 | 0.3477 | 81.6% |

V3 common-row points comparison (369 rows): V3 MAE **4.324**, V1 prop MAE **4.415**, challenger MAE **4.313**.
V3/challenger disagreement versus challenger absolute-error correlation: 0.149. No penalty is applied.

### current

| Target | Selection winner | V1 MAE | Challenger MAE | Δ MAE | V1 Brier | Challenger Brier | V1 ECE | Challenger ECE | Promote? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| points | structural_chain | 4.557 | 4.383 | -0.174 | 0.1205 | 0.1201 | 0.0214 | 0.0177 | No |
| rebounds | decay_90 | 1.765 | 1.783 | +0.018 | 0.1280 | 0.1290 | 0.0329 | 0.0243 | No |
| assists | role_usage | 1.295 | 1.280 | -0.015 | 0.1231 | 0.1249 | 0.0190 | 0.0254 | No |
| threes | structural_chain | 0.868 | 0.860 | -0.008 | 0.1214 | 0.1253 | 0.0201 | 0.0303 | No |
| turnovers | season_2 | 0.880 | 0.894 | +0.014 | 0.1296 | 0.1318 | 0.0318 | 0.0367 | No |
| fgm | structural_chain | 1.677 | 1.636 | -0.041 | 0.1206 | 0.1194 | 0.0272 | 0.0175 | No |
| fga | decay_90 | 2.555 | 2.523 | -0.032 | 0.0968 | 0.0975 | 0.0181 | 0.0198 | No |
| minutes | minutes | 4.560 | 4.510 | -0.050 | 0.0975 | 0.0976 | 0.0156 | 0.0196 | No |
| fg3a | season_4 | 1.441 | 1.428 | -0.013 | 0.1077 | 0.1063 | 0.0119 | 0.0099 | No |
| fta | rolling | 1.640 | 1.625 | -0.015 | 0.1379 | 0.1370 | 0.0178 | 0.0191 | No |
| ftm | structural_chain | 1.375 | 1.299 | -0.076 | 0.1411 | 0.1383 | 0.0164 | 0.0235 | No |
| pra | sum_of_components | 5.798 | 5.686 | -0.112 | 0.1081 | 0.1072 | 0.0229 | 0.0127 | No |
| pr | sum_of_components | 5.338 | 5.164 | -0.174 | 0.1146 | 0.1137 | 0.0248 | 0.0114 | No |
| pa | sum_of_components | 4.978 | 4.837 | -0.141 | 0.1137 | 0.1135 | 0.0174 | 0.0219 | No |
| ra | sum_of_components | 2.463 | 2.472 | +0.009 | 0.1211 | 0.1221 | 0.0250 | 0.0194 | No |

| Target | V1 RMSE | Challenger RMSE | V1 log loss | Challenger log loss | Challenger empirical 80% interval coverage |
|---|---:|---:|---:|---:|---:|
| points | 5.751 | 5.659 | 0.3733 | 0.3739 | 78.9% |
| rebounds | 2.284 | 2.309 | 0.4025 | 0.4085 | 81.4% |
| assists | 1.699 | 1.673 | 0.3795 | 0.3875 | 80.7% |
| threes | 1.176 | 1.183 | 0.3730 | 0.3932 | 82.4% |
| turnovers | 1.141 | 1.147 | 0.4097 | 0.4176 | 78.5% |
| fgm | 2.128 | 2.081 | 0.3751 | 0.3688 | 82.8% |
| fga | 3.294 | 3.243 | 0.3153 | 0.3158 | 80.1% |
| minutes | 5.943 | 5.842 | 0.3121 | 0.3179 | 81.2% |
| fg3a | 1.992 | 1.980 | 0.3517 | 0.3499 | 80.3% |
| fta | 2.174 | 2.172 | 0.4266 | 0.4198 | 80.1% |
| ftm | 1.923 | 1.905 | 0.4432 | 0.4335 | 76.4% |
| pra | 7.195 | 7.123 | 0.3399 | 0.3369 | 78.5% |
| pr | 6.648 | 6.552 | 0.3598 | 0.3571 | 78.3% |
| pa | 6.230 | 6.160 | 0.3588 | 0.3528 | 77.4% |
| ra | 3.154 | 3.167 | 0.3785 | 0.3906 | 82.0% |

V3 common-row points comparison (483 rows): V3 MAE **4.440**, V1 prop MAE **4.557**, challenger MAE **4.383**.
V3/challenger disagreement versus challenger absolute-error correlation: 0.141. No penalty is applied.

## Separate ablations

All available candidate selection and test errors are saved in `selection.json`. Unavailable fitting evidence is marked NOT_READY rather than filled with zero.

| Fold | Target | Candidate | Δ selection MAE vs expanding basic | Δ test MAE vs expanding basic |
|---|---|---|---:|---:|
| historical | fga | rolling | -0.0104 | -0.0069 |
| historical | fga | decay_90 | +0.1639 | +0.1246 |
| historical | fga | decay_365 | -0.0138 | -0.0050 |
| historical | fga | season_2 | +0.0150 | -0.0175 |
| historical | fga | season_4 | +0.0535 | +0.0266 |
| historical | fga | minutes | -0.0129 | -0.0049 |
| historical | fga | pace | +0.0225 | +0.0059 |
| historical | fga | defense | -0.0030 | -0.0151 |
| historical | fga | pace_defense | +0.0145 | +0.0003 |
| historical | fga | role_usage | +0.0207 | -0.0122 |
| historical | fga | pace_matchup | +0.0225 | +0.0059 |
| historical | fga | defense_matchup | -0.0030 | -0.0151 |
| historical | fga | blowout | -0.0100 | -0.0019 |
| historical | fga | full | +0.0315 | -0.0108 |
| historical | fga | structural_chain | +0.0203 | -0.0128 |
| historical | assists | rolling | +0.0108 | -0.0059 |
| historical | assists | decay_90 | +0.0328 | +0.0394 |
| historical | assists | decay_365 | -0.0030 | +0.0066 |
| historical | assists | season_2 | +0.0015 | +0.0156 |
| historical | assists | season_4 | +0.0082 | +0.0250 |
| historical | assists | minutes | -0.0012 | -0.0056 |
| historical | assists | pace | +0.0038 | -0.0020 |
| historical | assists | defense | -0.0031 | -0.0217 |
| historical | assists | pace_defense | -0.0014 | -0.0167 |
| historical | assists | role_usage | -0.0019 | -0.0070 |
| historical | assists | pace_matchup | +0.0038 | -0.0020 |
| historical | assists | defense_matchup | -0.0031 | -0.0217 |
| historical | assists | blowout | -0.0020 | -0.0007 |
| historical | assists | full | -0.0042 | -0.0200 |
| historical | turnovers | rolling | +0.0035 | -0.0004 |
| historical | turnovers | decay_90 | +0.0149 | +0.0128 |
| historical | turnovers | decay_365 | +0.0064 | -0.0007 |
| historical | turnovers | season_2 | +0.0078 | +0.0032 |
| historical | turnovers | season_4 | +0.0141 | +0.0038 |
| historical | turnovers | minutes | -0.0004 | -0.0000 |
| historical | turnovers | pace | -0.0005 | +0.0028 |
| historical | turnovers | defense | +0.0033 | +0.0086 |
| historical | turnovers | pace_defense | +0.0050 | +0.0081 |
| historical | turnovers | role_usage | +0.0035 | +0.0008 |
| historical | turnovers | pace_matchup | -0.0005 | +0.0028 |
| historical | turnovers | defense_matchup | +0.0033 | +0.0086 |
| historical | turnovers | blowout | -0.0023 | -0.0019 |
| historical | turnovers | full | +0.0027 | +0.0141 |
| historical | points | rolling | -0.0142 | +0.0350 |
| historical | points | decay_90 | +0.2862 | +0.1778 |
| historical | points | decay_365 | +0.0329 | +0.0563 |
| historical | points | season_2 | +0.0342 | +0.0436 |
| historical | points | season_4 | +0.0889 | +0.1166 |
| historical | points | minutes | -0.0031 | +0.0211 |
| historical | points | pace | +0.0372 | +0.0297 |
| historical | points | defense | +0.0547 | -0.0008 |
| historical | points | pace_defense | +0.0327 | -0.0153 |
| historical | points | role_usage | +0.0212 | +0.0033 |
| historical | points | pace_matchup | +0.0372 | +0.0297 |
| historical | points | defense_matchup | +0.0547 | -0.0008 |
| historical | points | blowout | +0.0160 | +0.0144 |
| historical | points | full | +0.0185 | -0.0124 |
| historical | points | structural_chain | -0.0730 | -0.0589 |
| historical | rebounds | rolling | -0.0047 | +0.0059 |
| historical | rebounds | decay_90 | +0.0823 | +0.0661 |
| historical | rebounds | decay_365 | +0.0111 | +0.0068 |
| historical | rebounds | season_2 | +0.0178 | +0.0131 |
| historical | rebounds | season_4 | +0.0349 | +0.0440 |
| historical | rebounds | minutes | +0.0007 | +0.0068 |
| historical | rebounds | pace | -0.0051 | +0.0055 |
| historical | rebounds | defense | -0.0011 | -0.0040 |
| historical | rebounds | pace_defense | -0.0012 | -0.0034 |
| historical | rebounds | role_usage | -0.0029 | -0.0059 |
| historical | rebounds | pace_matchup | -0.0051 | +0.0055 |
| historical | rebounds | defense_matchup | -0.0011 | -0.0040 |
| historical | rebounds | blowout | -0.0042 | +0.0077 |
| historical | rebounds | full | +0.0093 | +0.0059 |
| historical | threes | rolling | +0.0064 | -0.0032 |
| historical | threes | decay_90 | +0.0284 | +0.0378 |
| historical | threes | decay_365 | +0.0044 | +0.0121 |
| historical | threes | season_2 | +0.0054 | +0.0146 |
| historical | threes | season_4 | +0.0135 | +0.0231 |
| historical | threes | minutes | +0.0007 | +0.0000 |
| historical | threes | pace | -0.0014 | +0.0033 |
| historical | threes | defense | -0.0022 | +0.0021 |
| historical | threes | pace_defense | -0.0002 | +0.0011 |
| historical | threes | role_usage | +0.0018 | +0.0039 |
| historical | threes | pace_matchup | -0.0014 | +0.0033 |
| historical | threes | defense_matchup | -0.0022 | +0.0021 |
| historical | threes | blowout | -0.0025 | +0.0030 |
| historical | threes | full | -0.0001 | -0.0007 |
| historical | threes | structural_chain | -0.0158 | -0.0207 |
| historical | minutes | rolling | -0.0299 | -0.0199 |
| historical | minutes | decay_90 | +0.6325 | +0.2840 |
| historical | minutes | decay_365 | +0.0695 | +0.0242 |
| historical | minutes | season_2 | +0.0017 | -0.0310 |
| historical | minutes | season_4 | +0.1121 | -0.0067 |
| historical | minutes | minutes | -0.0760 | -0.0119 |
| historical | minutes | pace | +0.0210 | -0.0098 |
| historical | minutes | defense | -0.0428 | -0.0159 |
| historical | minutes | pace_defense | -0.0280 | -0.0421 |
| historical | minutes | role_usage | -0.0318 | -0.0466 |
| historical | minutes | pace_matchup | +0.0210 | -0.0098 |
| historical | minutes | defense_matchup | -0.0428 | -0.0159 |
| historical | minutes | blowout | -0.0266 | +0.0091 |
| historical | minutes | full | -0.0507 | -0.0431 |
| current | fga | rolling | -0.0054 | +0.0055 |
| current | fga | decay_90 | -0.0237 | -0.0037 |
| current | fga | decay_365 | -0.0040 | -0.0062 |
| current | fga | season_2 | -0.0156 | -0.0052 |
| current | fga | season_4 | -0.0211 | -0.0152 |
| current | fga | minutes | -0.0098 | -0.0054 |
| current | fga | pace | +0.0048 | -0.0129 |
| current | fga | defense | -0.0003 | -0.0028 |
| current | fga | pace_defense | -0.0009 | -0.0213 |
| current | fga | role_usage | +0.0064 | -0.0067 |
| current | fga | tracking | +0.0000 | +0.0000 |
| current | fga | lineup | +0.0000 | +0.0000 |
| current | fga | matchup | +0.0000 | +0.0000 |
| current | fga | pace_matchup | +0.0048 | -0.0129 |
| current | fga | defense_matchup | -0.0003 | -0.0028 |
| current | fga | blowout | -0.0026 | -0.0016 |
| current | fga | full | +0.0006 | -0.0169 |
| current | fga | structural_chain | +0.0064 | -0.0178 |
| current | assists | rolling | +0.0052 | -0.0002 |
| current | assists | decay_90 | -0.0105 | -0.0018 |
| current | assists | decay_365 | -0.0021 | -0.0012 |
| current | assists | season_2 | -0.0015 | +0.0006 |
| current | assists | season_4 | -0.0098 | +0.0021 |
| current | assists | minutes | -0.0019 | -0.0020 |
| current | assists | pace | +0.0002 | -0.0025 |
| current | assists | defense | +0.0015 | -0.0145 |
| current | assists | pace_defense | +0.0001 | -0.0110 |
| current | assists | role_usage | -0.0142 | -0.0042 |
| current | assists | tracking | +0.0000 | +0.0000 |
| current | assists | lineup | +0.0000 | +0.0000 |
| current | assists | matchup | +0.0000 | +0.0000 |
| current | assists | pace_matchup | +0.0002 | -0.0025 |
| current | assists | defense_matchup | +0.0015 | -0.0145 |
| current | assists | blowout | +0.0003 | -0.0048 |
| current | assists | full | -0.0087 | -0.0120 |
| current | turnovers | rolling | -0.0004 | +0.0017 |
| current | turnovers | decay_90 | +0.0015 | +0.0086 |
| current | turnovers | decay_365 | +0.0004 | +0.0006 |
| current | turnovers | season_2 | -0.0018 | +0.0029 |
| current | turnovers | season_4 | -0.0003 | +0.0066 |
| current | turnovers | minutes | -0.0007 | -0.0010 |
| current | turnovers | pace | -0.0001 | +0.0008 |
| current | turnovers | defense | +0.0042 | +0.0086 |
| current | turnovers | pace_defense | +0.0060 | +0.0106 |
| current | turnovers | role_usage | -0.0003 | -0.0035 |
| current | turnovers | tracking | +0.0000 | +0.0000 |
| current | turnovers | lineup | +0.0000 | +0.0000 |
| current | turnovers | matchup | +0.0000 | +0.0000 |
| current | turnovers | pace_matchup | -0.0001 | +0.0008 |
| current | turnovers | defense_matchup | +0.0042 | +0.0086 |
| current | turnovers | blowout | +0.0008 | +0.0035 |
| current | turnovers | full | +0.0054 | +0.0076 |
| current | points | rolling | +0.0076 | -0.0588 |
| current | points | decay_90 | -0.0499 | +0.0198 |
| current | points | decay_365 | -0.0202 | -0.0184 |
| current | points | season_2 | -0.0251 | -0.0199 |
| current | points | season_4 | -0.0503 | -0.0204 |
| current | points | minutes | -0.0140 | -0.0225 |
| current | points | pace | +0.0155 | -0.0190 |
| current | points | defense | +0.0055 | -0.0576 |
| current | points | pace_defense | +0.0069 | -0.0485 |
| current | points | role_usage | -0.0101 | -0.0097 |
| current | points | tracking | +0.0000 | +0.0000 |
| current | points | lineup | +0.0000 | +0.0000 |
| current | points | matchup | +0.0000 | +0.0000 |
| current | points | pace_matchup | +0.0155 | -0.0190 |
| current | points | defense_matchup | +0.0055 | -0.0576 |
| current | points | blowout | +0.0112 | -0.0085 |
| current | points | full | +0.0059 | -0.0290 |
| current | points | structural_chain | -0.0832 | -0.1360 |
| current | rebounds | rolling | -0.0137 | -0.0068 |
| current | rebounds | decay_90 | -0.0181 | +0.0110 |
| current | rebounds | decay_365 | -0.0169 | -0.0099 |
| current | rebounds | season_2 | -0.0097 | -0.0079 |
| current | rebounds | season_4 | -0.0148 | -0.0060 |
| current | rebounds | minutes | -0.0051 | -0.0026 |
| current | rebounds | pace | -0.0045 | -0.0101 |
| current | rebounds | defense | -0.0091 | -0.0071 |
| current | rebounds | pace_defense | -0.0084 | -0.0130 |
| current | rebounds | role_usage | -0.0030 | -0.0118 |
| current | rebounds | tracking | +0.0198 | +0.0426 |
| current | rebounds | lineup | +0.0039 | +0.0144 |
| current | rebounds | matchup | +0.0000 | +0.0000 |
| current | rebounds | pace_matchup | -0.0045 | -0.0101 |
| current | rebounds | defense_matchup | -0.0091 | -0.0071 |
| current | rebounds | blowout | -0.0020 | -0.0014 |
| current | rebounds | full | -0.0045 | -0.0153 |
| current | threes | rolling | -0.0008 | +0.0001 |
| current | threes | decay_90 | -0.0011 | +0.0120 |
| current | threes | decay_365 | +0.0030 | +0.0037 |
| current | threes | season_2 | +0.0007 | +0.0032 |
| current | threes | season_4 | -0.0022 | +0.0017 |
| current | threes | minutes | +0.0014 | -0.0001 |
| current | threes | pace | +0.0007 | -0.0006 |
| current | threes | defense | +0.0003 | +0.0004 |
| current | threes | pace_defense | +0.0028 | -0.0002 |
| current | threes | role_usage | +0.0001 | +0.0003 |
| current | threes | tracking | +0.0000 | +0.0000 |
| current | threes | lineup | +0.0000 | +0.0000 |
| current | threes | matchup | +0.0000 | +0.0000 |
| current | threes | pace_matchup | +0.0007 | -0.0006 |
| current | threes | defense_matchup | +0.0003 | +0.0004 |
| current | threes | blowout | +0.0011 | -0.0005 |
| current | threes | full | +0.0030 | +0.0026 |
| current | threes | structural_chain | -0.0123 | -0.0056 |
| current | minutes | rolling | -0.0151 | -0.0222 |
| current | minutes | decay_90 | +0.0140 | +0.0480 |
| current | minutes | decay_365 | -0.0031 | -0.0043 |
| current | minutes | season_2 | -0.0081 | +0.0039 |
| current | minutes | season_4 | -0.0253 | +0.0107 |
| current | minutes | minutes | -0.0318 | -0.0092 |
| current | minutes | pace | +0.0067 | +0.0182 |
| current | minutes | defense | -0.0038 | +0.0037 |
| current | minutes | pace_defense | +0.0068 | +0.0041 |
| current | minutes | role_usage | +0.0208 | +0.0114 |
| current | minutes | tracking | +0.0000 | +0.0000 |
| current | minutes | lineup | +0.0000 | +0.0000 |
| current | minutes | matchup | +0.0000 | +0.0000 |
| current | minutes | pace_matchup | +0.0067 | +0.0182 |
| current | minutes | defense_matchup | -0.0038 | +0.0037 |
| current | minutes | blowout | +0.0064 | -0.0048 |
| current | minutes | full | +0.0025 | -0.0289 |

## Game competitiveness

The blowout cutoff is the 75th percentile of absolute fitting margins; it is re-estimated only from each earlier fitting prefix for cross-fitted features. Final calibrated game probabilities are reporting outputs; downstream feature ablations use the raw chronological probability.

| Fold | Test games | Blowout cutoff | Margin MAE | Margin baseline MAE | Blowout Brier | Prior Brier | Win Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| historical | 17 | 18.0 | 13.912 | 13.047 | 0.2176 | 0.1804 | 0.3148 |
| current | 24 | 18.0 | 13.626 | 14.596 | 0.2250 | 0.2078 | 0.2083 |

Role/usage associations and actual minutes changes in large-margin games are in `role_minutes.csv`. Those are descriptive, not causal effects. Actual historical starter status is not available for the whole fitting period. The `blowout` and `minutes` ablations test learned numerical connections; no arbitrary minutes deduction is used.

## Feature families and interpretation

- `expanding`, `rolling`, `decay_90`, `decay_365`, `season_2`, `season_4`: the same basic player history/rest/home features, with different training windows/weights. Multipliers and half-lives are experimental grid values, not production rules.
- `pace`: prior team/opponent pace and their combined estimate.
- `defense`: points allowed plus observed opponents’ FGA, 3PA, assists, turnovers and rebounds. Incomplete team totals remain missing.
- `role_usage`: historical usage, touches, passes and possessions.
- `tracking`: lagged potential assists, passes, drives, drive FGA, touches and possession time.
- `matchup`: the offensive player’s prior matchup-stat rates aggregated across historical defenders. This is NOT a predicted upcoming defender.
- `lineup`: lagged five-player-combination on/off net-rating differences and on-court exposure. This is an observed association, not a causal effect or a verified future lineup.
- `minutes`: out-of-time predicted minutes. `blowout`: out-of-time expected margin and large-margin probability.
- `structural_chain`: predicted minutes/usage/possessions feed FGA; predicted FGA feeds 3PA and FTA; learned shooting rates produce FGM, 3PM, FTM and points. Predictions obey attempts/makes constraints.
- `full`: combined families. Exact input columns and component winners per target are in `results.json`; actual selected tree-split columns are in `selected_feature_usage.json`.

## Coverage and unavailable context

See `feature_coverage.csv` for every feature’s overall/current-season covered percentage, missingness and date range. Raw source coverage and access evidence are in `docs/v1_1/DATA_ACCESS.json`.
Bounded tracking/matchup/lineup backfill covers October 20–November 11, 2026 only. It improves current-season coverage but provides very few nonmissing fitting examples before October 26. Missing history remains NaN. Retrospective data availability is assumed after the prior game date; exact historical publication times and subsequent corrections are not reconstructed.
Teammate co-participation associations use scored-complete games and observed same-team intervals, minimum 10 observations in each group and shrinkage toward zero. `teammate_associations.csv` labels missing participation UNKNOWN, never injury. Without a historical pregame availability archive these are NOT eligible prediction features.
The internal defender scenario function labels USER_ASSUMED, reports sample size and shrunk evidence, and falls back from player/defender to similar-role defender to team to player baseline. It deliberately does not adjust a full-game projection or invent probabilities: no validated matchup-exposure model exists. This limitation is explicit even when partial-exposure history is substantial.
Five-player lineup statistics and a single play-by-play/starting-lineup probe are available. Historical full-game combination aggregates were backfilled and evaluated; a complete possession-by-possession stint reconstruction and timestamped future-lineup archive were not built. This is not an API-unavailable claim.

## Upgrade disposition

| Upgrade | Disposition |
|---|---|
| Current-season refits and weighting | IMPLEMENTED and evaluated; EXPERIMENTAL; no promotion |
| Separate FGA/assists/turnovers pace and defense | IMPLEMENTED and evaluated; target-specific mixed results |
| Opportunity/efficiency chain | IMPLEMENTED and evaluated; EXPERIMENTAL |
| Game competitiveness / minutes connection | IMPLEMENTED; calibrated blowout probability TESTED BUT REJECTED for production (worse than prior Brier in both folds); artifacts remain EXPERIMENTAL |
| Teammate effects as pregame inputs | NOT POSSIBLE WITH CURRENT DATA evidence quality; descriptive shrinkage study implemented |
| Lineup effects | EXPERIMENTAL lagged combination-stat features; true reconstructed stint model not implemented |
| Defender adjustment | EXPERIMENTAL historical features/scenario evidence; verified assignment and calibrated numerical scenario adjustment unavailable |
| Probability calibration | IMPLEMENTED; bank/calibration/test separation; several challengers worse than incumbent |
| Prospective settlement and monitoring | IMPLEMENTED; no eligible completed real forecasts yet |

## Production, storage and commands

No production database migrations, active-registry changes, original model writes or query-interface changes. Only a separate `data/research/prospective.sqlite` settlement table is created. It appends revised outcome observations and never edits old prediction records. Existing query logging supplies timestamped feature/context snapshots. Context not modeled by the incumbent remains Unknown/None.
Artifacts are research-format models, not drop-in PropSuite replacements. Do not activate them using `nba_platform.registry`. A reviewed deployment adapter and further prospective validation would be a separate step.
```bash
.venv/bin/python run_daily.py
.venv/bin/python -m nba_platform.research.status
.venv/bin/python nba_trader.py
.venv/bin/python evaluate_prospective.py
.venv/bin/python -m unittest discover -s tests -v
```
To reproduce in a NEW immutable directory:
```bash
.venv/bin/python run_v11_research.py
```
Do not rerun a completed research output directory. Daily ingestion remains the existing `run_daily.py`; it does not retrain or promote challengers.

## Files and verification

Added: `backfill_v11.py`, `run_v11_research.py`, `summarize_v11.py`, `evaluate_prospective.py`; `nba_platform/research/{__init__,features,models,contexts,monitoring,status}.py`; `tests/test_v11.py`; `docs/v1_1/` reports; bounded raw JSON under `data/research/v1_1_backfill/`; immutable experimental artifacts/reports under this research version. Pre-change snapshot/fingerprints are under `backups/v1_1_20261112T194816Z/`.
Existing production source files were not modified. See `docs/v1_1/VERIFICATION.json` for tests, CLI smoke checks and preservation results.
