"""Achievement — achievement loss metric, progress tracking, milestone detection.
Part of the PLATO framework."""
from .achievement import AchievementSystem, Achievement

# The package has always advertised ``AchievementTracker`` as its public name;
# keep it working as an alias of the implementation class.
AchievementTracker = AchievementSystem

__version__ = "0.1.0"
__all__ = ["AchievementSystem", "AchievementTracker", "Achievement"]
