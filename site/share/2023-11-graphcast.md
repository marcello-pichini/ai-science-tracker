# GraphCast: global 10-day weather forecasts

2023-11-graphcast · Published 2023-11-14 · Entry updated 2026-12-07

Google DeepMind · Peer-reviewed paper

GraphCast outperforms ECMWF’s deterministic HRES on 90.3% of 1,380 evaluated variable and forecast lead-time combinations and produces a 10-day forecast in under a minute on a single TPU. Training uses ERA5 reanalysis. The result for 1,380 targets appeared in the August 2023 preprint revision before the journal paper and announcement on 14 November 2023.

## AI contribution

GraphCast (graph neural network) — A machine-learning model trained directly on reanalysis data.

## What was tested

Test type — retrospective or benchmark

10-day forecasts of hundreds of variables at 0.25° in under a minute; outperforms the most accurate operational deterministic systems on 90% of 1,380 verification targets; supports better tropical-cyclone, atmospheric-river and extreme-temperature prediction.

## Limits

Comparison with ensemble systems is not described in the abstract.

## Sources

- [Original source](<https://deepmind.google/blog/graphcast-ai-model-for-faster-and-more-accurate-global-weather-forecasting/>)
- [Paper](<https://doi.org/10.1126/science.adi2336>)

Cite the original source and credit discovery via [AI Science Tracker](https://aisciencetracker.org/share/2023-11-graphcast.html).

Catalog text © [AI Science Tracker](https://aisciencetracker.org/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Original sources retain their own terms.
