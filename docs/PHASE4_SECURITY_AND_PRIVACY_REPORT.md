# گزارش امنیت، حریم خصوصی و پایداری Phase 4

## یافته‌های اصلاح‌شده

| یافته | اقدام | آزمون |
|---|---|---|
| تنظیمات JSON می‌توانست مقدارهایی با نوع/اندازه خارج از دامنه به `MainWindow` و `AnalysisAgent` بدهد یا startup را بشکند | `load_settings` اکنون فایل حداکثر ۶۴ KiB را می‌پذیرد، JSON/UTF-8 خراب را به defaults محدود برمی‌گرداند، فقط کلیدهای شناخته‌شده را می‌پذیرد، محدوده integer و map hash را بررسی و مسیر دارای NUL را رد می‌کند | `tests/test_phase4_security.py`؛ poison/oversize/malformed |
| ارسال دوباره یک نتیجه از مسیر retry می‌توانست row تکراری بسازد | SQLite schema v4 ستون nullable `analysis_id` و partial unique index دارد؛ درج با همان ID/file hash idempotent است؛ ID یکسان برای hash متفاوت رد می‌شود | `test_history_add_is_idempotent_for_retried_analysis_delivery`; migration v1/v2/v3 به v4 |
| دو یا سه ستون splitter بازرس پس از تغییر اندازه/راه‌اندازی دوباره حفظ نمی‌شدند و reset آشکار نداشت | ذخیره debounced در `QSettings`، restore با state محدود ۴ KiB و دکمه «بازنشانی چیدمان» اضافه شد | تست persistence/reset PyQt5 در `test_ui_smoke_inspector.py` |
| Qt static save dialog جایگزینی فایل گزارش را تضمین نمی‌کرد | در مقصد موجود یا symlink، نام فایل نشان داده شده و جایگزینی Yes/Cancel می‌خواهد؛ Cancel فایل قبلی را حفظ می‌کند | `test_existing_export_requires_confirmation` و تست JSON/PDF |
| ورودی می‌توانست بین stat/check و خواندن تغییر کند یا symlink فایل انتخاب‌شده را دنبال کند | snapshot از فایل regular خوانده می‌شود؛ symlink/ junction پایانی رد، identity قبل/بعد از open مقایسه و تغییر size/mtime حین خواندن تشخیص داده می‌شود | آزمون فایل در حال تغییر موفق؛ symlink به‌دلیل نبود مجوز Windows skip |
| محیط آزمون مرحله قبل برای صفحات خراب/خارج از دامنه ریسک‌هایی داشت | این فاز رفتار موجود PDF/DOCX، HTML/CSV، hash مدل و offline را با تست‌های adversarial تکمیل کرد؛ دو نتیجه C2PA اختیاری همچنان skip هستند | گزارش نهایی آزمون |

## حفاظت‌های تأییدشده در checkout

- Baseline joblib فقط پس از hash allowlist/metadata/version check و از buffer تأییدشده deserialize می‌شود. artifactهای Phase 3 با SHA واقعی تطبیق داشتند.
- فایل‌های PDF با سقف، deadline، output cap و subprocess argv پردازش می‌شوند. DOCX با حدود ZIP، مسیر داخلی، macro، DTD/entity و حجم بازشده بررسی می‌شود.
- ابزارهای OCR/ExifTool/C2PA در فرایند shell اجرا نمی‌شوند؛ argv جدا، timeout و output cap دارند. مسیر OCR باید محلی/مطلق باشد و OCR به‌صورت پیش‌فرض فعال نیست.
- هیچ HTTP client یا runtime update/download در `src`/`ui` یافت نشد. Python socket-deny روی analysis/export و external DOCX test موفق شد. این **OS firewall capture نیست**.
- Report HTML با `html.escape` ساخته می‌شود؛ CSV formula prefix با apostrophe آغاز می‌شود؛ output متن کامل را به‌صورت پیش‌فرض صادر نمی‌کند.
- SQLite در پوشه per-user محلی است و body/full path را نگه نمی‌دارد. migration v4 اتمیک است و failure در fixture rollback شد.
- ورودی و export مسیرهای کاربر را اجرا نمی‌کنند؛ PDF/Docx embedded macro/script اجرا نمی‌شود. parser لینک خارجی را resolve نمی‌کند.

## ریسک‌های باقی‌مانده و تصمیم امنیتی

1. **DB رمزنگاری نشده:** SQLCipher/key management اضافه نشد چون lock/portable packaging آن در محیط موجود اثبات نشده. به ACL پیش‌فرض LocalAppData و حداقل‌سازی داده تکیه می‌شود. Retention خودکار و secure erase وجود ندارد.
2. **PDF worker sandbox نیست:** workerهای محلی در Windows به Job Object با سقف ۵۱۲ MiB و kill-on-close بسته شده‌اند؛ تست واقعی اجرای child فراتر از limit آزمایشی ۹۶ MiB را متوقف کرد. در POSIX RLIMIT_AS اعمال می‌شود. Job Object low-integrity/AppContainer نیست و peak RSS فرزند در benchmark اندازه‌گیری نشد.
3. **Manifest/hash trust:** baseline hash protects artifact bytes; registry/settings خودشان امضای ناشر ندارند. `trusted_model_hashes` عمداً امکان trust صریح مدل محلی می‌دهد؛ hash یک مدل pickle trusted local code را اثبات نمی‌کند. فایل pin شده را فقط از فرایند و منبع مورد اعتماد وارد کنید.
4. **حساب/پوشه برنامه:** ACL اختصاصی Windows برای فایل history/config/model بررسی نشد. اکانت جاری استفاده شد؛ access توسط همان کاربر یا malware همان user خارج از حفاظت برنامه است.
5. **Temporary files:** parser عمومی در benchmark فایل اضافی در fixture workspace ننوشت؛ provenance از temp folder استفاده می‌کند. پاک‌سازی سیستم‌عامل و recovery SSD قابل تضمین نیست.
6. **Supply chain:** `python -m pip check` سالم بود. Ruff و pip-audit در interpreter نصب نبودند و نصب از اینترنت انجام نشد. اسکن CVE محلی انجام نشد. pypdf/pytest از pin lock فعال قدیمی‌ترند.
7. **Optional binaries/licenses:** Tesseract، داده‌های زبانی، ExifTool، C2PA و Poppler روی این میزبان کامل تست نشدند؛ license، binary hashing و clean Windows bundle را Phase 5 انجام دهد.

## تصمیم

برای **engineering demo با fixture ساختگی و رایانه محلی** ریسک شناخته‌شده‌ای که در آزمون‌های Phase 4 به‌عنوان باگ بحرانی تأیید شده و هنوز رفع نشده باشد پیدا نشد. این نتیجه penetration test، Windows malware sandbox یا security approval سازمانی نیست. برای داده واقعی دانشجویی، SQLite رمزنگاری‌نشده و مجوز/retention نامشخص مانع تأیید پایلوت است.
