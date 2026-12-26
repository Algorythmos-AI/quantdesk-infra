"""What one version of the bot reads in each journal under a folder: breaks in the chain, booked trades. usage: <folder>"""
import json
import sys
from pathlib import Path

from quantdesk_core import ledger

from quantdesk_options_clone.journal import Journal

for f in sorted(Path(sys.argv[1]).rglob("options_clone.jsonl")):
    try:
        said = [len(ledger.verify_chain(f)), sorted(Journal(f).booked_trades())]
    except Exception as e:  # noqa: BLE001
        said = f"raised {type(e).__name__}"
    print(json.dumps([str(f.relative_to(sys.argv[1])), said]))
