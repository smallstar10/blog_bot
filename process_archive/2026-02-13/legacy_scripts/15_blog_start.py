import time
import random
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains


NAVER_ID = "smallstar10"

TITLE_CANDIDATES = [
    "라즈베리파이 + 원격디버그 세션 점검 기록",
    "라즈베리파이 포스팅 루틴 점검 기록",
    "네이버 블로그 작성 플로우 점검 메모",
]

BODY_CANDIDATES = [
    "본문 입력은 정상입니다. 이어서 발행 직전 동작을 점검합니다.",
    "작성 흐름은 문제없고, 이제 발행 단계만 확인하면 됩니다.",
    "오늘 기록은 여기까지 정리하고 발행 단계로 넘어갑니다.",
]

# ✅ True면 진짜 최종 발행 버튼까지 클릭합니다(주의!)
DO_FINAL_PUBLISH = True

def attach():
    options = Options()
    options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    service = Service("/usr/bin/chromedriver")
    try:
        return webdriver.Chrome(service=service, options=options)
    except Exception as e:
        raise RuntimeError(
            "Chrome 원격 디버그(127.0.0.1:9222) 연결 실패. "
            "크롬을 '--remote-debugging-port=9222 --user-data-dir=/tmp/chrome_debug'로 먼저 실행하세요."
        ) from e

def keep_only_one_tab(driver):
    handles = driver.window_handles
    if not handles:
        return

    keep = handles[0]
    for h in handles[1:]:
        try:
            driver.switch_to.window(h)
            driver.close()
        except Exception:
            pass
    driver.switch_to.window(keep)

def switch_to_mainframe(driver):
    WebDriverWait(driver, 30).until(
        EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame"))
    )

def wait_editor_ready(driver):
    wait = WebDriverWait(driver, 15)
    wait.until(
        EC.presence_of_element_located(
            (By.CSS_SELECTOR, "div.se-title-text, div.se-documentTitle, div.se-placeholder")
        )
    )

def pick_post_text():
    return random.choice(TITLE_CANDIDATES), random.choice(BODY_CANDIDATES)

def close_popup(driver):
    xps = [
        "//button[normalize-space()='취소']",
        "//button[contains(.,'닫기')]",
        "//button[contains(.,'계속')]",
        "//button[contains(.,'확인')]",
        "//span[normalize-space()='취소']/ancestor::button",
        "//span[contains(.,'닫기')]/ancestor::button",
        "//span[contains(.,'계속')]/ancestor::button",
        "//span[contains(.,'확인')]/ancestor::button",
        # 툴바 '취소선' 버튼 오탐 방지
        "//button[contains(.,'취소') and not(contains(.,'취소선'))]",
        "//span[contains(.,'취소') and not(contains(.,'취소선'))]/ancestor::button",
    ]
    deadline = time.time() + 2.0
    while time.time() < deadline:
        for xp in xps:
            try:
                for el in driver.find_elements(By.XPATH, xp):
                    if el.is_displayed() and el.is_enabled():
                        el.click()
                        time.sleep(0.15)
                        return True
            except Exception:
                pass
        time.sleep(0.1)
    return False

def click_final_publish_by_point(driver):
    """
    오른쪽 발행 설정 패널이 열려있을 때,
    패널 내부의 '발행' 버튼을 찾아 버튼 중심 좌표를 클릭한다.
    (DOM click 대신 좌표 클릭)
    """
    wait = WebDriverWait(driver, 10)

    # 1) 패널이 떠 있는지 확인(텍스트로)
    panel = wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//*[contains(.,'카테고리') and contains(.,'태그')] | "
        "//*[contains(.,'태그 편집') and contains(.,'발행 시간')] | "
        "//*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )))

    # 2) 패널 내부 '발행' 버튼 찾기 (가능한 좁게)
    btn = wait.until(EC.presence_of_element_located((
        By.XPATH,
        ".//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )))

    # 3) 버튼의 화면 좌표 계산해서 중심점 클릭
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    time.sleep(0.2)

    driver.execute_script("""
        const btn = arguments[0];
        const r = btn.getBoundingClientRect();
        const x = r.left + r.width/2;
        const y = r.top + r.height/2;

        // elementFromPoint로 실제 클릭 대상 확인(디버그용)
        const el = document.elementFromPoint(x, y);

        // 마우스 이벤트를 좌표로 발생시켜 클릭
        ['mousemove','mousedown','mouseup','click'].forEach(type=>{
          const evt = new MouseEvent(type, {bubbles:true, cancelable:true, view:window, clientX:x, clientY:y, buttons:1});
          (el || btn).dispatchEvent(evt);
        });
    """, btn)

    time.sleep(1.5)
    return True


def fill_title_body(driver, actions, title_text, body_text):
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
            time.sleep(0.05)
            break
        except Exception:
            title_el = None
    if not title_el:
        raise RuntimeError("제목 영역 못 찾음")

    # 제목 입력
    actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
    actions.send_keys(Keys.BACKSPACE).perform()
    time.sleep(0.03)
    actions.send_keys(title_text).perform()
    time.sleep(0.1)

    # 본문 포커스: TAB/ENTER로 이동
    actions.send_keys(Keys.TAB).perform()
    time.sleep(0.05)
    actions.send_keys(Keys.ENTER).perform()
    time.sleep(0.05)

    # 본문 입력
    actions.send_keys(body_text).perform()
    time.sleep(0.08)

def open_publish_layer(driver, actions):
    """
    최종 발행 버튼 클릭 X
    - '발행' 버튼을 눌러 발행 설정 레이어(팝업)만 띄운다
    """
    wait = WebDriverWait(driver, 20)

    publish_btn_candidates = [
        (By.CSS_SELECTOR, "button.btn_publish"),
        (By.XPATH, "//button[contains(.,'발행')]"),
        (By.XPATH, "//span[contains(.,'발행')]/ancestor::button"),
        (By.CSS_SELECTOR, "button[aria-label*='발행']"),
    ]

    btn = None
    for by, sel in publish_btn_candidates:
        try:
            btn = wait.until(EC.element_to_be_clickable((by, sel)))
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            time.sleep(0.08)
            actions.move_to_element(btn).pause(0.08).click().perform()
            time.sleep(0.15)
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
                "//*[contains(.,'발행 시간') or contains(.,'카테고리') or contains(.,'태그')]"
            ))
        )
        return True
    except Exception:
        driver.save_screenshot("WARN_publish_layer_uncertain.png")
        return False
def hover_and_click(driver, element):
    """
    Selenium 버전에 영향 없는 방식으로 hover 후 클릭한다.
    """
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
    time.sleep(0.05)
    ActionChains(driver).move_to_element(element).pause(0.08).click().perform()

def click_final_publish_human(driver):
    wait = WebDriverWait(driver, 15)

    # 패널(레이어) 자체를 먼저 잡기
    panel = wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//*[contains(.,'카테고리') and contains(.,'태그')]"
        " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
        " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )))

    # 패널 내부의 하단 최종 '발행' 버튼 우선 탐색
    btn_candidates = panel.find_elements(
        By.XPATH,
        ".//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )
    if not btn_candidates:
        raise RuntimeError("최종 발행 버튼 후보를 찾지 못함")

    # 보통 하단 버튼이 뒤에 나와서 마지막 후보를 우선 사용
    btn = btn_candidates[-1]

    hover_and_click(driver, btn)
    time.sleep(1.2)
    return True

def switch_to_publish_context(driver):
    """
    발행 레이어가 어느 컨텍스트(현재/default/mainFrame)에 있는지 확인해서 전환한다.
    재부팅/에디터 UI 변경 시 컨텍스트 위치가 달라져도 대응하기 위함.
    """
    layer_xpath = (
        "//*[contains(.,'카테고리') and contains(.,'태그')]"
        " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
        " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )

    # 현재 컨텍스트
    if driver.find_elements(By.XPATH, layer_xpath):
        return

    # 기본 문서
    driver.switch_to.default_content()
    if driver.find_elements(By.XPATH, layer_xpath):
        return

    # mainFrame
    switch_to_mainframe(driver)
    if driver.find_elements(By.XPATH, layer_xpath):
        return

    raise RuntimeError("발행 레이어 컨텍스트를 찾지 못함")

# ✅ 최종 발행 버튼 클릭 (actions 인자 없음!)
def click_final_publish(driver):
    """
    오른쪽 발행 설정 패널 안의 최종 '발행' 버튼만 클릭한다.
    - actions 사용 안함 (JS click)
    """
    wait = WebDriverWait(driver, 15)

    # 패널(레이어) 찾기: 스샷에서 보이는 텍스트 기준
    panel = wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//*[contains(.,'카테고리') and contains(.,'태그')] | "
        "//*[contains(.,'태그 편집') and contains(.,'발행 시간')] | "
        "//*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )))

    # 패널 내부의 최종 발행 버튼
    btn = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        ".//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )))

    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    time.sleep(0.2)
    driver.execute_script("arguments[0].click();", btn)
    time.sleep(1.5)
    return True

def click_final_publish_by_point(driver):
    """
    발행 설정 패널 안의 최종 '발행' 버튼을 찾아
    버튼의 rect 중앙 좌표로 '그 버튼 자체'에 마우스 이벤트를 직접 발사한다.
    """
    wait = WebDriverWait(driver, 15)

    # 패널(레이어) 존재 확인 (텍스트로 넓게)
    wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//*[contains(.,'카테고리') and contains(.,'태그')]"
    )))

    # ✅ '발행' 텍스트가 정확히 들어간 버튼만 잡기
    btn = wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )))

    # 화면 중앙으로 스크롤
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    time.sleep(0.2)

    # ✅ 버튼 rect 중앙으로 이벤트를 '버튼에 직접' 발사
    info = driver.execute_script("""
        const btn = arguments[0];
        const r = btn.getBoundingClientRect();
        const x = Math.floor(r.left + r.width/2);
        const y = Math.floor(r.top + r.height/2);

        // 디버그: 버튼이 실제로 보이고 활성인지 확인
        const style = window.getComputedStyle(btn);
        const disabled = btn.disabled || btn.getAttribute('aria-disabled') === 'true';
        const visible = (r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none');

        // 버튼에 직접 이벤트 디스패치 (elementFromPoint 사용 안 함)
        ['mousemove','mousedown','mouseup','click'].forEach(type=>{
          const evt = new MouseEvent(type, {
            bubbles:true, cancelable:true, view:window,
            clientX:x, clientY:y, buttons:1
          });
          btn.dispatchEvent(evt);
        });

        return {x, y, visible, disabled, tag: btn.tagName, text: (btn.innerText || '').trim()};
    """, btn)

    print("FINAL_PUBLISH_DEBUG:", info)
    time.sleep(1.2)
    return True


def main():
    driver = attach()
    actions = ActionChains(driver)
    keep_only_one_tab(driver)

    # VNC 기본 창이 작을 수 있어 발행 패널 하단 버튼 노출을 보장
    try:
        driver.set_window_size(1920, 1080)
    except Exception:
        pass

    driver.get(f"https://blog.naver.com/{NAVER_ID}?Redirect=Write")
    switch_to_mainframe(driver)
    wait_editor_ready(driver)
    close_popup(driver)

    title_text, body_text = pick_post_text()
    print("📝 이번 글:", title_text)
    fill_title_body(driver, actions, title_text, body_text)

    ok = open_publish_layer(driver, actions)
    driver.save_screenshot("AFTER_open_publish_layer.png")

    if ok:
        print("✅ 발행 레이어 열린 것으로 보임 (AFTER_open_publish_layer.png)")
    else:
        print("⚠️ 레이어 감지는 확실치 않음. 스샷(AFTER_open_publish_layer.png / WARN_publish_layer_uncertain.png) 확인")

    # ✅ 최종 발행 (옵션)
    if DO_FINAL_PUBLISH:
        try:
            switch_to_publish_context(driver)
            click_final_publish_human(driver)
            driver.save_screenshot("AFTER_final_publish_click.png")
            print("✅ 최종 발행(hover->click) 시도 완료")
        except Exception as e:
            driver.save_screenshot("FAIL_final_publish.png")
            print("❌ 최종 발행 실패:", repr(e))




    print("🚦 여기서 멈춤. VNC로 확인하세요.")
    time.sleep(999)

if __name__ == "__main__":
    main()
