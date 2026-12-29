"""Customer questions, each with the document pages that answer it.

Written before measuring anything, and phrased the way a customer would ask
rather than with the documents' own words.
"""

HYGIENE = "Hygiene and Food Safety Report"
STORY = "Our Story"

QUESTIONS = [
    ("Do you follow HACCP?", {(HYGIENE, 2)}),
    ("How often does someone from outside check your kitchen?", {(HYGIENE, 2)}),
    ("Is veg food cooked separately from meat?", {(HYGIENE, 2)}),
    ("How do you make sure chicken is fully cooked?", {(HYGIENE, 2)}),
    ("Are you officially licensed to sell food?", {(HYGIENE, 3)}),
    ("Can you trace where an ingredient came from?", {(HYGIENE, 3)}),
    ("Are your cooks trained in hygiene?", {(HYGIENE, 4)}),
    ("Who is responsible for cleanliness at each restaurant?", {(HYGIENE, 4)}),
    ("How often do employees repeat their training?", {(HYGIENE, 4)}),
    ("How do you deal with rats and insects?", {(HYGIENE, 5)}),
    ("Is your water safe to drink?", {(HYGIENE, 5)}),
    ("Could my food contain traces of cashew?", {(HYGIENE, 5)}),
    ("Who are the owners?", {(STORY, 1), (STORY, 2), (STORY, 3)}),
    ("Where did the family come from?", {(STORY, 1)}),
    ("What did the owners' grandmother do?", {(STORY, 1)}),
    ("Where did Arjun learn to cook?", {(STORY, 2)}),
    ("What did Meera study at university?", {(STORY, 2)}),
    ("What business did they run before the restaurant?", {(STORY, 2)}),
    ("When did you open?", {(STORY, 3)}),
    ("Which cities can I find you in?", {(STORY, 3)}),
    ("Have you won any prizes?", {(STORY, 4)}),
    ("What happens to leftover food?", {(STORY, 4)}),
    ("Are you writing a recipe book?", {(STORY, 5)}),
    ("Is your packaging eco-friendly?", {(STORY, 5)}),
]
