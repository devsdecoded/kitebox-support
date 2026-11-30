"""The course calendar: "today" is a constant, never the real clock.

Every lesson, eval and test must give the same answer on any day the learner runs it,
because return windows and price adjustments are decided by date arithmetic. Code that
needs the date takes it as a parameter and defaults to these constants.
"""

from __future__ import annotations

from datetime import date, datetime

COURSE_TODAY = date(2026, 11, 20)  # a Friday
COURSE_NOW = datetime(2026, 11, 20, 12, 0)
