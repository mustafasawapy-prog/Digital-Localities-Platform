Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
venv\Scripts\activate
pip install -r requirements.txt
set SMTP_EMAIL=mustafasawapy@gmail.com
set SMTP_PASSWORD=xxxxxxxxxx
uvicorn main:app --reload


# منصة المحليات الرقمية (Digital Local Platform)

## التشغيل المحلي
1. ضع ملف الشعار الرسمي باسم `logo.png` داخل مجلد `static/`.
2. ثبّت المكتبات: `pip install -r requirements.txt`
3. شغّل السيرفر: `uvicorn main:app --reload`
4. افتح المتصفح على: `http://127.0.0.1:8000` (بوابة المواطن) أو `http://127.0.0.1:8000/gov-portal-2027` (بوابة القيادات والرقابة).

## متغيرات البيئة (SMTP)
- `SMTP_SERVER=smtp.gmail.com`
- `SMTP_PORT=587`
- `SMTP_EMAIL=بريدك_على_gmail`
- `SMTP_PASSWORD=كلمة_مرور_التطبيقات_16_حرف`
