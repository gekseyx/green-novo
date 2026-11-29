"""Логика ответов бота. Владелец: команда 4."""

from .backend_client import BackendClient

HELP_TEXT = (
    "Я ИИ-ассистент Green Novo 🌱\n"
    "Чтобы привязать аккаунт платформы: откройте профиль в веб-приложении, "
    "получите код привязки и отправьте его мне (6 цифр).\n"
    "Затем просто спросите про уход за растениями."
)

LINKED_TEXT = "Аккаунт привязан ✅ Теперь вы можете задавать вопросы по уходу за растениями."

# Соответствие «пользователь Max -> пользователь платформы».
# TODO(команда 4): персистентное хранилище (sqlite/redis), а не память процесса.
user_links: dict[str, str] = {}


async def handle_update(update: dict, backend: BackendClient) -> str | None:
    """
    Возвращает текст ответа на webhook-событие Max.

    TODO(команда 4): сверить схему webhook с актуальным Bot API Max
    (поля сообщения/отправителя) и добавить проверку подписи.
    """
    message = update.get("message") or {}
    text = ((message.get("text") or {}).get("text") or update.get("text") or "").strip()
    sender_id = str(
        (message.get("sender") or {}).get("user_id")
        or update.get("sender_id")
        or ""
    )
    if not text or not sender_id:
        return None

    # 6-значный код привязки
    if text.isdigit() and len(text) == 6:
        user = await backend.exchange_link_code(text)
        if user:
            user_links[sender_id] = user["user_id"]
            return LINKED_TEXT
        return "Код не найден или истёк. Сгенерируйте новый в профиле платформы."

    if sender_id not in user_links:
        return HELP_TEXT

    # TODO(команда 4): интеграция с LLM + контекст из API платформы
    # (паспорт растения, условия содержания, история полива).
    return f"Принял: «{text}». Консультации появятся на этапе интеграции с LLM."
