import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ===================== НАСТРОЙКИ =====================

BOT_TOKEN = "8025581170:AAHDJ4ATJ3g14NmroW8NCPEo-D01PXOXMQA"  # <<< CHANGE ME: вставь токен бота от @BotFather

ADMIN_ID = 421835243  # <<< CHANGE ME: вставь ЧИСЛОВОЙ Telegram ID администратора (без кавычек)

# Текст про режим работы (можно менять)
WORKING_HOURS = "каждый день с 10:00 до 20:00"

# Локальная «БД» для сохранения телефона пользователя
DATA_FILE = Path("data.json")

# Адреса
VET_ADDRESSES = ["ул. Юркина, 8А", "ул. Российская, 55А"]
GROOMING_ADDRESS = "ул. Елшанская, 55А"
HOTEL_ADDRESS = "ул. Новая стройка, 56Б, кв. 2"

# Справочники
SERVICES = {
    "vet": "Ветклиника",
    "groom": "Груминг",
    "hotel": "Зоогостиница",
}

PETS = {
    "dog": "Собака",
    "cat": "Кошка",
    "other": "Другое",
}

# ===================== ХРАНИЛИЩЕ ДАННЫХ =====================

def load_db():
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def save_db(db: dict):
    DATA_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")

# db структура:
# {
#   "123456789": {"phone": "+7999..."}
# }
db = load_db()

# Сессии незавершённых заявок:
# user_sessions[user_id] = {
#   "service": "vet/groom/hotel",
#   "pet_type": "Собака/Кошка/Другое",
#   "pet_other": "хомяк" (если выбрано "Другое"),
#   "address": "строка",
#   "date": "dd.mm",
#   "phone": "строка"
# }
user_sessions: dict[int, dict] = {}

# ===================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =====================

def next_5_dates():
    today = datetime.now()
    return [(today + timedelta(days=i)).strftime("%d.%m") for i in range(5)]

def kbd_services():
    kb = InlineKeyboardBuilder()
    kb.button(text="1) Ветклиника", callback_data="service|vet")
    kb.button(text="2) Груминг", callback_data="service|groom")
    kb.button(text="3) Зоогостиница", callback_data="service|hotel")
    kb.adjust(1)
    return kb.as_markup()

def kbd_pets():
    kb = InlineKeyboardBuilder()
    kb.button(text="1) Собака", callback_data="pet|dog")
    kb.button(text="2) Кошка", callback_data="pet|cat")
    kb.button(text="3) Другое", callback_data="pet|other")
    kb.adjust(1)
    return kb.as_markup()

def kbd_addresses(service: str):
    kb = InlineKeyboardBuilder()
    if service == "vet":
        for addr in VET_ADDRESSES:
            kb.button(text=addr, callback_data=f"addr|{addr}")
    elif service == "groom":
        kb.button(text=GROOMING_ADDRESS, callback_data=f"addr|{GROOMING_ADDRESS}")
    elif service == "hotel":
        kb.button(text=HOTEL_ADDRESS, callback_data=f"addr|{HOTEL_ADDRESS}")
    kb.adjust(1)
    return kb.as_markup()

def kbd_dates():
    kb = InlineKeyboardBuilder()
    for d in next_5_dates():
        kb.button(text=d, callback_data=f"date|{d}")
    kb.adjust(3, 2)
    return kb.as_markup()

def kbd_confirm():
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Подтвердить", callback_data="confirm|yes")
    kb.button(text="✏️ Исправить", callback_data="confirm|edit")
    kb.adjust(2)
    return kb.as_markup()

def kbd_use_saved_phone(user_id: int):
    """Кнопка «Использовать сохранённый номер», если есть в БД."""
    user_key = str(user_id)
    kb = InlineKeyboardBuilder()
    added = False
    if user_key in db and db[user_key].get("phone"):
        phone = db[user_key]["phone"]
        kb.button(text=f"Использовать {phone}", callback_data="phone|use_saved")
        added = True
    if not added:
        return None
    kb.adjust(1)
    return kb.as_markup()

def format_summary(data: dict) -> str:
    pet_display = data["pet_type"] if data["pet_type"] != PETS["other"] else data.get("pet_other", "Другое")
    return (
        f"Услуга: {SERVICES[data['service']]}\n"
        f"Питомец: {pet_display}\n"
        f"Адрес: {data['address']}\n"
        f"Дата: {data['date']}\n"
        f"Телефон: {data['phone']}"
    )

# ===================== ИНИЦИАЛИЗАЦИЯ БОТА =====================

bot: Bot | None = None
dp = Dispatcher()

# ===================== ХЭНДЛЕРЫ =====================

@dp.message(CommandStart())
async def start(message: Message):
    user_sessions[message.from_user.id] = {}
    text = (
        'Добро пожаловать в бот Ветклиники "Дейли"!\n'
        f"Мы работаем {WORKING_HOURS}.\n\n"
        "Выберите услугу, которая вам нужна:"
    )
    await message.answer(text, reply_markup=kbd_services())

@dp.message(Command("restart"))
async def restart(message: Message):
    user_sessions[message.from_user.id] = {}
    await message.answer("Начнём сначала. Выберите услугу:", reply_markup=kbd_services())

# ====== Шаг 1: выбор услуги ======
@dp.callback_query(F.data.startswith("service|"))
async def choose_service(callback: CallbackQuery):
    service = callback.data.split("|", 1)[1]  # vet / groom / hotel
    user_sessions.setdefault(callback.from_user.id, {})
    user_sessions[callback.from_user.id]["service"] = service

    await callback.message.edit_text(
        "Какого любимца привезёте?",
        reply_markup=kbd_pets()
    )
    await callback.answer()

# ====== Шаг 2: тип питомца ======
@dp.callback_query(F.data.startswith("pet|"))
async def choose_pet(callback: CallbackQuery):
    pet_key = callback.data.split("|", 1)[1]  # dog / cat / other
    session = user_sessions.setdefault(callback.from_user.id, {})
    session["pet_type"] = PETS[pet_key]

    if pet_key == "other":
        await callback.message.edit_text("Введите вид животного (например, хомяк, кролик и т.п.):")
    else:
        await callback.message.edit_text(
            "Выберите адрес:",
            reply_markup=kbd_addresses(session["service"])
        )
    await callback.answer()

# ====== Шаг 3: адрес ======
@dp.callback_query(F.data.startswith("addr|"))
async def choose_address(callback: CallbackQuery):
    addr = callback.data.split("|", 1)[1]
    session = user_sessions.setdefault(callback.from_user.id, {})
    session["address"] = addr

    await callback.message.edit_text(
        "Выберите дату (ближайшие 5 дней):",
        reply_markup=kbd_dates()
    )
    await callback.answer()

# ====== Шаг 4: дата ======
@dp.callback_query(F.data.startswith("date|"))
async def choose_date(callback: CallbackQuery):
    date = callback.data.split("|", 1)[1]
    session = user_sessions.setdefault(callback.from_user.id, {})
    session["date"] = date

    # Если есть сохранённый телефон — предложим кнопкой
    extra_kb = kbd_use_saved_phone(callback.from_user.id)
    if extra_kb:
        await callback.message.edit_text(
            "Введите ваш номер телефона или выберите сохранённый:",
            reply_markup=extra_kb
        )
    else:
        await callback.message.edit_text("Введите ваш номер телефона:")
    await callback.answer()

# Принимаем текст: либо «другое» животное, либо телефон (после даты)
@dp.message(F.text)
async def on_text(message: Message):
    user_id = message.from_user.id
    session = user_sessions.get(user_id)

    # Ожидаем ввод «другого» животного
    if session and session.get("pet_type") == PETS["other"] and not session.get("pet_other"):
        session["pet_other"] = message.text.strip()
        await message.answer("Выберите адрес:", reply_markup=kbd_addresses(session["service"]))
        return

    # Ожидаем телефон после выбора даты
    if session and session.get("date") and not session.get("phone"):
        phone = message.text.strip()
        if not any(ch.isdigit() for ch in phone):
            await message.answer("Похоже, это не телефон. Введите номер (можно с +7):")
            return
        session["phone"] = phone

        # Сохраняем телефон для быстрого выбора в будущем
        key = str(user_id)
        db.setdefault(key, {})
        db[key]["phone"] = phone
        save_db(db)

        await message.answer(
            "Проверьте данные:\n\n" + format_summary(session),
            reply_markup=kbd_confirm()
        )
        return

    # Иное — можно подсказать перезапуск:
    # await message.answer("Нажмите /restart, чтобы начать заново.")

# ====== Шаг 5: подтверждение ======
@dp.callback_query(F.data.startswith("confirm|"))
async def on_confirm(callback: CallbackQuery):
    action = callback.data.split("|", 1)[1]  # yes / edit
    session = user_sessions.get(callback.from_user.id, {})

    if action == "edit":
        # Полный откат к началу
        user_sessions[callback.from_user.id] = {}
        await callback.message.edit_text(
            "Ок, давайте начнём заново. Выберите услугу:",
            reply_markup=kbd_services()
        )
        await callback.answer()
        return

    if action == "yes":
        # Формируем и отправляем админу по ID (надёжно)
        summary = "🆕 Новая заявка:\n\n" + format_summary(session)

        sent_to_admin = False
        try:
            await bot.send_message(ADMIN_ID, summary)
            sent_to_admin = True
        except Exception:
            pass

        if sent_to_admin:
            await callback.message.edit_text(
                'Спасибо, что обратились в Ветцентр "Дейли"! '
                "В ближайшее время оператор свяжется с вами."
            )
        else:
            await callback.message.edit_text(
                'Спасибо, что обратились в Ветцентр "Дейли"! '
                "Заявка принята.\n\n⚠️ Не удалось автоматически отправить админу по ID. "
                "Проверьте корректность ADMIN_ID и права бота."
            )

        # Очищаем сессию
        user_sessions[callback.from_user.id] = {}
        await callback.answer()

# Техкоманда для отладки
@dp.message(Command("whoami"))
async def whoami(message: Message):
    await message.answer(f"Ваш user_id: `{message.from_user.id}`", parse_mode="Markdown")

# ===================== ЗАПУСК =====================

async def main():
    global bot
    bot = Bot(BOT_TOKEN, parse_mode="HTML")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
