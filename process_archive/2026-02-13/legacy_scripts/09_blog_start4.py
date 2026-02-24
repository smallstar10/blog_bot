import time
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver import ActionChains

os.environ["DISPLAY"] = ":0" 

NID_AUT = "nYrC59yxhA2liN2ngX9+ZSWsBAI8XekobhBYKj8B8x3N+nCFeReWkhupFuDW78in"
NID_SES = "AAAB1RwMfPaekqH2xyVtwISD0UHI/7aXszJQFn9jzRnAiQFfJcw5Qlx+V9s7FRiteH9pKEDSwalizNJpOq3MykPcZTlAz7p49Mgk0kWkMyRPuVrbJFj1Jhg/jUU4BTmynPJQfDMC9FvfsbqNH7uUF83HLoacQI9YlU71wJjvgqvdzUppXosBrYrvwAS0TbV5cbEJovR211U5pQ64ofHhUP7RpTtIrvcByZywtoq2YbZ8g90ul7Fmnfma/S44tyYgcALNE1PpqNnmFsjKBajXRbUEQBP/2/aBZGGXEcKJ6LwJf97iW1aUG1RDKjsIwaUC9+5s0CyjUKswMa5+9dJDPyXGXdGm4ciC3DYHlLzuQbRiPxnLzK4LOb6BCdRsk4H5X/le8rX4V1Yt9BC4qIJlv99imIiQBIVHoW35EdnMUx0KT0V4PFpYgwAgq4B1sBwjEAQMLT6k+iSY8xtK5imyRpJvXQkfTTzgoNVyGluLIhVjsosMIjX8YHqtQsrdzfaeGF6G+tA21mWtL30ubKJr1qDtDW72Ta+ePY7KVEew4HYvzSRHknyGCLJCnXIAjhjMTgeKjXVOlERSbOyIipWRuuFyGLQNPNB1l0okTXq0THXea372zb40lVeubK/v+zaGYSjfJA=="
NAVER_ID = "smallstar10"

def solve_loading_sequence():
    options = Options()
    options.add_argument('--no-sandbox')
    options.add_argument('--window-size=1200,1080')
    
    driver = webdriver.Chrome(service=Service('/usr/bin/chromedriver'), options=options)
    wait = WebDriverWait(driver, 20) # 최대 20초까지 대기하도록 설정

    try:
        driver.get("https://www.naver.com")
        driver.add_cookie({'name': 'NID_AUT', 'value': NID_AUT, 'domain': '.naver.com'})
        driver.add_cookie({'name': 'NID_SES', 'value': NID_SES, 'domain': '.naver.com'})
        
        # 1. 글쓰기 진입
        driver.get(f"https://blog.naver.com/{NAVER_ID}?Redirect=Write")
        print("🔄 로딩 시퀀스 감시 시작...")

        # 2. 프레임 진입
        wait.until(EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame")))

        # 3. [핵심] '취소' 버튼이 나타날 때까지 명시적 대기
        # 현빈님이 말씀하신 "로딩창 -> 팝업" 단계를 기다립니다.
        print("⏳ '작성중인 글' 팝업 대기 중...")
        time.sleep(5)
        try:
            # 버튼 텍스트에 '취소'가 포함된 요소가 클릭 가능할 때까지 기다림
            time.sleep(5)
            cancel_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(.,'취소')] | //span[contains(.,'취소')]")))
            time.sleep(5)
            cancel_btn.click()
            print("✅ 팝업 확인: '취소' 클릭 완료")
        except:
            print("ℹ️ 팝업이 나타나지 않았거나 이미 지나갔습니다.")

        # 4. 도움말 레이어 강제 삭제 (현빈님이 못 껐다고 한 부분)
        print("🧹 도움말 레이어 소거 중...")
        driver.execute_script("""
            const sidePanel = document.querySelector('.se-help-panel, .se-viewer-help');
            if(sidePanel) sidePanel.remove();
            const closeBtn = document.querySelector('.se-help-panel-close-button');
            if(closeBtn) closeBtn.click();
        """)
        time.sleep(20)

        # 5. 제목 입력 (안정화 대기 후)
        print("✍️ 제목 입력 시작...")
        time.sleep(0.5)
        title_area = driver.find_element(By.CSS_SELECTOR, ".se-placeholder, .se-ff-nanumgothic")
        
        # 제목 입력 후 엔터나 탭 대신 확실하게 클릭으로 마무리
        actions = ActionChains(driver)
        actions.move_to_element(title_area).click().send_keys("라즈베리파이 로딩 시퀀스 돌파 성공").perform()
        time.sleep(2) # 제목 입력 후 에디터가 반응할 시간을 줍니다.

        # 6. [수정 핵심] 본문 영역 명시적 클릭 후 입력
        print("✍️ 본문 영역으로 포커스 강제 이동...")
        try:
            # 본문 입력이 가능한 실제 에디터 영역(Content Editable)을 찾습니다.
            content_area = driver.find_element(By.CSS_SELECTOR, ".se-content") 
            
            # 본문을 직접 클릭해서 커서를 옮긴 후 글을 씁니다.
            actions.move_to_element(content_area).click().pause(1).send_keys("현빈님이 설명해주신 로딩 흐름을 코드로 완벽히 동기화했습니다.").perform()
            print("✅ 본문 입력 성공")
        except Exception as e:
            print(f"❌ 본문 영역 클릭 실패: {e}")
            # 대비책: 클릭 실패 시 탭 키라도 한 번 더 시도
            actions.send_keys(Keys.TAB).send_keys("탭 키를 통한 본문 입력 시도").perform()

        # 발행 전 멈춤
        print("🚦 발행 전 단계까지 완료. VNC 화면에서 입력 상태를 확인하세요.")
# 7. 발행 메뉴 열기 (JS 직접 실행으로 위치 무관하게 클릭)
        # 7. [마지막 시도] 발행 메뉴 강제 타격 (좌표 기반)
        print("🚀 발행 메뉴를 강제로 누릅니다...")
        driver.switch_to.default_content()
        time.sleep(2)

        try:
            # 방법 A: 버튼의 위치를 계산해서 그 자리를 정밀 타격
            publish_btn = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".btn_publish")))
            
            # 버튼 위로 마우스를 이동시킨 뒤 클릭 (단순 click()보다 훨씬 강력함)
            actions = ActionChains(driver)
            actions.move_to_element(publish_btn).pause(1).click().perform()
            print("✅ 1차 발행 버튼 클릭 시도 완료")
            
            time.sleep(3) # 레이어가 내려오는 시간

            # 방법 B: 레이어의 '발행' 버튼을 텍스트가 아닌 '엔터 키'로 타격
            # 보통 발행 설정창이 뜨면 '발행' 버튼에 포커스가 가 있습니다.
            actions.send_keys(Keys.ENTER).perform()
            print("🎯 엔터 키로 최종 발행 신호 전송")

        except Exception as e:
            # 최후의 수단: JavaScript로 '함수' 자체를 실행
            print("⚠️ 좌표 타격 실패, 내부 함수 강제 실행 시도...")
            driver.execute_script("document.querySelector('.btn_publish').click();")

    finally:
        driver.save_screenshot("LOADING_STEP_CHECK.png")

if __name__ == "__main__":
    solve_loading_sequence()