"""Fail CI on common accidental disclosures without displaying matched values."""
from pathlib import Path
import re
import subprocess
import sys

files = subprocess.check_output(["git","ls-files","-z"]).decode().strip("\0").split("\0")
patterns = [
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    rb"GOCSPX-[\w-]{16,}",
    rb"gh[pousr]_[a-zA-Z0-9]{30,}",
    rb"(?:AKIA|ASIA)[0-9A-Z]{16}",
    rb"(?m)^(?:SESSION_KEY|OBJECT_PASSWORD|DB_APP_PASSWORD|POSTGRES_PASSWORD|GOOGLE_CLIENT_SECRET)=\S{8,}",
    rb"[A-Za-z]:[\\/]+Users[\\/]+[^\\/]+[\\/]",
]
bad=False
for name in files:
    p=Path(name)
    if not p.is_file() or p.is_symlink():
        print("Check tracked file:",name)
        bad=True
        continue
    if (p.name.startswith('.env') or p.suffix.lower() in {'.pem','.key','.pfx','.sqlite','.sqlite3','.db','.dump','.csv','.pdf','.zip'}
        or 'client_secret' in p.name.lower() or 'secrets.toml'==p.name or '.streamlit' in p.parts
        or any(re.search(expr,p.read_bytes()) for expr in patterns)):
        print('Review before publication:',name)
        bad=True
if bad:sys.exit(1)
print(f'Checked {len(files)} tracked files.')

