"""Online worktime summary domain for the HR attendance module."""

from .models import PeriodWindow
from .rules import calculate_late_deduction_hours, calculate_late_minutes

__all__ = [
    "PeriodWindow",
    "calculate_late_deduction_hours",
    "calculate_late_minutes",
]
