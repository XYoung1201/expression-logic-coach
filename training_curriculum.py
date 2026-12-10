"""Resolve a practice goal and a held-out question from the authored curriculum."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path


DATA = Path(__file__).resolve().parent / "training"


@lru_cache(maxsize=1)
def curriculum():
    with (DATA / "objectives.json").open(encoding="utf-8") as source:
        goals = json.load(source)
    with (DATA / "word-transfers.json").open(encoding="utf-8") as source:
        words = json.load(source)
    return goals["objectives"], goals["scenes"], words


@dataclass(frozen=True)
class Lesson:
    objective: str
    label: str
    criterion: str
    probe: str
    transfer_prompt: str
    transfer_example: str


def get_lesson(exercise):
    if exercise.scene.get("objective") and exercise.scene["id"][:1] in ("S", "W", "X"):
        from course_coaching import get_course_lesson
        return get_course_lesson(exercise)
    objectives, scenes, words = curriculum()
    scene_id = exercise.scene["id"]
    if exercise.task == "word":
        item = words.get(scene_id, {}).get(exercise.term["word"])
        if item is None:
            return None
        objective_id = item["objective"]
        assessment = item
    else:
        item = scenes.get(scene_id)
        if item is None:
            return None
        objective_id = item["objective"]
        assessment = (objectives[objective_id]["parallel"] if exercise.transfer_variant == "parallel"
                      else {"prompt": exercise.scene["transfer"], "example": item["example"]})
    goal = objectives[objective_id]
    return Lesson(objective_id, goal["label"], goal["criterion"], goal["probe"],
                  assessment["prompt"], assessment["example"])


def public_training(catalog_scenes):
    """Expose goals used by this catalog. Keep all transfer materials server-side."""
    objectives, scenes, words = curriculum()
    return {
        "objectives": {
            key: {"label": item["label"], "criterion": item["criterion"]}
            for key, item in objectives.items()
        },
        "scenes": {key: scenes[key]["objective"] for key in catalog_scenes if key in scenes},
        "words": {
            key: {term["word"]: words[key][term["word"]]["objective"]
                  for term in scene["terms"] if term["word"] in words[key]}
            for key, scene in catalog_scenes.items() if key in words
        },
    }
