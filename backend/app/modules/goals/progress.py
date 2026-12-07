"""Progress and pace of a goal."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.modules.goals.models import Goal, GoalKind, GoalStatus


@dataclass
class GoalProgress:
    share: float  # 0..1
    expected: float | None  # share expected by now from the dates (None: no deadline)
    pace: str  # done | ahead | on_track | behind | late | none
    days_left: int | None


def progress(goal: Goal, today: date) -> GoalProgress:
    if goal.status == GoalStatus.DONE:
        share = 1.0
    elif goal.kind == GoalKind.MILESTONES:
        total = len(goal.milestones)
        share = sum(1 for m in goal.milestones if m.done_on) / total if total else 0.0
    elif goal.kind == GoalKind.NUMBER:
        start, target = goal.start_value, goal.target_value
        current = goal.current_value if goal.current_value is not None else start
        if start is None or target is None or current is None or target == start:
            share = 0.0
        else:
            share = max(0.0, min(1.0, (current - start) / (target - start)))
    else:
        share = 0.0

    days_left = (goal.target_date - today).days if goal.target_date else None
    expected = None
    if goal.target_date and goal.target_date > goal.created_on:
        span = (goal.target_date - goal.created_on).days
        expected = max(0.0, min(1.0, (today - goal.created_on).days / span))

    if goal.status == GoalStatus.DONE or share >= 1:
        pace = "done"
    elif goal.status != GoalStatus.ACTIVE or expected is None:
        pace = "none"
    elif days_left is not None and days_left < 0:
        pace = "late"
    elif goal.kind == GoalKind.SINGLE:
        pace = "on_track"  # nothing to measure until it is done
    elif share >= expected + 0.1:
        pace = "ahead"
    elif share >= expected - 0.1:
        pace = "on_track"
    else:
        pace = "behind"
    return GoalProgress(share=share, expected=expected, pace=pace, days_left=days_left)


PACE_LABELS = {
    "done": "concluída",
    "ahead": "adiantada",
    "on_track": "no ritmo",
    "behind": "atrasada",
    "late": "prazo vencido",
    "none": "",
}
