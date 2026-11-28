"""Jedyna lista fikcyjnych osób dla generatora Keycloak + PostgreSQL HR."""
MANAGERS = [
    ("Marta", "Zielińska", "manager.it@example.test"),
    ("Piotr", "Wiśniewski", "manager.hr@example.test"),
    ("Karolina", "Nowicka", "manager.ops@example.test"),
]
STAFF = [
    ("Anna", "Kowalska", "anna.kowalska@example.test", 0),
    ("Adam", "Nowak", "adam.nowak@example.test", 0),
    ("Jakub", "Lewandowski", "jakub.lewandowski@example.test", 0),
    ("Zofia", "Wójcik", "zofia.wojcik@example.test", 0),
    ("Michał", "Kamiński", "michal.kaminski@example.test", 0),
    ("Ewa", "Maj", "ewa.maj@example.test", 1),
    ("Tomasz", "Lis", "tomasz.lis@example.test", 1),
    ("Natalia", "Dąbrowska", "natalia.dabrowska@example.test", 1),
    ("Paweł", "Zając", "pawel.zajac@example.test", 1),
    ("Oliwia", "Król", "oliwia.krol@example.test", 1),
    ("Kamil", "Sikora", "kamil.sikora@example.test", 2),
    ("Julia", "Kaczmarek", "julia.kaczmarek@example.test", 2),
    ("Filip", "Mazur", "filip.mazur@example.test", 2),
    ("Weronika", "Pawlak", "weronika.pawlak@example.test", 2),
    ("Szymon", "Czarnecki", "szymon.czarnecki@example.test", 2),
]
ADMIN = ("Admin", "HR", "admin@example.test")
PEOPLE = [(ADMIN[0], ADMIN[1], ADMIN[2], "ADMIN", None)] + [
    (first, last, email, "MANAGER", None) for first, last, email in MANAGERS
] + [(first, last, email, "EMPLOYEE", manager) for first, last, email, manager in STAFF]
assert len(PEOPLE) == 19
