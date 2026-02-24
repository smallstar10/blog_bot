from google import genai
import time

# 1. 설정
API_KEY = "AIzaSyDNjf9_6FHN_iTgs0itJuLiHVH6z74L_rc".strip()
client = genai.Client(api_key=API_KEY)
MODEL_NAME = "gemma-3-27b-it" 

def run_gemma_bot():
    print(f"📡 무제한 엔진 {MODEL_NAME} 가동 시작...")
    
    # 2. 일기 파일 로드
    try:
        with open("diary.txt", "r", encoding="utf-8") as f:
            diary_content = f.read()
    except FileNotFoundError:
        print("❌ diary.txt를 찾을 수 없습니다.")
        return

    # 3. Gemma 맞춤형 정밀 프롬프트 (오픈 모델은 지시사항이 명확해야 함)
    prompt = f"""
    당신은 전문적인 테크 블로거이자 1994년생 전자공학도 '현빈'의 글쓰기 대리인입니다.
    다음 일기 내용을 바탕으로 네이버 블로그 포스팅을 작성하세요.

    [작성 규칙]
    1. 말투: 담백하고 자신감 있는 공학도의 어조.
    2. 구성: [제목] - [소제목1: 일상의 기록] - [소제목2: 공학적 통찰] - [소제목3: AI와 미래] - [해시태그]
    3. 핵심 내용: 옥천의 한적함, 걷기를 통한 사고의 흐름, AI 자동화에 대한 확신을 반드시 포함할 것.

    [일기 내용]
    {diary_content}
    """

    print("⏳ Gemma가 심오한 사고에 빠졌습니다... (잠시만 기다려 주세요)")
    start_time = time.time()

    try:
        # 4. 생성 요청
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )
        
        # 5. 결과 저장
        with open("blog_post.txt", "w", encoding="utf-8") as f:
            f.write(response.text)
        
        end_time = time.time()
        print(f"\n✅ 생성 완료! (소요 시간: {end_time - start_time:.2f}초)")
        print(f"결과가 'blog_post.txt'에 저장되었습니다. 하루 14,400번 중 1번 사용 완료!")

    except Exception as e:
        print(f"❌ 오류 발생: {e}")

if __name__ == "__main__":
    run_gemma_bot()
