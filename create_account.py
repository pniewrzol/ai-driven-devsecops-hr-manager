#!/usr/bin/env python3
"""Operator-only bootstrap and reviewed linking of Keycloak identities."""
import argparse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.config import IDENTITY_ISSUER
from app.database import SessionLocal
from app.identity_errors import IdentityProviderUnavailable, InvalidIdentityToken
from app.keycloak_admin import lookup_identity
from app.models import Account


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    bootstrap = subparsers.add_parser("bootstrap-admin", help="Create the first local administrator")
    bootstrap.add_argument("--email", required=True)
    bootstrap.add_argument("--issuer", required=True)
    bootstrap.add_argument("--subject", required=True)
    link = subparsers.add_parser("link", help="Link an existing local account by its numeric ID")
    link.add_argument("--account-id", required=True, type=int)
    link.add_argument("--issuer", required=True)
    link.add_argument("--subject", required=True)
    args = parser.parse_args()
    if not args.subject or args.subject != args.subject.strip() or len(args.subject) > 128:
        parser.error("Invalid Keycloak subject")
    if not IDENTITY_ISSUER or args.issuer != IDENTITY_ISSUER:
        parser.error("Issuer must exactly match the configured Keycloak issuer")
    try:
        lookup_identity(args.subject)
    except InvalidIdentityToken:
        parser.error("Keycloak user does not exist or is disabled")
    except IdentityProviderUnavailable:
        parser.error("Keycloak user lookup unavailable")
    with SessionLocal() as db:
        if db.scalar(
            select(Account).where(
                Account.identity_issuer == args.issuer,
                Account.identity_uid == args.subject,
            )
        ):
            parser.error("Identity already linked")
        if args.action == "bootstrap-admin":
            email = args.email.strip().lower()
            if not email or "@" not in email:
                parser.error("Invalid email")
            if db.scalar(select(Account).where(Account.role == "ADMIN")):
                parser.error("An administrator already exists; use reviewed linking for an existing account")
            if db.scalar(select(Account).where(Account.email == email)):
                parser.error("Account already exists; link by account ID instead")
            db.add(Account(email=email, identity_issuer=args.issuer, identity_uid=args.subject, role="ADMIN"))
        else:
            account = db.get(Account, args.account_id)
            if account is None or account.identity_uid is not None or account.identity_issuer is not None:
                parser.error("Account does not exist or is already linked")
            account.identity_issuer = args.issuer
            account.identity_uid = args.subject
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            parser.error("Account or identity already exists")
    print("Keycloak identity link saved; no password was collected.")


if __name__ == "__main__":
    main()
