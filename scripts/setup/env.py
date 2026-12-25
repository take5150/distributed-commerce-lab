from pathlib import Path
import secrets
import os

os.umask(0o077)
if not Path(".env").exists():
    with open(".env", "x") as output:
        for line in Path(".env.example").read_text().splitlines():
            print(line.replace("generate-on-setup", secrets.token_hex(24)), file=output)
