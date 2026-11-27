"""
Чтение ответов ассистента DeepSeek из открытого чата через готовый механизм
LocalAssitent: ResponseReader._copy_response_via_button (hover → кнопка
копирования → ClipboardManager) — ровно как в SeleniumChatClient.send_message.

Пример:
    python scripts/deepseek_read_answers.py --output out.md                # все ответы
    python scripts/deepseek_read_answers.py --index -1 --output out.md     # последний
    python scripts/deepseek_read_answers.py --index 1 --output out.md      # второй (0-based)
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from selenium import webdriver
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By

from agent.clipboard import ClipboardManager
from agent.handlers.response_reader import ResponseReader
from detection.action_panel import ActionPanelFinder
from detection.element_finder import ElementFinder
from detection.selectors import SELECTORS


class _Config:
    """Минимальный конфиг, совместимый с ResponseReader (только selectors)."""

    def __init__(self):
        self.selectors = SELECTORS
        self.response_strategy = "copy_message"
        self.check_interval = 0.5
        self.stable_duration = 1.0


class _NullLogger:
    def log(self, *args, **kwargs):
        pass

    def info(self, *args, **kwargs):
        pass

    def close(self, *args, **kwargs):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9222)
    ap.add_argument("--output", required=True, help="выходной markdown-файл")
    ap.add_argument("--index", type=int, default=None,
                    help="индекс сообщения (0-based, отрицательный = с конца); по умолчанию все")
    ap.add_argument("--header", default="Ответ DeepSeek", help="заголовок markdown")
    args = ap.parse_args(argv)

    options = Options()
    options.add_experimental_option("debuggerAddress", f"127.0.0.1:{args.port}")
    options.page_load_strategy = "eager"
    driver = webdriver.Edge(options=options)
    time.sleep(2)

    for h in driver.window_handles:
        driver.switch_to.window(h)
        if "deepseek" in driver.current_url:
            break
    time.sleep(2)
    print(f"URL: {driver.current_url}")

    config = _Config()
    null_logger = _NullLogger()
    finder = ElementFinder(driver, null_logger, config.selectors)
    panel_finder = ActionPanelFinder(driver, config, logger=None)
    clipboard = ClipboardManager()
    reader = ResponseReader(driver, null_logger, config, finder, clipboard)

    messages = finder.find_assistant_messages()
    print(f"Сообщений ассистента: {len(messages)}")
    if not messages:
        return 1

    if args.index is not None:
        idx = args.index if args.index >= 0 else len(messages) + args.index
        if idx < 0 or idx >= len(messages):
            print(f"Индекс {args.index} вне диапазона (0..{len(messages) - 1})")
            return 1
        messages = [messages[idx]]

    results = []
    for i, message in enumerate(messages):
        entry = {"index": i, "text": "", "error": None}
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", message)
            time.sleep(0.5)

            # Панель действий DeepSeek (Копировать/Лайк/...) — ds-flex с 5 кнопками,
            # лежит ВЫШЕ блока сообщения: ActionPanelFinder поднимается по родителям.
            copy_btn = None
            try:
                copy_btn = panel_finder.find_copy_button(message)
            except Exception:
                pass
            if copy_btn is None:
                # fallback: штатный поиск внутри сообщения (кнопки кода и т.п.)
                try:
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(message).perform()
                    time.sleep(0.4)
                    copy_btn = finder.find_copy_button_in_message(message)
                except Exception:
                    pass
            if copy_btn is None:
                entry["error"] = "copy button not found"
                print(f"  Ответ {i}: кнопка копирования не найдена")
            else:
                try:
                    driver.execute_script("arguments[0].scrollIntoView(true);", copy_btn)
                    time.sleep(0.3)
                    try:
                        copy_btn.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", copy_btn)
                    time.sleep(0.8)
                    text = clipboard.get_text() or ""
                    if text:
                        entry["text"] = text
                        print(f"  Ответ {i}: {len(text)} симв. — OK")
                    else:
                        entry["error"] = "clipboard empty"
                        print(f"  Ответ {i}: буфер пуст")
                except Exception as e:
                    entry["error"] = str(e)
                    print(f"  Ответ {i}: ОШИБКА клика {e}")
        except Exception as e:
            entry["error"] = str(e)
            print(f"  Ответ {i}: ОШИБКА {e}")
        results.append(entry)
        time.sleep(0.8)

    parent = os.path.dirname(os.path.abspath(args.output))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# {args.header}\n\n")
        for r in results:
            f.write("---\n\n")
            f.write(f"## Ответ {r['index']}\n\n")
            if r.get("error"):
                f.write(f"_{r['error']}_\n\n")
            f.write((r.get("text") or "").strip() + "\n\n")
        f.write("---\n")
    print(f"Сохранено: {args.output}")

    try:
        driver.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
