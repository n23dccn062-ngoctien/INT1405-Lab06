"""Bộ kiểm tra và mô phỏng hệ thống lưu trữ Key-Value dùng Gifford's Weighted Quorum."""
from dataclasses import dataclass


class QuorumError(Exception):
    """Lỗi cấu hình quorum không hợp lệ."""


class QuorumUnavailableError(Exception):
    """Lỗi không đủ số replica hoạt động để đạt quorum."""


@dataclass(frozen=True)
class QuorumValidationResult:
    n: int
    nr: int
    nw: int
    rule1_read_write_overlap: bool
    rule2_write_write_overlap: bool
    valid: bool
    rw_overlap_min: int
    ww_overlap_min: int
    max_read_failures: int
    max_write_failures: int
    reasons: tuple[str, ...]


def validate_quorum(n, nr, nw):
    """Kiểm tra hai bất đẳng thức Gifford: NR + NW > N và NW > N/2."""
    if any(type(value) is not int for value in (n, nr, nw)):
        raise ValueError("N, NR and NW must be integers")
    if n < 1:
        raise ValueError("N must be >= 1")
    if not (1 <= nr <= n) or not (1 <= nw <= n):
        raise ValueError("NR and NW must be in [1, N]")

    rule1 = (nr + nw) > n
    rule2 = (2 * nw) > n
    valid = rule1 and rule2
    reasons = []
    if rule1:
        reasons.append(f"Rule 1 OK: NR+NW = {nr + nw} > {n} (min overlap {nr + nw - n})")
    else:
        reasons.append(f"Rule 1 FAIL: NR+NW = {nr + nw} <= {n} (stale read risk)")
    if rule2:
        reasons.append(f"Rule 2 OK: NW = {nw} > {n / 2:g} (min write overlap {2 * nw - n})")
    else:
        reasons.append(f"Rule 2 FAIL: NW = {nw} <= {n / 2:g} (split-brain write risk)")

    return QuorumValidationResult(
        n=n,
        nr=nr,
        nw=nw,
        rule1_read_write_overlap=rule1,
        rule2_write_write_overlap=rule2,
        valid=valid,
        rw_overlap_min=max(0, nr + nw - n),
        ww_overlap_min=max(0, 2 * nw - n),
        max_read_failures=n - nr,
        max_write_failures=n - nw,
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class VersionedValue:
    value: object
    version: int


class ReplicaNode:
    """Một replica lưu trữ cặp (key -> VersionedValue) và hỗ trợ mô phỏng crash/recover."""

    def __init__(self, node_id):
        self.node_id = node_id
        self.alive = True
        self.store = {}

    def crash(self):
        self.alive = False

    def recover(self):
        self.alive = True

    def read(self, key):
        if not self.alive:
            raise ConnectionError(f"Replica R{self.node_id} is down")
        return self.store.get(key)

    def write(self, key, value, version):
        if not self.alive:
            raise ConnectionError(f"Replica R{self.node_id} is down")
        current = self.store.get(key)
        if current is None or version > current.version:
            self.store[key] = VersionedValue(value=value, version=version)
        return self.store[key]


class QuorumKVStore:
    """Hệ thống Key-Value phân tán dùng bỏ phiếu quorum Gifford (N, NR, NW)."""

    def __init__(self, n=5, nr=3, nw=3, strict=True, log=print):
        self.validation = validate_quorum(n, nr, nw)
        if strict and not self.validation.valid:
            raise QuorumError("; ".join(self.validation.reasons))
        self.n = n
        self.nr = nr
        self.nw = nw
        self.strict = strict
        self.log = log
        self.replicas = [ReplicaNode(i) for i in range(n)]
        self.latest_committed = {}

    def alive_replicas(self):
        return [r for r in self.replicas if r.alive]

    def _select_quorum(self, size, target_ids=None, op_name="OP"):
        if target_ids is not None:
            if len(target_ids) != size:
                raise ValueError(f"{op_name} requires exactly {size} replicas, got {len(target_ids)}")
            if any(type(i) is not int or not 0 <= i < self.n for i in target_ids):
                raise ValueError(f"{op_name} requires replica IDs in [0, {self.n - 1}]")
            if len(set(target_ids)) != size:
                raise ValueError(f"{op_name} requires distinct replicas")
            chosen = [self.replicas[i] for i in target_ids]
            down = [f"R{r.node_id}" for r in chosen if not r.alive]
            if down:
                raise QuorumUnavailableError(f"{op_name} failed: replicas {down} unavailable")
            return chosen
        alive = self.alive_replicas()
        if len(alive) < size:
            raise QuorumUnavailableError(
                f"{op_name} failed: need {size} alive replicas, only {len(alive)}/{self.n} available"
            )
        return alive[:size]

    def put(self, key, value, target_ids=None):
        quorum = self._select_quorum(self.nw, target_ids, op_name="WRITE")
        max_ver = 0
        for r in quorum:
            rec = r.read(key)
            if rec is not None and rec.version > max_ver:
                max_ver = rec.version
        new_ver = max_ver + 1
        for r in quorum:
            r.write(key, value, new_ver)
        self.latest_committed[key] = VersionedValue(value=value, version=new_ver)
        ids = [f"R{r.node_id}" for r in quorum]
        self.log(f"PUT {key}={value!r} (v{new_ver}) -> write quorum {ids}")
        return new_ver

    def get(self, key, target_ids=None):
        quorum = self._select_quorum(self.nr, target_ids, op_name="READ")
        responses = []
        best = None
        for r in quorum:
            rec = r.read(key)
            responses.append((f"R{r.node_id}", rec.version if rec else 0, rec.value if rec else None))
            if rec is not None and (best is None or rec.version > best.version):
                best = rec
        if best is None:
            self.log(f"GET {key} <- read quorum {responses} -> NOT FOUND")
            return None, 0
        committed = self.latest_committed.get(key)
        stale_note = ""
        if committed and best.version < committed.version:
            stale_note = f" [STALE! latest is v{committed.version}={committed.value!r}]"
        self.log(f"GET {key} <- read quorum {responses} -> {best.value!r} (v{best.version}){stale_note}")
        return best.value, best.version
