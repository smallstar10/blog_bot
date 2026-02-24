# blog_bot

네이버 + 티스토리 자동 발행 봇입니다.  
라즈베리파이에서 1일 3회(08/11/15시, 랜덤 분/초) 실행되며, 결과를 텔레그램으로 전송합니다.

## 핵심 기능
- 주제 수집 + 본문 생성 + 이미지 삽입 + 발행 자동화
- 한 사이클에서 `네이버 -> 티스토리` 순서로 연속 발행(환경변수로 개별 on/off)
- 발행 단계 재시도/실패코드 기록 (`reports/stats.csv`)
- 텔레그램 알림
  - 발행 성공/초안/실패 실시간 알림
  - 하루 성공 3회 달성 시 추가 알림

## 주요 파일
- `16_blog_start.py`: 스케줄러 + 사이클 실행 + 알림 라우팅
- `automation/pipeline.py`: 실제 글 작성/발행 파이프라인
- `telegram_notify.py`: 텔레그램 전송 모듈
- `.env.blog_bot.example`: 봇 설정 예시
- `ops/260213-blog.service`: systemd 서비스 예시
- `ops/telegram.env.example`: 텔레그램 시크릿 예시

## 설치
```bash
cd /home/hyeonbin/blog_bot
python3 -m venv venv
source venv/bin/activate
pip install -U pip
pip install -r requirements.txt

cp .env.blog_bot.example .env.blog_bot
# .env.blog_bot 값 채우기
```

## 텔레그램 환경변수
```bash
sudo mkdir -p /etc/260213_blog
sudo cp /home/hyeonbin/blog_bot/ops/telegram.env.example /etc/260213_blog/telegram.env
sudo nano /etc/260213_blog/telegram.env
sudo chmod 600 /etc/260213_blog/telegram.env
```

## 수동 실행/테스트
```bash
cd /home/hyeonbin/blog_bot
source venv/bin/activate
python 16_blog_start.py
```

채널 on/off 설정(`.env.blog_bot`):
```bash
PUBLISH_NAVER=true
PUBLISH_TISTORY=true
TISTORY_DAILY_CATEGORY=일상
```

알림 모듈 단독 테스트:
```bash
sudo -n bash -lc 'set -a && source /etc/260213_blog/telegram.env && set +a && python3 /home/hyeonbin/blog_bot/telegram_notify.py'
```

## systemd 자동실행
```bash
sudo cp /home/hyeonbin/blog_bot/ops/260213-blog.service /etc/systemd/system/260213-blog.service
sudo systemctl daemon-reload
sudo systemctl enable --now 260213-blog.service
```

확인:
```bash
sudo systemctl status 260213-blog.service --no-pager
sudo journalctl -u 260213-blog.service -n 100 --no-pager
```

## 스케줄/알림 정책
- 실행 슬롯: 매일 `08`, `11`, `15`시 + 랜덤(분 0~30, 초 0~59)
- 성공 시: `SUCCESS_PUBLISHED`
- 초안 모드 시: `SUCCESS_DRAFTED`
- 실패 시: `FAILED` (파이프라인 상태/에러 포함)
- 일일 성공 3회 도달 시: `DAILY_TARGET_REACHED` 1회

## 운영 데이터
- `reports/stats.csv`: 실행 통계/실패코드
- `data/daily_completion_state.json`: 일일 성공 카운터
- `data/topic_history.jsonl`: 주제 히스토리

## 주의
- `telegram.env`, `.env.blog_bot`는 Git에 올리지 말 것
- 브라우저 자동화(셀레니움) 환경이 준비되어 있어야 정상 발행됩니다.
