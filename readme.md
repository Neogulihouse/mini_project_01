# 기능
## 코인 급등락 알림
- 시세 급등락 알림
    - 주의 ±8% 이상 
    - 경고 ±15% 이상 
    - 위험 ±20% 이상
    - 비교기준 : 전일 종가 (prev_closing_price, 한국시간 0시 기준)
    - 결과: 대시보드에 (팝업이나 메세지 형태로) 알림 표시
- 사용 api
    - 현재가 조회 : `GET https://api.bithumb.com/v1/ticker?markets=KRW-BTC,KRW-ETH,KRW-DOGE`
        - 호출 주기 : 1분
        - 파라미터 : `markets` (필수, 쉼표로 여러 종목, 최대 200개)
        - 사용 필드
            - `market` : 종목 코드
            - `trade_price` : 현재가
            - `prev_closing_price` : 전일 종가 (KST 0시 기준)
            - `signed_change_rate` : 전일 종가 대비 변화율 (부호 포함, 0.08 = +8%) → 주의/경고/위험 판정
            - `change` : RISE / FALL / EVEN → 급등·급락 구분
            - `timestamp` : 조회 시각 (ms)
        - 출처 : 빗썸 API 문서 [현재가 조회](https://apidocs.bithumb.com/reference/%ED%98%84%EC%9E%AC%EA%B0%80-%EC%A1%B0%ED%9A%8C)

- 거래량의 급증시 알림
    - 전날(1일 전) 거래량이 그 전 7일(8일 전 ~ 2일 전) 평균 대비 '+ 20%' 이상이면 -> alerts
    - 판정 주기 : 하루 1회 (전날이 끝난 뒤)
- 사용 api
    - 일(Day) 캔들 조회 : `GET https://api.bithumb.com/v1/candles/days?market=KRW-BTC&count=9`
        - 호출 주기 : 하루 1회, 종목마다 1번 (3종목 = 3번)
        - 파라미터 : `market` (필수, 종목 1개씩), `count` (최대 200)
        - 사용 필드
            - `candle_date_time_kst` : 캔들 날짜 (KST)
            - `candle_acc_trade_volume` : 그날 누적 거래량
        - 응답은 최신순 (9개)
            - [0] : 오늘 (진행 중) → 사용 안 함
            - [1] : 1일 전 → 비교 대상 (전날 거래량)
            - [2] ~ [8] : 2일 전 ~ 8일 전 → 7일 평균
            - 판정 : `[1]의 거래량 ÷ 7일 평균 − 1 ≥ 0.20`
        - 출처 : 빗썸 API 문서 [일(Day) 캔들 조회](https://apidocs.bithumb.com/reference/%EC%9D%BCday-%EC%BA%94%EB%93%A4-%EC%A1%B0%ED%9A%8C)

## 접속 대응
    - terraform
    - ALB
- 사용 api
    - 빗썸 API 사용 없음 (인프라 기능)
    - 출처 : 우리 레포 구성
        - EKS Auto Mode, metrics-server : [devops_tf_k8s_ci / infra/08_eks.tf](https://github.com/chooiie66/devops_tf_k8s_ci/blob/main/infra/08_eks.tf)
        - ALB : [devops_tf_k8s_cd / k8s/base/ingress.yaml](https://github.com/chooiie66/devops_tf_k8s_cd/blob/main/k8s/base/ingress.yaml)
        - HPA (web·was 1~3개, CPU 60%) : [devops_tf_k8s_cd / k8s/base/was-hpa.yaml](https://github.com/chooiie66/devops_tf_k8s_cd/blob/main/k8s/base/was-hpa.yaml)
## 이상 거래 감지
- 차단
    - 해당 종목의 7일 평균 일 거래대금 대비 1% 이상의 '사용자의 하루 누적 거래대금'의 거래가 발생하는 즉시 해당 사용자의 거래를 실시간 10분간 차단 -> alerts + blocks
- 사용 api
    - 일(Day) 캔들 조회 : `GET https://api.bithumb.com/v1/candles/days?market=KRW-BTC&count=8`
        - 호출 주기 : 하루 1회 (7일 평균 기준값 생성)
        - 파라미터 : `market` (필수, 종목 1개씩), `count` (최대 200)
        - 사용 필드
            - `candle_date_time_kst` : 캔들 날짜 (KST)
            - `candle_acc_trade_price` : 그날 누적 거래 금액 → 7일 평균 일 거래대금 계산
        - 차단 기준값 = 7일 평균 일 거래대금 × 0.01
        - 출처 : 빗썸 API 문서 [일(Day) 캔들 조회](https://apidocs.bithumb.com/reference/%EC%9D%BCday-%EC%BA%94%EB%93%A4-%EC%A1%B0%ED%9A%8C)
    - 사용자의 하루 누적 거래대금 : 빗썸 API 아님
        - 출처 : 자체 DB `trades` 테이블 (더미 데이터)의 사용자별 오늘(KST 0시~) 거래 금액 합계

# 폴더 구조도
```
mini_project_01/
├── readme.md                 ← 프로젝트 소개, 기능 기준 (지금 올린 파일)
├── docs/                     ← 회의록, ERD 그림, API 정리, 발표 자료
│
├── collector/                ← ① 빗썸 데이터 수집
│   ├── main.py               (현재가 1분마다, 일 캔들 하루 1번)
│   ├── requirements.txt      (필요한 파이썬 패키지 목록)
│   └── Dockerfile            (이미지 만드는 설명서)
│
├── detector/                 ← ② 탐지 + 차단 서버 (FastAPI)
│   ├── main.py               (API 입구)
│   ├── rules.py              (8·15·20% 단계 판정, 거래량, 매도 금액 1% 판정)
│   ├── block.py              (사용자 10분 차단)
│   ├── requirements.txt
│   └── Dockerfile
│
├── dummy/                    ← ③ 더미 데이터 생성
│   ├── make_users.py         (더미 사용자 만들기)
│   └── make_trades.py        (더미 거래, 이상거래 섞어 넣기)
│
├── dashboard/                ← ④ 대시보드 (알림, 차단 화면)
│   ├── (화면 파일들)
│   └── Dockerfile
│
├── db/                       ← ⑤ DB 설계
│   ├── schema.sql            (테이블 만드는 SQL)
│   └── seed.sql              (markets에 코인 3개 넣기)
│
├── terraform/                ← ⑥ AWS 인프라 (시드니 리전)
│   ├── provider.tf           (AWS, 리전 설정)
│   ├── vpc.tf                (네트워크)
│   ├── eks.tf                (쿠버네티스 클러스터)
│   ├── rds.tf                (MySQL DB)
│   ├── ecr.tf                (이미지 보관 창고)
│   ├── variables.tf          (변수: 이름 규칙 등)
│   └── outputs.tf            (만든 결과 주소 출력)
│
├── k8s/                      ← ⑦ 쿠버네티스 배포 설정 (ArgoCD가 읽는 곳)
│   ├── collector-cronjob.yaml
│   ├── detector-deployment.yaml
│   ├── detector-hpa.yaml
│   └── dashboard-deployment.yaml
│
└── .github/workflows/        ← ⑧ CI/CD (자동 빌드 → ECR 올리기)
    └── build.yaml
```
# 이상거래 예시
![이상거래 예시](이상거래예시.png)

# 변경
```
mini_project_01/
├── readme.md                     ← 프로젝트 소개, 기능 기준
├── .gitignore                    ← tfstate, tfvars, .terraform/, __pycache__, .env 제외
├── docs/                         ← 회의록, ERD, API 정리, 발표 자료
│
├── collector/                    ← ① 빗썸 데이터 수집
│   ├── main.py                   (ticker 1분마다 / 일 캔들 하루 1번, 실행 모드 인자로 구분)
│   ├── requirements.txt
│   └── Dockerfile
│
├── detector/                     ← ② 탐지 + 차단 서버 (FastAPI, WAS 역할)
│   ├── main.py                   (API 입구: POST /api/trades, GET /api/alerts 등)
│   ├── rules.py                  (8·15·20% 단계, 거래량 +20%, 거래대금 1% 판정)
│   ├── block.py                  (사용자 10분 차단)
│   ├── db.py                     (RDS 연결, 접속 정보는 환경변수로)
│   ├── requirements.txt
│   └── Dockerfile
│
├── dashboard/                    ← ③ 대시보드 (WEB 역할, nginx)
│   ├── index.html
│   ├── (js/css 등 화면 파일)
│   ├── nginx.conf                (/api 요청은 detector로 넘김)
│   └── Dockerfile
│
├── dummy/                        ← ④ 더미 데이터 생성 (부하 발생기)
│   ├── make_users.py             (더미 사용자)
│   ├── make_trades.py            (POST /api/trades로 전송, 알림 뜨면 속도 ↑)
│   └── requirements.txt
│
├── db/                           ← ⑤ DB 설계
│   ├── schema.sql                (markets, prices, trades, alerts, blocks …)
│   └── seed.sql                  (markets에 BTC·ETH·DOGE)
│
├── terraform/                    ← ⑥ AWS 인프라 (시드니 ap-southeast-2)
│   ├── 01_versions.tf            (terraform·provider 버전 고정)
│   ├── 02_variables.tf           (이름 규칙 등 변수)
│   ├── 03_locals.tf              (공통 이름·태그)
│   ├── 04_providers.tf           (AWS 리전)
│   ├── 05_vpc.tf                 (VPC, public/app/db 서브넷, NAT)
│   ├── 06_iam.tf                 (EKS 클러스터·Auto Mode 역할)
│   ├── 07_logging.tf             (CloudWatch 로그)
│   ├── 08_eks.tf                 (EKS Auto Mode + metrics-server → HPA에 필요)
│   ├── 09_security.tf            (RDS 보안그룹)
│   ├── 10_ecr.tf                 (collector / detector / dashboard 저장소 3개)
│   ├── 11_rds.tf                 (MySQL)
│   ├── 12_github_oidc.tf         (GitHub Actions가 키 없이 ECR에 push할 권한)
│   ├── 13_outputs.tf             (클러스터 이름, ECR 주소, RDS 주소 출력)
│   └── terraform.tfvars  (진짜 tfvars는 commit 금지, 예시만)
│
├── k8s/                          ← ⑦ 쿠버네티스 매니페스트 (ArgoCD가 읽는 곳)
│   ├── base/
│   │   ├── kustomization.yaml
│   │   ├── namespace.yaml
│   │   ├── ingress-class.yaml
│   │   ├── ingress-class-params.yaml
│   │   ├── ingress.yaml          (ALB: / → dashboard, /api → detector)
│   │   ├── detector-deployment.yaml
│   │   ├── detector-service.yaml
│   │   ├── detector-hpa.yaml     (1~3개, CPU 60% → 시연 핵심)
│   │   ├── detector-pdb.yaml
│   │   ├── dashboard-deployment.yaml
│   │   ├── dashboard-service.yaml
│   │   ├── dashboard-hpa.yaml
│   │   ├── collector-ticker-cronjob.yaml   (*/1 * * * *)
│   │   └── collector-daily-cronjob.yaml    (하루 1번, KST 0시 이후)
│   └── overlays/
│       └── dev/
│           └── kustomization.yaml   ← CI가 이미지 태그를 자동으로 고치는 파일
│
├── argocd/                       ← ⑧ ArgoCD 설정
│   ├── project.yaml
│   └── application.yaml          (repoURL: 이 레포, path: k8s/overlays/dev)
│
├── scripts/                      ← ⑨ 실행 스크립트 (레퍼런스에서 필요한 것만)
│   ├── infra-apply.sh / .bat     (terraform apply)
│   ├── create-rds-secret.sh / .bat  (RDS 접속 정보 → k8s Secret)
│   ├── install-argocd.sh / .bat
│   ├── watch-autoscaling.sh / .ps1  (kubectl get hpa -w, 시연용)
│   └── destroy.sh / .bat         (⚠ 12/16 24시 전 반드시 실행)
│
└── .github/
    ├── dependabot.yml
    └── workflows/
        ├── ci.yml                ← 빌드 → ECR push → overlays/dev 태그 commit
        └── validate.yml          ← PR 때 terraform validate, kustomize build 검사
```