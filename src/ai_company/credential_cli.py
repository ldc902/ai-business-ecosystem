from __future__ import annotations

import argparse
import getpass
import sys
import warnings

from .credential_store import (
    PROVIDER_CREDENTIAL_IDS,
    CredentialStoreError,
    KeyringSecretStore,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-provider-credential",
        description="Manage provider API credentials in the local operating-system keyring.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    set_parser = commands.add_parser("set", help="securely add or replace one provider credential")
    set_parser.add_argument("provider", choices=sorted(PROVIDER_CREDENTIAL_IDS))
    delete_parser = commands.add_parser("delete", help="delete one provider credential")
    delete_parser.add_argument("provider", choices=sorted(PROVIDER_CREDENTIAL_IDS))
    commands.add_parser("status", help="list configured/not-configured status only")
    return parser


def _get_hidden_secret(prompt: str) -> str:
    """Refuse getpass's echoed-input fallback when the terminal cannot hide input."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(prompt)
    except getpass.GetPassWarning:
        raise CredentialStoreError(
            "The terminal cannot safely hide credential input; use a secure interactive terminal."
        ) from None


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        store = KeyringSecretStore()
        if args.command == "status":
            print(f"Credential backend: {store.backend_name}")
            for item in store.list_status():
                state = "configured" if item.configured else "not configured"
                print(f"{item.provider_name}: {state}")
            return 0

        if args.command == "set":
            first = _get_hidden_secret(f"Enter {args.provider} API key (input hidden): ")
            second = _get_hidden_secret("Confirm API key (input hidden): ")
            if first != second:
                print("Credential confirmation did not match.", file=sys.stderr)
                return 2
            store.set_secret(args.provider, first)
            print(f"{args.provider} credential saved in the operating-system keyring.")
            return 0

        if args.command == "delete":
            confirmation = input(
                f"Type DELETE to remove the {args.provider} credential from the OS keyring: "
            )
            if confirmation != "DELETE":
                print("Credential deletion cancelled.")
                return 2
            deleted = store.delete_secret(args.provider)
            print(
                f"{args.provider} credential deleted."
                if deleted
                else f"No {args.provider} credential was configured."
            )
            return 0

        return 2
    except CredentialStoreError as exc:
        # Store errors contain only sanitized reason codes/messages, never secret values.
        print(str(exc), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print(
            "Credential operation was cancelled. No credential was saved.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
