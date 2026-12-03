#!/usr/bin/env python3
"""Очистка, обезличивание и нормализация датасета Telegram."""

import re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = ROOT_DIR / "data" / "processed_raw.csv"
OUTPUT_FILE = ROOT_DIR / "data" / "processed.csv"

REQUIRED_COLUMNS = [
    "message_id",
    "timestamp",
    "sender",
    "sender_id",
    "text",
    "is_reply",
    "reply_to_id",
    "chat_id",
]

OUTPUT_COLUMNS = [
    "message_id",
    "timestamp",
    "sender",
    "sender_id",
    "text",
    "text_norm",
    "is_reply",
    "reply_to_id",
    "chat_id",
]

EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
URL_RE = re.compile(
    r"(?:(?:https?://|www\.)[^\s<>\"']+|(?:t\.me|telegram\.me|tg://)[^\s<>\"']*)",
    re.IGNORECASE,
)
DOMAIN_RE = re.compile(
    r"(?<![\w@])(?:[A-Za-zА-Яа-яЁё0-9-]+\.)+"
    r"(?:ru|com|org|net|io|me|рф|edu|gov|info|dev|ai|co|uk|de|fr|app|site|online)"
    r"(?:/[^\s<>\"']*)?",
    re.IGNORECASE,
)
MENTION_RE = re.compile(r"(?<![\w@])@[A-Za-z0-9_]{3,32}")
PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+?7|8)[\s\-\(\)]*\d{3}[\s\-\(\)]*\d{3}"
    r"[\s\-]*\d{2}[\s\-]*\d{2}(?!\w)"
)
IPV4_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")

EMOJI_RE = re.compile(
    "["
    "\U0001f1e6-\U0001f1ff"
    "\U0001f300-\U0001f5ff"
    "\U0001f600-\U0001f64f"
    "\U0001f680-\U0001f6ff"
    "\U0001f700-\U0001f77f"
    "\U0001f780-\U0001f7ff"
    "\U0001f800-\U0001f8ff"
    "\U0001f900-\U0001f9ff"
    "\U0001fa00-\U0001faff"
    "\U00002600-\U000027bf"
    "\U00002b00-\U00002bff"
    "\U0001f3fb-\U0001f3ff"
    "\ufe0f\u200d"
    "]+"
)
PLACEHOLDER_RE = re.compile(r"<(email|url|mention|phone|ip|name|emoji)>", re.IGNORECASE)

PII_PATTERNS = {
    "email": EMAIL_RE,
    "url": URL_RE,
    "domain": DOMAIN_RE,
    "mention": MENTION_RE,
    "phone": PHONE_RE,
    "ip": IPV4_RE,
}

STOP_NAME_WORDS = {
    "user",
    "unknown",
    "admin",
    "bot",
    "chat",
    "тест",
    "мир",
    "день",
    "канал",
    "группа",
}


def to_text(value: object) -> str:
    """Приводит значение ячейки к строке, сохраняя пустые значения пустыми."""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "".join(to_text(item) for item in value)
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


def build_sender_map(sender_ids: list[str]) -> dict[str, str]:
    """Стабильно сопоставляет sender_id -> User_N (чаще пишет — меньше номер)."""
    counts = Counter(sender_ids)
    ordered = sorted(counts, key=lambda sender_id: (-counts[sender_id], sender_id))
    return {sender_id: f"User_{index}" for index, sender_id in enumerate(ordered, 1)}


def build_chat_map(chat_ids: list[str]) -> dict[str, str]:
    """Сопоставляет chat_id -> Chat_N."""
    ordered = sorted(set(chat_ids))
    return {chat_id: f"Chat_{index}" for index, chat_id in enumerate(ordered, 1)}


def name_variants(name: str) -> set[str]:
    """Возвращает варианты имени для маскировки в тексте."""
    cleaned = re.sub(r"\s+", " ", EMOJI_RE.sub(" ", name)).strip()
    variants = {cleaned} if len(cleaned) >= 3 else set()
    variants.update(
        part
        for part in re.findall(r"[A-Za-zА-Яа-яЁё]{4,}", cleaned)
        if part.casefold() not in STOP_NAME_WORDS
    )
    return variants


def build_name_pattern(senders: list[str]) -> re.Pattern[str] | None:
    """Собирает одно регулярное выражение из всех известных имён отправителей."""
    variants = {
        variant
        for sender in senders
        for variant in name_variants(to_text(sender))
    }
    if not variants:
        return None
    alternatives = "|".join(
        rf"(?<!\w){re.escape(variant)}(?!\w)"
        for variant in sorted(variants, key=len, reverse=True)
    )
    return re.compile(alternatives, re.IGNORECASE)


def mask_url(match: re.Match[str]) -> str:
    """Маскирует URL, сохраняя знак препинания после ссылки."""
    value = match.group(0)
    trailing = value[len(value.rstrip(".,;:!?)]}")):]
    return "<URL>" + trailing


def mask_pii(text: str) -> tuple[str, Counter[str]]:
    """Маскирует контакты и ссылки, возвращая текст и счётчики замен."""
    stats: Counter[str] = Counter()
    replacements = [
        (EMAIL_RE, "<EMAIL>", "email"),
        (URL_RE, mask_url, "url"),
        (DOMAIN_RE, mask_url, "url"),
        (MENTION_RE, "<MENTION>", "mention"),
        (PHONE_RE, "<PHONE>", "phone"),
        (IPV4_RE, "<IP>", "ip"),
    ]
    for pattern, replacement, key in replacements:
        text, count = pattern.subn(replacement, text)
        stats[key] += count
    return text, stats


def normalize_text(text: str) -> str:
    """Нормализует текст для NLP: регистр, пробелы, токены эмодзи."""
    text = EMOJI_RE.sub(" <emoji> ", text.lower())
    text = re.sub(r"\s+", " ", text).strip()
    return PLACEHOLDER_RE.sub(lambda match: f"<{match.group(1).upper()}>", text)


def find_residual_pii(
    frame: pd.DataFrame, name_pattern: re.Pattern[str] | None
) -> dict[str, int]:
    """Ищет PII-паттерны в уже очищенном тексте."""
    texts = frame["text"].map(to_text)
    checks = {
        name: sum(1 for text in texts if pattern.search(text))
        for name, pattern in PII_PATTERNS.items()
    }
    if name_pattern is not None:
        checks["name"] = sum(1 for text in texts if name_pattern.search(text))
    return {name: count for name, count in checks.items() if count}


def print_summary(
    frame: pd.DataFrame,
    stats: Counter[str],
    residual: dict[str, int],
    warnings: list[str],
) -> None:
    """Выводит отчёт о работе скрипта."""
    print("=" * 64)
    print("Очистка и обезличивание завершены")
    print(f"Вход:  {INPUT_FILE}")
    print(f"Выход: {OUTPUT_FILE}")
    print(f"Строк: {len(frame)}")
    print(f"Отправителей: {frame['sender_id'].nunique()}")
    print(f"Чатов: {frame['chat_id'].nunique()}")
    print("Замаскировано:")
    for key in ("email", "url", "mention", "phone", "ip", "name"):
        print(f"  {key}: {stats.get(key, 0)}")

    if residual:
        print("ВНИМАНИЕ: после очистки найдены потенциальные PII:")
        for key, count in residual.items():
            print(f"  {key}: {count}")
    else:
        print("Проверка PII: подозрительных совпадений не найдено.")

    if warnings:
        print("Предупреждения:")
        for warning in warnings:
            print(f"  - {warning}")

    print("=" * 64)


def main() -> None:
    if not INPUT_FILE.exists():
        print(f"Ошибка: файл не найден: {INPUT_FILE}")
        return

    try:
        frame = pd.read_csv(INPUT_FILE, encoding="utf-8-sig")
    except Exception as error:
        print(f"Ошибка чтения {INPUT_FILE}: {error}")
        return

    if frame.empty:
        print(f"Ошибка: файл пуст: {INPUT_FILE}")
        return

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in frame]
    if missing_columns:
        print(
            "Ошибка: во входном файле нет обязательных колонок: "
            + ", ".join(missing_columns)
        )
        return

    sender_names = [to_text(value) for value in frame["sender"]]
    sender_ids = [to_text(value) or "Unknown" for value in frame["sender_id"]]
    chat_ids = [to_text(value) or "Unknown" for value in frame["chat_id"]]

    name_pattern = build_name_pattern(sender_names)
    sender_map = build_sender_map(sender_ids)
    chat_map = build_chat_map(chat_ids)

    frame["sender_id"] = pd.Series(
        [sender_map[sender_id] for sender_id in sender_ids],
        index=frame.index,
        dtype="string",
    )
    frame["sender"] = frame["sender_id"]
    frame["chat_id"] = pd.Series(
        [chat_map[chat_id] for chat_id in chat_ids],
        index=frame.index,
        dtype="string",
    )

    stats: Counter[str] = Counter()
    masked_texts: list[str] = []
    normalized_texts: list[str] = []

    for value in frame["text"]:
        text, pii_stats = mask_pii(to_text(value))
        stats.update(pii_stats)

        if name_pattern is not None:
            text, name_count = name_pattern.subn("<NAME>", text)
            stats["name"] += name_count

        masked_texts.append(text)
        normalized_texts.append(normalize_text(text))

    frame["text"] = pd.Series(masked_texts, index=frame.index, dtype="string")
    frame["text_norm"] = pd.Series(normalized_texts, index=frame.index, dtype="string")

    residual = find_residual_pii(frame, name_pattern)
    warnings: list[str] = []
    if stats.get("name", 0) == 0:
        warnings.append("имена в тексте не найдены; проверь маскировку вручную")

    frame = frame.loc[:, OUTPUT_COLUMNS]
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

    print_summary(frame, stats, residual, warnings)


if __name__ == "__main__":
    main()