from aiogram import types
from database import Session, User, Order, Bid, Payment
from datetime import datetime, timedelta
from sqlalchemy import func

# Функция для просмотра статистики (для администратора)
async def view_statistics(message: types.Message):
    session = Session()
    try:
        # Общее количество пользователей
        total_users = session.query(User).count()
        
        # Количество зарегистрированных водителей
        registered_drivers = session.query(User).filter(User.is_registered_driver == True).count()
        
        # Общее количество заказов
        total_orders = session.query(Order).count()
        
        # Количество активных заказов
        active_orders = session.query(Order).filter(Order.status == 'active').count()
        
        # Количество завершенных заказов
        completed_orders = session.query(Order).filter(Order.status == 'completed').count()
        
        # Общая сумма комиссий
        total_commission = session.query(Payment).filter(Payment.status == 'completed').with_entities(
            func.sum(Payment.commission)
        ).scalar() or 0.0
        
        # Сумма комиссий за последние 30 дней
        thirty_days_ago = datetime.now() - timedelta(days=30)
        recent_commission = session.query(Payment).filter(
            Payment.status == 'completed',
            Payment.created_at >= thirty_days_ago
        ).with_entities(func.sum(Payment.commission)).scalar() or 0.0
        
        response = f"""
Статистика системы:

Пользователи: {total_users}
Зарегистрированные водители: {registered_drivers}

Заказы:
- Всего: {total_orders}
- Активные: {active_orders}
- Завершенные: {completed_orders}

Финансы:
- Общая комиссия: {total_commission:.2f} руб.
- Комиссия за 30 дней: {recent_commission:.2f} руб.
"""
        
        await message.answer(response)
    except Exception as e:
        await message.answer(f"Ошибка при получении статистики: {str(e)}")
    finally:
        session.close()

# Функция для просмотра активных заказов с их ставками (для администратора)
async def view_active_orders_with_bids(message: types.Message):
    session = Session()
    try:
        # Получение активных заказов
        orders = session.query(Order).filter(Order.status == 'active').order_by(Order.created_at.desc()).all()
        
        if not orders:
            await message.answer("Нет активных заказов.")
            return
        
        for order in orders:
            response = f"Заказ #{order.id}\n"
            response += f"Отправление: {order.pickup_location}\n"
            response += f"Назначение: {order.destination}\n"
            response += f"Время: {order.pickup_time.strftime('%Y-%m-%d %H:%M')}\n\n"
            
            # Получение ставок по заказу
            bids = session.query(Bid).filter(Bid.order_id == order.id).order_by(Bid.price.asc()).all()
            
            if bids:
                response += "Ставки:\n"
                for bid in bids:
                    driver = session.query(User).filter(User.id == bid.driver_id).first()
                    response += f"- {bid.price} руб. от {driver.first_name or driver.username or driver.telegram_id}\n"
            else:
                response += "Нет ставок\n"
            
            await message.answer(response)
    except Exception as e:
        await message.answer(f"Ошибка при получении заказов: {str(e)}")
    finally:
        session.close()

# Функция для завершения заказа и обработки комиссии (для администратора)
async def complete_order(message: types.Message, order_id: int):
    session = Session()
    try:
        # Получение заказа
        order = session.query(Order).filter(Order.id == order_id).first()
        if not order:
            await message.answer("Заказ не найден.")
            return
        
        if order.status != 'active':
            await message.answer("Заказ уже завершен или отменен.")
            return
        
        # Получение ставок по заказу
        bids = session.query(Bid).filter(Bid.order_id == order_id).all()
        if not bids:
            await message.answer("По данному заказу нет ставок.")
            return
        
        # Нахождение ставки с минимальной ценой (победитель аукциона)
        winning_bid = min(bids, key=lambda bid: bid.price)
        
        # Обновление статуса заказа
        order.status = 'completed'
        
        # Обновление статуса победившей ставки
        winning_bid.status = 'accepted'
        
        # Отклонение остальных ставок
        for bid in bids:
            if bid.id != winning_bid.id:
                bid.status = 'rejected'
        
        # Создание записи о платеже
        # Комиссия составляет 10% от стоимости поездки
        commission = winning_bid.price * 0.1
        
        payment = Payment(
            order_id=order_id,
            amount=winning_bid.price,
            commission=commission,
            status='completed'
        )
        
        session.add(payment)
        session.commit()
        
        # Уведомление водителя-победителя
        driver = session.query(User).filter(User.id == winning_bid.driver_id).first()
        if driver:
            try:
                # Здесь должен быть код для отправки сообщения водителю
                # await bot.send_message(driver.telegram_id, f"Поздравляем! Вы выиграли аукцион по заказу #{order_id} за {winning_bid.price} руб.")
                pass
            except:
                pass  # Игнорируем ошибки отправки сообщения
        
        # Уведомление пассажира
        customer = session.query(User).filter(User.id == order.user_id).first()
        if customer:
            try:
                # Здесь должен быть код для отправки сообщения пассажиру
                # await bot.send_message(customer.telegram_id, f"Аукцион по вашему заказу #{order_id} завершен. Водитель свяжется с вами.")
                pass
            except:
                pass  # Игнорируем ошибки отправки сообщения
        
        await message.answer(f"Заказ #{order_id} успешно завершен.\nПобедившая ставка: {winning_bid.price} руб.\nКомиссия сервиса: {commission:.2f} руб.")
    except Exception as e:
        session.rollback()
        await message.answer(f"Ошибка при завершении заказа: {str(e)}")
    finally:
        session.close()

# Функция для установки комиссии (для администратора)
async def set_commission_rate(message: types.Message, rate: float):
    # В текущей реализации комиссия фиксирована на уровне 10%
    # В будущем можно добавить настройку в базе данных
    await message.answer("Комиссия зафиксирована на уровне 10% от стоимости поездки.")

# Функция для просмотра платежей (для администратора)
async def view_payments(message: types.Message):
    session = Session()
    try:
        # Получение последних 20 платежей
        payments = session.query(Payment).order_by(Payment.created_at.desc()).limit(20).all()
        
        if not payments:
            await message.answer("Платежи не найдены.")
            return
        
        response = "Последние платежи:\n\n"
        for payment in payments:
            order = session.query(Order).filter(Order.id == payment.order_id).first()
            response += f"Платеж #{payment.id}\n"
            response += f"Заказ: #{payment.order_id}\n"
            response += f"Сумма: {payment.amount} руб.\n"
            response += f"Комиссия: {payment.commission:.2f} руб.\n"
            response += f"Статус: {payment.status}\n"
            response += f"Дата: {payment.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
        
        await message.answer(response)
    except Exception as e:
        await message.answer(f"Ошибка при получении платежей: {str(e)}")
    finally:
        session.close()
