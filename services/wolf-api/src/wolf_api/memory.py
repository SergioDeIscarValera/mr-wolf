"""How much of the memory the deployment may hold is taken."""

from pathlib import Path

GROUPS = Path("/sys/fs/cgroup")


def own() -> Path:
    """The control group this process runs in: the deployment and what its sessions started."""
    return GROUPS / Path("/proc/self/cgroup").read_text().strip().rpartition("::")[2].lstrip("/")


def taken(group: Path | None = None) -> float:
    """The share of its limit the deployment holds and cannot give back: the files it read
    do not count. 0 where there is no limit to read, since nothing runs short there."""
    try:
        group = group or own()
        limit = int((group / "memory.max").read_text())
        stat = dict(line.split() for line in (group / "memory.stat").read_text().splitlines())
        return int(stat["anon"]) / limit
    except OSError, ValueError, KeyError:
        return 0.0
