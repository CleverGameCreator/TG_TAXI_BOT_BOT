from aiogram import types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import Session, User, Order
from datetime import datetime, timedelta

class OrderCreation(StatesGroup):
    waiting_for_pickup = State()
    waiting_for_destination = State()
    waiting_for_time = State()
    waiting_for_passengers = State()
    waiting_for_luggage = State()
    waiting_for_comment = State()
    confirming_order = State()

async def create_order_start(message: types.Message, state: FSMContext):
    await state.set_state(OrderCreation.waiting_for_pickup)
    await message.answer("Введите адрес места pickup (отправления):")

async def process_pickup(message: types.Message, state: FSMContext):
    await state.update_data(pickup=message.text)
    await state.set_state(OrderCreation.waiting_for_destination)
    await message.answer("Введите адрес места назначения:")

async def process_destination(message: types.Message, state: FSMContext):
    await state.update_data(destination=message.text)
    await state.set_state(OrderCreation.waiting_for_time)
    await message.answer("Введите время pickup (в формате ГГГГ-ММ-ДД ЧЧ:ММ или 'сейчас' для ближайшего времени):")

async def process_time(message: types.Message, state: FSMContext):
    time_text = message.text
    if time_text.lower() == 'сейчас':
        pickup_time = datetime.now() + timedelta(minutes=10)  # Ближайшее время через 10 минут
    else:
        try:
            pickup_time = datetime.strptime(time_text, '%Y-%m-%d %H:%M')
        except ValueError:
            await message.answer("Неверный формат времени. Пожалуйста, используйте формат ГГГГ-ММ-ДД ЧЧ:ММ или 'сейчас':")
            return
    
    await state.update_data(pickup_time=pickup_time)
    await state.set_state(OrderCreation.waiting_for_passengers)
    await message.answer("Сколько пассажиров будет?")

async def process_passengers(message: types.Message, state: FSMContext):
    try:
        passengers = int(message.text)
        if passengers <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Пожалуйста, введите корректное количество пассажиров (положительное число):")
        return
        
    await state.update_data(passengers=passengers)
    await state.set_state(OrderCreation.waiting_for_luggage)
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Да", callback_data="luggage_yes"),
             types.InlineKeyboardButton(text="Нет", callback_data="luggage_no")]
        ]
    )
    await message.answer("Есть ли багаж?", reply_markup=keyboard)

async def process_luggage(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    luggage = callback.data == "luggage_yes"
    
    await state.update_data(luggage=luggage)
    await state.set_state(OrderCreation.waiting_for_comment)
    await callback.message.answer("Добавьте комментарий к заказу (или напишите 'нет'):")

async def process_comment(message: types.Message, state: FSMContext):
    comment = message.text if message.text.lower() != 'нет' else None
    await state.update_data(comment=comment)
    data = await state.get_data()
    
    confirmation_text = f"""Проверьте ваш заказ:

Отправление: {data.get('pickup')}
Назначение: {data.get('destination')}
Время: {data.get('pickup_time').strftime('%Y-%m-%d %H:%M') if data.get('pickup_time') else 'Не указано'}
Пассажиры: {data.get('passengers')}
Багаж: {'Да' if data.get('luggage') else 'Нет'}
Комментарий: {data.get('comment') or 'Нет'}

Подтвердить заказ?"""
    
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Да", callback_data="order_confirm"), 
             types.InlineKeyboardButton(text="Нет", callback_data="order_cancel")]
        ]
    )
    await message.answer(confirmation_text, reply_markup=keyboard)
    await state.set_state(OrderCreation.confirming_order)

async def confirm_order(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer() # Подтверждаем получение callback

    if callback.data == "order_confirm":
        session = Session()
        try:
            data = await state.get_data()
            # Получаем или создаем пользователя в БД
            user = session.query(User).filter(User.telegram_id == callback.from_user.id).first()
            if not user:
                user = User(telegram_id=callback.from_user.id, username=callback.from_user.username)
                session.add(user)
                session.flush() # Получаем user.id перед коммитом

            new_order = Order(
                user_id=user.id,
                pickup_location=data.get('pickup'),
                destination=data.get('destination'),
                pickup_time=data.get('pickup_time'),
                passengers=data.get('passengers'),
                luggage=data.get('luggage'),
                comment=data.get('comment')
            )
            session.add(new_order)
            session.commit()
            
            await callback.message.edit_text("Ваш заказ принят! Водители скоро откликнутся.", reply_markup=None)
            
            # Здесь должна быть логика уведомления водителей

        except Exception as e:
            session.rollback()
            await callback.message.edit_text(f"Ошибка при создании заказа: {str(e)}", reply_markup=None)
        finally:
            session.close()

    elif callback.data == "order_cancel":
        await callback.message.edit_text("Создание заказа отменено.", reply_markup=None)
    
    await state.clear()

# Функция для просмотра активных заказов пользователя
async def view_my_orders(message: types.Message):
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == message.from_user.id).first()
        if not user:
            await message.answer("Ошибка: пользователь не найден.")
            return
        
        orders = session.query(Order).filter(Order.user_id == user.id).order_by(Order.created_at.desc()).limit(10).all()
        
        if not orders:
            await message.answer("У вас пока нет заказов.")
            return
        
        response = "Ваши последние заказы:\n\n"
        for order in orders:
            response += f"Заказ #{order.id}\n"
            response += f"Отправление: {order.pickup_location}\n"
            response += f"Назначение: {order.destination}\n"
            response += f"Время: {order.pickup_time.strftime('%Y-%m-%d %H:%M')}\n"
            response += f"Статус: {order.status}\n"
            response += "\n"
        
        await message.answer(response)
    except Exception as e:
        await message.answer(f"Ошибка при получении заказов: {str(e)}")
    finally:
        session.close()
