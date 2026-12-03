# Анализ переписки в мессенджерах (Telegram)

Курсовая работа: воспроизводимый пайплайн загрузки, очистки и обезличивания
экспорта переписки Telegram Desktop.

## Структура проекта

```
project/
├── data/
│   ├── raw/                  # исходный result.json (не коммитится)
│   ├── processed_raw.csv     # промежуточная таблица после load_data.py (не коммитится)
│   └── processed.csv         # обезличенный датасет для анализа и публикации
├── src/
│   ├── load_data.py          # JSON -> таблица
│   └── clean_data.py         # очистка, обезличивание, нормализация
├── notebooks/                # ноутбуки с аналитикой
├── report/                   # пояснительная записка
├── requirements.txt
└── README.md
```

## Требования

- Python 3.10+ (проект проверен на Python 3.14)
- `pandas`, `numpy` — см. `requirements.txt`

## Установка

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Данные

Данные выгружаются самостоятельно из Telegram Desktop:

1. Открыть нужный чат.
2. Меню чата → **Export chat history**.
3. Выбрать формат **JSON (Machine-readable JSON)**.
4. Снять галочки с медиафайлов.
5. Положить полученный `result.json` в `data/raw/result.json`.

Исходный `result.json` содержит персональные данные и **не должен попадать
в репозиторий**. Каталог `data/raw/` исключён через `.gitignore`.

## Запуск пайплайна

```bash
python src/load_data.py
python src/clean_data.py
```

Что происходит:

1. `load_data.py` читает `data/raw/result.json`, приводит сообщения к таблице
   с колонками `message_id`, `timestamp`, `sender`, `sender_id`, `text`,
   `is_reply`, `reply_to_id`, `chat_id`, корректно разворачивает `text`-массивы,
   удаляет служебные сообщения и пустые тексты и сохраняет
   `data/processed_raw.csv`.
2. `clean_data.py` читает `data/processed_raw.csv`, заменяет отправителей
   на `User_N`, чаты на `Chat_N`, маскирует имена, email, телефоны, ссылки и
   `@-упоминания`, нормализует текст в `text_norm` и сохраняет итоговый
   обезличенный датасет `data/processed.csv`.

`data/processed_raw.csv` считается промежуточным и в репозиторий не коммитится.
`data/processed.csv` — итоговый обезличенный датасет, который можно публиковать.

## Обезличивание

- `sender` и `sender_id` заменяются на `User_1`, `User_2`, …;
- `chat_id` заменяется на `Chat_1`, `Chat_2`, …;
- в тексте маскируются имена (`<NAME>`), email (`<EMAIL>`), ссылки (`<URL>`),
  упоминания (`<MENTION>`), телефоны (`<PHONE>`) и IP-адреса (`<IP>`);
- `clean_data.py` в конце проверяет итоговый текст на остатки PII и выводит
  предупреждение, если что-то найдено.

## Результат

`data/processed.csv` — таблица с колонками:

`message_id`, `timestamp`, `sender`, `sender_id`, `text`, `text_norm`,
`is_reply`, `reply_to_id`, `chat_id`.