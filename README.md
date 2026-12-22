<div style="width: 100%; max-width: 1500px; height: 400px; overflow: hidden; position: relative;">
  <img src="https://github.com/user-attachments/assets/1ec9e217-508d-4b10-a41a-08dface269c7" alt="VIEWS Twitter Header" style="position: absolute; top: -50px; width: 100%; height: auto;">
</div>

# views-dhurb

**Dhurb builds on:**

- Hegre, H. (2024). SHURF: A hurdle random forest armed conflict prediction model accounting
  for uncertainty. Paper presented to the PACE Workshop, 7–8 March 2024, Dublin.
- Hegre, H., Vesco, P., Colaresi, M., et al. (2025). The 2023/24 VIEWS Prediction Challenge:
  Predicting the Number of Fatalities in Armed Conflict, with Uncertainty. *Journal of Peace
  Research*, 62(6), 2070–2087. https://doi.org/10.1177/00223433241300862
- Mittermaier, D., Bohne, T., Hofer, M., & Racek, D. (2025). Forests of Uncertaint(r)ees: Using
  tree-based ensembles to estimate probability distributions of future conflict. arXiv
  preprint arXiv:2512.06210. https://doi.org/10.48550/arXiv.2512.06210

**Also inspired by** other two-part (hurdle) models for zero-heavy outcomes, in conflict
forecasting and beyond:

- Fritz, C., Dworschak, C., & Mehrl, M. (2024). Predicting uncertainty in stages: Using a
  semiparametric hierarchical hurdle model for predicting distributions of conflict fatalities.
  Contribution to the 2023/24 VIEWS Prediction Challenge.
  https://viewsforecasting.org/wp-content/uploads/Fritz_VIEWSPredictionChallenge2023.pdf
- Muchlinski, D., & Thornhill, C. (2024). A zero-inflated Poisson generalized additive model for
  forecasting conflict fatalities. Contribution to the 2023/24 VIEWS Prediction Challenge.
  https://viewsforecasting.org/wp-content/uploads/Muchlinski_VIEWSPredictionChallenge2023.pdf
- Bodentien, T., & Rüter, L. (2024). Forecasting monthly fatalities via a negative binomial
  distribution and comparison with a hurdle model and neural networks. Contribution to the
  2023/24 VIEWS Prediction Challenge.
  https://viewsforecasting.org/wp-content/uploads/Bodentien_VIEWSPredictionChallenge2023.pdf
- Randahl, D., & Vegelius, J. (2024). Forecasting fatalities from state based conflicts using
  Markov models. Contribution to the 2023/24 VIEWS Prediction Challenge.
  https://viewsforecasting.org/wp-content/uploads/Randahl_VIEWSPredictionChallenge2023.pdf
- Hastie, T., Tibshirani, R., & Friedman, J. (2009). *The Elements of Statistical Learning*
  (2nd ed.), Section 10.14.2: a two-part model of fish catch with boosted trees, from models by
  J. Leathwick and J. Elith. Springer.
- Croston, J. D. (1972). Forecasting and stock control for intermittent demands. *Operational
  Research Quarterly*, 23(3), 289–303. https://doi.org/10.1057/jors.1972.50
- März, A. (2019). XGBoostLSS – An extension of XGBoost to probabilistic forecasting. arXiv
  preprint arXiv:1907.03178. https://doi.org/10.48550/arXiv.1907.03178
- März, A., & Kneib, T. (2022). Distributional Gradient Boosting Machines. arXiv preprint
  arXiv:2204.00778. https://doi.org/10.48550/arXiv.2204.00778
- So, B. (2023). Enhanced gradient boosting for zero-inflated insurance claims and comparative
  analysis of CatBoost, XGBoost, and LightGBM. arXiv preprint arXiv:2307.07771.
  https://doi.org/10.48550/arXiv.2307.07771
- Chevalier, D., & Côté, M.-P. (2024). From point to probabilistic gradient boosting for claim
  frequency and severity prediction. arXiv preprint arXiv:2412.14916.
  https://doi.org/10.48550/arXiv.2412.14916

**Related package.** Dhurb is closely related to Daniel Mittermaier's
[views-skstepshifter](https://github.com/views-platform/views-skstepshifter). Dhurb's model is
close to one skstepshifter configuration: the distributional hurdle model
(`SkDistributionalHurdleModel`) with an XGBoost classifier and an NGBoost regressor (LogNormal,
fitted by CRPS). It differs in three ways:

- each draw is zero with probability 1 − *p*, where skstepshifter keeps a fixed number,
  round(*p* · S), of non-zero draws;
- positive draws are random lognormal draws, where skstepshifter uses evenly spaced quantiles;
- both parts stop early on a time-ordered holdout and are then refitted on all training rows,
  where skstepshifter's classifier does not stop early and its NGBoost regressor can stop early
  only on a random share of the training rows.

> **Intellectual credit.** All intellectual credit for Dhurb goes to **Håvard Hegre** and
> **Daniel Mittermaier**, with contributions from **Xiaolong Sun** and **Dylan Dornin Pinheiro**.

**Dhurb** (Distributional HURdle Boosting): a direct multi-step, multi-target hurdle model for
zero-inflated conflict fatality counts, with a gradient-boosted classifier and a
natural-gradient distributional boosting head. Part of the VIEWS platform; country-month (cm)
first, with admin-1-month and PRIO-GRID-month (pgm) designed for from the start. All data come
from views-datafactory.

**Status: version 0.1.0 released on [PyPI](https://pypi.org/project/views-dhurb/) (2026-12-22);
run once on real data.** Install with `pip install views-dhurb`. The model layer and the
views-pipeline-core adapter (`DhurbManager`) are tested end to end on synthetic data. The model
`amber_heron` is registered in views-models (development branch) and has completed one
calibration run on data-factory data, from a local development install. The acceptance test on
the validation partition (spec R-29) has not been run.

The full specification is [`docs/spec.md`](docs/spec.md). The implementation is written from
that spec alone, in a clean room: see [`CLAUDE.md`](CLAUDE.md). Notebooks in
[`notebooks/`](notebooks/) show the forecasts as maps and timelines, and evaluate them beyond
CRPS against simple baselines and the benchmark model `ashen_condor`.

## What the model does (summary of the spec)

For every target and every forecast step *s* (1–36 months ahead):

1. An XGBoost classifier estimates the probability *p* that the month has any fatalities.
2. An NGBoost head with a lognormal distribution, trained only on months with fatalities,
   predicts a centre and a width for each unit-month.
3. Each predictive draw is zero with probability 1 − *p*, otherwise a rounded draw (at least 1)
   from that lognormal.

The output is a `PredictionFrame` of S samples per unit-month and target, consumed by
views-pipeline-core and scored by views-evaluation.

## License

MIT, see [LICENSE](LICENSE).

---

<p align="center">
  <img src="https://raw.githubusercontent.com/views-platform/docs/main/images/views_funders.png" alt="Views Funders" width="80%">
</p>
