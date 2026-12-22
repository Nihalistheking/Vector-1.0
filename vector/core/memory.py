"""How much memory this Mac can spare."""
from __future__ import annotations

import re
import subprocess


def free_memory_gb() -> float:
    """Memory that can be handed to a model without squeezing open apps."""
    out = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
    page = int(re.search(r"page size of (\d+)", out)[1])
    pages = {k.strip('" '): int(v) for k, v in re.findall(r"^(.+?):\s+(\d+)\.", out, re.M)}
    used = (pages["Anonymous pages"] - pages.get("Pages purgeable", 0) + pages["Pages wired down"]
            + pages["Pages occupied by compressor"])
    total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout)
    return (total - used * page) / 1e9
