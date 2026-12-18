import os
import math
import uuid
import shutil
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from fastapi import FastAPI, Request, Form, UploadFile, File, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from database import SessionLocal, Report, AuditLog, User, hash_password, init_db

app = FastAPI(title="منصة المحليات الرقمية")

os.makedirs("static/uploads", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

init_db()

# ================= إعدادات إرسال البريد الإلكتروني (SMTP) =================
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

# المسار السري لبوابة الجهات التنفيذية والرقابية والأدمن
GOV_PORTAL_URL = "/gov-portal-2027"

def send_email_notification(to_email: str, subject: str, html_body: str) -> bool:
    """إرسال إشعار بريد إلكتروني بتنسيق HTML احترافي عبر SMTP مع دعم المحاكاة التلقائية"""
    if not SMTP_EMAIL or not SMTP_PASSWORD:
        print(f"[Email Simulation] To: {to_email} | Subject: {subject}")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"منصة المحليات الرقمية <{SMTP_EMAIL}>"
        msg["To"] = to_email

        part_html = MIMEText(html_body, "html", "utf-8")
        msg.attach(part_html)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.sendmail(SMTP_EMAIL, to_email, msg.as_string())
        return True
    except Exception as e:
        print(f"[Email Error] Failed to send email to {to_email}: {e}")
        return False

def build_email_template(title: str, citizen_name: str, tracking_code: str, body_lines: list, status_badge: str, footer_note: str = "") -> str:
    """قالب بريد إلكتروني رسمي بهوية منصة المحليات الرقمية"""
    lines_html = "".join([f"<p style='margin:6px 0;color:#1e293b;font-size:14px;'>{line}</p>" for line in body_lines])
    return f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <body style="font-family: Tahoma, Arial, sans-serif; background-color: #f1f5f9; padding: 20px; direction: rtl; text-align: right;">
        <div style="max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 14px; overflow: hidden; border: 1px solid #cbd5e1;">
            <div style="background-color: #0f172a; padding: 20px; border-bottom: 4px solid #f59e0b; text-align: center;">
                <h2 style="color: #fbbf24; margin: 0; font-size: 20px;">منصة المحليات الرقمية 🇪🇬</h2>
                <p style="color: #cbd5e1; margin: 4px 0 0; font-size: 12px;">الربط المجتمعي والخدمات المحلية الذكية – رؤية مصر 2030</p>
            </div>
            <div style="padding: 24px;">
                <h3 style="color: #0f172a; margin-top: 0;">{title}</h3>
                <p style="color: #334155; font-size: 14px;">أهلاً أ/ <strong>{citizen_name}</strong>،</p>
                <div style="background-color: #f8fafc; border-right: 4px solid #f59e0b; padding: 14px; border-radius: 8px; margin: 16px 0;">
                    <p style="margin: 0 0 8px; font-size: 13px; color: #64748b;">رقم التتبع الموحد: <strong style="color: #0f172a; font-family: monospace; font-size: 15px;">{tracking_code}</strong></p>
                    <p style="margin: 0 0 10px;">
                        <span style="background-color: #0f172a; color: #fbbf24; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: bold;">{status_badge}</span>
                    </p>
                    {lines_html}
                </div>
                {f'<p style="font-size:13px;color:#047857;font-weight:bold;margin-top:12px;">{footer_note}</p>' if footer_note else ''}
            </div>
            <div style="background-color: #f8fafc; padding: 12px; text-align: center; font-size: 11px; color: #64748b; border-top: 1px solid #e2e8f0;">
                هذه رسالة آلية صادرة من منصة المحليات الرقمية، يرجى عدم الرد عليها مباشرة.
            </div>
        </div>
    </body>
    </html>
    """

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(request: Request, db: Session):
    username = request.cookies.get("session_user")
    if not username:
        return None
    return db.query(User).filter(User.username == username, User.is_active == True).first()

def calculate_distance_meters(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def compute_ai_priority(category: str, severity: str, duplicate_count: int):
    base_scores = {"عاجل": 50.0, "مرتفع": 30.0, "عادي": 10.0}
    category_weights = {
        "أغطية بالوعات صرف صحي مفقودة أو مكسورة": 30.0,
        "كابلات كهرباء مكشوفة أو أعمدة إنارة آيلة للسقوط": 30.0,
        "طفح مياه صرف صحي أو كسر ماسورة مياه رئيسية": 28.0,
        "هبوط أرضي أو انهيار جزئي في الطريق": 28.0,
        "تجمع مياه أمطار أو سيول تعيق الحركة": 25.0,
        "حفر ومطبات عشوائية تعيق حركة المرور": 18.0,
        "تهالك طبقة الرصف والحاجة لإعادة السفلتة": 15.0,
        "انقطاع الإنارة العامة في الشوارع الرئيسية أو الفرعية": 18.0,
        "تلف إشارات المرور أو اللوحات الإرشادية": 16.0,
        "تراكم القمامة والمخلفات الصلبة": 15.0,
        "إلقاء مخلفات هدم ومباني (رتش) في الطريق العام": 14.0,
        "حرق مكشوف للمخلفات أو انبعاثات ملوثة": 20.0,
        "تلف أو إهمال الحدائق العامة والمساحات الخضراء": 8.0,
        "أشجار متهالكة أو أفرع تشكل خطرًا على المارة والأسلاك": 16.0,
        "إشغالات طريق وتعدي المحال أو الباعة على الأرصفة": 14.0,
        "مواقف عشوائية أو إعاقة حركة النقل الجماعي": 14.0,
        "بناء مخالف أو تعدي على أملاك الدولة والأراضي الزراعية": 22.0,
        "تشغيل منشأة أو ورشة مقلقة للراحة بدون ترخيص": 15.0,
        "انتشار الكلاب الضالة أو القوارض بالمنطقة": 15.0
    }
    score = base_scores.get(severity, 10.0) + category_weights.get(category, 12.0)
    score += (duplicate_count - 1) * 20.0

    if score >= 75 or duplicate_count >= 3:
        label = "أولوية قصوى / تنبيه عاجل (AI Alert)"
    elif score >= 45:
        label = "أولوية مرتفعة"
    else:
        label = "أولوية عادية"
    return score, label

@app.get("/", response_class=HTMLResponse)
def citizen_form(request: Request):
    return templates.TemplateResponse(request=request, name="citizen.html")

@app.post("/submit-report", response_class=HTMLResponse)
async def submit_report(
    request: Request,
    citizen_name: str = Form(...),
    national_id: str = Form(...),
    phone: str = Form(...),
    email: str = Form(...),
    governorate: str = Form(...),
    district: str = Form(...),
    category: str = Form(...),
    citizen_severity: str = Form(...),
    description: str = Form(""),
    latitude: float = Form(...),
    longitude: float = Form(...),
    image: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    clean_email = email.strip().lower()
    file_ext = os.path.splitext(image.filename)[1] or ".jpg"
    file_name = f"{uuid.uuid4().hex}{file_ext}"
    file_path = f"static/uploads/{file_name}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(image.file, buffer)

    existing_reports = db.query(Report).filter(
        Report.governorate == governorate,
        Report.district == district,
        Report.category == category,
        Report.status != "تم الحل"
    ).all()

    matched_report = None
    for rep in existing_reports:
        if calculate_distance_meters(latitude, longitude, rep.latitude, rep.longitude) <= 150:
            matched_report = rep
            break

    tracking_code = f"LOC-{datetime.now().strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"

    if matched_report:
        matched_report.duplicate_count += 1
        new_score, new_label = compute_ai_priority(category, matched_report.citizen_severity, matched_report.duplicate_count)
        matched_report.ai_priority_score = new_score
        matched_report.ai_priority_label = new_label
        db.add(AuditLog(
            tracking_code=matched_report.tracking_code,
            action_by="محرك الذكاء الاصطناعي (AI)",
            action_description=f"رصد بلاغ متكرر رقم ({matched_report.duplicate_count}) في ({governorate} - {district}) ورفع التصنيف إلى: {new_label}"
        ))
        tracking_code = matched_report.tracking_code
        ai_note = f"تم دمج بلاغك مع ({matched_report.duplicate_count - 1}) بلاغات سابقة في نفس الموقع ورفع الأولوية تلقائيًا!"
    else:
        score, label = compute_ai_priority(category, citizen_severity, 1)
        new_report = Report(
            tracking_code=tracking_code,
            citizen_name=citizen_name,
            national_id=national_id,
            phone=phone,
            email=clean_email,
            governorate=governorate,
            district=district,
            category=category,
            citizen_severity=citizen_severity,
            description=description,
            latitude=latitude,
            longitude=longitude,
            image_path="/" + file_path,
            duplicate_count=1,
            ai_priority_score=score,
            ai_priority_label=label
        )
        db.add(new_report)
        db.add(AuditLog(
            tracking_code=tracking_code,
            action_by="المواطن",
            action_description=f"تسجيل بلاغ جديد ({category} - {governorate} / {district}) عبر البريد ({clean_email}) وتصنيفه آليًا: {label}"
        ))
        ai_note = "تم تسجيل البلاغ كحالة جديدة وتوجيهه لحظيًا لرئيس الوحدة المحلية وعضو المجلس المحلي."

    db.commit()

    subject = f"تم استلام بلاغك بنجاح - رقم الطلب: {tracking_code}"
    html_body = build_email_template(
        title="تأكيد استلام بلاغ خدمة محلية",
        citizen_name=citizen_name,
        tracking_code=tracking_code,
        status_badge="مفتوح - قيد المراجعة والتوجيه",
        body_lines=[
            f"<strong>النطاق الجغرافي:</strong> محافظة {governorate} - {district}",
            f"<strong>التصنيف:</strong> {category}",
            f"<strong>درجة الخطورة المسجلة:</strong> {citizen_severity}",
            f"<strong>ملاحظة النظام:</strong> {ai_note}"
        ],
        footer_note="يمكنك متابعة حالة البلاغ وتقييم مستوى الخدمة بعد الحل من خلال بوابة المواطن باستخدام رقم الطلب أو بريدك الإلكتروني."
    )
    email_sent = send_email_notification(clean_email, subject, html_body)

    email_preview_text = (
        f"تم استلام بلاغك بنجاح.\n"
        f"رقم الطلب: {tracking_code}\n"
        f"النطاق: محافظة {governorate} - {district}\n"
        f"التصنيف: {category}\n"
        f"الحالة الحالية: مفتوح - قيد المراجعة والتوجيه."
    )

    return templates.TemplateResponse(
        request=request,
        name="citizen.html",
        context={
            "success": True,
            "tracking_code": tracking_code,
            "email_preview_text": email_preview_text,
            "email_sent": email_sent,
            "ai_note": ai_note,
            "citizen_email": clean_email
        }
    )

def build_track_results(search_query: str, db: Session):
    clean_upper = search_query.strip().upper()
    clean_lower = search_query.strip().lower()
    raw_phone = search_query.strip()

    matched_reports = db.query(Report).filter(
        (Report.tracking_code == clean_upper) |
        (Report.email == clean_lower) |
        (Report.phone == raw_phone)
    ).order_by(Report.created_at.desc()).all()

    results = []
    for rep in matched_reports:
        rep_logs = db.query(AuditLog).filter(
            AuditLog.tracking_code == rep.tracking_code
        ).order_by(AuditLog.timestamp.asc()).all()
        results.append({"report": rep, "logs": rep_logs})
    return results

@app.post("/track-report", response_class=HTMLResponse)
def track_report(request: Request, search_query: str = Form(...), db: Session = Depends(get_db)):
    results = build_track_results(search_query, db)
    return templates.TemplateResponse(
        request=request, name="citizen.html",
        context={"track_searched": True, "search_query": search_query.strip(), "track_results": results}
    )

@app.post("/rate-report/{tracking_code}", response_class=HTMLResponse)
def rate_report(
    request: Request, tracking_code: str, rating: int = Form(...),
    feedback: str = Form(""), search_query: str = Form(""), db: Session = Depends(get_db)
):
    report = db.query(Report).filter(Report.tracking_code == tracking_code).first()
    if report and "تم الحل" in report.status and report.citizen_rating is None:
        safe_rating = max(1, min(5, rating))
        report.citizen_rating = safe_rating
        report.citizen_feedback = feedback.strip()
        report.rated_at = datetime.utcnow()
        stars_text = "⭐" * safe_rating
        db.add(AuditLog(
            tracking_code=report.tracking_code,
            action_by=f"المواطن ({report.citizen_name})",
            action_description=f"تقييم جودة الحل بعد التنفيذ: ({safe_rating}/5 {stars_text}) | ملاحظة: {feedback.strip() or 'لا توجد ملاحظات إضافية'}"
        ))
        db.commit()

    query_to_show = search_query.strip() or tracking_code
    results = build_track_results(query_to_show, db)
    return templates.TemplateResponse(
        request=request, name="citizen.html",
        context={"track_searched": True, "search_query": query_to_show, "track_results": results, "rating_saved": True}
    )

@app.get(GOV_PORTAL_URL, response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.post(GOV_PORTAL_URL)
def login_submit(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if not user or user.password_hash != hash_password(password):
        return templates.TemplateResponse(
            request=request, name="login.html",
            context={"error": "اسم المستخدم أو كلمة المرور غير صحيحة، أو الحساب موقوف."}
        )
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(key="session_user", value=user.username, httponly=True)
    return response

@app.get("/logout")
def logout():
    response = RedirectResponse(url=GOV_PORTAL_URL, status_code=303)
    response.delete_cookie("session_user")
    return response

@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role not in ["admin", "ministry"]:
        return RedirectResponse(url=GOV_PORTAL_URL, status_code=303)
    users = db.query(User).order_by(User.created_at.desc()).all()
    return templates.TemplateResponse(request=request, name="admin.html", context={"user": user, "users": users, "msg": msg})

@app.post("/admin/create-user")
def create_user(
    request: Request, full_name: str = Form(...), username: str = Form(...), password: str = Form(...),
    role: str = Form(...), governorate: str = Form("الكل"), district: str = Form("الكل"), db: Session = Depends(get_db)
):
    current_user = get_current_user(request, db)
    if not current_user or current_user.role not in ["admin", "ministry"]:
        return RedirectResponse(url=GOV_PORTAL_URL, status_code=303)

    role_titles = {
        "admin": "مدير النظام (وزارة التنمية المحلية)",
        "district_exec": "رئيس حي / موظف تنفيذي",
        "governor": "السيد المحافظ (إشراف المحافظة)",
        "ministry": "قيادة بوزارة التنمية المحلية (إشراف قومي)",
        "local_council": "عضو مجلس محلي منتخب (رقابة شعبية)",
        "parliament": "عضو مجلس نواب (رقابة برلمانية)",
        "caa": "عضو الجهاز المركزي للمحاسبات (رقابة مالية)",
        "aca": "عضو هيئة الرقابة الإدارية (رقابة إدارية)"
    }
    if db.query(User).filter(User.username == username).first():
        return RedirectResponse(url="/admin?msg=اسم+المستخدم+موجود+بالفعل", status_code=303)
    if role in ["admin", "ministry", "caa", "aca"]:
        governorate, district = "الكل", "الكل"
    elif role == "governor":
        district = "الكل"

    new_u = User(
        full_name=full_name, username=username, password_hash=hash_password(password),
        role=role, role_title=role_titles.get(role, role), governorate=governorate, district=district
    )
    db.add(new_u)
    db.add(AuditLog(
        tracking_code="ADMIN-SYS", action_by=current_user.full_name,
        action_description=f"إنشاء حساب جديد للمستخدم ({full_name}) بصلاحية [{role_titles.get(role)}] للنطاق: {governorate} - {district}"
    ))
    db.commit()
    return RedirectResponse(url="/admin?msg=تم+إنشاء+الحساب+وتفعيل+الصلاحيات+بنجاح", status_code=303)

@app.post("/admin/toggle-user/{user_id}")
def toggle_user(request: Request, user_id: int, db: Session = Depends(get_db)):
    current_user = get_current_user(request, db)
    if not current_user or current_user.role not in ["admin", "ministry"]:
        return RedirectResponse(url=GOV_PORTAL_URL, status_code=303)
    target = db.query(User).filter(User.id == user_id).first()
    if target and target.username != "admin":
        target.is_active = not target.is_active
        db.commit()
    return RedirectResponse(url="/admin?msg=تم+تحديث+حالة+الحساب", status_code=303)

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, gov_filter: str = "الكل", dist_filter: str = "الكل", db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url=GOV_PORTAL_URL, status_code=303)

    base_query = db.query(Report)
    if user.governorate != "الكل":
        base_query = base_query.filter(Report.governorate == user.governorate)
        gov_filter = user.governorate
    elif gov_filter != "الكل":
        base_query = base_query.filter(Report.governorate == gov_filter)

    if user.district != "الكل":
        base_query = base_query.filter(Report.district == user.district)
        dist_filter = user.district
    elif dist_filter != "الكل":
        base_query = base_query.filter(Report.district == dist_filter)

    reports = base_query.order_by(Report.ai_priority_score.desc(), Report.created_at.desc()).all()

    rated_reports = [r.citizen_rating for r in reports if r.citizen_rating is not None]
    avg_rating = round(sum(rated_reports) / len(rated_reports), 1) if rated_reports else 0.0
    satisfaction_pct = round((avg_rating / 5.0) * 100) if rated_reports else 0

    kpis = {
        "total": len(reports),
        "open": sum(1 for r in reports if "مفتوح" in r.status),
        "in_progress": sum(1 for r in reports if "قيد التنفيذ" in r.status),
        "resolved": sum(1 for r in reports if "تم الحل" in r.status),
        "blocked": sum(1 for r in reports if "متوقف" in r.status),
        "critical_ai": sum(1 for r in reports if "قصوى" in r.ai_priority_label),
        "avg_rating": avg_rating, "rated_count": len(rated_reports), "satisfaction_pct": satisfaction_pct
    }

    scope_reports = db.query(Report)
    if user.governorate != "الكل":
        scope_reports = scope_reports.filter(Report.governorate == user.governorate)
    all_scope_reports = scope_reports.all()

    units_summary = {}
    for r in all_scope_reports:
        key = r.governorate if (user.governorate == "الكل" and gov_filter == "الكل") else r.district
        if key not in units_summary:
            units_summary[key] = {
                "total": 0, "open": 0, "in_progress": 0, "resolved": 0, "blocked": 0,
                "ratings": [], "is_gov": (user.governorate == "الكل" and gov_filter == "الكل")
            }
        units_summary[key]["total"] += 1
        if "مفتوح" in r.status: units_summary[key]["open"] += 1
        elif "قيد التنفيذ" in r.status: units_summary[key]["in_progress"] += 1
        elif "تم الحل" in r.status: units_summary[key]["resolved"] += 1
        else: units_summary[key]["blocked"] += 1
        if r.citizen_rating is not None: units_summary[key]["ratings"].append(r.citizen_rating)

    for key, st in units_summary.items():
        st["avg_rating"] = round(sum(st["ratings"]) / len(st["ratings"]), 1) if st["ratings"] else None

    category_counts = {}
    map_pins = []
    for r in reports:
        category_counts[r.category] = category_counts.get(r.category, 0) + 1
        map_pins.append({
            "code": r.tracking_code, "lat": r.latitude, "lng": r.longitude,
            "cat": r.category, "dist": r.district, "status": r.status,
            "priority": r.ai_priority_label, "dup": r.duplicate_count
        })

    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(20).all()
    return templates.TemplateResponse(
        request=request, name="dashboard.html",
        context={
            "user": user, "reports": reports, "kpis": kpis,
            "units_summary": units_summary, "gov_filter": gov_filter, "dist_filter": dist_filter,
            "category_labels_json": json.dumps(list(category_counts.keys()), ensure_ascii=False),
            "category_values_json": json.dumps(list(category_counts.values())),
            "map_pins_json": json.dumps(map_pins, ensure_ascii=False), "logs": logs
        }
    )

@app.post("/update-status/{report_id}")
def update_status(
    request: Request, report_id: int, new_status: str = Form(...),
    status_reason: str = Form(""), db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user or user.role not in ["district_exec", "admin"]:
        return RedirectResponse(url="/dashboard", status_code=303)

    report = db.query(Report).filter(Report.id == report_id).first()
    if report:
        report.status = new_status
        report.status_reason = status_reason
        report.updated_at = datetime.utcnow()

        if new_status == "قيد التنفيذ":
            subject = f"تحديث حالة البلاغ رقم {report.tracking_code}: جاري التنفيذ"
            html_body = build_email_template(
                title="تحديث ميداني لبلاغك", citizen_name=report.citizen_name,
                tracking_code=report.tracking_code, status_badge="قيد التنفيذ الميداني",
                body_lines=[
                    f"<strong>الجهة المختصة:</strong> محافظة {report.governorate} - {report.district}",
                    f"<strong>التفاصيل:</strong> {status_reason or 'تم تكليف الفرق الميدانية وجاري العمل حاليًا على حل المشكلة.'}"
                ]
            )
            log_notif = f"إشعار بريد إلكتروني (المرحلة 2 - قيد التنفيذ) إلى ({report.email})"
        elif new_status == "تم الحل":
            subject = f"تم حل بلاغك رقم {report.tracking_code} بنجاح ✅"
            html_body = build_email_template(
                title="تم حل المشكلة وإغلاق البلاغ", citizen_name=report.citizen_name,
                tracking_code=report.tracking_code, status_badge="تم الحل بنجاح ✅",
                body_lines=[
                    f"<strong>الجهة المنفذة:</strong> محافظة {report.governorate} - {report.district}",
                    f"<strong>تقرير الحل:</strong> {status_reason or 'تمت المعالجة الميدانية وإزالة سبب الشكوى بنجاح.'}"
                ],
                footer_note="⭐ يسعدنا تقييمك لجودة الحل عبر إدخال رقم الطلب أو بريدك الإلكتروني في بوابة المواطن."
            )
            log_notif = f"إشعار بريد إلكتروني (المرحلة 3 - تم الحل + دعوة للتقييم) إلى ({report.email})"
        else:
            subject = f"تحديث بخصوص بلاغك رقم {report.tracking_code}"
            html_body = build_email_template(
                title="بيان الجهة التنفيذية حول البلاغ", citizen_name=report.citizen_name,
                tracking_code=report.tracking_code, status_badge=new_status,
                body_lines=[f"<strong>السبب / التفاصيل:</strong> {status_reason or 'يتطلب اعتمادًا ماليًا أو تنسيقًا مع جهة مختصة أخرى.'}"]
            )
            log_notif = f"إشعار بريد إلكتروني (المرحلة 3 - {new_status}) إلى ({report.email}) | السبب: {status_reason}"

        send_email_notification(report.email, subject, html_body)

        db.add(AuditLog(
            tracking_code=report.tracking_code, action_by=f"{user.full_name} ({user.role_title})",
            action_description=f"تحديث الحالة إلى [{new_status}] | {log_notif}"
        ))
        db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)
