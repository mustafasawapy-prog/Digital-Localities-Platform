import hashlib
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, Text
from sqlalchemy.orm import declarative_base, sessionmaker

SQLALCHEMY_DATABASE_URL = "sqlite:///./localities.db"

engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)
    role_title = Column(String, nullable=False)
    governorate = Column(String, default="الكل")
    district = Column(String, default="الكل")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    tracking_code = Column(String, unique=True, index=True, nullable=False)
    citizen_name = Column(String, nullable=False)
    national_id = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    email = Column(String, index=True, nullable=False)
    governorate = Column(String, nullable=False)
    district = Column(String, nullable=False)
    category = Column(String, nullable=False)
    citizen_severity = Column(String, nullable=False)
    description = Column(Text, default="")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    image_path = Column(String, nullable=False)

    duplicate_count = Column(Integer, default=1)
    ai_priority_score = Column(Float, default=10.0)
    ai_priority_label = Column(String, default="أولوية عادية")

    status = Column(String, default="مفتوح (بانتظار الاستجابة)")
    status_reason = Column(Text, default="")

    # حقول قياس رضا المواطن بعد الحل
    citizen_rating = Column(Integer, nullable=True)
    citizen_feedback = Column(Text, default="")
    rated_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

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
                    full_name="مدير النظام المركزي",
                    username="admin",
                    password_hash=hash_password("admin123"),
                    role="admin",
                    role_title="مدير النظام (وزارة التنمية المحلية)",
                    governorate="الكل",
                    district="الكل"
                ),
                User(
                    full_name="م. طارق عبد العزيز",
                    username="mokattam_head",
                    password_hash=hash_password("123456"),
                    role="district_exec",
                    role_title="رئيس حي / موظف تنفيذي",
                    governorate="القاهرة",
                    district="حي المقطم"
                ),
                User(
                    full_name="أ. سارة محمود",
                    username="mokattam_council",
                    password_hash=hash_password("123456"),
                    role="local_council",
                    role_title="عضو مجلس محلي منتخب (رقابة شعبية)",
                    governorate="القاهرة",
                    district="حي المقطم"
                ),
                User(
                    full_name="السيد محافظ القاهرة",
                    username="cairo_gov",
                    password_hash=hash_password("123456"),
                    role="governor",
                    role_title="السيد المحافظ (إشراف المحافظة)",
                    governorate="القاهرة",
                    district="الكل"
                ),
                User(
                    full_name="معالي وزير التنمية المحلية",
                    username="minister",
                    password_hash=hash_password("123456"),
                    role="ministry",
                    role_title="قيادة بوزارة التنمية المحلية (إشراف قومي)",
                    governorate="الكل",
                    district="الكل"
                ),
                User(
                    full_name="مفتش هيئة الرقابة الإدارية",
                    username="aca_inspector",
                    password_hash=hash_password("123456"),
                    role="aca",
                    role_title="عضو هيئة الرقابة الإدارية (رقابة إدارية)",
                    governorate="الكل",
                    district="الكل"
                )
            ]
            db.add_all(default_users)
            db.commit()
    finally:
        db.close()
