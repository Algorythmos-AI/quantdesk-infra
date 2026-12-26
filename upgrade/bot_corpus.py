"""A pytest plugin: every plan file the bot's own tests save, kept as it was written. $CORPUS says where."""
import hashlib
import os
from pathlib import Path

from quantdesk_options_clone import plan

_save, out = plan.PlanStore.save, Path(os.environ["CORPUS"])


def save(self, p):
    _save(self, p)
    b = self.path(p.trade_id).read_bytes()
    d = out / hashlib.sha256(b).hexdigest()[:20]
    d.mkdir(parents=True, exist_ok=True)
    (d / self.path(p.trade_id).name).write_bytes(b)


plan.PlanStore.save = save
