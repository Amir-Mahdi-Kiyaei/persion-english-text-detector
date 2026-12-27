# آمادگی پایلوت — Phase 4

ارزیابی در ۲۴ نوامبر ۲۰۲۶، روی checkout Windows موجود و با fixtureهای ساختگی انجام شد. این readiness، تأیید دانشگاه، pentest یا اعتبار علمی detector نیست.

## دروازه‌های مستقل

| دروازه | وضعیت | شاهد و دامنه نتیجه |
|---|---|---|
| Regression | **PASS** | `python -m pytest -q -rs`: ۹۹ passed، ۳ skipped، ۰ failed؛ `compileall` و `pip check` هم موفق. دو skip به دلیل نبود C2PA و یکی به دلیل نبود دسترسی symlink در حساب فعلی است. |
| Offline & provenance | **BLOCKED** | hash مدل‌های baseline با registry تطبیق دارد؛ static scan و socket-deny تست‌های تحلیل/خروجی/DOCX و بنچمارک آفلاین موفق‌اند. Windows firewall/packet capture یا مانیتور سیستم‌عامل اجرا نشد؛ بنابراین نبود هر ترافیک سیستم‌عامل‌سطح تأیید نشده است. |
| Input security | **PASS** | اعتبارسنجی فایل، DOCX external relationship، خروجی HTML/CSV، poison settings، snapshot تغییر فایل، محدودیت حافظه Windows Job Object و تست‌های مدل اجرا شدند. تست symlink به خاطر محدودیت حساب skip شد؛ parser sandbox سطح OS ندارد. |
| Privacy | **PASS** | history متن کامل و مسیر کامل سند را نگه نمی‌دارد و آزمون خروجی متن/فرمول اجرا شد. SQLite **رمزنگاری نشده**، retention خودکار ندارد و secure erase تضمین نمی‌شود؛ این وضعیت در UI/docs افشا شده است. |
| GUI | **BLOCKED** | ۱۲ screenshot واقعی PyQt5 در سه اندازه منطقی و دو تم تولید شد؛ سه نماینده دستی بررسی شدند و هم‌پوشانی بحرانی در آن‌ها مشاهده نشد. DPI فیزیکی ۱۰۰/۱۲۵/۱۵۰٪، چندمانیتوره و screen reader در سخت‌افزار واقعی در دسترس نبود. |
| Reliability | **PASS** | migration و rollback fixture DB، درج idempotent، اجرای صف ۱۰سندی و عدم نشت نتیجه بین اسناد، خطای مسیر export و smokeهای UI گذشتند. صف پس از restart پایدار نیست و ادامه کار پس از بستن برنامه تضمین نمی‌شود. |
| Performance | **BLOCKED** | زمان، p50/p95، CPU/RSS والد و انتظار صف روی همین Windows ثبت شد؛ فقط fixture مصنوعی موجود است. ظرفیت مقاله‌ای، OCR واقعی یا workload پایلوت نماینده اندازه‌گیری نشد. |
| Scientific validity | **BLOCKED** | corpus دانشگاهی مجاز و برچسب‌خورده/مستقل ارائه نشد؛ `ACADEMIC_VALIDATION_NOT_COMPLETED`. هیچ مدل، threshold یا ادعای اعتبار دانشگاهی تغییر نکرد. |
| Governance | **BLOCKED** | اختیار دانشگاه، موافقت‌نامه، مبنای پردازش، رضایت/مبنای جایگزین، retention مصوب یا تماس نهادی برای این run وجود نداشت. schema و validator آماده‌اند اما تأیید ایجاد نمی‌کنند. |
| Windows compatibility | **BLOCKED** | اجرا روی Windows واقعی موفق بود، اما محیط فعلی clean install نیست، حساب تازه/بدون admin و lock کاملاً سازگار آزمایش نشدند؛ pypdf نسخه 6.21.2 فعال است، lock نسخه 6.21.4 می‌خواهد. |

## نتیجه‌های آمادگی

- **Engineering demo ready: PASS با محدودیت.** فقط fixture ساختگی، کاربر مسئول و رایانه محلی؛ هیچ مقاله واقعی، student record یا claim علمی را وارد نکنید. برای نمایش، از پروتکل انسانی استفاده کنید و محدودیت «این سامانه به‌تنهایی برای اثبات استفاده از هوش مصنوعی یا تخلف علمی کافی نیست» را واضح نگه دارید.
- **Authorized limited pilot ready: BLOCKED** تا تأییدهای governance، بررسی داده و دستگاه/نصب هدف تکمیل شوند.
- **Validated detection scope: BLOCKED** تا پروتکل Phase 3 روی corpus مجاز، مستقل و برچسب‌خورده اجرا شود.
- **Institution-wide deployment ready: BLOCKED / خارج از دامنه Phase 4.**

برای شروع یک نمایش مهندسی، برنامه را با `python app.py` اجرا کنید و فقط فایل‌های مصنوعی/مجاز را باز کنید. هیچ Qwen، cloud inference، API پولی یا سرویس آنلاین در Phase 4 اضافه نشد.

جزئیات آزمون در [نتایج آزمون](PHASE4_TEST_RESULTS.md)، اندازه‌گیری در [گزارش عملکرد](PHASE4_PERFORMANCE_REPORT.md)، ریسک‌ها در [گزارش امنیت](PHASE4_SECURITY_AND_PRIVACY_REPORT.md) و کارهای بعدی در [handoff Phase 5](PHASE4_HANDOFF_TO_PHASE5.md) است.
