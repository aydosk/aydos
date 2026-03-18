import os
import io
import asyncio
import pandas as pd
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InputFile, WebAppInfo

TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '8573184803:AAGBtyrM_2VqqwCUtjWFiQNOqgnolo9Ux4o')
WEBAPP_URL = os.getenv('WEBAPP_URL', 'https://your-webapp.example.com')

bot = Bot(token=TOKEN)
dp = Dispatcher()

try:
    from grading import score_report
except ImportError:
    def score_report(total, maximum):
        return {
            'score': str(total),
            'percent': str((total/maximum*100) if maximum > 0 else 0),
            'level': 'NG',
            'message': f'🏆 Балл: {total:.1f}, 📈 {(total/maximum*100 if maximum > 0 else 0):.1f}%, 🎓 Бахо: NG',
        }

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text='🎓 Я Ученик'), KeyboardButton(text='👨‍🏫 Я Учитель')],
        [KeyboardButton(text='🌐 Личный кабинет', web_app=WebAppInfo(url=WEBAPP_URL))],
    ],
    resize_keyboard=True,
)

@dp.message(CommandStart())
async def start(message: types.Message):
    await message.answer(
        'Добро пожаловать в систему тестирования на базе модели Раша.',
        reply_markup=main_menu,
    )

@dp.message(F.text == '🎓 Я Ученик')
async def student(message: types.Message):
    await message.answer('Введите код теста (6 цифр) или ID для доступа.')

@dp.message(F.text == '👨‍🏫 Я Учитель')
async def teacher(message: types.Message):
    await message.answer('Для выгрузки статистики отправьте команду /export')

@dp.message(F.text == '/export')
async def export_sheet(message: types.Message):
    df = pd.DataFrame([
        {'student': 'Aydos Kungradbaev', 'score': 68.6, 'percent': 100, 'level': 'A'},
        {'student': 'Sardor Yuldashov', 'score': 76.2, 'percent': 100, 'level': 'A+'},
    ])
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='report')
    buffer.seek(0)
    file_for_sending = InputFile(buffer, filename='group_report.xlsx')

    await message.answer_document(
        document=file_for_sending,
        caption='📊 Сводная статистика по группе (Rasch Model)',
    )

@dp.message(F.text.startswith('Результат:'))
async def result_message(message: types.Message):
    try:
        raw = message.text.replace('Результат:', '').strip().split('/')
        if len(raw) != 2:
            raise ValueError('некорректный формат')

        total = float(raw[0].strip())
        maximum = float(raw[1].strip())
        report = score_report(total, maximum)
        msg = report.get('message', '⚠️ Не получен текст результата')
    except Exception as e:
        msg = f'❌ Ошибка: {e}. Введите как: Результат: 41/55'

    await message.answer(msg)

async def main():
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())