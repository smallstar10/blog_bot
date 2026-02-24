import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains

NAVER_ID = "smallstar10"

TITLE_TEXT = "라즈베리파이 + 원격디버그 세션으로 자동 글쓰기 테스트"
BODY_TEXT = "본문 자동 입력 성공! 이제 발행 레이어 열기 테스트까지 왔습니다."

def attach():
    options = Options()
    options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    service = Service("/usr/bin/chromedriver")
    return webdriver.Chrome(service=service, options=options)

def switch_to_mainframe(driver):
    WebDriverWait(driver, 30).until(
        EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame"))
    )

def close_popup(driver):
    xps = [
        "//button[contains(.,'취소')]",
        "//button[contains(.,'닫기')]",
        "//button[contains(.,'계속')]",
        "//button[contains(.,'확인')]",
        "//span[contains(.,'취소')]/ancestor::button",
        "//span[contains(.,'닫기')]/ancestor::button",
        "//span[contains(.,'계속')]/ancestor::button",
        "//span[contains(.,'확인')]/ancestor::button",
    ]
    for xp in xps:
        try:
            WebDriverWait(driver, 2).until(EC.element_to_be_clickable((By.XPATH, xp))).click()
            time.sleep(0.3)
            return True
        except Exception:
            pass
    return False

def fill_title_body(driver, actions):
    wait = WebDriverWait(driver, 20)

    # 제목 클릭
    title_candidates = [
        "div.se-title-text",
        "div.se-component.se-documentTitle",
        "div.se-documentTitle",
        "div.se-placeholder",
    ]
    title_el = None
    for sel in title_candidates:
        try:
            title_el = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
            actions.move_to_element(title_el).click().perform()
            time.sleep(0.2)
            break
        except Exception:
            title_el = None
    if not title_el:
        raise RuntimeError("제목 영역 못 찾음")

    # 제목 입력
    actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
    actions.send_keys(Keys.BACKSPACE).perform()
    time.sleep(0.1)
    actions.send_keys(TITLE_TEXT).perform()
    time.sleep(0.3)

    # 본문 포커스: TAB/ENTER로 이동
    actions.send_keys(Keys.TAB).perform()
    time.sleep(0.15)
    actions.send_keys(Keys.ENTER).perform()
    time.sleep(0.15)

    # 본문 입력
    actions.send_keys(BODY_TEXT).perform()
    time.sleep(0.3)

def open_publish_layer(driver, actions):
    """
    최종 발행 버튼 클릭 X
    - '발행' 버튼을 눌러 발행 설정 레이어(팝업)만 띄운다
    """
    wait = WebDriverWait(driver, 20)

    # 네이버 에디터 상단 "발행" 버튼 케이스 여러 개 대비
    publish_btn_candidates = [
        (By.CSS_SELECTOR, "button.btn_publish"),  # 일부 케이스
        (By.XPATH, "//button[contains(.,'발행')]"),
        (By.XPATH, "//span[contains(.,'발행')]/ancestor::button"),
        (By.CSS_SELECTOR, "button[aria-label*='발행']"),
    ]

    btn = None
    for by, sel in publish_btn_candidates:
        try:
            btn = wait.until(EC.element_to_be_clickable((by, sel)))
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            time.sleep(0.2)
            actions.move_to_element(btn).pause(0.2).click().perform()
            time.sleep(1.0)
            break
        except Exception:
            btn = None

    if not btn:
        driver.save_screenshot("FAIL_no_publish_btn.png")
        raise RuntimeError("발행 버튼을 못 찾음 (FAIL_no_publish_btn.png)")

    # 발행 레이어가 떠 있는지 간단 확인(텍스트 기반)
    try:
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((
                By.XPATH,
                "//*[contains(.,'발행 설정') or contains(.,'공개') or contains(.,'카테고리') or contains(.,'태그')]"
            ))
        )
        return True
    except Exception:
        # 레이어가 다른 형태일 수도 있으니 스샷만 남김
        driver.save_screenshot("WARN_publish_layer_uncertain.png")
        return False

def main():
    driver = attach()
    actions = ActionChains(driver)

    # 새 탭
    driver.execute_script("window.open('about:blank','_blank');")
    driver.switch_to.window(driver.window_handles[-1])

    driver.get(f"https://blog.naver.com/{NAVER_ID}?Redirect=Write")
    time.sleep(2)

    switch_to_mainframe(driver)
    time.sleep(1)
    close_popup(driver)

    fill_title_body(driver, actions)

    ok = open_publish_layer(driver, actions)
    driver.save_screenshot("AFTER_open_publish_layer.png")

    if ok:
        print("✅ 발행 레이어 열린 것으로 보임 (AFTER_open_publish_layer.png)")
    else:
        print("⚠️ 레이어 감지는 확실치 않음. 스샷(AFTER_open_publish_layer.png / WARN_publish_layer_uncertain.png) 확인")

    print("🚦 여기서 멈춤 (최종 발행 버튼은 누르지 않음). VNC로 발행 설정 레이어가 떴는지 확인하세요.")
    time.sleep(999)

if __name__ == "__main__":
    main()
