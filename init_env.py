"""Create fresh local configuration without reading any other application."""

import os
import secrets
from pathlib import Path


def main():
    path = Path(".env")
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf8") as f:
            for name in [
                "POSTGRES_PASSWORD",
                "OBJECT_PASSWORD",
                "SESSION_KEY",
                "DB_APP_PASSWORD",
            ]:
                print(name + "=" + secrets.token_hex(32), file=f)
            print("APP_URL=http://127.0.0.1:8512", file=f)
            print("GOOGLE_CLIENT_ID=\nGOOGLE_CLIENT_SECRET=", file=f)
    elif not any(
        line.startswith("DB_APP_PASSWORD=")
        for line in path.read_text("utf8").splitlines()
    ):
        with path.open("a", encoding="utf8") as f:
            print("\nDB_APP_PASSWORD=" + secrets.token_hex(32), file=f)


if __name__ == "__main__":
    main()
