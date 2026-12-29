"""Customer questions, each with the document pages that answer it.

Written before measuring anything, and phrased the way a customer would ask
rather than with the documents' own words.
"""

HYGIENE = "Piadineria Hygiene Compliance Report"
HISTORY = "Piadineria Owner History and Achievements"

QUESTIONS = [
    ("Do you follow HACCP?", {(HYGIENE, 2)}),
    ("How often does someone from outside check your kitchen?", {(HYGIENE, 2)}),
    ("What do you do to avoid cross-contamination?", {(HYGIENE, 2)}),
    (
        "Which international standard do you use to manage food safety?",
        {(HYGIENE, 3), (HYGIENE, 1)},
    ),
    ("Can you trace where an ingredient came from?", {(HYGIENE, 3)}),
    ("Are your cooks trained in hygiene?", {(HYGIENE, 4)}),
    ("Who is responsible for cleanliness at each restaurant?", {(HYGIENE, 4)}),
    ("How often do employees repeat their training?", {(HYGIENE, 4)}),
    ("How do you deal with mice and insects?", {(HYGIENE, 5)}),
    ("Do you record fridge temperatures?", {(HYGIENE, 5)}),
    ("How do you control allergens?", {(HYGIENE, 5)}),
    ("Who are the owners?", {(HISTORY, 1), (HISTORY, 3), (HISTORY, 5)}),
    ("Where did the family come from?", {(HISTORY, 1)}),
    ("What did the owners' grandparents do?", {(HISTORY, 1)}),
    ("Where did Luca learn to cook?", {(HISTORY, 2)}),
    ("What did Sofia study at university?", {(HISTORY, 2)}),
    ("What business did they run before the restaurant?", {(HISTORY, 2)}),
    ("When did you open?", {(HISTORY, 3)}),
    ("Which cities can I find you in?", {(HISTORY, 3)}),
    ("How many things were on the first menu?", {(HISTORY, 3)}),
    ("Have you won any prizes?", {(HISTORY, 4)}),
    ("Do you give anything back to the community?", {(HISTORY, 4)}),
    ("Are you writing a recipe book?", {(HISTORY, 5)}),
    ("Is your packaging eco-friendly?", {(HISTORY, 5)}),
]
