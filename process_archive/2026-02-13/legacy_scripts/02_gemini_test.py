from google import genai
import os

# 1. 환경 설정
client = genai.Client(api_key="AIzaSyDNjf9_6FHN_iTgs0itJuLiHVH6z74L_rc".strip())

# 2. 입력 데이터 (현빈님의 일기)
diary_text = """
2월 12일 휴가 기간, 충북 옥천 나들이. 
물쫄면집 수제비는 실패했지만, 걸으면서 뇌에 심장박동을 전달하니 생각 정리가 잘 됨.
AI를 활용하는 것이 비트코인 초창기처럼 큰 기회라고 느낌.
라즈베리파이와 제미나이 API로 자동화 수익 기반을 만들기로 결심함.
"""

print("🚀 Gemini 2.0 flash 모델 시동 중... ")

try:
    # 3. 모델 호출 (정확한 ID 사용)
    response = client.models.generate_content(
        # model="gemini-2-pro",
        model="gemma-3-27B",
        contents=f"""
        너는 1994년생 전자공학 전공자 '현빈'의 퍼스널 브랜딩 매니저야. 
        아래 일기를 바탕으로 네이버 블로그 포스팅을 작성해줘. 
        
        [페르소나]
        - 이성적이지만 감각적인 통찰을 즐기는 공학도
        - 새로운 기술(AI)의 파도를 타려는 실행가
        
        [포스팅 구성]
        1. 제목: 독자의 호기심을 자극하면서도 '성장'의 키워드가 담길 것.
        2. 본문: 옥천의 한적함 -> 수제비 실패의 해학 -> 걷기의 과학적 효능 -> AI 자동화의 결심 순으로 서술.
        3. 마무리: '함께 시작하자'는 메시지로 독자의 반응 유도.
        
        [일기 원문]
        {diary_text}
        """
    )
    
    print("\n" + "✨" * 15)
    print("生成된 블로그 포스팅 결과:")
    print("-" * 30)
    print(response.text)
    print("-" * 30)
    
except Exception as e:
    print(f"❌ 실행 중 오류 발생: {e}")