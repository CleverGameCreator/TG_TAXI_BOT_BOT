from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False)
    username = Column(String)
    first_name = Column(String)
    last_name = Column(String)
    is_driver = Column(Boolean, default=False)
    is_registered_driver = Column(Boolean, default=False)
    phone = Column(String)
    car_model = Column(String)
    car_number = Column(String)
    rating = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    orders = relationship("Order", back_populates="user")
    bids = relationship("Bid", back_populates="driver")

class Order(Base):
    __tablename__ = 'orders'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    pickup_location = Column(String, nullable=False)
    destination = Column(String, nullable=False)
    pickup_time = Column(DateTime, nullable=False)
    passengers = Column(Integer, default=1)
    luggage = Column(Boolean, default=False)
    comment = Column(String)
    status = Column(String, default='active')  # active, completed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    user = relationship("User", back_populates="orders")
    bids = relationship("Bid", back_populates="order")

class Bid(Base):
    __tablename__ = 'bids'
    
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey('orders.id'), nullable=False)
    driver_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    price = Column(Float, nullable=False)
    comment = Column(String)
    status = Column(String, default='pending')  # pending, accepted, rejected
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    order = relationship("Order", back_populates="bids")
    driver = relationship("User", back_populates="bids")

class Payment(Base):
    __tablename__ = 'payments'
    
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey('orders.id'), nullable=False)
    amount = Column(Float, nullable=False)
    commission = Column(Float, nullable=False)  # Комиссия сервиса
    status = Column(String, default='pending')  # pending, completed, failed
    transaction_id = Column(String)  # ID транзакции от платежной системы
    created_at = Column(DateTime, default=datetime.utcnow)

# Создание движка и сессии
engine = create_engine('sqlite:///taxi_bot.db')
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)
