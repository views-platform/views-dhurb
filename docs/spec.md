# Dhurb: Specification

**Dhurb** (Distributional HURdle Boosting) is a direct multi-step, multi-target hurdle model for zero-inflated conflict fatality counts. It has a gradient-boosted classifier and a natural-gradient distributional boosting head.

| | |
|---|---|
| Status | Draft v0.6, for the maintainer's review (v0.2 folds in the method review of 2026-12-04; v0.3 settles OD-1 and adds admin-1; v0.4 records what the first implementation found: R-15, R-26, §9, OD-6; v0.5 fixes R-08, R-24 and R-25 from reminder issues #8, #11, #32, #33; v0.6, 2026-12-07, sets R-09's initial `subsample` and tree ceiling to those of the first calibration run) |
| Date | 2026-12-04 |
| Owner | Simon Polichinel von der Maase |
| Level | Country-month (cm) first; admin-1-month and PRIO-GRID-month (pgm) designed for from the start |
| Governs | Everything under `views_dhurb/` |

**How to read this document.**
- Requirements are numbered **R-xx**. "Must" is binding; "should" is the default unless the maintainer decides otherwise.
- Every claim about the literature cites the library: `paper_id` plus claim IDs (`C-xxxx`), all checked to exist in `/home/simon/dev/library/papers/_claims/` on 2026-12-04.
- Short forms:
  - **ESL** = `Hastie2009_ESL_ChNN_…`
  - **SR** = `McElreath2020_StatRethinking_ChNN_…`
  - **JS** = `JolliffeStephenson2012_ForecastVerification_ChNN_…`
  - The full IDs are in §12.
- Open decisions are numbered **OD-x** and listed in §11. They must be settled before the step they block, not guessed.

---

## 0. Clean room

**R-00.** The implementation must be written from this document alone.
- **Forbidden reading:**
  - all of views-stepshifter, including its Hurdle and Shurf models and the branch `feature/multiple_targets`;
  - views-r2darts2;
  - views-pipeline-core `templates/` and `PackageManager`;
  - views-models `tools/scaffold/`.
- **Allowed:**
  - this spec and the library sources it cites;
  - views-baseline, as the structural template;
  - views-frames;
  - views-evaluation;
  - the public interface of views-pipeline-core's `ForecastingModelManager`, as described in §7;
  - public xgboost and ngboost documentation.
- If this spec is unclear, amend it with the maintainer. Never look at forbidden code to find out how it was done before.

The author of this spec has read the forbidden code. This document therefore describes only the *behaviour* to avoid (§2.3), never the code.

---

## 1. Purpose and scope

### 1.1 Purpose
Dhurb produces predictive distributions, as S samples per unit-month, of UCDP fatality counts for 1–36 months ahead. It does this for several fatality types (targets) at once, for use in the VIEWS pipeline and its ensembles. It must be at least as good as the conflict-history benchmark on CRPS (§8).

### 1.2 In scope
- Three spatial levels: country-month (cm), admin-1-month and PRIO-GRID-month (pgm). The urgent need is good distributional models at cm, so cm is built and accepted first. Nothing in §4–§7 may assume cm: admin-1 and pgm must run on the same code with a different `level`.
  - Admin-1 depends on work outside this repository: views-frames' `SpatialLevel` has only `CM` and `PGM` today (checked 2026-12-04), so an admin-1 level must be added there before Dhurb can output admin-1 frames. The data factory already builds admin-1 units from FAO GAUL level 1.
  - Acceptance at admin-1 and pgm needs a benchmark at that level; §8 defines acceptance at cm only.
- The three UCDP violence types as separate targets.
- Train, evaluate (rolling origin) and forecast run types through views-pipeline-core.

### 1.3 Non-goals (decided; do not reopen without the maintainer)
- No negative binomial, Tweedie or other distribution families. No comparison between model variants.
- No joint model of dependence between targets, or between countries, in version 1 (see §5.4).
- No ensemble of submodels as a source of uncertainty (see §2.3 and §4.4).
- No hyperparameter sweep machinery beyond what the pipeline's `_evaluate_sweep` contract requires.

---

## 2. Prior art and positioning

### 2.1 The structure is established
- **The two-part (hurdle) model.**
  - One process decides zero versus positive. A second, fitted only on positives, decides the size. The likelihood factorises, so the two parts can be estimated separately: `Cragg1971_LimitedDependentVariables` C-790, C-791; `Mullahy1986_ModifiedCountDataModels` C-809, C-811.
  - Unlike a zero-inflated model, every zero comes from the first part: `Lambert1992_ZeroInflatedPoisson` C-798; SR ch. 12 C-8118.
  - The same split is used in forecasting intermittent demand: `Croston1972_IntermittentDemand` C-8069.
  - Boosted trees have been used for both parts, on a zero-heavy outcome: ESL ch. 10 C-8105.
- **The closest prior art is nearly Dhurb.** `Mittermaier2025_ForestsOfUncertainty` uses:
  - a probabilistic classifier on all rows;
  - a distributional regressor on non-zero rows (NGBoost lognormal fitted on CRPS was chosen in most cases);
  - one model per forecast step (C-8058);
  - draws built as a mixture: a share p of the draws come from the regressor, and the rest are zero (C-8059).

  It beat naive and conflict-history benchmarks on CRPS, the interval score and the ignorance score at grid level in almost every test year (C-8060).
- **Global (pooled) learning across many series is what wins at scale:** `Makridakis2022_M5Uncertainty` C-8087; `Smyl2020_HybridESSRNN` C-3081; `Damato2025_IntermittentLocalVsGlobal` C-578.

### 2.2 What Dhurb changes relative to Mittermaier2025
| | Mittermaier2025 | Dhurb |
|---|---|---|
| Level | grid-month | country-month first |
| Targets | one | several (§6.2) |
| Positive part | AutoML choice of QRF, DRF or NGBoost per step | NGBoost lognormal only |
| Steps | t+3 … t+14 | t+1 … t+36 |
| Draw count | 1,000 | S, declared (§5.3) |
| Evaluation split | country-level ranks, with countries compared by violence observed in the test window (C-8063) | by conflict history *before* the forecast origin (§8.3) |
| Mixture draws | a fixed share p of the draws from the regressor (C-8059) | a Bernoulli(p) draw per sample (§5.1) |
| Head scoring rule | CRPS (C-8058) | CRPS (R-02) |

### 2.3 Behaviour the predecessor showed, which Dhurb must not reproduce
The predecessor model in views-stepshifter has the same high-level structure, and showed four behaviours that are defects. They are stated here as behaviour, with the literature that rules each out.

1. **Spread from an ensemble of identical members.**
   - Several submodels were trained identically, so their predictions were the same, and averaging them added nothing.
   - The variance of an average of correlated predictors bottoms out at ρσ² (ESL ch. 15 C-8106).
   - Spread across members measures how much the *prediction* varies, not how much the *outcome* does: `Wager2014_ConfidenceIntervalsRandomForests` C-8054; ESL ch. 8 C-8094, C-8095.
   - A useful ensemble needs members that differ (random initialisation, shuffled data): `Lakshminarayanan2017_DeepEnsembles` C-1477.
   - → **R-01** (§4.4).
2. **A fixed, hand-set noise width.**
   - Draws were point predictions plus lognormal noise of a constant, configured width.
   - Letting the width depend on the inputs was "almost always better" than one constant width fitted to the residuals: `Duan2020_NGBoost` C-8015. This was shown for a Normal distribution on UCI regression data only; a LogNormal was not tested (C-8017).
   - A single residual distribution added to a mean model lost on all 14 data sets: `Cevid2022_DistributionalRandomForests` C-8048.
   - The width should be fitted by a proper score, not set by hand: `Gneiting2005_EMOS` C-3554, C-3556. (C-3554 also found that fitting by CRPS gave sharper, better-calibrated distributions than maximum likelihood; see OD-2.)
   - → **R-02** (§4.3).
3. **Draws distorted after sampling.**
   - Draws were passed through an absolute value, and shifted around a `+1` transform.
   - Results under log(1+y)-type transforms depend on arbitrary units and constants: `ChenRoth2024_LogsWithZeros` C-3326; `MullahyNorton2024_WhyTransformY` C-3394.
   - → **R-03** (§5.2).
4. **Draws independent across units.** This one is kept in version 1 as a stated limitation, not fixed (§5.4).

---

## 3. Data contract

### 3.1 Input
**R-04.** The model reads the pipeline's cached input:
- a pandas DataFrame with a two-level index (`month_id`, unit). The unit is the identifier views-datafactory delivers for the level (at cm the FAO GAUL country code, delivered as `c_id`; at admin-1 the GAUL admin-1 code; at pgm the PRIO-GRID cell id). The spatial level is taken from the declared `level`, never from the index name (ADR-003).
- columns: the declared target columns, raw counts, non-negative integers; and the declared feature columns, numeric.

**R-05.** Input validation, at entry (ADR-009):
- every declared target and feature column is present;
- targets are finite, non-negative and integer-valued;
- features are finite. Missing or infinite values are refused with an error naming the column and the number of rows. They are never filled silently.

### 3.2 Targets
**R-06.** The targets are declared in `regression_targets`.
- Version 1 must be evaluated on exactly the same targets and actuals as the benchmark it is compared with (§8). The cm conflictology benchmark `ashen_condor` uses `lr_sb_best`, `lr_ns_best` and `lr_os_best`, from views-datafactory, region `land_gaul`.
- Targets are raw counts. The `lr_` prefix does not mean "log": scale is declared (ADR-003). Any transform happens inside the model and is inverted before output (views-pipeline-core ADR-055).

### 3.3 Features
**OD-1 (decided by the maintainer, 2026-12-04).**

**R-32. Source.** Every input column, targets and features, comes from views-datafactory, at every level.
- viewser (the legacy database) is not used. Dhurb does not read it, and does not map its identifiers.
- Features that exist only in viewser today (for example World Bank WDI) are not used until they are in the data factory, or in the feature factory planned on top of it.
- Because targets and features come from one source, they share one set of units and one identifier, and no mapping between identifier systems is needed.

**R-33. Version 1 features: the conflict history of the three targets.** The feature set is the three target columns at month t: `lr_sb_best`, `lr_ns_best` and `lr_os_best` (the names are those at cm; other levels use their data-factory names).
- Every model M(k, s) gets all three, not only its own target's history.
- A column can therefore be both a target and a feature. As a feature it is always read at month t (R-07); as a target, at month t + s (R-08). A missing value at t is refused (R-05); a missing value at t + s drops the row (R-08).
- This is a starting point. Features that are not targets will be added later, one experiment at a time, and kept only if they improve the scores on the calibration partition (R-31).
- The configuration lists features explicitly (R-26), so adding one needs no code change.

**R-07.** Features used to predict month t+s must be observed at or before month t, where t is the last month of the training window or the forecast origin. No feature may use information after t. Red-team tests check this (§9).

### 3.4 Partitions and steps
The pipeline's partitions and steps:
- calibration: train 121–456, test 457–504;
- validation: train 121–504, test 505–552;
- forecasting: train from 121 to the latest month, then forecast the next 36 months.

`steps` = 1…36, and `time_steps` = 36. Evaluation uses 13 rolling origins with stride 1 (`MAX_SHIFT_COUNT + 1`). For origin i = 0…12, step s predicts month `test_start − 1 + i + s`, from features at month `test_start − 1 + i`. Origin 12, step 36 is the last test month.

**R-30.** Dhurb is fitted once per partition, on that partition's training months, and is not refitted per origin. Later origins use observed features from the test window as inputs, never targets as training rows. (This fixed scheme is also what the significance test in §8.5 assumes: `Giacomini2006_TestsConditionalPredictiveAbility` C-407.)

---

## 4. Model definition

For each target k and each step s ∈ {1…36}, Dhurb fits one **hurdle model** M(k, s), giving 3 × 36 = 108 at cm with three targets. All are global: one model pooled over all units (§6.3).

### 4.1 Training rows
**R-08.** The training set of M(k, s) pairs features at month t with target k at month t + s, for every unit and every t with t + s ≤ the last training month. A pair exists only where the panel has a row for the same unit at both t and t + s, matched by month number, not by row position. Where the unit has no row at t + s (the last s months, or a gap in an unbalanced panel), the pair is dropped and counted in the log. A row that is present but holds a missing or infinite value, in a target or a feature, is refused under R-05, never dropped. (This resolves the earlier conflict between R-05 and R-08.)

### 4.2 Part 1: occurrence classifier
**R-09.** An XGBoost binary classifier (`binary:logistic`) estimates p = P(y_{t+s} > 0 | x_t) on all training rows of M(k, s).
- Why boosted trees, and how to regularise them:
  - ESL ch. 10 C-8101 (algorithm);
  - C-8102: tree size J limits the interaction order, and 4 ≤ J ≤ 8 usually works;
  - C-8103: shrinkage, plus the number of trees chosen by early stopping;
  - C-8104: subsampling;
  - `Chen2016_XGBoost` C-1485, C-1486.
- Binomial deviance, not exponential loss, for robustness to label noise: ESL ch. 10 C-8100.
- All XGBoost parameters are declared (§7.4). Initial values: `max_depth` 4, `learning_rate` 0.05, `subsample` 0.8, `n_estimators` chosen by early stopping (R-12) with a ceiling of 2,000. (v0.6: these are the values of the first calibration run, amber_heron, 2026-12-07; v0.5 said `subsample` 0.5 and a ceiling of 1,000. The calibration results were produced with 0.8 and 2,000, so the spec follows them. Like every value, they are frozen before the validation run, R-31.)
- **p is used raw (R-10), so nothing may distort it:**
  - early stopping uses log loss (`eval_metric = "logloss"`), never AUC or error rate. Rank measures do not see calibration: `Harrell1996_MultivariablePrognosticModels` C-7135;
  - `scale_pos_weight` = 1, and no class resampling or weighting. Rebalancing shifts the predicted probabilities: `HeGarcia2009_LearningFromImbalancedData` C-2848; `King2001_RareEventsLogit` C-2648.
  - The configuration contract (R-26) refuses any other value of these settings.

**R-10.** The classifier's probabilities are checked for calibration (§8.4), not recalibrated, in version 1.
- Logistic regression underestimates rare-event probabilities: `King2001_RareEventsLogit` C-2645. Whether boosted trees share the problem is not in the library; the primary source (Niculescu-Mizil & Caruana 2005) is on the to-fetch list.
- The diagnostic is a reliability diagram plus a CORP decomposition: `Dimitriadis2024_ProbabilisticClassifiersTriptych` C-3579, C-3580.
- If the check fails, recalibration is a spec amendment (OD-3), not a silent fix.

### 4.3 Part 2: intensity head
**R-02.** An NGBoost regressor with a **LogNormal** distribution, fitted only on training rows where y_{t+s} > 0, predicts per row the two parameters (μ, σ) of a lognormal for y | y > 0. Both μ and σ depend on the inputs. A fixed, configured σ is forbidden (§2.3 item 2).
- **Method:**
  - every distribution parameter gets its own boosting sequence, fitted to the natural gradient of a proper scoring rule: `Duan2020_NGBoost` C-8010, C-8011;
  - the natural gradient is needed to fit several parameters at once: C-8012, C-8014;
  - covariate-dependent width beats a constant width: C-8015.
- **Scoring rule: CRPS** (NGBoost's LogNormal CRPS score). Decided by the maintainer on 2026-12-04 (OD-2).
  - Both candidate rules are proper. Fitting by a proper score is consistent, and maximum likelihood is the special case that uses the log score: `Gneiting2007_StrictlyProperScoringRules` C-29, C-34.
  - **The problem with the plain log score here.** NGBoost's log score evaluates the lognormal *density* at the observed count. The targets are integers, and many positives sit on the same value (checked 2026-12-04 on viewser cm data, months 121–456: exactly 1 death in 7% of positive `sb` months, 7% of `ns`, 14.5% of `os`). Where boosting isolates a region of tied counts, the density, and so the score, grows without limit as σ → 0. The early-stopping score has the same flaw, so it does not stop this.
  - The issued forecast is discrete: P(Y = k) = F(k + ½) − F(k − ½) for k ≥ 2, and P(Y = 1) = F(1.5) after the floor (§5.1). A quantiser turns a density into point masses equal to its integral over each bin: `Papoulis2002_ProbabilityRandomVariablesStochasticProcesses_Ch05_FunctionsOneRandomVariable` C-5520. The count log score is the log of that mass, not of the density: `Czado2009_PredictiveAssessmentCountData` C-3562.
  - **Why CRPS.** NGBoost's LogNormal implements a CRPS score (checked in ngboost 0.6.1, `distns/lognormal.py`), so no new code is needed. CRPS does not reward a vanishing σ at tied counts. It is the evaluation score (§8.2), and Mittermaier used it (C-8058). Fitting by CRPS gave sharper, better-calibrated distributions than maximum likelihood in `Gneiting2005_EMOS` C-3554.
  - **Rejected alternative:** the log score on dequantised targets (y + u, u ~ Uniform(−½, ½)). It also removes the unbounded score, but it still trains on a different score from the one used to evaluate.
- **Base learner:** depth-3 regression trees, as in C-8013. The number of boosting stages is chosen by early stopping on the holdout value of the chosen score (R-12). Initial `learning_rate` 0.01, ceiling 2,000 stages.
- **Why a lognormal, and its known limits:**
  - The lognormal's mean is exp(μ + σ²/2), not exp(μ), so the mean depends on σ. In general, exp(E ln y) ≠ E y: `Manning1999_EstimatingLogModels` C-808.
  - Dhurb outputs samples, not a mean, so no retransformation is needed.
  - Any point summary reported must say whether it is the mean or the median: `Gneiting2011_MakingEvaluatingPointForecasts` C-3531.
- **Known risk.** Distributional boosting libraries model one target at a time and do not model dependence between observations: `Marz2019_XGBoostLSS` C-8024; `Marz2022_DistributionalGradientBoostingMachines` C-8033. Dhurb accepts this (§5.4).

**R-11.** If a training set for M(k, s) has fewer than `min_positive_rows` positive rows (a declared parameter), training stops with an error naming k, s and the count. It does not fall back silently. The `ns` and `os` targets are sparser than `sb`, so this guard matters.
- The same minimum applies to the positive rows in the early-stopping holdout (R-12). Otherwise the number of stages is chosen on a handful of rows.
- Training logs, per (k, s), the number of positive rows and the number of distinct units that contribute them. Positive months are autocorrelated within countries, so the information they carry is less than the row count suggests: `JolliffeStephenson2012_ForecastVerification_Ch12_EpilogueNewDirections` C-7409.

### 4.4 No ensemble of submodels
**R-01.** Each M(k, s) is one classifier and one head. Predictive uncertainty comes only from the head's distribution and the Bernoulli occurrence draw. Dhurb must not train several copies of either part to create spread (§2.3 item 1).

### 4.5 Early stopping
**R-12.** Early stopping uses a **time-ordered holdout**: the last H = `early_stopping_months` months (a declared parameter, initial value 24) of the target months in the training window T. It never uses a random split, which would leak the future into the past.
- **Gap.** For M(k, s), the fitting rows are those with target month ≤ T − H − s, not ≤ T − H. A holdout row's features are from month t = target − s. Without the gap, the fit would already contain targets after t, including the same country's outcome in the months just before the holdout target. The holdout score would then look better than it is, most at long steps, and too many trees would be kept. Training must end at the forecast origin: `Serafini2025_BenchmarkTenYearsProspectiveCSEPForecastsCalifornia` C-7562.
- The classifier stops on holdout log loss (R-09). The head stops on the holdout value of its scoring rule (R-02).
- After the number of trees or stages is chosen, each part is refitted on the full training window with that number, as in `Duan2020_NGBoost` C-8013.
- Model selection is kept apart from model assessment: ESL ch. 7 C-8159, C-8161.

---

## 5. Sampling

### 5.1 Rule
**R-13.** For each prediction row with parameters (p, μ, σ), and each of S draws j = 1…S:

```
b_j ~ Bernoulli(p)
if b_j == 0:  y_j = 0
else:         z_j ~ LogNormal(μ, σ);  y_j = max(1, round_half_to_even(z_j))
```

- This follows Mittermaier's mixture (C-8059), with one difference. They filled a fixed share p of the draws from the regressor. Dhurb draws Bernoulli(p) per sample, which has the same expected share. They report that the mixture did better than multiplying the two parts, and that a threshold rule did significantly worse, but give no numbers for either comparison.
- A hard 0/1 first stage breaks uncertainty propagation: `Zhang2025_HurdleIMDLImbalancedRainfall` C-3042.
- The floor at 1 keeps the hurdle's meaning: a positive draw is never zero. It puts mass F(1.5) on y = 1, where F is the fitted lognormal's distribution function. It is a declared rule, not a fix-up. Mittermaier likewise replaced zero predictions of the regressor with one (C-8059).

### 5.2 Forbidden distortions
**R-03.** Draws must not be passed through `abs()`, shifted by +1 or −1, clipped silently, or replaced when non-finite. A non-finite draw is an error that names the row.

### 5.3 Sample count and randomness
**R-14.** S is declared as `n_samples`. For comparison with the benchmark, S must equal the benchmark's sample count: `ashen_condor` uses 128.
- The ensemble CRPS used by views-evaluation is the standard estimator, not the "fair" one. Its expected value depends on S: `Ferro2008_EffectEnsembleSizeRPS` C-3760; `Ferro2014_FairScoresEnsembleForecasts` C-1383, C-1384; `Zamo2018_EstimationCRPSLimitedInformation` C-1456.
- Equal S does **not** give both models the same penalty. The expected standard CRPS exceeds the true CRPS by E|X − X′|/(2S), which scales with each model's own spread (C-3760; `Leutbecher2019_EnsembleSizeSuboptimal` C-3741). The benchmark issues all-zero draws wherever a country had no violence in the last 12 months, and pays nothing there. Dhurb pays wherever p > 0. The acceptance rule therefore uses the fair CRPS (R-29).

**R-15.** All randomness comes from one declared `seed`.
- A `numpy.random.SeedSequence(seed)` spawns independent child streams per (target, step, purpose): the classifier's subsampling, the head's subsampling, and the sampler. The sampler's stream is also keyed by the forecast origin month, so the draws for different origins are independent. The target enters the key by its name, not its position in `regression_targets`, so reordering targets changes no draw.
- No global random state is used.
- The same data, configuration and seed must give byte-identical draws.

### 5.4 Independence (stated limitation)
**R-16.** In version 1, draws are independent across units, targets and steps, given (p, μ, σ).
- This is a known limitation, not an oversight.
- Joint reliability cannot be checked one dimension at a time: JS ch. 8 C-7376. Conventional hurdle models treat their two parts, and several targets, as independent: `Kong2020_DeepHurdleNetworks` C-8006.
- The standard remedy is to reorder draws to restore a dependence template (the Schaake shuffle; ensemble copula coupling): `Clark2004_SchaakeShuffle` C-4794, C-4796; `Schefzik2013_EnsembleCopulaCoupling` C-4784, C-4785.
- This matters only for aggregates across units or targets, for example a sum over grid cells, or reconciliation across levels (`Panagiotelis2023_ProbabilisticForecastReconciliation` C-1546). It is recorded as open item OD-4 and is not built in version 1.

### 5.5 Output checks
**R-17.** Before output, every draw array is checked to be finite, non-negative and integer-valued, with shape (N, S). A failure raises (ADR-008).

---

## 6. Multi-step, multi-target, global

### 6.1 Direct multi-step
**R-18.** Each step s has its own model, trained on (x_t, y_{t+s}) pairs (R-08). Predictions are never fed back as inputs.
- This is direct, not recursive, multi-step forecasting. Recursive forecasting accumulates error over long horizons: `Lim2020_DeepLearningTimeSeriesSurvey` C-1952. (The direct-versus-recursive choice is a bias–variance trade-off; the primary source, Ben Taieb et al. 2012, is on the to-fetch list.)
- It is the VIEWS stepshifter design: `VonDerMaase2025_ViEWSPipelineHandbook` C-118; `Hegre2019_ViEWS` C-107; `Hegre2021_ViEWS2020` C-1334.
- Skill is expected to fall with the horizon: `Hegre2019_ViEWS` C-105; `Galbraith2003_ContentHorizons` C-3320.

### 6.2 Multi-target
**R-19.** Each declared target k gets its own set of 36 hurdle models. The targets share the input features and the configuration, and nothing else.
- Specialised multi-task optimisers rarely beat simple separate or summed objectives: `Xin2022_MultiTaskOptimizationEvenHelp` C-7998; `Kurin2022_UnitaryScalarizationMultiTask` C-7974.
- The output is one `PredictionFrame` per target (§7.3).

### 6.3 Global pooling
**R-20.** Each M(k, s) is fitted on all units together. Unit identity must not enter as a numeric feature.
- A numeric country code tells a tree nothing real, and splits on it act as arbitrary groupings.
- Dhurb pools completely. The library has no source comparing complete pooling with per-country models for this kind of data; Montero-Manso & Hyndman 2021 is on the to-fetch list.
- Cross-learning across series: `Makridakis2022_M5Uncertainty` C-8087.
- Between-country variation carries most of the skill: `MuellerRauh2018_ReadingBetweenLines` C-6747.

---

## 7. Package architecture

### 7.1 Layout and boundary
These follow ADR-001, ADR-002 and the physical architecture standard.

```
views_dhurb/
  model/        hurdle model, sampler, configuration contract, frame boundary
                (never imports views_pipeline_core)
  manager/
    dhurb_manager.py   the only subclass of ForecastingModelManager
```

**R-21.** No module under `views_dhurb/model/` imports `views_pipeline_core`. A test enforces this.
- The model is policy; the pipeline is a detail: `Martin2017_CleanArch_Ch22_CleanArchitecture`; `Martin2017_CleanArch_Ch32_FrameworksAreDetails`.
- Implementation inheritance couples a subclass to its parent: `Ousterhout2018_SoftwareDesign_Ch19_SoftwareTrends`; `Martin2017_CleanArch_Ch11_DIP`.
- The hard-to-test part is kept thin: `Martin2017_CleanArch_Ch23_PresentersHumbleObjects`.
- views-baseline follows the same split: only its `manager/baseline_manager.py` imports pipeline-core (checked 2026-12-04).

### 7.2 Model-layer interface
**R-22.** The model layer exposes, at minimum:

- `DhurbModel(config)`: validates `config` with the configuration contract (R-26) on construction, and raises on any problem.
- `.fit(df) -> self`: fits all M(k, s) on the input frame (R-04, R-05, R-08).
- `.predict(df, origin_month) -> dict[str, PredictionFrame]`: for every target, draws S samples for months `origin_month + s`, s = 1…36, for every unit present at `origin_month`. The result has `y_pred` of shape (N, S), float32, and identifiers time = target month, unit = unit id.

The exact class split inside `model/` is the implementer's choice, within ADR-001's categories. One class per file.

### 7.3 Output format
**R-23.** Output is `prediction_format = "prediction_frame"`.
- **Evaluation:** `_evaluate_model_artifact` returns `Dict[target, List[PredictionFrame]]`, one frame per rolling origin (13). Dict keys equal `regression_targets` exactly. The frame is views-frames `PredictionFrame(y_pred (N,S) float32, SpatioTemporalIndex(time=month_id, unit=…, level=SpatialLevel.CM|PGM))`.
- **Forecasting:** `_forecast_model_artifact` returns `Dict[target, PredictionFrame]`.
- The samples array is the contract between Dhurb and the pipeline. It is a data format that outlives the code on both sides: `Kleppmann2017_DDIA_Ch04_EncodingAndEvolution`.

### 7.4 Configuration contract
**R-26.** A run must declare these keys. Missing, mistyped or out-of-range values raise before any work starts (ADR-009). Semantic keys have no defaults.

| Key | Kind | Rule |
|---|---|---|
| `name`, `algorithm` (`"DhurbModel"`), `level` (`"cm"` or `"pgm"`, plus the admin-1 value once views-frames defines it), `creator` | semantic | required by the platform |
| `regression_targets` | semantic | non-empty list of column names |
| `regression_sample_metrics` | semantic | as for the benchmark: `["CRPS","QS_sample","MCR_sample","Brier_rgs_sample"]` |
| `steps` = 1…`time_steps`, `time_steps`, `rolling_origin_stride` = 1 | semantic | `steps` must be exactly 1…`time_steps`; platform runs use `time_steps` = 36 (tests use fewer, for speed) |
| `prediction_format` = `"prediction_frame"`, `skip_predictions_delivery` (bool) | semantic | platform-required |
| `features` | semantic | explicit list of feature columns from the data factory (R-32); in version 1 the three target columns (R-33) |
| `n_samples` | semantic | positive int; 128 for benchmark comparison (R-14) |
| `seed` | semantic | int |
| `min_positive_rows` | semantic | positive int (R-11) |
| `early_stopping_months` | tuning | positive int (R-12) |
| `classifier` | tuning | dict of XGBoost parameters, all stated (R-09): `max_depth`, `learning_rate`, `subsample`, `max_estimators` (the early-stopping ceiling), `early_stopping_rounds` (patience), `n_jobs`, `eval_metric` = `"logloss"`, `scale_pos_weight` = 1. Any other key is refused |
| `head` | tuning | dict of NGBoost parameters: `learning_rate`, `max_stages`, `base_max_depth`, `early_stopping_rounds` (patience), `score` = `"CRPScore"` (R-02). Any other key or score is refused |
| maturity (`config_maturity.py`) | platform | as other views-models models |

### 7.5 Pipeline adapter
**R-24.** `views_dhurb/manager/dhurb_manager.py` defines `DhurbManager(ForecastingModelManager)`. It implements the abstract methods of views-pipeline-core 3.x (`managers/model/model.py`):

| Method | Does |
|---|---|
| `_train_model_artifact(self)` | reads the cached input via `self._get_cached_data_path()`; takes the training partition from the data loader's `partition_dict`; builds and fits `DhurbModel`; saves the artifact (R-25); returns the fitted model |
| `_evaluate_model_artifact(self, eval_type, artifact_name)` | loads the artifact (latest if `artifact_name` is empty); checks its stored configuration against the run's (R-25); returns the 13 per-origin frames per target (R-23) |
| `_forecast_model_artifact(self, artifact_name)` | the same, for the forecasting partition; returns one frame per target |
| `_evaluate_sweep(self, eval_type, model)` | the same as evaluation, for an in-memory model |

- `_evaluate_model_artifact_streaming` may be overridden later to cut memory use. It is not required in version 1.
- Configuration is read via `self.config` / `self.configs`. `config` returns a fresh dict on each access, so anything persisted goes through `self._config_manager.add_config(...)` (pipeline-core ADR-052).
- The adapter contains no model logic (ADR-001).
- Package registration in views-models: add `"DhurbModel": "views_dhurb"` (the import name, with an underscore) to `ALGORITHM_TO_PACKAGE` (`tests/test_algorithm_coherence.py`), and put `views-dhurb` as the first non-comment line of the model's `requirements.txt`.

### 7.6 Artifacts
**R-25.** An artifact is one file holding:
- every fitted M(k, s);
- the configuration it was trained with;
- the training window;
- the package version.

Rules:
- It is named with the platform template `{run_type}_model{suffix}_{YYYYmmdd_HHMMSS}{ext}` (views-pipeline-core `data/constants.py` `MODEL_ARTIFACT_TEMPLATE`).
- On load, the stored targets, steps, level, features and `n_samples` must equal the run's declared values. If they differ, loading raises (ADR-003, "Known-stale artifacts").
- On load, the artifact's file name must be for the run's run type, and its training window must end at the run's training-partition end and start no earlier than its start. Otherwise loading raises.
- A different package version is logged at WARNING, not refused: a release that only fixes the adapter or the sampler should not force a retrain. Changes that alter fitted models must say so in their release notes.
- The format is pickle, with the single suffix `.pkl`: pipeline-core's artifact finder accepts `.pkl` and not `.joblib`, and exactly one suffix.

---

## 8. Evaluation and acceptance

### 8.1 Benchmark and data
**R-27.** The benchmark is the cm conflictology model `ashen_condor`. Both models are scored:
- on the validation partition (test months 505–552);
- with the same 13 rolling origins;
- on the same targets and actuals (R-06);
- with the same S (R-14);
- on the same set of countries, under the same identifiers (both read from the data factory, R-32);
- by views-evaluation, with `evaluation_profile = "hydranet_ucdp"`, plus the fair CRPS computed from the same saved draws (R-29).

Reasons:
- Skill depends on the benchmark: `Pappenberger2015_BenchmarksHydrologicalEnsemble` C-6770.
- Conflict-history baselines are strong: `Hegre2022_LessonsEscalationCompetition` C-1434; `Hegre2025_PredictionChallenge` C-111; `vonDerMaase2025_CurrentsOfConflict` C-1347.

### 8.2 Scores
- **Primary:** mean **fair** CRPS per target over all unit-months, steps and origins. The pairwise term uses 1/(2S(S − 1)) instead of 1/(2S²), which removes the finite-sample penalty for i.i.d. draws: `Ferro2014_FairScoresEnsembleForecasts` C-1384, C-1386; `Zamo2018_EstimationCRPSLimitedInformation` C-1456. The standard CRPS that views-evaluation reports is shown alongside. Definition and sample form: `Gneiting2007_StrictlyProperScoringRules` C-31.
- **Secondary:** QS_sample, MCR_sample and Brier_rgs_sample, as declared; the interval score (`Bracher2021_EvaluatingEpidemicForecasts` C-1282).
- **Reading the numbers.** Mean CRPS on zero-inflated fatalities is dominated by a few high-fatality unit-months: `Mittermaier2025_ForestsOfUncertainty` C-8061 (grid level); `Bolin2023_LocalScaleInvarianceScoringRules` C-93. At country level the scores are not small (the benchmark scores around 49: `Hegre2025_PredictionChallenge` C-111), but a handful of large months can still decide a comparison. Report per target and per step, not only the grand mean: `Bosse2022_EvaluatingForecastsScoringutils` C-7506.

### 8.3 Split by conflict history (ex ante)
**R-28.** Results are also reported for two groups of units, defined *before* the forecast origin:
- **"recent conflict":** the unit had at least one month with the target > 0 in the 12 months up to and including the origin's feature month;
- **"no recent conflict":** all other units.

Do not split by violence observed in the test window. Conditioning evaluation on observed outcomes makes scores improper and rewards bad forecasts: `Lerch2017_ForecastersDilemmaExtremeEvents` C-79, C-80. Mittermaier's per-country split did exactly that (`Mittermaier2025_ForestsOfUncertainty` C-8063). Verify within subsets that share a base rate: `HamillJuras2006_ForecastSkillClimatology` C-6762, C-6767.

The "no recent conflict" group holds the hard problem of onset: `MuellerRauh2022_HardProblemPrediction` C-6754. Under a proper score, a calibrated p cannot lose to the benchmark in expectation within a group defined ex ante. A loss in this group therefore means p is too high there, or bad luck, not an unavoidable cost. It is checked with a reliability diagram restricted to the group (R-10): `Lerch2017_ForecastersDilemmaExtremeEvents` C-80; `Gneiting2011_ComparingDensityForecasts` C-53. (Mittermaier's weak country-level ranks, `Mittermaier2025_ForestsOfUncertainty` C-8063, come from comparing countries grouped by observed outcome, so they do not show such a cost.)

### 8.4 Calibration checks
- PIT histograms for counts, non-randomised: `Czado2009_PredictiveAssessmentCountData` C-3561.
- Calibration and sharpness: `Gneiting2007_CalibrationSharpness` C-3526, C-3529.
- A reliability diagram for the classifier's p (R-10).
- Coverage of central intervals; M5 found systematic under-coverage: `Makridakis2022_M5Uncertainty` C-8086.

These are diagnostics. They are reported, and are not pass/fail in version 1.

### 8.5 Significance
Differences in mean CRPS are tested with a conditional predictive ability test (Giacomini–White) on the score differences, aggregated per target month: `Giacomini2006_TestsConditionalPredictiveAbility` C-406, C-407. The rolling-origin score differences overlap and are autocorrelated (JS ch. 2 C-7012), so a naive t-test is not used.
- The 13 origins share most of their target months, so the test window is in effect one 48-month window. The test uses a HAC variance with a lag that covers the overlap, and the report states that 48 months give little power.
- The CRPS difference is reported with its interval, not only its sign: C-7409.

### 8.6 Acceptance rule (stated in advance)
**R-31. Development and acceptance use different partitions.**
- Every decision taken by looking at results is taken on the **calibration** partition only. This covers adding features (R-33) and OD-3, `min_positive_rows`, `early_stopping_months`, and any recalibration.
- The **validation** partition is scored once, with the configuration frozen. Any later re-run is labelled as a re-run in the report.
- Accuracy measured on data used to choose the model is optimistic: ESL ch. 7 C-8159, C-8161; `Harrell1996_MultivariablePrognosticModels` C-7137.

**R-29.** Dhurb version 1 is **accepted** for the cm ensemble if, on the validation partition:
1. its mean fair CRPS (§8.2) is lower than `ashen_condor`'s for `lr_sb_best`;
2. for `lr_ns_best` and `lr_os_best`, the Giacomini–White test (§8.5) does not reject equal accuracy in the benchmark's favour at 5%;
3. conditions 1 and 2 also hold within the "recent conflict" group (R-28);
4. R-15's reproducibility test and all tests of §9 pass.

- Each verdict is reported with the CRPS difference, its interval and the test's p-value.
- The "no recent conflict" group is reported, not gated. A loss there is read as evidence that p is miscalibrated in that group (§8.3).
- Calibration-partition results are reported alongside, but not gated, because development decisions were taken on them (R-31).
- **OD-5:** whether condition 1 should also require significance.
- If Dhurb fails the rule, the result is reported as it is. Whether to iterate is a maintainer decision, not a reason to tune against the validation partition.

---

## 9. Test requirements
Tests follow ADR-005: 🟩 green (happy path), 🟫 beige (edge cases), 🟥 red (red team). Each new test is seen to fail first.

- 🟩 **Recovery.** Simulate integer counts from a known p(x), μ(x) and σ(x), passed through the R-13 rule (Bernoulli, lognormal, round, floor at 1), so the test data are counts like the real data. On a held-out grid, a fitted M(k, s) must recover:
  - p within ±0.03;
  - P(Y = 1), P(Y = 2) and P(Y = 3) given Y > 0, within ±0.03;
  - the median of the positive part within 10%;
  - the coverage of central 80% intervals of the positive part within 80% ± 5 points. This checks σ(x), the parameter the head exists to learn. Coverage is measured with the randomised PIT for counts (`Czado2009_PredictiveAssessmentCountData`): a fixed interval on counts covers more than 80% even under the true model, while the randomised PIT is exactly uniform under it.
  - The simulated centres are exp(μ) ≥ 4.5. Where most positive counts are 1 or 2, the head does not meet these tolerances (OD-6); a strict expected-failure test records this.
  This is the simulation check SR ch. 12 recommends for mixture models (C-8119); `Marz2019_XGBoostLSS` C-8020 uses coverage on simulated heteroskedastic data the same way.
- 🟩 **Contract.** `predict` returns one `PredictionFrame` per target, with shape (N, S), float32, the correct identifiers, and keys equal to `regression_targets`.
- 🟩 **Reproducibility.** Same data, configuration and seed give byte-identical draws (R-15). A different seed gives different draws.
- 🟩 **End to end.** On a small synthetic panel, train → evaluate → forecast runs through `DhurbManager`, using a minimal fake of the pipeline inputs.
- 🟫 **Sampler limits.** p = 0 gives all-zero draws; p = 1 gives all draws ≥ 1; draws are never negative (R-13, R-17).
- 🟫 **Configuration refusals.** Each required key in R-26, missing or invalid, is refused with a message naming the key.
- 🟫 **Too few positives.** A target with fewer than `min_positive_rows` positive rows, in the fitting set or in the early-stopping holdout, raises (R-11).
- 🟫 **Tied ones.** In one covariate region, every positive count is 1. The fitted σ(x) there stays positive and finite, and the holdout CRPS stays finite (R-02).
- 🟫 **One unit, one target.** A single-unit panel and a single-target configuration work.
- 🟥 **Bad input.** NaN or infinite features or targets are refused (R-05).
- 🟥 **Leakage.** A feature set that includes the target at t + s, or anything after t, is caught. The test plants such a column and checks that held-out skill is not suspiciously perfect, or, better, that the frame boundary's time alignment is exactly t → t + s (R-07, R-08).
- 🟥 **Early-stopping gap.** For M(k, s), no fitting row has a target month later than T − H − s (R-12). The test checks the row sets directly.
- 🟥 **Classifier settings.** A configuration with an early-stopping metric other than log loss, `scale_pos_weight` ≠ 1, or class weighting is refused (R-09).
- 🟥 **Stale artifact.** Loading an artifact with a configuration that differs from the run's raises (R-25).
- 🟥 **Import boundary.** No module in `views_dhurb/model/` imports `views_pipeline_core` (R-21).
- **Mutation testing** runs on the changed code of the sampler, the hurdle model, the configuration contract and the frame boundary (ADR-005).

---

## 10. Known risks
To be entered in `reports/technical_risk_register.md` when the code exists:

1. **Classifier miscalibration on rare onsets.** p feeds Bernoulli(p) directly (R-10). The library shows the problem for logistic regression only (`King2001_RareEventsLogit` C-2645); the source for boosted trees (Niculescu-Mizil & Caruana 2005) is not yet in the library.
2. **Sparse positives for `ns` and `os` at long steps.** Too few rows, from few countries, for the head to learn σ(x) (R-11). This is an estimate; it is not shown in the library. Effective sample size for boosted trees is in Harrell's *Regression Modeling Strategies* (to fetch).
3. **Lognormal tail misfit.** Fatality tails may be heavier than lognormal. M5 winners improved the middle of the distribution and did worse in the tails: `Makridakis2022_M5Uncertainty` C-8085. On the log scale, departures in the tail are amplified when transformed back: `Duan1983_SmearingEstimate` C-797.
4. **No dependence across units or targets** (R-16).
5. **Observation error in the targets.** UCDP undercounts: `Vesco2026_UnderreportedDeathTollWars` C-113. Scores against noisy truth: `Ferro2017_MeasuringForecastPerformanceObservationError` C-74.
6. **No parameter uncertainty.** The predictive distribution uses fitted (p, μ, σ) as if they were known. It represents the noise in outcomes, not uncertainty about the fitted model, which is largest where data are sparse: `Kendall2017_WhatUncertaintiesDoWeNeed` C-1609. Expect under-coverage for `ns` and `os` at long steps and at onsets. If §8.4 shows this, it is this limitation, not necessarily the lognormal.
7. **A single test window.** The 13 origins overlap, so validation is in effect one 48-month window, and a few large months can decide the verdict (§8.2, §8.5).
8. **Head misfit at small counts (OD-6, accepted).** Found by the recovery test on simulated data (2026-12-04): where exp(μ) ≈ 1.6, the fitted σ is biased and P(Y = 1, 2, 3) is off by up to about 0.14. The cost on CRPS is small: on simulated single-region fits, Dhurb's draws scored 0.4–4% above a perfect model where most positives are 1 or 2, and no worse at exp(μ) ≥ 4.5. Drawing without rounding (continuous draws) scored slightly worse than rounding, because the actuals are integers. Registered as C-01, tier 3.

---

## 11. Open decisions
| ID | Decision | Blocks | Default if the maintainer has no preference |
|---|---|---|---|
| OD-1 | Feature set and source (§3.3) | — | **Decided 2026-12-04: data factory only; version 1 uses the three targets' own history (R-32, R-33)** |
| OD-2 | Head scoring rule (R-02) | — | **Decided 2026-12-04: CRPS** |
| OD-3 | Recalibrate p if the reliability check fails (R-10); decided on the calibration partition (R-31) | after the first calibration-partition run | no recalibration |
| OD-4 | Restore dependence between draws (Schaake shuffle / ECC) (R-16) | pgm aggregation, ensembles | not in v1 |
| OD-5 | Require significance for `sb` in the acceptance rule (R-29, condition 1) | acceptance | report, do not gate |
| OD-6 | How the head handles small counts (§10 item 8) | — | **Decided 2026-12-04: accept and report.** The bias costs 0.4–4% CRPS at small counts on simulated data and nothing at larger counts; an interval-censored score is not worth a custom ngboost score now. Revisit if the PIT at low counts (§8.4) shows it matters on real data |

---

## 12. References

### 12.1 Library sources cited
All are in `/home/simon/dev/library/papers/`.

**Hurdle models and zero-inflation**
- Cragg1971_LimitedDependentVariables
- Mullahy1986_ModifiedCountDataModels
- Lambert1992_ZeroInflatedPoisson
- McElreath2020_StatRethinking_Ch12_MonstersMixtures
- Kong2020_DeepHurdleNetworks
- Zhang2025_HurdleIMDLImbalancedRainfall
- Mittermaier2025_ForestsOfUncertainty
- ChenRoth2024_LogsWithZeros
- MullahyNorton2024_WhyTransformY

**Distributional boosting and forests**
- Duan2020_NGBoost
- Marz2019_XGBoostLSS
- Marz2022_DistributionalGradientBoostingMachines
- Cevid2022_DistributionalRandomForests
- Wager2014_ConfidenceIntervalsRandomForests
- Gneiting2005_EMOS
- Papoulis2002_ProbabilityRandomVariablesStochasticProcesses_Ch05_FunctionsOneRandomVariable
- Kendall2017_WhatUncertaintiesDoWeNeed

**Log scale**
- Duan1983_SmearingEstimate
- Manning1999_EstimatingLogModels
- Gneiting2011_MakingEvaluatingPointForecasts

**Ensembles**
- Hastie2009_ESL_Ch08_ModelInferenceAveraging
- Hastie2009_ESL_Ch15_RandomForests
- Lakshminarayanan2017_DeepEnsembles

**Boosting**
- Hastie2009_ESL_Ch10_BoostingAdditiveTrees
- Chen2016_XGBoost
- King2001_RareEventsLogit
- Dimitriadis2024_ProbabilisticClassifiersTriptych
- Harrell1996_MultivariablePrognosticModels
- HeGarcia2009_LearningFromImbalancedData

**Model selection**
- Hastie2009_ESL_Ch07_ModelAssessmentSelection

**Scoring and calibration**
- Gneiting2007_StrictlyProperScoringRules
- Gneiting2007_CalibrationSharpness
- Hersbach2000_DecompositionCRPSEnsemble
- Zamo2018_EstimationCRPSLimitedInformation
- Ferro2008_EffectEnsembleSizeRPS
- Ferro2014_FairScoresEnsembleForecasts
- Leutbecher2019_EnsembleSizeSuboptimal
- Gneiting2011_ComparingDensityForecasts
- JolliffeStephenson2012_ForecastVerification_Ch12_EpilogueNewDirections
- Serafini2025_BenchmarkTenYearsProspectiveCSEPForecastsCalifornia
- Czado2009_PredictiveAssessmentCountData
- Lerch2017_ForecastersDilemmaExtremeEvents
- HamillJuras2006_ForecastSkillClimatology
- Bracher2021_EvaluatingEpidemicForecasts
- Bolin2023_LocalScaleInvarianceScoringRules
- Bosse2022_EvaluatingForecastsScoringutils
- Giacomini2006_TestsConditionalPredictiveAbility
- Pappenberger2015_BenchmarksHydrologicalEnsemble
- JolliffeStephenson2012_ForecastVerification_Ch02_BasicConcepts
- JolliffeStephenson2012_ForecastVerification_Ch08_EnsembleForecasts

**Multi-step, global and multi-target**
- VonDerMaase2025_ViEWSPipelineHandbook
- Hegre2019_ViEWS
- Hegre2021_ViEWS2020
- Lim2020_DeepLearningTimeSeriesSurvey
- Galbraith2003_ContentHorizons
- Makridakis2022_M5Uncertainty
- Smyl2020_HybridESSRNN
- Damato2025_IntermittentLocalVsGlobal
- MuellerRauh2018_ReadingBetweenLines
- Xin2022_MultiTaskOptimizationEvenHelp
- Kurin2022_UnitaryScalarizationMultiTask

**Dependence**
- Clark2004_SchaakeShuffle
- Schefzik2013_EnsembleCopulaCoupling
- Panagiotelis2023_ProbabilisticForecastReconciliation

**Intermittent demand**
- Croston1972_IntermittentDemand

**Conflict evaluation**
- Hegre2022_LessonsEscalationCompetition
- Hegre2025_PredictionChallenge
- vonDerMaase2025_CurrentsOfConflict
- MuellerRauh2022_HardProblemPrediction
- Vesco2026_UnderreportedDeathTollWars
- Ferro2017_MeasuringForecastPerformanceObservationError

**Architecture**
- Martin2017_CleanArch_Ch11_DIP
- Martin2017_CleanArch_Ch22_CleanArchitecture
- Martin2017_CleanArch_Ch23_PresentersHumbleObjects
- Martin2017_CleanArch_Ch32_FrameworksAreDetails
- Ousterhout2018_SoftwareDesign_Ch19_SoftwareTrends
- Kleppmann2017_DDIA_Ch04_EncodingAndEvolution

### 12.2 Relevant, not yet in the library
To be fetched before the claims that would rest on them are made:
- Niculescu-Mizil & Caruana 2005 (calibration of boosted probabilities)
- Kolassa 2016 (scoring intermittent count forecasts)
- Ben Taieb et al. 2012 (multi-step strategies)
- Montero-Manso & Hyndman 2021 (global vs local)
- Friedman 2001 (gradient boosting)
- Diebold & Mariano 1995
- Gneiting et al. 2008 (energy score)
- Percival & Gregory 2020 (*Architecture Patterns with Python*)
- Harvey, Leybourne & Newbold 1997 (small-sample correction to the Diebold–Mariano test)
- Hyndman & Athanasopoulos, *Forecasting: Principles and Practice*, 3rd ed., §5.10 (time-series cross-validation)
- Tashman 2000 (rolling-origin evaluation, with and without refitting)
- Bergmeir, Hyndman & Koo 2018 (cross-validation for autoregressive models)
- Krüger, Lerch, Thorarinsdottir & Gneiting 2021 (estimating CRPS from samples)
- Harrell, *Regression Modeling Strategies*, 2nd ed., ch. 4–5 (effective sample size, validation)
- Bishop 2006, *Pattern Recognition and Machine Learning*, §3.3.2 (predictive variance), §9.2.1 (maximum-likelihood singularities)
- Theis, van den Oord & Bethge 2016 (dequantisation and likelihoods of discrete data)
- Van Calster et al. 2019 (calibration of risk models)

### 12.3 Library metadata to correct
Known errors in the library's metadata; do not copy them into citations:
- Bergmeir2016: authors and title fields
- Meinshausen2006: venue should be *JMLR*
- Hegre2022, Dawid2007, Hyndman2011, Giannopoulos2025, Turkmen2021 and Schincariol2025: the title field holds a venue string
- Zito2025: authors field incomplete
