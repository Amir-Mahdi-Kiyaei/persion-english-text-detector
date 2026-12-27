# گزارش نهایی تحویل Phase 5

تاریخ: ۲۴ نوامبر ۲۰۲۶  
محصول: «سنجش مقاله دانشگاهی» / ArticleDetector · نسخه 0.1.0 · کانال `professor-demo`  
مبدأ کد: `0fd328cda6ab48d184323af2d1ddce23fd6122dc` به‌علاوه snapshot تغییرات محلی ثبت‌شده در `BuildManifest.json`  
هدف build: Windows 11 x64، AMD64، Python 3.12.10، PyInstaller 6.22.3

## خلاصهٔ gateهای تحویل

| Gate | وضعیت | شاهد و محدودیت |
|---|---|---|
| `ENGINEERING_TESTS` | **PASS** | full suite: 103 passed، 3 skipped، 0 failed؛ compileall، pip check و source/package self-test موفق |
| `WINDOWS_CLEAN_VM` | **BLOCKED** | build و GUI روی Windows 11 واقعی اجرا شدند، اما VM/حساب تازه بدون Python در دسترس نبود |
| `OFFLINE_VERIFIED` | **NOT_TESTED** | firewall/packet capture و خاموشی شبکهٔ سیستم‌عامل آزمایش نشد؛ API مدل آنلاین، Qwen، telemetry یا auto-update در محصول اضافه نشده است |
| `PACKAGE_INTEGRITY` | **PASS** | PEهای AMD64، version/runtime/models، 17 check خودآزمایی، استخراج ZIP نهایی در مسیر فارسی/دارای فاصله، checksum بیرونی 2/2 و manifest داخلی 2581/2581 گذشتند |
| `PRIVACY_SECURITY` | **PASS با محدودیت ثبت‌شده** | محافظت‌های Phase 4 و آزمون‌های adversarial/حریم خصوصی حفظ شدند؛ SQLite رمزنگاری نشده، OCR اختیاری نیست و آزمون OS-level انجام نشده است |
| `REDISTRIBUTION_LICENSES` | **BLOCKED** | بررسی مجوز و حق بازتوزیع PyQt5/Qt، مجوز پروژه و حقوق model/dataset نیازمند تأیید مالک است |
| `SCIENTIFIC_VALIDATION` | **BLOCKED** | دادهٔ دانشگاهی مستقل و مجاز موجود نیست؛ metricهای عمومی به جامعه دانشگاهی تعمیم ندارند |
| `DELIVERY_READY` | **DEMO_READY** | self-test و آزمون استخراج ZIP موفق؛ فقط نمایش کنترل‌شده با fixture ساختگی. انتشار عمومی/پایلوت/تصمیم‌گیری دانشگاهی تأیید نشده است |

## محتوای محصول و حفظ قابلیت‌ها

رابط PyQt5 و صفحات قبلی، تحلیل فارسی و انگلیسی، baselineهای محلی، history در SQLite، صف پردازش و خروجی‌های JSON/TXT/CSV/HTML/PDF حفظ شده‌اند. تغییرات این فاز مسیرهای resource و worker را برای PyInstaller اصلاح کردند، تنظیمات و history را در دادهٔ محلی کاربر نگه می‌دارند، نسخهٔ محصول را در About/عنوان/metadata یکسان نشان می‌دهند، Diagnostics محلی و بدون متن مقاله/مسیر کامل اضافه می‌کنند و مسیرهای dataset محلی را از metadata انتشار حذف می‌کنند.

- Qwen، API آنلاین، دانلود مدل، telemetry و updater در محصول استفاده نشده‌اند.
- مدل‌ها فقط پس از تطبیق hash مورد اعتماد load می‌شوند: FA `fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f`؛ EN `efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca`.
- روی خطای مدل/ورودی، نتیجهٔ ساختگی ساخته نمی‌شود. «نامشخص» و محدودیت دامنه باید حفظ شود.
- تاریخچه متن کامل یا مسیر کامل ورودی را نگه نمی‌دارد؛ پاک‌کردن history شامل فایل اصلی یا آثار backup/SSD نیست.

## build بازتولیدپذیر

پیش‌نیاز build: Windows x64 و Python 3.12.x 64-bit. نسخهٔ دقیق آزموده‌شده Python 3.12.10 است. در PowerShell از ریشهٔ source:

```powershell
python -m venv .build-venv
.build-venv\Scripts\python.exe -m pip install -r requirements-win-py312.lock -r requirements-build-win-py312.lock
.build-venv\Scripts\python.exe -m pip check
.\scripts\build_windows.ps1 -BuildPython .\.build-venv\Scripts\python.exe
.\scripts\verify_release.ps1 -PackageDirectory .\release\ArticleDetector
```

برای ساخت source checkout، اجرای `python app.py` و آزمون‌ها به `INSTALLATION_GUIDE_FA.md` و `README_FA.txt` مراجعه شود. build برای CPU است. بسته onedir را کامل استخراج کنید؛ فقط `ArticleDetector.exe` را از پوشه جدا نکنید.

## آزمون‌های نهایی

جزئیات و فرمان‌ها در `PHASE5_TEST_RESULTS.md` درج شده است. در اجرای قفل‌شده:

- `pytest`: 103 موفق، 3 skip، 0 شکست.
- `compileall`: موفق.
- `pip check`: بدون dependency conflict.
- self-test منبع و بسته: موفق؛ 17 check، شامل model hash/load، ورودی‌های synthetic TXT/DOCX/PDF، startup PyQt5، SQLite و پنج نوع export.
- ZIP به مسیر تصادفی فارسی و دارای فاصله استخراج شد؛ `verify_release.ps1` از همان پوشه PE x64 و self-test را PASS کرد.
- checksum بیرونی: **2/2** ZIP درست؛ manifest داخلی: **2581/2581** فایل درست. فایل checksum بیرونی مرجع هش نهایی است.

دو skip به‌دلیل نبود C2PA اختیاری و یکی به‌دلیل محدودیت مجوز symbolic link حساب Windows بود. اینها در `PHASE5_TEST_RESULTS.md` توضیح داده شده‌اند.

## نصب و اجرای نسخهٔ استاد

1. ZIP مربوط به Windows x64 را در پوشهٔ تازه استخراج کنید و نام/ساختار پوشه را نگه دارید.
2. برای اجرای برنامه روی Windows x64 از نسخهٔ نهایی، به‌عنوان کاربر معمولی وارد حساب شوید و `ArticleDetector\ArticleDetector.exe` را از داخل پوشهٔ استخراج‌شده اجرا کنید. Python جداگانه برای اجرای عادی لازم نیست، اما آزمون clean-machine مستقل در این پروژه انجام نشده است.
3. ابتدا فقط فایل‌های نمونهٔ synthetic داخل `Sample-Articles` را باز کنید؛ آنها برای نمایش گردش کارند و دادهٔ اعتبارسنجی نیستند.
4. در نبود Tesseract، PDF اسکن‌شده OCR نمی‌شود؛ PDF دارای متن و DOCX/TXT مسیر native دارند. ابزارهای اختیاری باید جداگانه و محلی پیکربندی شوند.
5. پیش از واردکردن مقاله واقعی، محدودیت علمی، حریم خصوصی و سیاست دانشگاه را بخوانید. خروجی برای حکم نویسندگی یا تخلف کافی نیست.

ممکن است Windows SmartScreen درباره ناشر نامشخص هشدار نشان دهد؛ binary امضای Authenticode ندارد. آنتی‌ویروس/SmartScreen را غیرفعال نکنید؛ فایل و checksum را با مسئول IT بررسی کنید.

## خروجی‌های تحویل

- ZIP اجرایی Windows x64: `release/Phase5_Final_Delivery/ArticleDetector_Phase5_Professor_Demo_Windows_x64.zip`
- ZIP منبع: `release/Phase5_Final_Delivery/ArticleDetector_Phase5_Source.zip`
- checksum بیرونی: `release/Phase5_Final_Delivery/SHA256SUMS.txt`
- فهرست hash داخلی فایل‌های بسته: `PACKAGE_SHA256SUMS.txt` داخل ZIP اجرایی
- راهنمای فارسی، نصب، گزارش فنی، ethics/limitations، سناریوی دفاع و demo در `release/Documentation`
- گزارش audit ورودی Phase 5: `docs/PHASE5_ENTRY_AUDIT.md`
- گزارش آزمون‌ها: `docs/PHASE5_TEST_RESULTS.md`
- محدودیت‌ها: `docs/PHASE5_KNOWN_LIMITATIONS.md`
- این گزارش: `docs/PHASE5_FINAL_RELEASE_REPORT.md`

## موارد باز برای Phase 5 پذیرش نهایی / Phase 6

- اجرای extraction/launch روی VM پاک Windows 10/11 x64 و حساب non-admin با path/username غیرلاتین.
- اجرای واقعی با Windows Firewall outbound-deny و ثبت نتیجهٔ startup → import → analysis → history → پنج export.
- تکمیل clearance مجوز PyQt5 و Qt، تعیین license پروژه و حقوق انتقال مدل/داده؛ انتشار عمومی تا آن زمان مسدود است.
- اجرای پروتکل مستقل با corpus دانشگاهی مجاز، holdout گروهی نویسنده/موضوع، برچسب‌گذاری دوگانه، FPR/abstention/CI و تأیید ethics/data governance.
- آزمون OCR با Tesseract/fas/eng و rasterizer محلی؛ آزمون PDF خراب/رمزدار، عمر فایل بزرگ و ظرفیت روی hardware هدف.
- امضای Authenticode و سازمان/ناشر فقط پس از تهیه گواهی واقعی؛ در این نسخه امضا وجود ندارد.

## تصمیم نهایی

نسخه در طبقهٔ **DEMO_READY** برای نمایش مهندسی کنترل‌شده قرار می‌گیرد. **DISTRIBUTION_READY** و **ACADEMICALLY_VALIDATED** نیست. نتایج عمومی detector ادعای اعتبار برای دانشگاه آزاد یا نویسندگی قطعی ایجاد نمی‌کنند. checksumهای نسخهٔ نهایی در `release/Phase5_Final_Delivery/SHA256SUMS.txt` هستند.
