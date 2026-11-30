"""Invented customer and reviewer names. Surnames are made up, so no real person is meant."""

from __future__ import annotations

import random

FIRST_NAMES = ("Ada", "Bram", "Cleo", "Dario", "Esme", "Farid", "Gwen", "Hugo", "Ilse", "Jonas", "Kira",
               "Luca", "Maren", "Nils", "Odile", "Pavel", "Quinn", "Rhea", "Soren", "Talia", "Ugo", "Vera",
               "Wren", "Xavi", "Yara", "Zane", "Alma", "Boris", "Carys", "Dmitri", "Elin", "Fenna")
LAST_NAMES = ("Alderwick", "Brennick", "Corvane", "Dunmere", "Eskelund", "Farrowby", "Galveston-Roe", "Harrowmoor",
              "Ivarsen", "Jessamy", "Kettlewood", "Larkspur", "Marrowfield", "Nettlebed", "Oakhollow",
              "Pennyroyal", "Quillfeather", "Ravensmoor", "Stillwater", "Thistledown", "Umberfield",
              "Vantongeren", "Wexcombe", "Yarrowby", "Zellmann", "Ashbourne-Vale", "Brightwater", "Caldermoor")


class NamePool:
    """Hands out unique (name, email) pairs from a seeded random stream."""

    def __init__(self, rng: random.Random) -> None:
        self._rng, self._used = rng, set()

    def person(self) -> tuple[str, str]:
        while True:
            first, last = self._rng.choice(FIRST_NAMES), self._rng.choice(LAST_NAMES)
            if (first, last) not in self._used:
                self._used.add((first, last))
                email = f"{first}.{last}".lower().replace("-", "") + "@example.com"
                return f"{first} {last}", email

    def short(self) -> str:
        return f"{self._rng.choice(FIRST_NAMES)} {self._rng.choice(LAST_NAMES)[0]}."
