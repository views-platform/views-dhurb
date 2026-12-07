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

**Status: implemented and run once on real data, not yet released.** The model layer and the
views-pipeline-core adapter (`DhurbManager`) are tested end to end on synthetic data. The model
`amber_heron` is registered in views-models (development branch) and has completed one
calibration run on data-factory data, from a local development install. views-dhurb is not yet
on PyPI. The acceptance test on the validation partition (spec R-29) has not been run.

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
