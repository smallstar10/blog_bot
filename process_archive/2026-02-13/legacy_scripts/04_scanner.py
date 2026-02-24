from google import genai
import time

client = genai.Client(api_key="AIzaSyDNjf9_6FHN_iTgs0itJuLiHVH6z74L_rc".strip())
def sweep_all_models():
    print("🚀 [전수 조사] 서버 리스트상의 모든 모델을 스캔합니다...\n")
    
    try:
        # 2. 서버에서 전체 모델 리스트 동적으로 가져오기
        available_models = [m.name for m in client.models.list()]
    except Exception as e:
        print(f"❌ 리스트를 가져오지 못했습니다: {e}")
        return

    results = {"SUCCESS": [], "QUOTA_ERROR": [], "OTHER_ERROR": []}

    for model_id in available_models:
        # 'models/' 접두사 제거 (ID만 추출)
        clean_id = model_id.replace("models/", "")
        
        # 임베딩, AQA, Imagen, Veo 등 텍스트 생성과 무관한 모델은 제외 (노이즈 제거)
        if any(keyword in clean_id for keyword in ["embedding", "aqa", "imagen", "veo", "robotics"]):
            continue

        print(f"📡 Testing: {clean_id} ...", end=" ", flush=True)
        
        try:
            # 3. 실제 텍스트 생성 테스트
            response = client.models.generate_content(
                model=clean_id,
                contents="test"
            )
            print("✅ [성공]")
            results["SUCCESS"].append(clean_id)
        except Exception as e:
            err_msg = str(e)
            if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                print("❌ [쿼터 없음]")
                results["QUOTA_ERROR"].append(clean_id)
            else:
                print(f"⚠️ [불가] {err_msg.split('.')[0]}")
                results["OTHER_ERROR"].append(clean_id)
        
        time.sleep(0.5) # 서버 부하 방지용 딜레이

    # 4. 최종 결과 리포트
    print("\n" + "="*40)
    print("📊 [최종 스캔 리포트]")
    print(f"✅ 즉시 사용 가능: {len(results['SUCCESS'])}개")
    print(f"🚫 쿼터 제한(유료용): {len(results['QUOTA_ERROR'])}개")
    print("="*40)
    for model in results['SUCCESS']:
        print(f"👉 {model}")
    print("="*40)

if __name__ == "__main__":
    sweep_all_models()