import json
import os
import random
import shutil
import smtplib
import string
from collections import Counter
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import requests
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import AuditLog, Report, SessionLocal, User, init_db

app = FastAPI(title="منصة المحليات الرقمية")

os.makedirs("static/uploads", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# إعدادات البريد الإلكتروني: الأولوية لـ HTTP API (مفتوح دائماً)، ثم SMTP كبديل
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip()
SENDER_EMAIL = os.getenv("SENDER_EMAIL", SMTP_EMAIL or "onboarding@resend.dev").strip()

# تهيئة قاعدة البيانات وإنشاء الحسابات الافتراضية
init_db()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(request: Request, db: Session) -> Optional[User]:
    username = request.cookies.get("session_user")
    if not username:
        return None
    return db.query(User).filter(User.username == username).first()


def generate_tracking_code() -> str:
    digits = "".join(random.choices(string.digits, k=6))
    return f"LOC-{datetime.now().year}-{digits}"


def analyze_priority(category: str, description: str) -> str:
    text = f"{category} {description}".lower()
    high_keywords = ["خطر", "انهيار", "حريق", "كهرباء", "ماس", "غرق", "انفجار", "صرف صحي", "تسريب", "حادث", "طارئ"]
    for kw in high_keywords:
        if kw in text:
            return "أولوية قصوى - تدخل فوري"
    return "أولوية عادية"


def send_email_notification(to_email: str, subject: str, html_body: str) -> bool:
    """إرسال الإشعارات عبر Brevo أو Resend (منفذ 443) لتجنب حجب SMTP، مع بقاء SMTP كاحتياطي"""
    if not to_email:
        return False

    # 1. المحاولة عبر Brevo HTTP API (الأفضل للمرسِل الشخصي على Gmail بعد توثيقه)
    if BREVO_API_KEY:
        try:
            resp = requests.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "accept": "application/json",
                    "api-key": BREVO_API_KEY,
                    "content-type": "application/json",
                },
                json={
                    "sender": {"name": "منصة المحليات الرقمية", "email": SENDER_EMAIL},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "htmlContent": html_body,
                },
                timeout=15,
            )
            if resp.status_code in (200, 201, 202):
                print(f"[Email Success - Brevo] Sent to: {to_email}")
                return True
            print(f"[Email Error - Brevo] Status {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[Email Error - Brevo] {type(e).__name__}: {e}")

    # 2. المحاولة عبر Resend HTTP API
    if RESEND_API_KEY:
        try:
            resp = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": f"منصة المحليات الرقمية <{SENDER_EMAIL}>",
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                },
                timeout=15,
            )
            if resp.status_code in (200, 201):
                print(f"[Email Success - Resend] Sent to: {to_email}")
                return True
            print(f"[Email Error - Resend] Status {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[Email Error - Resend] {type(e).__name__}: {e}")

    # 3. البديل الاحتياطي عبر SMTP
    if not SMTP_EMAIL or not SMTP_PASSWORD:
        print(f"[Email Simulation] Configure BREVO_API_KEY / RESEND_API_KEY or SMTP credentials. To: {to_email}")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"منصة المحليات الرقمية <{SMTP_EMAIL}>"
        msg["To"] = to_email
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=20) as server:
                server.login(SMTP_EMAIL, SMTP_PASSWORD)
                server.sendmail(SMTP_EMAIL, to_email, msg.as_string())
        else:
            with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(SMTP_EMAIL, SMTP_PASSWORD)
                server.sendmail(SMTP_EMAIL, to_email, msg.as_string())

        print(f"[Email Success - SMTP] Sent to: {to_email}")
        return True
    except Exception as e:
        print(f"[Email Error - SMTP] Failed to send to {to_email}: {type(e).__name__}: {e}")
        return False


def build_analytics_and_ai_insights(reports: list, user: User) -> dict:
    """حساب مؤشرات الأداء وتوليد توصيات الذكاء الاصطناعي حسب مستوى المسؤول"""
    total = len(reports)
    resolved = 0
    admin_closed = 0
    open_count = 0
    high_priority_open = 0
    categories = Counter()
    districts = Counter()
    ratings = []

    for r in reports:
        status_str = r.status or ""
        categories[r.category or "أخرى"] += 1
        districts[f"{r.governorate} - {r.district}"] += 1
        if r.citizen_rating:
            ratings.append(r.citizen_rating)

        if "تم الحل" in status_str:
            resolved += 1
        elif "متوقف" in status_str or "إداري" in status_str or "اعتماد مالي" in status_str or "دون حل" in status_str:
            admin_closed += 1
        else:
            open_count += 1
            if "قصوى" in (r.ai_priority_label or ""):
                high_priority_open += 1

    resolution_rate = round((resolved / total) * 100, 1) if total > 0 else 0
    avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0

    top_category, top_category_count = ("لا توجد بيانات", 0)
    if categories:
        top_category, top_category_count = categories.most_common(1)[0]

    top_district, top_district_count = ("لا توجد بيانات", 0)
    if districts:
        top_district, top_district_count = districts.most_common(1)[0]

    # توصيات الذكاء الاصطناعي لدعم اتخاذ القرار حسب الدور
    ai_recommendations = []
    if high_priority_open > 0:
        ai_recommendations.append(
            f"رصد الذكاء الاصطناعي {high_priority_open} بلاغاً مفتوحاً بدرجة (أولوية قصوى) تتطلب تحريك فرق الطوارئ فوراً لمنع تفاقم المخاطر بالشارع."
        )
    if top_category_count > 0:
        ai_recommendations.append(
            f"القطاع الأكثر ضغطاً في نطاقك هو ({top_category}) بعدد {top_category_count} بلاغ — يُوصى بتوجيه ميزانية الصيانة الوقائية والمعدات لهذا القطاع."
        )
    if admin_closed > 0:
        ai_recommendations.append(
            f"يوجد {admin_closed} بلاغاً متوقفاً أو مغلقاً لأسباب إدارية/مالية؛ يُوصى بالتنسيق بين الجهات المعنية لتذليل العقبات التمويلية والتنفيذية."
        )
    if user.role in ["ministry", "aca", "admin"] and top_district_count > 0:
        ai_recommendations.append(
            f"أعلى كثافة شكاوى على المستوى القومي مسجلة في ({top_district}) بعدد {top_district_count} بلاغ — يُوصى بالمتابعة الرقابية المباشرة ودعم الحي بموارد إضافية."
        )
    if not ai_recommendations:
        ai_recommendations.append(
            "الأداء مستقر حالياً؛ سيقوم الذكاء الاصطناعي بتحليل أنماط الشكاوى فور تسجيل بلاغات جديدة وتقديم توصيات استباقية."
        )

    return {
        "total": total,
        "open_count": open_count,
        "resolved": resolved,
        "admin_closed": admin_closed,
        "high_priority_open": high_priority_open,
        "resolution_rate": resolution_rate,
        "avg_rating": avg_rating,
        "top_category": top_category,
        "category_labels": list(categories.keys()),
        "category_values": list(categories.values()),
        "ai_recommendations": ai_recommendations,
    }


# ==================== بوابة المواطن ====================

@app.get("/", response_class=HTMLResponse)
def citizen_form(request: Request):
    return templates.TemplateResponse(request=request, name="citizen.html")


@app.post("/submit-report", response_class=HTMLResponse)
async def submit_report(
    request: Request,
    citizen_name: str = Form(...),
    phone: str = Form(...),
    email: str = Form(...),
    governorate: str = Form(...),
    district: str = Form(...),
    category: str = Form(...),
    description: str = Form(""),
    latitude: float = Form(30.0444),
    longitude: float = Form(31.2357),
    image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    tracking_code = generate_tracking_code()
    image_path = ""

    if image and image.filename:
        ext = os.path.splitext(image.filename)[1].lower()
        filename = f"{tracking_code}{ext}"
        file_location = os.path.join("static", "uploads", filename)
        with open(file_location, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
        image_path = f"/static/uploads/{filename}"

    priority = analyze_priority(category, description)

    new_report = Report(
        tracking_code=tracking_code,
        citizen_name=citizen_name,
        phone=phone,
        email=email,
        governorate=governorate,
        district=district,
        category=category,
        description=description,
        image_path=image_path,
        latitude=latitude,
        longitude=longitude,
        ai_priority_label=priority,
        status="جديد - قيد المراجعة"
    )
    db.add(new_report)
    db.add(AuditLog(
        tracking_code=tracking_code,
        action_by=f"المواطن: {citizen_name}",
        action_description=f"تسجيل بلاغ جديد ({category}) في {governorate} - {district}"
    ))
    db.commit()

    email_html = f"""
    <div dir="rtl" style="font-family: Tahoma, Arial, sans-serif; line-height: 1.7;">
        <h2 style="color: #0f172a;">تم استلام بلاغكم بنجاح</h2>
        <p>عزيزي المواطن <strong>{citizen_name}</strong>،</p>
        <p>تم تسجيل بلاغكم على <strong>منصة المحليات الرقمية</strong> بالبيانات التالية:</p>
        <ul>
            <li><strong>رقم التتبع:</strong> {tracking_code}</li>
            <li><strong>التصنيف:</strong> {category}</li>
            <li><strong>المحافظة / الحي:</strong> {governorate} - {district}</li>
            <li><strong>درجة الأولوية (AI):</strong> {priority}</li>
        </ul>
        <p>يمكنكم متابعة حالة البلاغ وتقييم الخدمة فور حلها عبر رقم التتبع.</p>
    </div>
    """
    send_email_notification(email, f"تم استلام بلاغكم رقم {tracking_code}", email_html)

    return templates.TemplateResponse(
        request=request,
        name="citizen.html",
        context={
            "success_code": tracking_code,
            "success_priority": priority
        }
    )


@app.get("/track", response_class=HTMLResponse)
def track_report(request: Request, code: str = "", db: Session = Depends(get_db)):
    report = None
    error = None
    if code:
        report = db.query(Report).filter(Report.tracking_code == code.strip()).first()
        if not report:
            error = "لم يتم العثور على بلاغ بهذا الرقم، يرجى التأكد والمحاولة مرة أخرى."
    return templates.TemplateResponse(
        request=request,
        name="citizen.html",
        context={"tracked_report": report, "track_error": error}
    )


@app.post("/rate-report/{report_id}")
def rate_report(
    report_id: int,
    rating: int = Form(...),
    feedback: str = Form(""),
    db: Session = Depends(get_db)
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if report:
        report.citizen_rating = rating
        report.citizen_feedback = feedback
        db.add(AuditLog(
            tracking_code=report.tracking_code,
            action_by=f"المواطن: {report.citizen_name}",
            action_description=f"تقييم الخدمة: {rating}/5 - {feedback}"
        ))
        db.commit()
        return RedirectResponse(url=f"/track?code={report.tracking_code}", status_code=303)
    return RedirectResponse(url="/", status_code=303)


# ==================== بوابة القيادات والرقابة ====================

@app.get("/gov-portal-2027", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == username.strip(), User.password == password.strip()).first()
    if not user:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "اسم المستخدم أو كلمة المرور غير صحيحة."}
        )
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(key="session_user", value=user.username, httponly=True)
    return response


@app.get("/logout")
def logout():
    response = RedirectResponse(url="/gov-portal-2027", status_code=303)
    response.delete_cookie("session_user")
    return response


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/gov-portal-2027", status_code=303)

    query = db.query(Report)
    if user.role in ["district_exec", "local_council"] and user.district and user.district != "الكل":
        query = query.filter(Report.district == user.district)
    elif user.role == "governor" and user.governorate and user.governorate != "الكل":
        query = query.filter(Report.governorate == user.governorate)

    reports = query.order_by(Report.created_at.desc()).all()
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(20).all()

    analytics = build_analytics_and_ai_insights(reports, user)

    # تجهيز بيانات الخريطة بصيغة JSON آمنة لضمان ظهور جميع الدبابيس بدون أخطاء
    map_points = []
    for rep in reports:
        try:
            lat = float(rep.latitude) if rep.latitude is not None else 30.0444
            lng = float(rep.longitude) if rep.longitude is not None else 31.2357
        except (TypeError, ValueError):
            lat, lng = 30.0444, 31.2357

        map_points.append({
            "code": rep.tracking_code,
            "category": rep.category,
            "district": f"{rep.governorate} - {rep.district}",
            "status": rep.status,
            "priority": rep.ai_priority_label or "أولوية عادية",
            "lat": lat,
            "lng": lng,
        })

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": user,
            "reports": reports,
            "logs": logs,
            "analytics": analytics,
            "reports_json": json.dumps(map_points, ensure_ascii=False),
            "analytics_json": json.dumps(analytics, ensure_ascii=False),
        }
    )


@app.post("/update-status/{report_id}")
def update_status(
    request: Request,
    report_id: int,
    new_status: str = Form(...),
    status_reason: str = Form(""),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user or user.role not in ["district_exec", "admin"]:
        return RedirectResponse(url="/dashboard", status_code=303)

    report = db.query(Report).filter(Report.id == report_id).first()
    if report:
        report.status = new_status
        report.status_reason = status_reason
        db.add(AuditLog(
            tracking_code=report.tracking_code,
            action_by=f"{user.full_name} ({user.role_title})",
            action_description=f"تحديث الحالة إلى: {new_status} | {status_reason}"
        ))
        db.commit()

        email_html = f"""
        <div dir="rtl" style="font-family: Tahoma, Arial, sans-serif; line-height: 1.7;">
            <h2 style="color: #0f172a;">تحديث جديد على بلاغكم رقم {report.tracking_code}</h2>
            <p>عزيزي المواطن <strong>{report.citizen_name}</strong>،</p>
            <p>تم تحديث حالة بلاغكم (<strong>{report.category}</strong>) إلى:</p>
            <p style="font-size: 16px; color: #0f766e;"><strong>{new_status}</strong></p>
            <p><strong>تفاصيل الرد / الإجراء:</strong> {status_reason or 'تم تسجيل التحديث لدى الجهة المختصة.'}</p>
            <p>بإمكانكم مراجعة البلاغ وتقييم مستوى الخدمة عبر رقم التتبع على المنصة.</p>
        </div>
        """
        send_email_notification(report.email, f"تحديث حالة البلاغ رقم {report.tracking_code}", email_html)

    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/delete-report/{report_id}")
def delete_report(request: Request, report_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    report = db.query(Report).filter(Report.id == report_id).first()
    if report:
        code = report.tracking_code
        if report.image_path:
            local_img = report.image_path.lstrip("/")
            if os.path.exists(local_img):
                try:
                    os.remove(local_img)
                except Exception as e:
                    print(f"[File Delete Warning] {e}")

        db.add(AuditLog(
            tracking_code=code,
            action_by=f"{user.full_name} ({user.role_title})",
            action_description=f"حذف البلاغ نهائيًا من النظام (محافظة {report.governorate} - {report.district})"
        ))
        db.delete(report)
        db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


# ==================== لوحة إدارة الحسابات (أدمن الوزارة) ====================

@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role not in ["admin", "ministry"]:
        return RedirectResponse(url="/dashboard", status_code=303)

    users = db.query(User).all()
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"user": user, "users": users}
    )


@app.post("/admin/create-user")
def create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    role: str = Form(...),
    role_title: str = Form(...),
    governorate: str = Form(""),
    district: str = Form(""),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user or user.role not in ["admin", "ministry"]:
        return RedirectResponse(url="/dashboard", status_code=303)

    existing = db.query(User).filter(User.username == username.strip()).first()
    if not existing:
        db.add(User(
            username=username.strip(),
            password=password.strip(),
            full_name=full_name.strip(),
            role=role,
            role_title=role_title.strip(),
            governorate=governorate.strip(),
            district=district.strip()
        ))
        db.commit()

    return RedirectResponse(url="/admin", status_code=303)
