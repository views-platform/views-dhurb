# views-dhurb

> **Intellectual credit.** All intellectual credit for Dhurb goes to **Håvard Hegre** and
> **Daniel Mittermaier**, with contributions from **Sun** and **Pinheiro**.

**Dhurb** (Distributional HURdle Boosting): a direct multi-step, multi-target hurdle model for
zero-inflated conflict fatality counts, with a gradient-boosted classifier and a
natural-gradient distributional boosting head. Part of the VIEWS platform; country-month (cm)
first, with admin-1-month and PRIO-GRID-month (pgm) designed for from the start. All data come
from views-datafactory.

**Status: implemented, not yet run on real data.** The model layer and the views-pipeline-core
adapter (`DhurbManager`) exist and are tested end to end on synthetic data. Not yet registered in
views-models, and not yet run on data-factory data. The full specification is [`docs/spec.md`](docs/spec.md). The implementation is written
from that spec alone, in a clean room: see [`CLAUDE.md`](CLAUDE.md).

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
