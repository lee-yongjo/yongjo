# 나만의 로컬 AI (localai)

내 컴퓨터에서만 돌아가는 개인 AI 비서. 외부 API·사용량 제한·요금 없음.

- **파일을 이해합니다** — PDF, Excel, PowerPoint, Word, CSV, 이미지, 음악/음성을 올리면 내용을 색인해 근거로 답합니다.
- **스스로 판단하고 행동합니다** — 필요하면 문서 검색 → 파이썬 실행 → 그림/음악 생성을 스스로 골라 연달아 수행합니다.
- **만들어줍니다** — 로컬 확산 모델로 그림, MusicGen으로 음악을 생성합니다.
- **어디서나 접속** — 집 PC에서 켜두고 사무실·휴대폰에서 로그인해서 사용합니다.

## 구조

```
브라우저 ──HTTP/SSE──▶ FastAPI (app/main.py)
                        ├── agent.py    도구 호출 루프 (판단 → 실행 → 관찰 → 답변)
                        ├── llm.py      Ollama 클라이언트 (대화 / 비전 / 임베딩)
                        ├── ingest.py   PDF·Excel·PPT·Word·이미지·오디오 → 텍스트
                        ├── store.py    SQLite + numpy 벡터 검색 (별도 DB 서버 불필요)
                        ├── auth.py     비밀번호 로그인 (외부 노출 시)
                        └── tools/      문서검색 · 파이썬실행 · 그림생성 · 음악생성
                                 │
                                 ▼
                          Ollama (로컬 LLM)
```

## 빠른 시작 (Windows, Docker 없이)

```powershell
git clone <이 저장소 주소> localai
cd localai
.\scripts\setup-windows.ps1          # Ollama 모델 내려받기 + 파이썬 환경 구성
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

브라우저에서 http://localhost:8000 접속.

> Ollama가 없으면 https://ollama.com/download 에서 먼저 설치하세요.

## 빠른 시작 (Docker, 권장 — 재부팅 후 자동 실행)

```bash
cp .env.example .env        # LOCALAI_PASSWORD, LOCALAI_SECRET 채우기
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:7b-instruct
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull qwen2.5vl:3b     # 이미지 이해용(선택)
```

`restart: unless-stopped` 이므로 PC를 켜면 자동으로 다시 뜹니다.

## 밖에서 접속하기

### 1) Tailscale (추천 — 포트 개방 없음, 무료)

1. 집 PC와 사무실 노트북·휴대폰에 [Tailscale](https://tailscale.com/download) 설치, 같은 계정으로 로그인
2. 집 PC의 Tailscale IP 확인: `tailscale ip -4` (예: `100.x.y.z`)
3. 어디서든 `http://100.x.y.z:8000` 접속

공유기 설정을 건드리지 않고, 인터넷에 노출되지도 않습니다. 가장 안전합니다.

### 2) Cloudflare Tunnel (공개 HTTPS 주소가 필요할 때)

```bash
cloudflared tunnel --url http://localhost:8000
```

`https://…trycloudflare.com` 주소가 발급됩니다. **이 경우 `.env`의 `LOCALAI_PASSWORD`를 반드시 설정하세요.**
고정 도메인이 필요하면 `cloudflared tunnel create` 로 이름 있는 터널을 만드세요.

### 3) 같은 집/사무실 네트워크만

`LOCALAI_BIND=0.0.0.0` 으로 두고 `http://<PC의 내부IP>:8000` 접속. Windows 방화벽에서 8000 포트 허용이 필요합니다.

## 설정 (.env / 환경변수)

| 변수 | 기본값 | 설명 |
| --- | --- | --- |
| `LOCALAI_PASSWORD` | (없음) | 설정하면 로그인 필요. **외부 노출 시 필수** |
| `LOCALAI_SECRET` | 매번 랜덤 | 세션 쿠키 서명 키. 고정해야 재시작 후 로그인 유지 |
| `LOCALAI_SESSION_HOURS` | `720` | 로그인 유지 시간 |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama 주소 |
| `LOCALAI_CHAT_MODEL` | `qwen2.5:7b-instruct` | 대화 모델 |
| `LOCALAI_VISION_MODEL` | `qwen2.5vl:3b` | 이미지 이해 모델 |
| `LOCALAI_EMBED_MODEL` | `nomic-embed-text` | 문서 검색 임베딩 모델 |
| `LOCALAI_IMAGE_MODEL` | `stabilityai/sdxl-turbo` | 그림 생성 모델 |
| `LOCALAI_MUSIC_MODEL` | `facebook/musicgen-small` | 음악 생성 모델 |
| `LOCALAI_MAX_AGENT_STEPS` | `8` | 에이전트가 도구를 연속 사용할 최대 횟수 |
| `LOCALAI_CODE_TIMEOUT` | `30` | 파이썬 실행 제한 시간(초) |
| `LOCALAI_DATA` | `./data` | 업로드·색인·생성 결과 저장 위치 |

## 그림 / 음악 / 음성 기능 켜기

기본 설치에는 포함되지 않습니다(수 GB). 필요할 때만:

```bash
pip install -r requirements-generative.txt   # torch, diffusers, audiocraft, faster-whisper
```

음성 파일 자동 전사에는 `ffmpeg`도 필요합니다(Docker 이미지에는 이미 포함).

## 하드웨어 기준 성능 (참고)

| 환경 | 대화(7B Q4) | 그림 1장 | 음악 10초 |
| --- | --- | --- | --- |
| i5-12400 + RAM 32GB, GPU 미사용 | 약 5~8 토큰/초 | 30초~2분 (SDXL-Turbo) | 수 분 |
| RTX 3060 12GB | 약 40~60 토큰/초 | 2~5초 | 20~40초 |

GT 710 같은 구형 2GB GPU는 최신 모델을 올릴 수 없어 CPU 추론이 더 빠릅니다.
문서 이해·대화·검색은 CPU만으로도 충분히 쓸 만하고, 그림·음악을 자주 쓰려면 GPU 증설을 권합니다.

## 개발

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest pytest-asyncio
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --reload
```

## 주의

- `run_python` 도구는 **샌드박스가 아닙니다.** 앱을 실행한 계정 권한으로 코드가 돌아갑니다. 신뢰하지 않는 사람에게 접속을 열지 마세요.
- 인터넷에 직접 노출할 때는 반드시 `LOCALAI_PASSWORD`를 설정하고, 가능하면 Tailscale을 쓰세요.
