import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
import os
from dotenv import load_dotenv
from database import Session, User, Order, Bid
from passenger import OrderCreation, create_order_start, process_pickup, process_destination, \
    process_time, process_passengers, process_luggage, process_comment, confirm_order, view_my_orders
from driver import DriverRegistration, BidCreation, driver_menu, start_driver_registration, process_phone, \
    process_car_model, process_car_number, confirm_registration, view_active_orders, start_make_bid, \
    process_bid_price, process_bid_comment, confirm_bid

# Загрузка переменных окружения
load_dotenv()

# Конфигурация логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
API_TOKEN = os.getenv('TELEGRAM_TOKEN')
bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Создание или обновление пользователя в базе данных
async def create_or_update_user(telegram_id, username=None, first_name=None, last_name=None):
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                last_name=last_name
            )
            session.add(user)
        else:
            # Обновляем информацию о пользователе
            user.username = username
            user.first_name = first_name
            user.last_name = last_name
        
        session.commit()
        return user
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()

# Команда /start
# Главное меню
def main_keyboard():
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Пассажир", callback_data="role_passenger"), 
             types.InlineKeyboardButton(text="Водитель", callback_data="role_driver")]
        ]
    )

@dp.message(Command('start'))
async def start(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    await state.clear()
    
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == message.from_user.id).first()
        if not user:
            new_user = User(telegram_id=message.from_user.id, username=message.from_user.username)
            session.add(new_user)
            session.commit()
    finally:
        session.close()

    welcome_text = """Добро пожаловать в бот для заказа поездок!

Вы можете быть как пассажиром, так и водителем.

Используйте /help для получения списка команд.

Выберите режим:"""
    
    await message.answer(welcome_text, reply_markup=main_keyboard())

# Обработчики выбора роли
@dp.callback_query(lambda c: c.data == 'role_passenger')
async def process_callback_role_passenger(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    await passenger_start(callback_query.message, state)

@dp.callback_query(lambda c: c.data == 'role_driver')
async def process_callback_role_driver(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        # Если пользователь уже зарегистрирован как водитель, показываем меню
        if user and user.is_registered_driver:
            await driver_menu(callback_query.message)
        # Иначе начинаем регистрацию
        else:
            await start_driver_registration(callback_query.message, state)
    finally:
        session.close()


# Обработчик для кнопки "Посмотреть активные заказы"
@dp.callback_query(lambda c: c.data == 'view_active_orders')
async def process_view_active_orders(callback_query: types.CallbackQuery):
    await callback_query.answer()
    await view_active_orders(callback_query)

# Обработчик для кнопки "Сделать ставку"
# Обработчик должен срабатывать только на 'bid_' + цифры, а не на 'bid_confirm' и т.д.
@dp.callback_query(lambda c: c.data.startswith('bid_') and c.data.split('_')[1].isdigit())
async def process_make_bid_callback(callback_query: types.CallbackQuery, state: FSMContext):
    order_id = int(callback_query.data.split('_')[1])
    await state.update_data(order_id=order_id)
    await start_make_bid(callback_query, state)


# Команда /passenger
@dp.message(Command('passenger'))
async def passenger_start(message: types.Message, state: FSMContext):
    await create_order_start(message, state)

# Обработка состояний создания заказа
@dp.message(StateFilter(OrderCreation.waiting_for_pickup))
async def order_pickup_handler(message: types.Message, state: FSMContext):
    await process_pickup(message, state)

@dp.message(StateFilter(OrderCreation.waiting_for_destination))
async def order_destination_handler(message: types.Message, state: FSMContext):
    await process_destination(message, state)

@dp.message(StateFilter(OrderCreation.waiting_for_time))
async def order_time_handler(message: types.Message, state: FSMContext):
    await process_time(message, state)

@dp.message(StateFilter(OrderCreation.waiting_for_passengers))
async def order_passengers_handler(message: types.Message, state: FSMContext):
    await process_passengers(message, state)

@dp.callback_query(StateFilter(OrderCreation.waiting_for_luggage))
async def order_luggage_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await process_luggage(callback_query, state)

@dp.message(StateFilter(OrderCreation.waiting_for_comment))
async def order_comment_handler(message: types.Message, state: FSMContext):
    await process_comment(message, state)

@dp.callback_query(StateFilter(OrderCreation.confirming_order))
async def order_confirm_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await confirm_order(callback_query, state)

# Команда /driver
@dp.message(Command('driver'))
async def driver_start(message: types.Message, state: FSMContext):
    await start_driver_registration(message, state)

# Обработка состояний регистрации водителя
@dp.message(StateFilter(DriverRegistration.waiting_for_phone))
async def driver_phone_handler(message: types.Message, state: FSMContext):
    await process_phone(message, state)

@dp.message(StateFilter(DriverRegistration.waiting_for_car_model))
async def driver_car_model_handler(message: types.Message, state: FSMContext):
    await process_car_model(message, state)

@dp.message(StateFilter(DriverRegistration.waiting_for_car_number))
async def driver_car_number_handler(message: types.Message, state: FSMContext):
    await process_car_number(message, state)

@dp.callback_query(StateFilter(DriverRegistration.confirming_registration))
async def driver_confirm_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await confirm_registration(callback_query, state)

# Команда /my_orders
@dp.message(Command('my_orders'))
async def my_orders(message: types.Message):
    await view_my_orders(message)

# Команда /bids
@dp.message(Command('bids'))
async def bids(message: types.Message):
    await view_active_orders(message)

# Обработка callback-запросов для ставок
@dp.callback_query(lambda c: c.data.startswith('make_bid:'))
async def make_bid_callback_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await start_make_bid(callback_query, state)

@dp.callback_query(lambda c: c.data.startswith('change_bid:'))
async def change_bid_callback_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await start_make_bid(callback_query, state)

# Обработка состояний создания ставки
@dp.message(StateFilter(BidCreation.waiting_for_price))
async def bid_price_handler(message: types.Message, state: FSMContext):
    await process_bid_price(message, state)

@dp.message(StateFilter(BidCreation.waiting_for_comment))
async def bid_comment_handler(message: types.Message, state: FSMContext):
    await process_bid_comment(message, state)

@dp.callback_query(BidCreation.confirming_bid, lambda c: c.data in ["bid_confirm", "bid_cancel"])
async def bid_confirm_handler(callback_query: types.CallbackQuery, state: FSMContext):
    # Передаем глобальный объект bot в функцию confirm_bid
    await confirm_bid(callback_query, state, bot=bot)

# Команда /help
@dp.message(Command('help'))
async def send_help(message: types.Message):
    help_text = """
Доступные команды:
/passenger - Заказать такси
/driver - Зарегистрироваться как водитель
/admin - Административные функции
/help - Показать эту справку
/start - Начать работу с ботом
"""
    await message.answer(help_text)

# Обработка всех остальных сообщений
@dp.message()
async def echo_message(message: types.Message, state: FSMContext):
    await message.answer("Неизвестная команда. Используйте /start или /help для получения списка команд.")

if __name__ == '__main__':
    import asyncio
    asyncio.run(dp.start_polling(bot))
