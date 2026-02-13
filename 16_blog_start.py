import time

from automation.config import load_config
from automation.pipeline import run_blog_pipeline


def main():
    cfg = load_config()
    cycle = 0
    while True:
        cycle += 1
        print(f"\n===== BLOG BOT CYCLE #{cycle} START =====")
        try:
            run_blog_pipeline(cfg)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print("❌ 사이클 실패:", repr(e))
        print(f"===== BLOG BOT CYCLE #{cycle} END =====")
        time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 사용자 요청으로 중지")
