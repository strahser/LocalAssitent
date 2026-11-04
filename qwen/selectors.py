"""
selectors.py — CSS-селекторы для chat.qwen.ai.

Каждое значение — список селекторов в порядке приоритета:
HtmlChangeMonitor.marker / QwenClient используют первый совпавший.
"""
QWEN_SELECTORS = {
    # === Поле ввода ===
    "input_textarea": [
        "textarea.message-input-textarea",
        "textarea",
        "div[contenteditable='true']",
        "[contenteditable='true']",
    ],

    # === Новый чат (обнуление контекста) ===
    # Qwen Studio (09.2026, факт из DOM):
    # div[role='button'][aria-label='Новый чат'].sidebar-entry-fixed-list-content
    # с иконкой #qwpcicon-newDialogue
    "new_chat": [
        "div[role='button'][aria-label='Новый чат']",
        "[aria-label='Новый чат']",
        "[aria-label='New chat' i]",
    ],

    # === Кнопка отправки ===
    # Qwen Studio (09.2026): кнопки отправки НЕТ в DOM пока поле пустое —
    # появляется после ввода текста внутри .message-input-right-button-send.
    "send_button": [
        ".chat-prompt-send-button button",
        "button.send-button",
        ".message-input-right-button-send [role='button']",
        ".message-input-right-button-send button",
        "button[type='submit']",
        "div[role='button'][aria-label*='send' i]",
        "button[aria-label*='Send' i]",
        "button[aria-label*='Отправ' i]",
        "div[role='button'][aria-label*='Отправ' i]",
        "[data-testid*='send' i]",
    ],

    # === Кнопка копирования ответа ===
    # Наблюдаемый DOM (2026-08-06): кнопка div[role='button'][aria-label='Копировать']
    # в .response-message-footer, который СКРЫТ классом 'response-message-footer-none'
    # до наведения мыши на сообщение. См. README «Известные проблемы Qwen UI».
    "copy_answer_button": [
        # Qwen Studio (11.2026): футерная кнопка «Копировать» имеет класс
        # *action-control-container-copy* (aria-label='Копировать', но таких же
        # aria-label у кнопок копирования code-блоков — их НЕ брать).
        "button[class*='action-control-container-copy']",
        "button[class*='action-control-container'][class*='copy']",
        # запасные варианты (старый UI)
        "div[role='button'][aria-label='Копировать']",
        "div[role='button'][aria-label='Copy']",
        "button.copy-response-button",
        "button[aria-label*='copy' i]",
        "[data-testid*='copy' i]",
        "div[role='button'][aria-label*='copy' i]",
        "button[class*='copy' i]",
    ],

    # === Футер сообщения (панель действий: копировать/голосовать и т.п.) ===
    "response_footer": [
        "div.response-message-footer",
        "div[class*='message-footer']",
    ],

    # === Индикатор «думает» / загрузка ===
    "thinking_indicator": [
        "[class*='thinking' i]",
        "[class*='spinner' i]",
        "[class*='loading' i]",
        "div[class*='reasoning' i]",
    ],

    # === Чип прикреплённого файла ===
    "file_chip": [
        "[class*='file' i][class*='chip' i]",
        "[class*='attachment' i]",
        "[class*='file-preview' i]",
        "[class*='upload' i]",
    ],

    # === Контейнер чата ===
    "chat_container": [
        "main",
        "[class*='chat' i]",
        "div[class*='conversation' i]",
    ],

    # === Сообщение пользователя ===
    "user_message": [
        "[class*='user' i][class*='message' i]",
        "[data-role='user']",
        "div[class*='user']",
    ],

    # === Сообщение ассистента ===
    # Qwen Studio (09.2026, факт из DOM): div.qwen-chat-message-assistant
    #   > div.chat-response-message#chat-response-message-<uuid>
    #   > div.chat-response-message-right > div.chat-response-message-render-flow
    "assistant_message": [
        "div.qwen-chat-message-assistant",
        "div.qwen-chat-message.qwen-chat-message-assistant",
        "[class*='assistant' i][class*='message' i]",
        "[data-role='assistant']",
        "article",
    ],
}
