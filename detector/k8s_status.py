"""쿠버네티스 안에서 실행될 때 HPA·파드 상태를 직접 읽는다 (인프라 상태 화면용).

- Pod에 붙은 ServiceAccount 토큰으로 API 서버에 GET만 한다 (권한: CD 레포 k8s/base/was-rbac.yaml).
- 추가 패키지 없이 표준 라이브러리(urllib)만 쓴다.
- 화면이 1초마다 부르므로 결과를 CACHE_SEC 동안 재사용한다 (Pod마다 따로 캐시).
- 쿠버네티스 밖(로컬)이거나 읽기에 실패하면 None → dashboard.py가 예전 고정값을 쓴다.
"""
import json
import os
import ssl
import threading
import time
import urllib.request

SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
CACHE_SEC = float(os.environ.get("K8S_STATUS_CACHE_SEC", "2"))
TIMEOUT_SEC = 1.5

_lock = threading.Lock()
_cache = {"at": 0.0, "value": None}


def in_cluster():
    return bool(os.environ.get("KUBERNETES_SERVICE_HOST")) and os.path.exists(SA_DIR + "/token")


def _namespace():
    ns = os.environ.get("K8S_NAMESPACE")
    if ns:
        return ns
    try:
        with open(SA_DIR + "/namespace", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "default"


def _get(path):
    host = os.environ["KUBERNETES_SERVICE_HOST"]
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
    with open(SA_DIR + "/token", encoding="utf-8") as f:
        token = f.read().strip()
    ctx = ssl.create_default_context(cafile=SA_DIR + "/ca.crt")
    req = urllib.request.Request(f"https://{host}:{port}{path}",
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC, context=ctx) as res:
        return json.loads(res.read().decode("utf-8"))


def _cpu_m(q):
    """'250m' → 250, '1' → 1000, '123456789n' → 123"""
    q = str(q or "0")
    if q.endswith("n"):
        return round(int(q[:-1]) / 1_000_000)
    if q.endswith("u"):
        return round(int(q[:-1]) / 1_000)
    if q.endswith("m"):
        return round(float(q[:-1]))
    return round(float(q) * 1000)


def _mem_mi(q):
    """'300Mi' → 300, '307200Ki' → 300, 바이트 숫자도 처리"""
    q = str(q or "0")
    units = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024, "K": 1000 / 1024 ** 2, "M": 1000 ** 2 / 1024 ** 2, "G": 1000 ** 3 / 1024 ** 2}
    for u in ("Ki", "Mi", "Gi", "K", "M", "G"):
        if q.endswith(u):
            return round(float(q[:-len(u)]) * units[u])
    return round(float(q) / 1024 ** 2)


def _hpa(ns, name):
    h = _get(f"/apis/autoscaling/v2/namespaces/{ns}/horizontalpodautoscalers/{name}")
    spec, st = h.get("spec", {}), h.get("status", {})
    target, cpu = 0, 0
    for m in spec.get("metrics") or []:
        r = m.get("resource") or {}
        if r.get("name") == "cpu":
            target = r.get("target", {}).get("averageUtilization") or 0
    for m in st.get("currentMetrics") or []:
        r = m.get("resource") or {}
        if r.get("name") == "cpu":
            cpu = r.get("current", {}).get("averageUtilization") or 0
    return {
        "current": st.get("currentReplicas", 0),
        # HPA가 막 생겨 아직 계산 전이면 desiredReplicas가 0 → "줄이는 중"으로 보이지 않게 current로
        "desired": st.get("desiredReplicas") or st.get("currentReplicas", 0),
        "min": spec.get("minReplicas", 1),
        "max": spec.get("maxReplicas", 1),
        "cpu_pct": cpu,
        "target_pct": target,
    }


def _pods(ns):
    items = _get(f"/api/v1/namespaces/{ns}/pods").get("items", [])
    try:
        usage = {m["metadata"]["name"]: m.get("containers", [])
                 for m in _get(f"/apis/metrics.k8s.io/v1beta1/namespaces/{ns}/pods").get("items", [])}
    except Exception:
        usage = {}  # metrics-server 응답이 없으면 CPU·메모리만 0
    out = []
    for p in items:
        meta, st = p.get("metadata", {}), p.get("status", {})
        name = meta.get("name", "")
        status = st.get("phase", "Unknown")
        if meta.get("deletionTimestamp"):
            status = "Terminating"
        for c in st.get("containerStatuses") or []:
            waiting = (c.get("state") or {}).get("waiting")
            if waiting and waiting.get("reason"):
                status = waiting["reason"]
        cs = usage.get(name, [])
        out.append({
            "name": name,
            "node": p.get("spec", {}).get("nodeName") or "-",
            "status": status,
            "restarts": sum(c.get("restartCount", 0) for c in st.get("containerStatuses") or []),
            "cpu_m": sum(_cpu_m(c.get("usage", {}).get("cpu")) for c in cs),
            "mem_mi": sum(_mem_mi(c.get("usage", {}).get("memory")) for c in cs),
        })
    out.sort(key=lambda x: x["name"])
    return out


def read_status():
    """{"hpa": {...}, "pods": [...]} 또는 None (쿠버네티스 밖이거나 실패)."""
    if not in_cluster():
        return None
    now = time.monotonic()
    with _lock:
        if _cache["at"] and now - _cache["at"] < CACHE_SEC:
            return _cache["value"]  # 실패(None)도 잠깐 재사용 → 실패할 때마다 1.5초씩 기다리지 않게
    ns = _namespace()
    try:
        value = {"hpa": _hpa(ns, os.environ.get("HPA_NAME", "was")), "pods": _pods(ns)}
    except Exception as e:
        print(f"[k8s_status] 읽기 실패: {e}", flush=True)
        value = None
    with _lock:
        _cache["at"], _cache["value"] = now, value
    return value
