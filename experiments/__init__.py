"""Experiment harnesses for validating the milk-quality screening engine.

Three experiments from the project's validation plan:

* **M1** :mod:`experiments.benchmark` - in-silico detection benchmark.
* **M2** :mod:`experiments.retrospective` - retrospective check against plant lab records.
* **M4** :mod:`experiments.drift` - analyser (AMCU) calibration drift detection.

The harnesses only call the public functions of :mod:`pipeline` and therefore work
with any version of the engine that keeps that API.
"""

__all__ = ["benchmark", "common", "drift", "retrospective", "synthetic"]
