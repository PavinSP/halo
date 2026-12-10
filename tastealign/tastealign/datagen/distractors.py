"""Off-topic user turns. They add realism and test whether the model gets distracted (they carry NO preference)."""
from __future__ import annotations

import random

from tastealign.schema import Event

BANK = [
    "exam period is killing me, library until midnight every day", "ugh my train was 40 minutes late again",
    "it's freezing here today, my hands are numb", "so tired, didn't sleep much last night",
    "I just booked flights home for the holidays", "my laptop fan is making a horrible noise",
    "finally finished my assignment, such a relief", "the weather has been so grey this week",
    "my neighbour was playing music until 2am", "I need to renew my bike lock, mine broke",
    "just got back from the gym", "can't believe how expensive everything is lately",
    "my phone battery dies so fast now", "had a really long meeting today",
    "I'm thinking about adopting a cat", "the supermarket was out of oat milk, annoying",
    "my cousin is moving to Hamburg in the spring", "I've started learning guitar",
    "so much laundry to do this weekend", "there was a big football match last night, so loud outside",
    "I'm trying to wake up earlier these days", "my internet kept dropping during class",
    "found a cute cafe near campus today", "my plants are all dying, I have no green thumb",
]


def sample_distractors(rng: random.Random, k: int) -> list[Event]:
    return [Event(t=0, kind="distractor", owner="self", note=text) for text in rng.sample(BANK, k)]
