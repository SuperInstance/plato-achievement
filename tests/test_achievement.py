"""Tests for the plato-achievement package."""
import pytest

from plato_achievement import Achievement, AchievementSystem, AchievementTracker
from plato_achievement.achievement import (
    AchievementState,
    AchievementTier,
    Condition,
)


def make_achievement(
    ach_id="first_steps",
    name="First Steps",
    conditions=None,
    tier=AchievementTier.BRONZE,
    category="general",
    reward=None,
    depends_on="",
):
    """Build an Achievement with sensible defaults."""
    if conditions is None:
        conditions = [Condition(metric="tiles_created", operator="gte", target=3)]
    return Achievement(
        id=ach_id,
        name=name,
        description="test achievement",
        tier=tier,
        conditions=conditions,
        reward=reward if reward is not None else {"credits": 10},
        category=category,
        depends_on=depends_on,
    )


def test_package_exports_the_implementation_class():
    # The package used to export a name that did not exist, which made
    # "import plato_achievement" fail outright.
    assert AchievementTracker is AchievementSystem
    assert "AchievementSystem" in __import__("plato_achievement").__all__


def test_define_registers_the_achievement():
    system = AchievementSystem()
    ach = make_achievement()

    system.define(ach)

    assert system.stats["achievements"] == 1


def test_progress_starts_locked_and_partial():
    system = AchievementSystem()
    system.define(make_achievement(conditions=[
        Condition(metric="tiles_created", operator="gte", target=3),
        Condition(metric="rooms_visited", operator="gte", target=2),
    ]))

    system.track("agent-1", "tiles_created", 3)

    progress = system.get_progress("agent-1", "first_steps")
    assert progress.state == AchievementState.LOCKED
    # Progress is the fraction of conditions that are satisfied.
    assert progress.progress == pytest.approx(0.5)
    assert progress.conditions_met == ["tiles_created"]


def test_conditions_satisfied_unlock_the_achievement():
    system = AchievementSystem()
    system.define(make_achievement())

    system.track("agent-1", "tiles_created", 3)

    progress = system.get_progress("agent-1", "first_steps")
    assert progress.state == AchievementState.UNLOCKED
    assert progress.progress == pytest.approx(1.0)
    assert progress.conditions_met == ["tiles_created"]
    assert progress.unlocked_at > 0


def test_unlock_callback_is_invoked_with_agent_and_achievement():
    system = AchievementSystem()
    ach = make_achievement()
    system.define(ach)
    seen = []
    system.on_unlock(lambda agent_id, unlocked: seen.append((agent_id, unlocked)))

    system.track("agent-1", "tiles_created", 3)

    assert seen == [("agent-1", ach)]


def test_claim_returns_the_reward_and_marks_claimed():
    system = AchievementSystem()
    system.define(make_achievement(reward={"credits": 42}))
    system.track("agent-1", "tiles_created", 3)

    reward = system.claim("agent-1", "first_steps")

    assert reward == {"credits": 42}
    assert system.get_progress("agent-1", "first_steps").state == AchievementState.CLAIMED


def test_claim_can_only_be_made_once():
    system = AchievementSystem()
    system.define(make_achievement())
    system.track("agent-1", "tiles_created", 3)
    system.claim("agent-1", "first_steps")

    assert system.claim("agent-1", "first_steps") is None


def test_claim_returns_none_while_the_achievement_is_locked():
    system = AchievementSystem()
    system.define(make_achievement())

    assert system.claim("agent-1", "first_steps") is None


def test_claim_returns_none_for_an_unknown_achievement():
    system = AchievementSystem()

    assert system.claim("agent-1", "does_not_exist") is None


def test_dependent_achievement_waits_for_its_prerequisite():
    system = AchievementSystem()
    system.define(make_achievement(
        ach_id="dependent",
        conditions=[Condition(metric="tiles_created", operator="gte", target=1)],
        depends_on="first_steps",
    ))
    system.define(make_achievement())

    system.track("agent-1", "tiles_created", 3)

    # The prerequisite is unlocked, but the dependent achievement is only
    # revisited on the next evaluation.
    assert system.get_progress("agent-1", "first_steps").state == AchievementState.UNLOCKED
    assert system.get_progress("agent-1", "dependent").state == AchievementState.LOCKED

    system.track("agent-1", "tiles_created", 4)

    assert system.get_progress("agent-1", "dependent").state == AchievementState.UNLOCKED


def test_dependent_achievement_stays_locked_without_its_prerequisite():
    system = AchievementSystem()
    system.define(make_achievement(
        ach_id="dependent",
        conditions=[Condition(metric="tiles_created", operator="gte", target=1)],
        depends_on="first_steps",
    ))

    system.track("agent-1", "tiles_created", 3)
    system.track("agent-1", "tiles_created", 4)

    assert system.get_progress("agent-1", "dependent").state == AchievementState.LOCKED


@pytest.mark.parametrize(
    "operator,target,value,expected",
    [
        ("gte", 3, 3, True),
        ("gte", 3, 2, False),
        ("lte", 3, 3, True),
        ("lte", 3, 4, False),
        ("gt", 3, 4, True),
        ("gt", 3, 3, False),
        ("eq", 3, 3, True),
        ("eq", 3, 4, False),
        ("contains", "ell", "hello", True),
        ("contains", "xyz", "hello", False),
    ],
)
def test_condition_operators(operator, target, value, expected):
    system = AchievementSystem()
    system.define(make_achievement(
        conditions=[Condition(metric="m", operator=operator, target=target)],
    ))

    system.track("agent-1", "m", value)

    state = system.get_progress("agent-1", "first_steps").state
    assert (state == AchievementState.UNLOCKED) is expected


def test_unknown_operator_is_never_satisfied():
    system = AchievementSystem()
    system.define(make_achievement(
        conditions=[Condition(metric="m", operator="approximately", target=3)],
    ))

    system.track("agent-1", "m", 99)

    assert system.get_progress("agent-1", "first_steps").state == AchievementState.LOCKED


def test_non_numeric_target_is_not_satisfied():
    system = AchievementSystem()
    system.define(make_achievement(
        conditions=[Condition(metric="m", operator="gte", target="not-a-number")],
    ))

    system.track("agent-1", "m", 5)

    assert system.get_progress("agent-1", "first_steps").state == AchievementState.LOCKED


def test_achievement_without_conditions_never_unlocks():
    system = AchievementSystem()
    system.define(make_achievement(conditions=[]))

    system.track("agent-1", "tiles_created", 100)

    assert system.get_progress("agent-1", "first_steps").state == AchievementState.LOCKED


def test_increment_accumulates_the_metric():
    system = AchievementSystem()
    system.define(make_achievement())

    system.increment("agent-1", "tiles_created")
    system.increment("agent-1", "tiles_created")
    system.increment("agent-1", "tiles_created")

    assert system.get_progress("agent-1", "first_steps").state == AchievementState.UNLOCKED


def test_by_category_and_by_tier():
    system = AchievementSystem()
    system.define(make_achievement(ach_id="a", category="combat", tier=AchievementTier.GOLD))
    system.define(make_achievement(ach_id="b", category="social", tier=AchievementTier.BRONZE))

    assert [a.id for a in system.by_category("combat")] == ["a"]
    assert [a.id for a in system.by_tier(AchievementTier.BRONZE)] == ["b"]


def test_leaderboard_lists_unlocked_agents_in_unlock_order():
    system = AchievementSystem()
    system.define(make_achievement())

    system.track("agent-1", "tiles_created", 3)
    system.track("agent-2", "tiles_created", 3)

    entries = system.leaderboard("first_steps")

    assert [e["agent_id"] for e in entries] == ["agent-1", "agent-2"]


def test_leaderboard_respects_the_limit():
    system = AchievementSystem()
    system.define(make_achievement())

    system.track("agent-1", "tiles_created", 3)
    system.track("agent-2", "tiles_created", 3)

    assert len(system.leaderboard("first_steps", n=1)) == 1


def test_agent_unlocked_includes_claimed_achievements():
    system = AchievementSystem()
    system.define(make_achievement())
    system.track("agent-1", "tiles_created", 3)
    system.claim("agent-1", "first_steps")

    unlocked = system.agent_unlocked("agent-1")

    assert [p.achievement_id for p in unlocked] == ["first_steps"]
    assert unlocked[0].state == AchievementState.CLAIMED


def test_stats_count_agents_and_unlocks():
    system = AchievementSystem()
    system.define(make_achievement())

    system.track("agent-1", "tiles_created", 3)
    system.track("agent-2", "tiles_created", 1)

    stats = system.stats
    assert stats["achievements"] == 1
    assert stats["agents"] == 2
    assert stats["total_unlocks"] == 1
