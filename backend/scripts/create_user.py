"""Create or reset the single PLAAI user account.

Usage (inside the backend container):
    python scripts/create_user.py                 # asks for username and password
    python scripts/create_user.py --username greg # asks for password only
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import get_sessionmaker  # noqa: E402
from app.models.user import User  # noqa: E402

MIN_PASSWORD_LENGTH = 12


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--username")
    args = parser.parse_args()

    username = args.username or input("Nazwa użytkownika: ").strip()
    password = getpass.getpass("Hasło: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków.", file=sys.stderr)
        return 1
    if getpass.getpass("Powtórz hasło: ") != password:
        print("Hasła nie są takie same.", file=sys.stderr)
        return 1

    with get_sessionmaker()() as session:
        existing = session.execute(
            select(User).where(User.username == username)
        ).scalar_one_or_none()
        if existing:
            existing.password_hash = hash_password(password)
            print(f"Zmieniono hasło użytkownika {username}.")
        else:
            count = session.execute(select(func.count()).select_from(User)).scalar_one()
            if count:
                print("Konto już istnieje. PLAAI ma jedno konto użytkownika.", file=sys.stderr)
                return 1
            session.add(User(username=username, password_hash=hash_password(password)))
            print(f"Utworzono użytkownika {username}.")
        session.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
