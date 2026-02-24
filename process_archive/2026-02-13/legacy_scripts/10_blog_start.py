from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
import time

options = Options()
options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")

# 라즈베리파이에서는 Selenium Manager가 깨질 수 있어서 chromedriver를 직접 지정
service = Service("/usr/bin/chromedriver")

driver = webdriver.Chrome(service=service, options=options)

print("현재 페이지:", driver.current_url)
time.sleep(10)
