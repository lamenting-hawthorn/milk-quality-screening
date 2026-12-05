"""Grounded LLM report writer.

Facts come from code (:mod:`reports.facts`), the model writes prose with ``{{fact:ID}}`` placeholders, a validator
(:mod:`reports.grounding`) rejects anything that is not grounded, and a deterministic template is the fallback so a
report is always produced. The core of this package uses only the standard library.
"""

from reports.facts import Fact, FactTable, build_fact_table
from reports.writer import Report, generate_report

__version__ = "0.1.0"
__all__ = ["Fact", "FactTable", "Report", "build_fact_table", "generate_report", "__version__"]
