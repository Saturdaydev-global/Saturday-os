"""Replay an original committed sale after the baseline database upgrade."""
import json
import os
from pathlib import Path

from test_sales_concurrency import Session

assert os.environ.get("SAT_QA_DISPOSABLE") == "1"
origin = os.environ["SAT_QA_URL"]
assert origin == "http://127.0.0.1:18069"
fixture = json.loads(Path(os.environ["SAT_QA_UPGRADE_REPLAY"]).read_text())
session = Session(origin, fixture["login"], os.environ["SAT_QA_PASSWORD"])
status, result = session.post("generate", fixture["payload"])
assert status == 200, result
assert (result["id"], result["invoiceId"], result["fulfillment"], result["outstanding"]) == (
    fixture["order"], fixture["invoice"], "dispatched", 0)
print("Pre-upgrade request returned the original order and posted invoice")
