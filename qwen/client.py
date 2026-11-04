"""
client.py — QwenClient: полный поток задачи в chat.qwen.ai.

Поток: открыть чат → загрузить файл drag-and-drop → зафиксировать получение
файла → отправить промпт → зафиксировать начало «думания» → дождаться
готовности ответа → скопировать ответ → сохранить в markdown.

Selenium импортируется лениво (внутри connect), agent.clipboard — внутри
extract_answer, чтобы модуль импортировался офлайн и в тестах без selenium.
"""
import os
import time

from qwen.dnd_uploader import DragAndDropUploader
from qwen.html_monitor import HtmlChangeMonitor, HtmlSnapshot
from qwen.selectors import QWEN_SELECTORS


class QwenClient:
    """Автоматизация chat.qwen.ai: файл → промпт → ответ."""

    def __init__(self, logger, driver=None, selectors: dict = None,
                 url: str = "https://chat.qwen.ai"):
        self.logger = logger
        self.driver = driver
        self.selectors = selectors if selectors is not None else QWEN_SELECTORS
        self.url = url
        self.monitor = None
        self._uploader = None
        self._owns_driver = False
        self._last_file_name = ""

    # === Подключение ===

    @staticmethod
    def _find_edge_exe() -> str:
        candidates = [
            "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
            "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
        ]
        for p in candidates:
            if os.path.exists(p):
                return p
        return "msedge.exe"

    @staticmethod
    def _check_port(port: int) -> bool:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.connect(("127.0.0.1", port))
                return True
            except Exception:
                return False

    def _ensure_components(self):
        if self.monitor is None:
            self.monitor = HtmlChangeMonitor(
                self.driver, logger=self.logger, selectors=self.selectors
            )
        if self._uploader is None:
            self._uploader = DragAndDropUploader(
                self.driver, logger=self.logger, selectors=self.selectors
            )

    def connect(self, debug_port: int = 9222, user_data_dir: str = None) -> None:
        """Подключается к Edge (debug mode) или использует переданный driver."""
        if self.driver is not None:
            self._ensure_components()
            return

        import subprocess
        from selenium import webdriver
        from selenium.webdriver.edge.options import Options

        user_data_dir = user_data_dir or os.path.expandvars(
            r"%LOCALAPPDATA%\QwenDebugProfile"
        )

        if not self._check_port(debug_port):
            edge_exe = self._find_edge_exe()
            os.makedirs(user_data_dir, exist_ok=True)
            cmd = [
                edge_exe,
                f"--user-data-dir={user_data_dir}",
                f"--remote-debugging-port={debug_port}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--disable-search-engine-choice-screen",
                self.url,
            ]
            if self.logger:
                self.logger.log(f"🚀 Запуск Edge (порт {debug_port})...")
            subprocess.Popen(cmd, shell=False)
            for _ in range(20):
                time.sleep(1)
                if self._check_port(debug_port):
                    break
            else:
                raise RuntimeError(f"Edge не запустился за 20 секунд (порт {debug_port})")

        options = Options()
        options.add_experimental_option("debuggerAddress", f"127.0.0.1:{debug_port}")
        options.page_load_strategy = "eager"
        self.driver = webdriver.Edge(options=options)
        self._owns_driver = True
        if self.logger:
            self.logger.log(f"Edge подключён (debug mode, порт {debug_port}).")
        self._ensure_components()

    def close(self) -> None:
        """Закрывает браузер, только если он запущен этим клиентом."""
        if self._owns_driver and self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass

    # === Шаги потока ===

    def _input_empty(self) -> bool:
        """Поле ввода пусто (свежий чат, без черновика)."""
        try:
            v = self.driver.execute_script(
                "const ta = document.querySelector("
                "'textarea.message-input-textarea');"
                "return ta ? ta.value : '';")
            return not (v or "").strip()
        except Exception:
            return False

    def _composer_healthy(self) -> bool:
        """Здоров ли композитор в текущей вкладке (textarea имеет размер)."""
        try:
            r = self.driver.execute_script(
                "const ta = document.querySelector("
                "'textarea.message-input-textarea');"
                "if (!ta) return null;"
                "const b = ta.getBoundingClientRect();"
                "return {w: b.width, h: b.height};")
            return bool(r) and r["w"] > 100
        except Exception:
            return False

    def _switch_to_healthy_tab(self) -> bool:
        """Переключиться на вкладку Qwen со здоровым композитором.

        Qwen иногда открывает /c/new-chat со схлопнувшимся layout
        (splitter display:none, textarea 0x0) — в такой вкладке ввод
        невозможен. Ищем вкладку, где у textarea есть размер.
        """
        try:
            handles = list(self.driver.window_handles)
        except Exception:
            return False
        for h in handles:
            try:
                self.driver.switch_to.window(h)
                url = self.driver.current_url or ""
                if "qwen.ai" not in url:
                    continue
                if self._composer_healthy():
                    if self.logger:
                        self.logger.log(f"✅ здоровая вкладка: {url[:60]}")
                    return True
            except Exception:
                continue
        return False

    def _current_url(self) -> str:
        try:
            return self.driver.current_url or ""
        except Exception:
            return ""

    def _click_new_chat(self) -> bool:
        """Клик по кнопке «Новый чат» в сайдбаре. True — клик выполнен."""
        try:
            from selenium.webdriver.common.by import By
        except Exception:
            return False
        for sel in self.selectors.get("new_chat", []):
            try:
                if sel.startswith("//"):
                    els = self.driver.find_elements(By.XPATH, sel)
                else:
                    els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            for el in els:
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block:'nearest'});", el)
                    time.sleep(0.3)
                    self.driver.execute_script("arguments[0].click();", el)
                    return True
                except Exception:
                    continue
        return False

    def new_chat(self, timeout: float = 20) -> bool:
        """Начать новый чат (обнулить контекст): клик «Новый чат» в сайдбаре.

        Долгие методологические диалоги накапливают контекст и деградируют;
        мост вызывает new_chat() перед независимыми задачами.
        Возвращает True если URL сменился на /c/new-chat или новый /c/ чат.
        """
        old_url = self._current_url()
        clicked = self._click_new_chat()
        if not clicked:
            if self.logger:
                self.logger.log("❌ кнопка «Новый чат» не найдена", "ERROR")
            return False
        # верификация: свежая домашняя /c/new-chat / новый /c/uuid + здоровый
        # композитор + пустое поле ввода. (Клик из уже-пустого /c/new-chat
        # ведёт на домашнюю / — это тоже свежее состояние.)
        deadline = time.time() + timeout
        while time.time() < deadline:
            url = self._current_url()
            home = url.rstrip("/") in ("https://chat.qwen.ai", "http://chat.qwen.ai")
            if url and ("/c/new-chat" in url or home
                        or (url != old_url and "/c/" in url)):
                if self._composer_healthy() and self._input_empty():
                    if self.logger:
                        self.logger.log(f"✅ новый чат: {url[:60]}")
                    return True
            time.sleep(1.0)
        if self.logger:
            self.logger.log("⚠️ новый чат не подтвердился (URL не сменился)",
                            "WARNING")
        return False

    def open_chat(self) -> None:
        """Открывает URL чата и ждёт появления body + здорового композитора."""
        # сначала пробуем существующие вкладки (без перезагрузки чата)
        try:
            if self._switch_to_healthy_tab():
                return
        except Exception:
            pass
        self.driver.get(self.url)
        if self.logger:
            self.logger.log(f"🌐 Открыт {self.url}")
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                if self.driver.execute_script(
                    "return document.body ? true : false;"
                ):
                    break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            if self.logger:
                self.logger.log("⚠️ Не дождались body за 15 секунд", "WARNING")
        # дождаться здорового композитора (до 20с), иначе поискать по вкладкам
        deadline = time.time() + 20
        while time.time() < deadline:
            if self._composer_healthy():
                return
            time.sleep(1.0)
        if self._switch_to_healthy_tab():
            return
        if self.logger:
            self.logger.log("⚠️ здоровый композитор не найден", "WARNING")

    def send_task_file(self, file_path: str) -> bool:
        """Загружает файл-задание drag-and-drop'ом. True — если загружен."""
        self._last_file_name = os.path.basename(file_path)
        return self._uploader.upload(file_path)

    def wait_file_received(self, timeout: float = 30,
                           file_name: str = "") -> HtmlSnapshot:
        """Ждёт появления чипа файла (и имени файла в тексте страницы)."""
        baseline = self.monitor.snapshot()
        snap = self.monitor.wait_for_change(
            baseline, timeout, desc="file received",
            marker_queries={"file_chip": self.selectors["file_chip"]},
        )
        if file_name:
            deadline = time.time() + timeout
            while time.time() < deadline:
                text = self.monitor.get_page_text()
                if file_name in text:
                    snap = self.monitor.snapshot()
                    break
                time.sleep(0.5)
        return snap

    def _find_textarea(self):
        from selenium.webdriver.common.by import By
        for sel in self.selectors["input_textarea"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            for el in els:
                try:
                    if el.is_displayed():
                        return el
                except Exception:
                    return el
        return None

    def _get_input_value(self, element) -> str:
        try:
            val = self.driver.execute_script(
                "return arguments[0].value || arguments[0].textContent || '';",
                element,
            )
            if val:
                return val
        except Exception:
            pass
        try:
            return element.get_attribute("value") or ""
        except Exception:
            return ""

    def _click_send_or_enter(self, textarea) -> bool:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        for sel in self.selectors["send_button"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            for btn in els:
                try:
                    # JS-клик первичен: selenium is_displayed врёт на этом UI
                    # (для всех кнопок возвращает False), DOM-click срабатывает
                    try:
                        self.driver.execute_script(
                            "arguments[0].click();", btn)
                    except Exception:
                        if btn.is_displayed():
                            btn.click()
                        else:
                            continue
                    if self.logger:
                        self.logger.log(f"✅ клик по кнопке отправки: {sel}")
                    return True
                except Exception:
                    pass
        # фолбэки клавиатурой: сначала Ctrl+Enter, затем Enter
        for keys, name in ((Keys.CONTROL + Keys.RETURN, "Ctrl+Enter"),
                           (Keys.RETURN, "Enter")):
            try:
                textarea.send_keys(keys)
                if self.logger:
                    self.logger.log(f"✅ отправка через {name}")
                return True
            except Exception as e:
                if self.logger:
                    self.logger.log(f"⚠️ {name} не сработал: {e}", "WARNING")
        if self.logger:
            self.logger.log("❌ отправка не удалась", "ERROR")
        return False

    def send_prompt(self, prompt: str, wait_textarea: float = 30) -> bool:
        """Вставляет промпт (nativeSetter) и отправляет. True — если отправлен."""
        textarea = None
        deadline = time.time() + wait_textarea
        while time.time() < deadline:
            textarea = self._find_textarea()
            if textarea is not None:
                break
            time.sleep(1.0)
        if textarea is None:
            if self.logger:
                self.logger.log("❌ textarea не найдена", "ERROR")
            return False

        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys

        # очистка поля ПЕРЕД вставкой — вдруг там остаток прошлой попытки
        try:
            self.driver.execute_script(
                "arguments[0].focus(); arguments[0].value='';"
                "arguments[0].dispatchEvent(new Event('input',{bubbles:true}));",
                textarea)
            time.sleep(0.3)
        except Exception:
            pass

        def _react_send_rendered() -> bool:
            """Дорисовал ли React кнопку отправки (состояние непустое).

            В пустом поле в .message-input-right-button-send только голосовая
            кнопка .omb__btn; после ввода текста появляется
            .chat-prompt-send-button > button.send-button.
            Проверяем ПРИСУТСТВИЕ в DOM (не видимость — is_displayed врёт).
            """
            try:
                els = []
                for sub in (".message-input-right-button-send [role='button']",
                            ".message-input-right-button-send button",
                            ".chat-prompt-send-button button"):
                    els += self.driver.find_elements(By.CSS_SELECTOR, sub)
                for el in els:
                    cls = (el.get_attribute("class") or "")
                    if "omb__btn" in cls:
                        continue
                    return True
            except Exception:
                pass
            return False

        # PRIMARY: CDP Input.insertText — доверенный ввод на уровне браузера,
        # React обрабатывает как живой набор текста (paste/nativeSetter игнорит).
        pasted = False
        try:
            textarea.click()
            time.sleep(0.3)
            self.driver.execute_cdp_cmd("Input.insertText", {"text": prompt})
            time.sleep(1.0)
            value = self._get_input_value(textarea)
            pasted = bool(value) and len(value) >= len(prompt) // 2
            if self.logger:
                self.logger.log(f"⌨️ cdp insertText: {'ок' if pasted else 'не вставилось'}")
        except Exception as e:
            if self.logger:
                self.logger.log(f"❌ cdp insertText failed: {e}", "ERROR")

        if not pasted:
            # FALLBACK 2: paste через буфер обмена (Ctrl+V)
            try:
                from agent.clipboard import ClipboardManager
                textarea.click()
                time.sleep(0.3)
                if ClipboardManager.set_text(prompt):
                    textarea.send_keys(Keys.CONTROL, "v")
                    time.sleep(1.0)
                    value = self._get_input_value(textarea)
                    pasted = bool(value) and len(value) >= len(prompt) // 2
                if self.logger:
                    self.logger.log(f"📋 paste: {'ок' if pasted else 'не вставилось'}")
            except Exception as e:
                if self.logger:
                    self.logger.log(f"❌ paste failed: {e}", "ERROR")

        if not pasted:
            # FALLBACK: nativeSetter + input-события
            try:
                self.driver.execute_script(
                    """
                    const el = arguments[0];
                    const text = arguments[1];
                    const proto = el.tagName === 'TEXTAREA'
                        ? window.HTMLTextAreaElement.prototype
                        : window.HTMLDivElement.prototype;
                    const nativeSetter = Object.getOwnPropertyDescriptor(proto, 'value').set;
                    nativeSetter.call(el, text);
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    """,
                    textarea,
                    prompt,
                )
                time.sleep(0.5)
            except Exception as e:
                if self.logger:
                    self.logger.log(f"⚠️ nativeSetter failed: {e}", "WARNING")

        if not _react_send_rendered():
            if self.logger:
                self.logger.log("❌ React не принял текст (кнопки отправки нет)",
                                "ERROR")
            return False

        if not self._click_send_or_enter(textarea):
            return False

        time.sleep(1.5)
        after = self._get_input_value(textarea)
        if after == "":
            if self.logger:
                self.logger.log("✅ промпт отправлен, поле очищено")
            return True
        # поле не очистилось — сообщение НЕ ушло: fail fast, не ждать ответ
        if self.logger:
            self.logger.log("❌ поле не очистилось — сообщение не отправлено",
                            "ERROR")
        return False

    def wait_thinking_started(self, timeout: float = 120) -> HtmlSnapshot:
        """Ждёт начала генерации (индикатор thinking или рост текста)."""
        baseline = self.monitor.snapshot()
        return self.monitor.wait_for_change(
            baseline, timeout, desc="thinking started",
            marker_queries={"thinking": self.selectors["thinking_indicator"]},
        )

    def wait_answer_ready(self, timeout: float = 600,
                          stable_duration: float = 3.0) -> HtmlSnapshot:
        """Ждёт стабилизации ответа и появления кнопки копирования."""
        return self.monitor.wait_for_stable(
            timeout, stable_duration=stable_duration, desc="answer ready",
            marker_queries={"copy": self.selectors["copy_answer_button"]},
        )

    def _reveal_response_footer(self) -> None:
        """Раскрывает скрытый футер сообщения (response-message-footer-none).

        В новом UI Qwen кнопка «Копировать» видна только после наведения мыши на
        сообщение; CSS-класс .response-message-footer-none прячет футер.
        """
        try:
            from selenium.webdriver.common.action_chains import ActionChains
            from selenium.webdriver.common.by import By
        except Exception:
            return

        for sel in self.selectors["assistant_message"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            if not els:
                continue
            try:
                target = els[-1]
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", target
                )
                time.sleep(0.3)
                ActionChains(self.driver).move_to_element(target).perform()
                time.sleep(0.5)
                # Снять класс скрытия у всех футеров страницы (надёжнее hover)
                self.driver.execute_script(
                    "document.querySelectorAll('div.response-message-footer')"
                    ".forEach(el => el.classList.remove('response-message-footer-none'));"
                )
                if self.logger:
                    self.logger.log("✅ Футер ответа раскрыт (hover + снят класс скрытия).")
                return
            except Exception:
                continue

    @staticmethod
    def normalize_answer_text(text: str) -> str:
        """Нормализует скопированный текст: CRLF→LF, без одиночных \r и дублей пустых строк."""
        if not text:
            return ""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = [ln.rstrip() for ln in text.split("\n")]
        out = []
        prev_blank = False
        for ln in lines:
            blank = not ln.strip()
            if blank and prev_blank:
                continue
            out.append(ln)
            prev_blank = blank
        return "\n".join(out).strip()

    def _last_assistant_node(self):
        """Последнее сообщение ассистента (скоуп для кнопки «Копировать»)."""
        try:
            from selenium.webdriver.common.by import By
        except Exception:
            return None
        for sel in self.selectors["assistant_message"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            if els:
                return els[-1]
        return None

    @staticmethod
    def _braces_balanced(text: str) -> bool:
        """Эвристика полноты JSON-ответа: есть `{` и скобки сбалансированы."""
        return "{" in text and text.count("{") == text.count("}")

    def _read_clipboard_stable(self, ClipboardManager, min_len: int = 50,
                               tries: int = 8, interval: float = 0.4) -> str:
        """Читать буфер до стабилизации длины (длинные copy дописываются с лагом).

        Возвращает лучший (самый длинный) вариант ≥ min_len, иначе ''.
        """
        best = ""
        prev = None
        stable = 0
        for _ in range(tries):
            try:
                cur = ClipboardManager.get_text() or ""
            except Exception:
                cur = ""
            if len(cur) > len(best):
                best = cur
            if cur and cur == prev and len(cur) >= min_len:
                stable += 1
                if stable >= 2:
                    break
            else:
                stable = 0
            prev = cur
            time.sleep(interval)
        if len(best) >= min_len:
            return self.normalize_answer_text(best)
        return ""

    def _copy_message_via_button(self, min_len: int = 50) -> str:
        """Кнопка «Копировать» строго внутри последнего сообщения ассистента.

        Глобальный поиск цеплял чужие кнопки (сайдбар/тосты) — отсюда мусор
        в ответе. Короткий текст (< min_len) считаем промахом → '' (фолбэк
        extract_answer заберёт innerText узла).
        """
        try:
            from agent.clipboard import ClipboardManager
            from selenium.webdriver.common.by import By
        except Exception:
            return ""
        node = self._last_assistant_node()
        if node is None:
            return ""
        try:
            self.driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'});", node)
        except Exception:
            pass
        time.sleep(0.3)
        # снять скрытие футера внутри узла
        try:
            self.driver.execute_script(
                "arguments[0].querySelectorAll('div.response-message-footer')"
                ".forEach(el => el.classList.remove("
                "'response-message-footer-none'));",
                node)
        except Exception:
            pass
        for sel in self.selectors["copy_answer_button"]:
            try:
                els = node.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            for el in els:
                try:
                    try:
                        ClipboardManager.set_text("")
                    except Exception:
                        pass
                    time.sleep(0.2)
                    self.driver.execute_script(
                        "arguments[0].click();", el)
                    text = self._read_clipboard_stable(ClipboardManager, min_len=min_len)
                    if text:
                        if self.logger:
                            self.logger.log(
                                f"✅ ответ скопирован из сообщения "
                                f"(длина {len(text)})"
                            )
                        return text
                    if self.logger:
                        self.logger.log(
                            "⚠️ копия слишком короткая/нестабильная, "
                            "не то сообщение?", "WARNING")
                except Exception:
                    continue
        return ""

    def extract_answer(self) -> str:
        """Копирует ответ через кнопку copy; фолбэк — текст последнего сообщения."""
        try:
            from selenium.webdriver.common.by import By
        except Exception:
            By = None

        self._reveal_response_footer()
        text = self._copy_message_via_button()
        node = self._last_assistant_node()

        if text and "{" in text and not self._braces_balanced(text):
            # копия JSON оборвана (длинный code-блок) — пробуем innerText узла:
            # fences теряются, но текст полный; парсер моста (extract_json_from_text)
            # берёт JSON от первой `{` и переживает номера строк.
            try:
                inner = self.driver.execute_script(
                    "return arguments[0].innerText || '';", node) or "" if node is not None else ""
            except Exception:
                inner = ""
            inner = self.normalize_answer_text(inner)
            if inner and (self._braces_balanced(inner) or len(inner) > len(text)):
                if self.logger:
                    self.logger.log(
                        f"✅ копия оборвана — взят innerText узла (длина {len(inner)})")
                return inner
            # innerText не лучше — возвращаем копию как есть (мост честно
            # зафиксирует _error, сырец — в .raw.md)
            return text
        if text:
            return text

        # Фолбэк: innerText последнего сообщения ассистента (без markdown,
        # но надёжно — для JSON-ответов моста достаточно)
        if node is not None:
            try:
                text = self.driver.execute_script(
                    "return arguments[0].innerText || '';", node) or ""
            except Exception:
                text = ""
            if text:
                if self.logger:
                    self.logger.log(
                        f"✅ ответ извлечён из сообщения (длина {len(text)})"
                    )
                return self.normalize_answer_text(text)
        return ""

    def extract_all_answers(self) -> list:
        """Копирует ВСЕ ответы ассистента через футерную кнопку «Копировать».

        Используется ТОЛЬКО кнопка с классом *action-control-container-copy*
        (она копирует весь ответ в Markdown). Кнопки копирования code-блоков
        (aria-label='Копировать' без этого класса) игнорируются — иначе
        получается обрезанный мусор.

        Возвращает список dict: {'index': int, 'text': str, 'error': str|None}.
        При неудаче копирования (кнопка не найдена / буфер пустой/короткий)
        делается аудит: в лог пишутся найденные кандидаты (классы/aria), а
        фолбэком служит innerText узла (помечается в error). Сырой текст
        ответа НЕ парсится как Markdown-мусор.
        """
        try:
            from agent.clipboard import ClipboardManager
            from selenium.webdriver.common.action_chains import ActionChains
            from selenium.webdriver.common.by import By
        except Exception:
            ClipboardManager = None
            ActionChains = None
            By = None

        results = []
        if By is None or ClipboardManager is None:
            return results

        messages = []
        for sel in self.selectors["assistant_message"]:
            try:
                messages = self.driver.find_elements(By.CSS_SELECTOR, sel)
            except Exception:
                continue
            if messages:
                break

        for i, message in enumerate(messages, start=1):
            entry = {"index": i, "text": "", "error": None}
            try:
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", message
                )
                time.sleep(0.3)
                if ActionChains is not None:
                    try:
                        ActionChains(self.driver).move_to_element(message).perform()
                    except Exception:
                        pass
                    time.sleep(0.4)
                # снять скрытие футера внутри узла
                try:
                    self.driver.execute_script(
                        "const el = arguments[0];"
                        "el.querySelectorAll('div.response-message-footer')"
                        ".forEach(f => f.classList.remove('response-message-footer-none'));",
                        message,
                    )
                except Exception:
                    pass
                time.sleep(0.3)

                # поиск футерной кнопки копирования (приоритет — специфичный класс)
                copied = ""
                btn = None
                for sel in self.selectors["copy_answer_button"]:
                    try:
                        els = message.find_elements(By.CSS_SELECTOR, sel)
                    except Exception:
                        continue
                    for el in els:
                        try:
                            if el.is_displayed():
                                btn = el
                                break
                        except Exception:
                            continue
                    if btn is not None:
                        break

                if btn is not None:
                    # очистить буфер, чтобы не прочитать старое
                    try:
                        ClipboardManager.set_text("")
                    except Exception:
                        pass
                    time.sleep(0.2)
                    try:
                        self.driver.execute_script("arguments[0].click();", btn)
                    except Exception as e:
                        if self.logger:
                            self.logger.log(f"⚠️ клик по copy не удался: {e}", "WARNING")
                    # поллинг буфера до стабилизации
                    best = ""
                    stable = 0
                    prev = None
                    for _ in range(25):
                        time.sleep(0.4)
                        try:
                            cur = ClipboardManager.get_text() or ""
                        except Exception:
                            cur = ""
                        if len(cur) > len(best):
                            best = cur
                        if cur and cur == prev and len(cur) >= 50:
                            stable += 1
                            if stable >= 2:
                                break
                        else:
                            stable = 0
                        prev = cur
                    copied = best
                else:
                    # аудит: что реально есть в узле
                    try:
                        cand = message.find_elements(By.CSS_SELECTOR, "button[aria-label='Копировать']")
                        classes = sorted({(c.get_attribute("class") or "")[:60] for c in cand})
                    except Exception:
                        classes = []
                    if self.logger:
                        self.logger.log(
                            f"⚠️ аудит: футерная кнопка copy не найдена в ответе {i}. "
                            f"Кандидатов aria='Копировать': {len(classes)}. "
                            f"Классы: {classes}. Возможно, Qwen сменил виджеты — "
                            f"обновите селекторы copy_answer_button.",
                            "WARNING",
                        )

                if copied and len(copied) >= 50:
                    entry["text"] = self.normalize_answer_text(copied)
                else:
                    # фолбэк: innerText узла (без markdown-разметки)
                    try:
                        inner = self.driver.execute_script(
                            "return arguments[0].innerText || '';", message
                        ) or ""
                    except Exception:
                        inner = ""
                    entry["text"] = self.normalize_answer_text(inner)
                    entry["error"] = (
                        "copy button not found/clicked or clipboard too short, "
                        "fallback innerText"
                    )
                if self.logger:
                    self.logger.log(
                        f"✅ Ответ {i}: {len(entry['text'])} симв."
                        + (f" ({entry['error']})" if entry["error"] else "")
                    )
            except Exception as e:
                entry["error"] = str(e)
                if self.logger:
                    self.logger.log(f"❌ Ответ {i}: {e}", "ERROR")
            results.append(entry)
            time.sleep(0.5)

        return results

    def save_all_answers(self, answers: list, output_file: str,
                         chat_id: str = "") -> str:
        """Сохраняет все ответы в один markdown. Возвращает путь."""
        from datetime import datetime

        parent = os.path.dirname(os.path.abspath(output_file))
        if parent:
            os.makedirs(parent, exist_ok=True)

        with open(output_file, "w", encoding="utf-8", newline="\n") as f:
            f.write("# Ответы Qwen (chat.qwen.ai)\n\n")
            f.write(f"**Чат:** {chat_id}\n\n")
            f.write(f"**Дата:** {datetime.now().isoformat(timespec='seconds')}\n\n")
            for a in answers:
                f.write("---\n\n")
                f.write(f"## Ответ {a['index']}\n\n")
                if a.get("error"):
                    f.write(f"_{a['error']}_\n\n")
                f.write((a.get("text") or "").strip() + "\n\n")
            f.write("---\n")
        if self.logger:
            self.logger.log(f"💾 Все ответы сохранены: {output_file} ({len(answers)} шт.)")
        return output_file

    def save_answer(self, answer: str, output_file: str) -> str:
        """Сохраняет ответ в markdown (шапка: дата + имя файла). Возвращает путь."""
        from datetime import datetime

        parent = os.path.dirname(os.path.abspath(output_file))
        if parent:
            os.makedirs(parent, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            f.write("# Ответ Qwen\n\n")
            f.write(f"**Дата:** {datetime.now().isoformat(timespec='seconds')}\n")
            f.write(f"**Источник:** {self._last_file_name or os.path.basename(output_file)}\n\n")
            f.write("---\n\n")
            f.write(answer)
            f.write("\n")
        if self.logger:
            self.logger.log(f"💾 Ответ сохранён: {output_file}")
        return output_file

    # === Оркестрация ===

    def run_task(self, file_path: str, prompt: str,
                 output_file: str = "qwen_answer.md",
                 timeout_file: float = 30, timeout_thinking: float = 120,
                 timeout_answer: float = 600) -> dict:
        """Полный поток: файл → промпт → ответ → сохранение."""
        stages = {"file_received": 0.0, "thinking_started": 0.0, "answer_ready": 0.0}
        error = ""
        answer = ""
        try:
            self.connect()
            self.open_chat()

            t0 = time.time()
            if not self.send_task_file(file_path):
                error = "file drop failed"
            else:
                snap = self.wait_file_received(
                    timeout_file, os.path.basename(file_path)
                )
                elapsed = time.time() - t0
                stages["file_received"] = elapsed
                if self.monitor:
                    self.monitor.log_stage("file_received", snap, elapsed)

            if not error:
                t0 = time.time()
                if not self.send_prompt(prompt):
                    error = "prompt send failed"
                else:
                    snap = self.wait_thinking_started(timeout_thinking)
                    elapsed = time.time() - t0
                    stages["thinking_started"] = elapsed
                    if self.monitor:
                        self.monitor.log_stage("thinking_started", snap, elapsed)

            if not error:
                t0 = time.time()
                snap = self.wait_answer_ready(timeout_answer)
                elapsed = time.time() - t0
                stages["answer_ready"] = elapsed
                if self.monitor:
                    self.monitor.log_stage("answer_ready", snap, elapsed)

                answer = self.extract_answer()
                if not answer:
                    error = "answer extraction failed"
                else:
                    output_file = self.save_answer(answer, output_file)
        except Exception as e:
            error = str(e)
            if self.logger:
                self.logger.log(f"❌ QwenClient error: {e}", "ERROR")
        finally:
            self.close()

        return {
            "ok": not error,
            "stages": stages,
            "answer": answer,
            "output_file": output_file,
            "error": error,
        }
