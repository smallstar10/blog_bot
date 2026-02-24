from google import genai

client = genai.Client(api_key="AIzaSyDNjf9_6FHN_iTgs0itJuLiHVH6z74L_rc")

print("📋 구글 서버에서 보내준 모델 리스트:")
try:
    # 모든 모델의 이름을 출력합니다.
    for model in client.models.list():
        print(f"- {model.name}")
except Exception as e:
    print(f"❌ 오류 발생: {e}")