import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import sessionmaker, declarative_base

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./localities.db")

# تصحيح الصيغة إذا كانت تبدأ بـ postgres:// بدل postgresql://
if SQLALCHEMY_DATABASE_URL.startswith("postgres://"):
    SQLALCHEMY_DATABASE_URL = SQLALCHEMY_DATABASE_URL.replace("postgres://", "postgresql://", 1)

if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        pool_pre_ping=True
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, nullable=False)  # admin, ministry, governor, district_exec, local_council, aca
    role_title = Column(String, nullable=False)
    governorate = Column(String, default="")
    district = Column(String, default="")


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    tracking_code = Column(String, unique=True, index=True, nullable=False)
    citizen_name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    email = Column(String, nullable=False)
    governorate = Column(String, nullable=False)
    district = Column(String, nullable=False)
    category = Column(String, nullable=False)
    description = Column(Text, default="")
    image_path = Column(String, default="")
    latitude = Column(Float, default=30.0444)
    longitude = Column(Float, default=31.2357)
    ai_priority_label = Column(String, default="أولوية عادية")
    status = Column(String, default="جديد - قيد المراجعة")
    status_reason = Column(Text, default="")
    citizen_rating = Column(Integer, nullable=True)
    citizen_feedback = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    tracking_code = Column(String, index=True, nullable=False)
    action_by = Column(String, nullable=False)
    action_description = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            default_users = [
                User(
                    username="admin",
                    password="admin123",
                    full_name="مدير النظام",
                    role="admin",
                    role_title="أدمن وزارة التنمية المحلية",
                    governorate="الكل",
                    district="الكل"
                ),
                User(
                    username="minister",
                    password="123456",
                    full_name="وزير التنمية المحلية",
                    role="ministry",
                    role_title="الوزير - إشراف قومي",
                    governorate="الكل",
                    district="الكل"
                ),
                User(
                    username="aca_inspector",
                    password="123456",
                    full_name="هيئة الرقابة الإدارية",
                    role="aca",
                    role_title="رقابة ومتابعة قومية",
                    governorate="الكل",
                    district="الكل"
                ),
                User(
                    username="cairo_gov",
                    password="123456",
                    full_name="محافظ القاهرة",
                    role="governor",
                    role_title="محافظ القاهرة",
                    governorate="القاهرة",
                    district="الكل"
                ),
                User(
                    username="mokattam_head",
                    password="123456",
                    full_name="رئيس حي المقطم",
                    role="district_exec",
                    role_title="رئيس الحي (تنفيذي)",
                    governorate="القاهرة",
                    district="المقطم"
                ),
                User(
                    username="mokattam_council",
                    password="123456",
                    full_name="عضو مجلس محلي المقطم",
                    role="local_council",
                    role_title="مجلس محلي (رقابي)",
                    governorate="القاهرة",
                    district="المقطم"
                ),
            ]
            db.add_all(default_users)
            db.commit()
    finally:
        db.close()