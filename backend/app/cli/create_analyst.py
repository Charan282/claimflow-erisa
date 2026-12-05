"""Interactive command-line analyst provisioning."""

import getpass
import sys
import warnings

from sqlalchemy.exc import SQLAlchemyError

from app.core.analyst_validation import (
    normalize_email,
    normalize_full_name,
    validate_password_confirmation,
)
from app.db.session import SessionLocal
from app.services.analysts import (
    AnalystAlreadyExistsError,
    create_analyst,
)


def main() -> int:
    """Interactively create an analyst account."""

    print()
    print("ClaimFlow | Analyst Account Setup")
    print("-" * 32)
    print()

    if not sys.stdin.isatty():
        print(
            "Error: An interactive terminal is required.",
            file=sys.stderr,
        )
        return 1

    try:
        email = normalize_email(
            input("Email: ")
        )

        full_name = normalize_full_name(
            input("Full name: ")
        )

        # Reject password entry if hidden input
        # cannot be guaranteed.
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                getpass.GetPassWarning,
            )

            password = getpass.getpass(
                "Password: "
            )

            confirmation = getpass.getpass(
                "Confirm password: "
            )

        validate_password_confirmation(
            password,
            confirmation,
        )

        with SessionLocal() as db:
            result = create_analyst(
                db,
                email=email,
                full_name=full_name,
                password=password,
            )

    except AnalystAlreadyExistsError:
        print(
            "\nError: An analyst with this email "
            "already exists.",
            file=sys.stderr,
        )
        return 1

    except getpass.GetPassWarning:
        print(
            "\nError: Secure password input "
            "is unavailable.",
            file=sys.stderr,
        )
        return 1

    except (ValueError, TypeError) as exc:
        print(
            f"\nValidation error: {exc}",
            file=sys.stderr,
        )
        return 1

    except (KeyboardInterrupt, EOFError):
        print(
            "\nAccount creation cancelled.",
            file=sys.stderr,
        )
        return 130

    except SQLAlchemyError:
        print(
            "\nDatabase error: Account creation failed. "
            "Verify the database configuration "
            "and migrations.",
            file=sys.stderr,
        )
        return 1

    print()
    print("Analyst account created successfully.")
    print()
    print(f"User ID: {result.id}")
    print(f"Email: {result.email}")
    print(f"Full name: {result.full_name}")
    print(
        "Status: "
        + ("Active" if result.is_active else "Inactive")
    )
    print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
