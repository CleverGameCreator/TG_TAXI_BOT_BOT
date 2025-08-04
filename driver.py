from aiogram import types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import Session, User, Order, Bid
from datetime import datetime, timedelta

class DriverRegistration(StatesGroup):
    waiting_for_phone = State()
    waiting_for_car_model = State()
    waiting_for_car_number = State()
    confirming_registration = State()

class BidCreation(StatesGroup):
    waiting_for_price = State()
    waiting_for_comment = State()
    confirming_bid = State()

# Начало регистрации водителя
async def start_driver_registration(message: types.Message, state: FSMContext):
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == message.from_user.id).first()
        if not user:
            await message.answer("Ошибка: пользователь не найден. Пожалуйста, начните сначала с команды /start.")
            return
        
        if user.is_registered_driver:
            await message.answer("Вы уже зарегистрированы как водитель!")
            return
        
        await state.set_state(DriverRegistration.waiting_for_phone)
        await message.answer("Введите ваш номер телефона для связи:")
    finally:
        session.close()

# Обработка номера телефона
async def process_phone(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.text)
    await state.set_state(DriverRegistration.waiting_for_car_model)
    await message.answer("Введите модель вашего автомобиля:")

# Обработка модели автомобиля
async def process_car_model(message: types.Message, state: FSMContext):
    await state.update_data(car_model=message.text)
    await state.set_state(DriverRegistration.waiting_for_car_number)
    await message.answer("Введите номер вашего автомобиля:")

# Обработка номера автомобиля
async def process_car_number(message: types.Message, state: FSMContext):
    await state.update_data(car_number=message.text)
    data = await state.get_data()
        
    # Подтверждение регистрации
    confirmation_text = f"""
Проверьте введенные данные:

Телефон: {data.get('phone')}
Автомобиль: {data.get('car_model')}
Номер: {data.get('car_number')}

Подтвердить регистрацию?
"""
    
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Подтвердить", callback_data="driver_reg_confirm"),
             types.InlineKeyboardButton(text="Отменить", callback_data="driver_reg_cancel")]
        ]
    )
    await message.answer(confirmation_text, reply_markup=keyboard)
    await state.set_state(DriverRegistration.confirming_registration)

# Подтверждение регистрации водителя
async def confirm_registration(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.data == "driver_reg_confirm":
        session = Session()
        try:
            data = await state.get_data()
            # Обновляем данные пользователя
            user = session.query(User).filter(User.telegram_id == callback.from_user.id).first()
            user.phone = data.get('phone')
            user.car_model = data.get('car_model')
            user.car_number = data.get('car_number')
            user.is_driver = True
            user.is_registered_driver = True
            session.commit()
            
            await callback.message.edit_text("Регистрация успешно завершена!", reply_markup=None)

        except Exception as e:
            session.rollback()
            await callback.message.edit_text(f"Ошибка при регистрации: {str(e)}", reply_markup=None)
        finally:
            session.close()
    elif callback.data == "driver_reg_cancel":
        await callback.message.edit_text("Регистрация отменена. Вы можете начать заново с команды /driver.", reply_markup=None)
    
    await state.clear()

# Просмотр активных заказов
async def driver_menu(message: types.Message):
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Посмотреть активные заказы", callback_data="view_active_orders")],
            # TODO: Добавить кнопку "Мои ставки"
            # [types.InlineKeyboardButton(text="Мои ставки", callback_data="view_my_bids")]
        ]
    )
    await message.answer("Меню водителя:", reply_markup=keyboard)

# Просмотр активных заказов
async def view_active_orders(callback: types.CallbackQuery):
    session = Session()
    try:
        # Проверка регистрации водителя
        user = session.query(User).filter(User.telegram_id == callback.from_user.id).first()
        if not user or not user.is_registered_driver:
            await callback.message.answer("Вы не зарегистрированы как водитель. Пожалуйста, пройдите регистрацию через главное меню.")
            return

        await callback.message.answer("Активные заказы:")
        # Получение активных заказов (созданных за последние 24 часа и со статусом 'active')
        twenty_four_hours_ago = datetime.now() - timedelta(hours=24)
        orders = session.query(Order).filter(
            Order.status == 'active',
            Order.created_at >= twenty_four_hours_ago
        ).order_by(Order.created_at.desc()).limit(10).all()
        
        if not orders:
            await callback.message.answer("Нет активных заказов.")
            return
        
        for order in orders:
            order_info = f"""
Заказ #{order.id}
Откуда: {order.pickup_location}
Куда: {order.destination}
Время: {order.pickup_time.strftime('%Y-%m-%d %H:%M')}
Пассажиры: {order.passengers}
Багаж: {'Да' if order.luggage else 'Нет'}
Комментарий: {order.comment or 'Нет'}
"""
            keyboard = types.InlineKeyboardMarkup(
                inline_keyboard=[[types.InlineKeyboardButton(text="Сделать ставку", callback_data=f"bid_{order.id}")]]
            )
            await callback.message.answer(order_info, reply_markup=keyboard)

    except Exception as e:
        await callback.message.answer(f"Ошибка при получении заказов: {str(e)}")
    finally:
        session.close()

# Начало создания ставки
async def start_make_bid(callback_query: types.CallbackQuery, state: FSMContext):
    await state.set_state(BidCreation.waiting_for_price)
    await callback_query.message.answer("Введите вашу цену за поездку (в рублях):")
    await callback_query.answer()

# Обработка цены
async def process_bid_price(message: types.Message, state: FSMContext):
    try:
        price = float(message.text)
        if price <= 0:
            raise ValueError()
    except ValueError:
        await message.answer("Пожалуйста, введите корректную цену (положительное число):")
        return
    
    await state.update_data(price=price)
    await state.set_state(BidCreation.waiting_for_comment)
    await message.answer("Добавьте комментарий к вашей ставке (или напишите 'нет'):")

# Обработка комментария к ставке
async def process_bid_comment(message: types.Message, state: FSMContext):
    comment = message.text if message.text.lower() != 'нет' else None
    await state.update_data(comment=comment)
    data = await state.get_data()
        
    # Подтверждение ставки
    confirmation_text = f"""
Проверьте вашу ставку:

Цена: {data.get('price')} руб.
Комментарий: {data.get('comment') or 'Нет'}

Подтвердить ставку?
"""
    
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Подтвердить ставку", callback_data="bid_confirm"),
             types.InlineKeyboardButton(text="Отменить", callback_data="bid_cancel")]
        ]
    )
    await message.answer(confirmation_text, reply_markup=keyboard)
    await state.set_state(BidCreation.confirming_bid)

# Подтверждение ставки
async def confirm_bid(callback: types.CallbackQuery, state: FSMContext, bot: Bot):
    await callback.answer()
    if callback.data == "bid_confirm":
        session = Session()
        try:
            data = await state.get_data()
            # Создание ставки
            new_bid = Bid(
                order_id=data.get('order_id'),
                driver_id=callback.from_user.id,
                price=data.get('price'),
                comment=data.get('comment')
            )
            session.add(new_bid)
            session.commit()
            
            await callback.message.edit_text("Ваша ставка успешно сделана!", reply_markup=None)

            # Отправляем уведомление пассажиру
            try:
                order = session.query(Order).filter(Order.id == data.get('order_id')).first()
                if order and order.user:
                    passenger_telegram_id = order.user.telegram_id
                    notification_text = f"На ваш заказ #{order.id} (Откуда: {order.pickup_location}, Куда: {order.destination}) поступила новая ставка: {new_bid.price} руб."
                    # TODO: Добавить кнопку для просмотра всех ставок
                    # keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
                    #     [types.InlineKeyboardButton(text="Посмотреть ставки", callback_data=f"view_bids_{order.id}")]
                    # ])
                    await bot.send_message(passenger_telegram_id, notification_text)
            except Exception as e:
                # В случае ошибки просто логируем, чтобы не прерывать основной процесс
                print(f"Ошибка при отправке уведомления пассажиру: {e}")

            


        except Exception as e:
            session.rollback()
            await callback.message.edit_text(f"Ошибка при создании ставки: {str(e)}", reply_markup=None)
        finally:
            session.close()
    elif callback.data == "bid_cancel":
        await callback.message.edit_text("Создание ставки отменено.", reply_markup=None)
    
    await state.clear()
