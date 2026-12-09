# 기능
## 코인 급등락 알림
- 시세 급등락 알림
    - 주의 ±8% 이상 
    - 경고 ±15% 이상 
    - 위험 ±20% 이상
    - 비교기준 : 전일 종가 (prev_closing_price, 한국시간 0시 기준)
    - 결과: 대시보드에 (팝업이나 메세지 형태로) 알림 표시

- 거래량의 급증시 알림
    - 일 누적거래량의 7일 평균 대비 '+ 20%' 급등의 거래량 -> alerts 

## 접속 대응
    - terraform
    - ALB

## 이상 거래 감지
- 차단
    - 해당 종목의 7일 평균 일 거래대금 대비 1% 이상의 '사용자의 하루 누적 거래대금'의 거래가 발생하는 즉시 해당 사용자의 거래를 실시간 10분간 차단 -> alerts + blocks

## 폴더 구조도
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
```
![alt text](image.png)
```