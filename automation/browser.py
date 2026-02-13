import time
import os
import subprocess

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from automation.config import AppConfig


def attach(cfg: AppConfig):
    options = Options()
    options.add_experimental_option("debuggerAddress", cfg.debugger_address)
    service = Service(cfg.chromedriver_path)
    try:
        driver = webdriver.Chrome(service=service, options=options)
        # 파일 선택기를 브라우저 내부에서 인터셉트하여 OS 팝업으로 멈추는 현상 방지
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": True})
        except Exception:
            pass
        return driver
    except Exception as e:
        raise RuntimeError(
            f"Chrome 원격 디버그({cfg.debugger_address}) 연결 실패. "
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


def _try_insert_image(driver, image_path):
    if not image_path or not os.path.exists(image_path):
        return False

    # 네이티브 파일 팝업을 띄우지 않기 위해 버튼 클릭 없이 file input에 직접 경로 전달
    inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
    if not inputs:
        # 인터셉트 활성 상태에서 사진 버튼을 눌러도 OS 팝업 없이 file input만 노출되길 기대
        photo_btn_candidates = [
            (By.CSS_SELECTOR, "button.se-toolbar-item-image"),
            (By.XPATH, "//button[contains(@aria-label,'사진')]"),
            (By.XPATH, "//button[contains(.,'사진')]"),
            (By.XPATH, "//span[contains(.,'사진')]/ancestor::button"),
        ]
        for by, sel in photo_btn_candidates:
            try:
                btn = WebDriverWait(driver, 1.2).until(EC.element_to_be_clickable((by, sel)))
                btn.click()
                break
            except Exception:
                pass

        try:
            WebDriverWait(driver, 1.8).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']"))
            )
        except Exception:
            return _try_insert_image_by_clipboard(driver, os.path.abspath(image_path))
        inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")

    abs_path = os.path.abspath(image_path)
    for file_input in inputs:
        try:
            file_input.send_keys(abs_path)
            time.sleep(1.2)
            return True
        except Exception:
            pass
    return _try_insert_image_by_clipboard(driver, abs_path)


def _try_insert_image_by_clipboard(driver, abs_path):
    ext = os.path.splitext(abs_path.lower())[1]
    mime = "image/png"
    if ext in {".jpg", ".jpeg"}:
        mime = "image/jpeg"
    elif ext == ".webp":
        mime = "image/webp"
    elif ext == ".gif":
        mime = "image/gif"

    try:
        subprocess.run(
            ["xclip", "-selection", "clipboard", "-t", mime, "-i", abs_path],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return False

    try:
        ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
        time.sleep(1.2)
        return True
    except Exception:
        return False


def _focus_editor_body(driver):
    candidates = [
        "div.se-component.se-text.se-l-default",
        "div.se-component-content",
        "div.se-main-container",
    ]
    for sel in candidates:
        try:
            el = driver.find_element(By.CSS_SELECTOR, sel)
            ActionChains(driver).move_to_element(el).click().perform()
            return True
        except Exception:
            pass
    return False


def _normalize_image_items(image_paths):
    items = []
    for v in image_paths or []:
        if isinstance(v, dict):
            p = v.get("path", "")
            c = v.get("caption", "")
        else:
            p = str(v)
            c = ""
        if p:
            items.append({"path": p, "caption": c})
    return items


def _chunk_text(text: str, chunk_size=350):
    s = text or ""
    if len(s) <= chunk_size:
        return [s]
    out = []
    i = 0
    while i < len(s):
        out.append(s[i : i + chunk_size])
        i += chunk_size
    return out


def fill_title_body(
    driver,
    title_text,
    body_text,
    image_paths=None,
    insert_every=2,
    internal_links=None,
    cta_lines=None,
):
    actions = ActionChains(driver)
    wait = WebDriverWait(driver, 20)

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

    actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
    actions.send_keys(Keys.BACKSPACE).perform()
    time.sleep(0.03)
    actions.send_keys(title_text).perform()
    time.sleep(0.1)

    actions.send_keys(Keys.TAB).perform()
    time.sleep(0.05)
    actions.send_keys(Keys.ENTER).perform()
    time.sleep(0.05)

    paragraphs = [p.strip() for p in (body_text or "").splitlines() if p.strip()]
    if not paragraphs:
        paragraphs = [body_text or ""]

    image_items = _normalize_image_items(image_paths)

    # 1) 본문을 먼저 끝까지 입력한다. (중간 클릭 최소화)
    for para in paragraphs:
        for part in _chunk_text(para, chunk_size=350):
            actions.send_keys(part).perform()
            time.sleep(0.02)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.06)

    # 2) 본문 입력 완료 후 이미지/출처를 별도 섹션으로 넣는다.
    source_lines = []
    if image_items:
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("관련 이미지").perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.08)

    for item in image_items:
        inserted = _try_insert_image(driver, item["path"])
        if inserted:
            print("🖼️ 이미지 삽입 성공:", os.path.basename(item["path"]))
            actions.send_keys(Keys.ENTER).perform()
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.12)
            if item.get("caption"):
                source_lines.append(item["caption"])
        else:
            print("⚠️ 이미지 삽입 실패:", os.path.basename(item["path"]))
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.06)

    # 3) 출처는 이미지 아래에서 한 번에 정리
    if source_lines:
        actions.send_keys("이미지 출처").perform()
        actions.send_keys(Keys.ENTER).perform()
        for i, s in enumerate(source_lines, start=1):
            actions.send_keys(f"{i}. {s}\n").perform()
            actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()

    # 4) 내부 링크 섹션
    if internal_links:
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("함께 보면 좋은 글").perform()
        actions.send_keys(Keys.ENTER).perform()
        for i, item in enumerate(internal_links, start=1):
            title = (item.get("title") or "").strip()
            url = (item.get("url") or "").strip()
            if not url:
                continue
            line = f"{i}. {title} - {url}" if title else f"{i}. {url}"
            actions.send_keys(line).perform()
            actions.send_keys(Keys.ENTER).perform()

    # 5) CTA 섹션
    if cta_lines:
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("더 많은 자료 보기").perform()
        actions.send_keys(Keys.ENTER).perform()
        for line in cta_lines:
            actions.send_keys(line).perform()
            actions.send_keys(Keys.ENTER).perform()

    # 6) 고정 문구를 본문 마지막에 항상 추가
    actions.send_keys("이 블로그 글은 AI 자동 봇에 의하여 작성되었습니다.").perform()
    actions.send_keys(Keys.ENTER).perform()


def open_publish_layer(driver):
    wait = WebDriverWait(driver, 20)
    actions = ActionChains(driver)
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

    try:
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located(
                (By.XPATH, "//*[contains(.,'발행 시간') or contains(.,'카테고리') or contains(.,'태그')]")
            )
        )
        return True
    except Exception:
        driver.save_screenshot("WARN_publish_layer_uncertain.png")
        return False


def switch_to_publish_context(driver):
    layer_xpath = (
        "//*[contains(.,'카테고리') and contains(.,'태그')]"
        " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
        " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    driver.switch_to.default_content()
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    switch_to_mainframe(driver)
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    raise RuntimeError("발행 레이어 컨텍스트를 찾지 못함")


def click_final_publish_human(driver):
    wait = WebDriverWait(driver, 15)
    panel = wait.until(
        EC.presence_of_element_located(
            (
                By.XPATH,
                "//*[contains(.,'카테고리') and contains(.,'태그')]"
                " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
                " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]",
            )
        )
    )
    btn_candidates = panel.find_elements(
        By.XPATH, ".//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )
    if not btn_candidates:
        raise RuntimeError("최종 발행 버튼 후보를 찾지 못함")

    btn = btn_candidates[-1]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    time.sleep(0.05)
    ActionChains(driver).move_to_element(btn).pause(0.08).click().perform()
    time.sleep(1.2)
    return True


def select_publish_category(driver, category_label: str):
    label = (category_label or "").strip()
    if not label:
        return False
    wait = WebDriverWait(driver, 8)
    # 카테고리 선택 박스(현재값)를 열고 옵션 클릭 시도
    open_candidates = [
        (By.XPATH, "//*[contains(.,'카테고리')]/following::button[1]"),
        (By.XPATH, "//*[contains(.,'카테고리')]/following::*[@role='button'][1]"),
        (By.XPATH, "//button[contains(@aria-label,'카테고리')]"),
    ]
    opener = None
    for by, sel in open_candidates:
        try:
            opener = wait.until(EC.element_to_be_clickable((by, sel)))
            opener.click()
            time.sleep(0.15)
            break
        except Exception:
            opener = None
    if not opener:
        return False

    option_xpaths = [
        f"//li[normalize-space()='{label}']",
        f"//button[normalize-space()='{label}']",
        f"//*[contains(@role,'option') and normalize-space()='{label}']",
        f"//*[contains(@class,'item') and normalize-space()='{label}']",
    ]
    for xp in option_xpaths:
        try:
            el = wait.until(EC.element_to_be_clickable((By.XPATH, xp)))
            el.click()
            time.sleep(0.2)
            return True
        except Exception:
            pass
    return False
