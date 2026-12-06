#!/usr/bin/env python3
"""No secret NAME used by production (trading-lab-research's host secrets, read at @96b66c09) appears anywhere in
this repository: QuantDesk uses new credentials with new names (plan, section 3 and "Verification").

The names are kept here only as sha256 hashes, so this check does not itself carry them. Every upper-case
identifier in every tracked text file is hashed and compared.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile(r"\b[A-Z][A-Z0-9_]{3,63}\b")
PRODUCTION_NAME_SHA256 = frozenset(
    {
        "036405af5f51dfa4cd51762097252444a813b4ca9b0bcf6a5deb2942ccc87857",
        "088fb90ae5890ea655afbb6471038181ff8b4c9bb1f1ceed47935770a1bfb300",
        "0e201b30d2ad7c78baf33329959e910f83236235b8096bb32cec8a8c9aaaf3b5",
        "133e21f58f9d243ff4c221d643446d1a7109712f29075f233159c48968be818c",
        "151a2d0cea362208c245014adb8ba00c6e633fd59f4756cbf591001959376488",
        "183d23d5756992fa06dc8c19732b587859980019aa721a9834f3d5bd61c54a54",
        "1e0f026d2dd980e67ebcefeb20edc15fb4a1eefad80dc6df864865256136d396",
        "330edd84d56fcab478a4906199d07aaf96b46677dcd4cf653dbf3bddb25285e6",
        "3cc24c3b2657f6cd6c75e52c7c6e1a66795ec26b27761be5b07765607028a3a3",
        "3dc3f619bbdbad6583c6b55f9c37f44fffb89bacd07498b6870747109c4292b6",
        "3ff1e5253fc23c11b6a6c0d6ee61ea1b32d467d7d8f021899396eaa247abc41e",
        "4fe0c99a7403f3a57b69fd0c40ef280fb0ca6664bc042d642d6cd45b057f00e7",
        "513d0389d18c4ea94a8fb5cb8d7778ec60f07641d73e8002ba62f182f5b63139",
        "536ec5cf1021df4b654a9415eccd672ed72d76eb526152bb3ba758e71347e6cf",
        "543b3ebb6026d0146245415d4001c853260e379e155b0f8d5baca1796f3bf99c",
        "5a06dfbc42a64599d54f4cd253cd43b3bfc151c4e1b88df358c2f17b2d5ef867",
        "5b03007dc084103a152c98e202dcc8ff9ca5de0fb0fb9dd612b76b78bb02c31f",
        "605fca9a39748028fea75b7f2bfdf840e7a8080b565508234186093c50721ecd",
        "7c9262178a2a9234ae2cf175bc8b8dff80c26b6c2cf29ae2c5c4f2e1b3664d6e",
        "8437c927e4c41ae416cfcb9fa315ecc39c0785f40cf739d39701c34218b678eb",
        "861a7aeab7e2984ae6b918b0463a9c41d60fe6048493aff71c7f4b0c03ab9fcc",
        "86cc3b082027ad6b444b08ab0b0e0978021d5f5d340724e99c17f609c3aebf3d",
        "904b59211baa80d1b748d51362a39e937c0c035ef8ee404f3910a65ec8de3bd0",
        "91d2cfac65611e7dc930cd101af6051c3bfc69cb8455675ed8f9edc55439e15a",
        "9c2e5e4fbf9cda37e37639e0f49df12e67b4fc04697dd59cae9e222817ef3b5d",
        "ad1588a9f01b579132b0a93f23aedc88f9f74cd8bf28239d8cac341df7523a6f",
        "b198456d191577e67b858a79bf68f12fac621bd95768265835b7de6fe9a988f4",
        "e27f6874df9e710657c6ad636e397e6d4b3494dad52b8c8607562d414d6e50b0",
        "ea5d5efe9bd757a67389223722801317b359f5379c7d49c76532f6882243f080",
        "ec32157037881bf3494e5198f5e776146fd0f876b8a298c0d85c91c1160a7161",
        "f51dddfd8a3ea86d71b83ae4609e4666988e2b5464b7a558afd1ef621dbb7600",
        "fb0ba9e051ae016a0e49563fecadfad8b0a565c6bc05ae2bffab0fac3abbedee",
    }
)


def tracked() -> list[Path]:
    r = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return [ROOT / p for p in r.stdout.splitlines() if p]


def main() -> int:
    hits = []
    for f in tracked():
        try:
            text = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for w in WORD.findall(line):
                if hashlib.sha256(w.encode()).hexdigest() in PRODUCTION_NAME_SHA256:
                    hits.append(f"{f.relative_to(ROOT)}:{n}: a production secret name")
    for h in hits:
        print(h, file=sys.stderr)
    print(f"production secret names: {len(hits)} found")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
