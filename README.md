# سامانه محلی تحلیل مقالات دانشگاهی

برنامه دسکتاپ PyQt5 برای مقاله فارسی و انگلیسی. شواهد منشأ فایل، شباهت آماری سبک متن و بررسی قاعده‌محور ساختار و ارجاع‌ها هرکدام بخش مستقلی در گزارش دارند. استفاده دانشگاهی به بازبینی سند اصلی و نظر داور انسانی نیاز دارد.

نسخهٔ ۰٫۴٫۰ مدل فارسی و انگلیسی را با نمونه‌های داستانی، مکالمه و نوشتار عمومی آموزش می‌دهد. در گزارش، برچسب مدل، امتیاز و آستانهٔ تصمیم از ۳۵ واژه به بالا دیده می‌شود. [روش و آزمون نسخهٔ جدید](docs/GENRE_MODELS_FA.md)

## اجرا

آزمایش این نسخه با Python 3.12 روی Windows 11 انجام شد. فایل lock مخصوص این محیط است. برای نصب آفلاین از wheelhouse تأییدشده استفاده کنید. [جزئیات نسخه‌ها و نصب آفلاین](docs/QA_AND_DEPENDENCIES.md)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-win-py312.lock
python app.py
```

در Linux، در محیط مجازی با `python -m pip install -r requirements.txt` نصب کنید. پردازش سند در برنامه محلی است. نصب عادی وابستگی‌ها می‌تواند به مخزن بسته متصل شود و نصب آفلاین مسیر جداگانه دارد.

## کار با برنامه

1. در «تحلیل جدید» فایل متن‌دار PDF، DOCX، TXT یا متن چسبانده‌شده وارد کنید. پیش‌خوانی فایل، وضعیت استخراج، زبان و بخش‌های شناسایی‌شده را نشان می‌دهد. انتخاب دسته‌ای تا ۱۰ فایل، آن‌ها را به ترتیب در صف محلی پردازش می‌کند.
2. گزینه‌های تحلیل را انتخاب کنید. اگر PDF اسکن‌شده است، در تنظیمات به نسخه محلی Tesseract، داده `fas+eng` و `pdftoppm` نیاز دارید. متن OCR در پیش‌نمایش مشخص است و از طبقه‌بند آماری کنار گذاشته می‌شود. [قالب‌ها و محدودیت استخراج](docs/DOCUMENT_INGESTION.md)
3. محدودیت‌ها و شواهد هر کارت را بخوانید. «بازرس سند» گزارش‌های محلی و متن استخراج‌شدهٔ همین نشست را در سه پنل نشان می‌دهد. برای گزارش قدیمی، فایل اصلی را دوباره انتخاب کنید؛ متن مقاله در تاریخچه ذخیره نمی‌شود. نظر و وضعیت بازبینی در گزارش محلی می‌ماند.
4. خروجی محلی JSON، TXT، CSV قطعه‌ها، HTML یا PDF بگیرید. گزینه ناشناس‌سازی نام فایل، مقادیر مشاهده‌شده متادیتا و یادداشت داور را در خروجی حذف می‌کند. هش فایل برای تطبیق گزارش باقی می‌ماند. برای اشتراک‌گذاری خارج از تیم، محتوای خروجی را قبل از ارسال بررسی کنید. [راهنمای گزارش و شواهد](docs/PROVENANCE_AND_REPORTS.md)

تاریخچه گزارش‌ها در SQLite محلی داخل پوشه داده‌های کاربر ذخیره می‌شود (در Windows زیر `%LOCALAPPDATA%\PersianAIArticleInspector\analysis_history.sqlite3`). متن کامل، متن قطعه‌ها و مسیر کامل فایل مقاله ذخیره نمی‌شوند؛ نام فایل، hash و نتایج ساختاریافته نگه‌داری می‌شوند. SQLite معمولی رمزنگاری‌شده نیست. سابقه‌های انتخابی یا همه سابقه‌ها را می‌توان از داخل برنامه حذف کرد؛ این کار فایل اصلی مقاله را پاک نمی‌کند. حذف پایگاه، پاک‌سازی امن فیزیکی روی SSD یا نسخه‌های پشتیبان سیستم‌عامل را تضمین نمی‌کند. زنجیره رسیدهای منشأ فعلاً فقط در نشست جاری است. خروجی انتخابی کاربر روی مقصد دلخواه ذخیره می‌شود. آموزش از اسناد ورودی به تحلیل اجرا نمی‌شود.

## مدل و منشأ

- مدل‌های مرجع موجود در پوشه محلی `models` با داده عمومی فارسی و انگلیسی آموزش دیده‌اند. تشخیص در سطح سند در این دامنه دانشگاهی نامشخص می‌ماند و نتایج قطعه‌ها به‌صورت آزمایشی ارائه می‌شوند. مدل‌ها در Git قرار نگرفته‌اند. [ممیزی و بازتولید مدل مرجع](docs/BASELINE_AUDIT.md) [ارزیابی و کارت پژوهشی](docs/DETECTOR_RESEARCH.md)
- بارگذاری joblib با SHA-256 از قبل مورد اعتماد و نسخه سازگار کتابخانه انجام می‌شود. برای مدل سفارشی از فرایند آموزش محلی، SHA-256 معتبر هر زبان را در `trusted_model_hashes` در `config/settings.json` ثبت کنید. مدل نامعتبر، ناسازگار یا غایب در رابط به‌عنوان در دسترس نبودن نمایش داده می‌شود.
- مدل‌های فعال در [registry محلی](config/model_registry.json) baseline ثابت‌اند. آموزش از رابط یا CLI فقط در پوشه `models/candidates/` مدل کاندیدا می‌سازد و مدل فعال را بازنویسی یا خودکار trusted نمی‌کند. استفاده دانشگاهی به corpus مستقل و مجاز و بررسی انتشار نیاز دارد.
- متادیتای معمول سند یک مشاهده درباره فایل است. بررسی رمزنگاری C2PA و ExifTool اختیاری‌اند و با نصب و تنظیم صریح ابزار محلی در دسترس قرار می‌گیرند. [نصب و دامنه شواهد](docs/PROVENANCE_AND_REPORTS.md)
- در این نسخه ساختار مقاله، طول چکیده، وجود بخش روش، قالب DOI و سازگاری ارجاع شماره‌دار بررسی می‌شوند. داوری روش، خط استدلال و صحت منابع به ارزیاب انسانی نیاز دارند. [الگوی ارزیابی علمی](docs/ACADEMIC_RUBRIC.md)

## نگهداری و آزمون

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = Join-Path $env:WINDIR 'Fonts'
python -m pytest -q
```

ورودی دسکتاپ `app.py` است. تحلیل نسخه‌دار در `src/application.py` و تحلیل سازگار متن در `src/analysis_agent.py` قرار دارند. مرحله‌های اجرا، نتایج آزمون و کارهای وابسته به پایلوت در گزارش تغییرات آمده‌اند. [گزارش مراحل](docs/CHANGELOG_IMPLEMENTATION.md) [طراحی و کنترل کیفیت UI](docs/UI_UX_SPEC.md) [آمادگی پایلوت](docs/PILOT_AND_CAPACITY.md)

جزئیات تغییرهای این فاز در [پیاده‌سازی Phase 2](docs/PHASE2_IMPLEMENTATION.md)، [مرور تصویری UI](docs/PHASE2_UI_REVIEW.md)، [نتایج آزمون](docs/PHASE2_TEST_RESULTS.md) و [محدودیت‌های شناخته‌شده](docs/PHASE2_KNOWN_LIMITATIONS.md) هستند.

برای Phase 3، data policy و [فرهنگ داده](docs/DATA_DICTIONARY.md)، [پروتکل ارزیابی](docs/PHASE3_EVALUATION_PROTOCOL.md)، [مقایسه مدل](docs/PHASE3_MODEL_COMPARISON.md) و [محدودیت‌ها](docs/PHASE3_RISK_AND_LIMITATIONS_FA.md) را ببینید. مجموعه دانشگاهی مجاز در این checkout ارائه نشده است؛ بنابراین مدل دانشگاهی آموزش/فعال نشده و هیچ معیار دانشگاهی گزارش نمی‌شود. شروع اعتبارسنجی corpus محلی: `python training/validate_academic_dataset.py --help`.

Phase 4 hardening، manifesto محلی governance و benchmark آفلاین در [ممیزی ورود](docs/PHASE4_ENTRY_AUDIT.md)، [پروتکل پایلوت](docs/PHASE4_PILOT_PROTOCOL_FA.md)، [مدل تهدید](docs/PHASE4_THREAT_MODEL.md)، [امنیت/حریم خصوصی](docs/PHASE4_SECURITY_AND_PRIVACY_REPORT.md)، [QA استخراج](docs/PHASE4_EXTRACTION_QA.md)، [مرور UI](docs/PHASE4_UI_ACCESSIBILITY_REVIEW.md)، [عملکرد](docs/PHASE4_PERFORMANCE_REPORT.md)، [نتایج آزمون](docs/PHASE4_TEST_RESULTS.md)، [آمادگی پایلوت](docs/PHASE4_PILOT_READINESS.md) و [handoff Phase 5](docs/PHASE4_HANDOFF_TO_PHASE5.md) ثبت شده‌اند. برای بررسی governance واقعی، ابتدا manifest محلی را مطابق schema بسازید و اجرا کنید:

```powershell
python -m training.validate_pilot_manifest <مسیر-محلی-manifest.json>
python -m training.validate_pilot_import <مسیر-محلی-manifest.json> <فایل‌های-محلی.pdf/docx/txt>
python -m training.benchmark_desktop --offline --queue-sizes 1,3,5,10,30 --output-json phase4-benchmark.json --output-csv phase4-benchmark.csv
```

benchmark از fixture ساختگی استفاده می‌کند؛ throughput آن تخمین ظرفیت دانشگاهی یا کیفیت مدل نیست. گزارش Phase 4 نشان می‌دهد corpus دانشگاهی/تأیید نهادی برای اجرای فعلی موجود نبود.

## نسخهٔ نمایشی استاد — Phase 5

نسخهٔ Windows x64 onedir، راهنمای فارسی، فایل‌های synthetic demonstration، manifest بسته و نتایج self-test در پوشهٔ `release` ساخته می‌شوند. بسته را کامل استخراج کنید و `ArticleDetector\ArticleDetector.exe` را اجرا کنید؛ Python جداگانه نیاز نیست. ساخت از source checkout:

```powershell
.\scripts\build_windows.ps1
```

پس از آماده‌سازی `release\Sample-Articles` و `release\Documentation`، آزمون باینری با `scripts\verify_release.ps1` و آرشیوسازی با `scripts\package_release.py` انجام می‌شود. نصب وابستگی‌های زمان ساخت ممکن است به دسترسی مخزن Python نیاز داشته باشد؛ برنامهٔ بسته‌بندی‌شده برای تحلیل سند به API آنلاین یا Qwen متکی نیست.

وضعیت این نسخه Demo Ready با محدودیت است؛ آزمون clean Windows بدون Python، clearance بازتوزیع PyQt/Qt و مدل‌ها، امضای ناشر و اعتبارسنجی دانشگاهی در دسترس نیستند. جزئیات واقعی در [گزارش نهایی Phase 5](docs/PHASE5_FINAL_RELEASE_REPORT.md)، [محدودیت‌ها](docs/PHASE5_KNOWN_LIMITATIONS.md) و [وضعیت اعتبارسنجی](docs/VALIDATION_STATUS_FA.md) ثبت می‌شود.
