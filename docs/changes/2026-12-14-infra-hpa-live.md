# 인프라 화면 HPA·파드 실시간 값

커밋: 커밋 전 (CI 레포 + CD 레포 둘 다)

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "locust로 부하를 주는데 계속 부하를 받으면 저렇게만 나오더라 부하 받는 부분을 실시간으로 바로 확인되게 하고 싶은데" | 부하 중 인프라 화면 HPA 카드가 2 / 최대 6 / CPU 47%로 고정 → 실제 HPA replica·CPU가 1초마다 보이게 |

## 원인
- 화면의 2 / 6 / 47%는 `mock-extra.js`의 예시 데이터. 부하 중 `/api/infra/status`가 3초를 넘기면 화면이 예시 데이터로 바뀐다.
- 응답이 와도 서버 HPA 값은 환경변수 고정값(1/1/3, CPU 0)이었다.

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| HPA 값 | 환경변수 고정, CPU 0 | 쿠버네티스 API의 HPA `was` 실제 값 (current·desired·min·max·CPU·목표) |
| 파드 목록 | 이 서버 1개 | 네임스페이스 전체 파드 (노드·상태·재시작, metrics API가 있으면 CPU·메모리) |
| 응답 실패 시 화면 | 예시 데이터로 바뀜 | 마지막 실제 값 유지 + "서버 응답이 늦어 … 값" 표시 |
| 권한 | 없음 | ServiceAccount `was` + Role(HPA·pods·pod metrics get/list, 읽기 전용) |

## 바꾼 내용
- `detector/k8s_status.py` (새 파일): 표준 라이브러리로 API 서버 GET, Pod마다 2초 캐시, 실패해도 2초 동안은 다시 시도 안 함(1.5초 타임아웃이 매번 걸리지 않게). 쿠버네티스 밖이면 None.
- `detector/dashboard.py`: `infra_status`가 위 값을 쓰고, 없으면 예전 고정값. 응답에 `k8s_live` 추가.
- `dashboard/js/views/infra.js`: 늘리는 중/줄이는 중(current → desired) 문구, 마지막 실제 값 유지.
- `detector/tests/test_api.py`: 응답 키에 `k8s_live` 추가 (로컬은 false).
- CD 레포 `k8s/base/was-rbac.yaml`(새 파일), `kustomization.yaml`, `was-deployment.yaml`(serviceAccountName, HPA_NAME, K8S_NAMESPACE. HPA_MIN/MAX/TARGET 환경변수 삭제).

## 참고
- 2026-12-14 확인: metrics-server 정상(`kubectl top pods` 동작). 파드별 CPU·메모리도 실제 값으로 나온다. metrics API가 응답하지 않을 때만 0.
- HPA는 15초 정도 간격으로 CPU를 다시 계산한다. 화면은 1초마다 갱신하지만 HPA 숫자는 그 간격으로 바뀐다.
