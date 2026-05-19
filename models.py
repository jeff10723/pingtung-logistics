from sqlalchemy import Column, Integer, String, Date, DateTime, Float, ForeignKey, Text
from sqlalchemy.sql import func
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    department = Column(String(50), nullable=False)
    role = Column(String(20), default="department")
    created_at = Column(DateTime, server_default=func.now())


class LogisticsOrder(Base):
    __tablename__ = "logistics_orders"

    id = Column(Integer, primary_key=True, index=True)

    department = Column(String(50), nullable=False)
    handler_name = Column(String(50), nullable=False)
    delivery_date = Column(Date, nullable=False)

    route_type = Column(String(20), nullable=False)
    delivery_location = Column(String(50), nullable=False)

    item_name = Column(String(100), nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String(20), nullable=False)

    status = Column(String(20), default="草稿")

    driver_checked_by = Column(String(50), nullable=True)
    driver_checked_at = Column(DateTime, nullable=True)

    signed_by = Column(String(50), nullable=True)
    signed_at = Column(DateTime, nullable=True)

    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)
    username = Column(String(50), nullable=True)
    department = Column(String(50), nullable=True)
    action = Column(String(50), nullable=False)
    description = Column(Text, nullable=False)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now())