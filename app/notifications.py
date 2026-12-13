"""Transaction-local notification producer; never commit or include sensitive payloads."""
from sqlalchemy import select
from .models import Account, Employee, Notification

MESSAGES = {
    "leave_submitted": "Nowy wniosek w kolejce Twojego zespołu.",
    "leave_withdrawn": "Pracownik wycofał oczekujący wniosek. Sprawdź kolejkę.",
    "leave_approved": "Twój wniosek został zatwierdzony.",
    "leave_rejected": "Twój wniosek został odrzucony.",
    "cancel_requested": "W kolejce zespołu pojawiła się prośba o cofnięcie wniosku.",
    "cancel_accepted": "Twoja prośba o cofnięcie wniosku została zaakceptowana.",
    "cancel_rejected": "Twoja prośba o cofnięcie wniosku została odrzucona.",
    "limit_changed": "Zmieniono Twój roczny limit urlopu.",
    "manager_changed": "Zmieniono przypisanie Twojego managera.",
    "role_changed": "Zmieniono uprawnienia Twojego konta.",
    "password_change": "Administrator wymaga zmiany Twojego hasła przy następnym logowaniu.",
}


def notify(db, recipient_id, kind):
    if kind not in MESSAGES:
        raise ValueError("Unknown notification kind")
    if recipient_id is not None:
        db.add(Notification(recipient_id=recipient_id, kind=kind))


def notify_employee(db, employee_id, kind):
    for recipient in db.scalars(select(Account.id).where(
            Account.employee_id == employee_id, Account.is_active.is_(True))):
        notify(db, recipient, kind)


def notify_manager(db, employee_id, kind):
    recipient = db.scalar(select(Account.id).join(Employee, Employee.manager_account_id == Account.id)
                          .where(Employee.id == employee_id, Account.is_active.is_(True),
                                 Account.role == "MANAGER", Account.employee_id != employee_id))
    notify(db, recipient, kind)


def notify_transition(db, leave, previous, current):
    if previous == "PENDING" and current == "CANCELLED":
        notify_manager(db, leave.employee_id, "leave_withdrawn")
    elif current == "CANCEL_REQUESTED":
        notify_manager(db, leave.employee_id, "cancel_requested")
    elif previous == "CANCEL_REQUESTED":
        notify_employee(db, leave.employee_id,
                        "cancel_accepted" if current == "CANCELLED" else "cancel_rejected")
    elif current in ("APPROVED", "REJECTED"):
        notify_employee(db, leave.employee_id, "leave_approved" if current == "APPROVED" else "leave_rejected")
