# گزارش اجرای برنامه

تغییرات روی همان checkout موجود انجام شدند. نام مخزن و ورودی PyQt5 حفظ شدند. مسیر تحلیل آماری استفاده‌های قدیمی از کلاس `AnalysisAgent` را می‌پذیرد. تغییرهای رفتار گزارش در این نسخه شامل حذف متن قطعه از صادرات پیش‌فرض، حذف احتمال مدل خارج از دامنه، و حذف تجمیع غیرمعتبر چند قطعه است.

| فاز | انجام شد | باقی‌مانده یا محدود | خطرات و وابستگی | آزمون | فایل‌های اصلی | commit پیشنهادی |
| --- | --- | --- | --- | --- | --- | --- |
| A · ممیزی و قرارداد | خواندن کد و محیط، بررسی QSS، ثبت هش/حجم و بازتولید آرتیفکت، V2 و سیاست بارگذاری | دسترسی به داده فقط در محیط بررسی ثبت شد | مدل‌های عمومی مناسب اثبات منشأ یا داوری دانشگاهی نیستند | خط مبنا ۱۳ موفق. بازتولید دو مدل با مطابقت هش و معیارها | `docs/BASELINE_AUDIT.md`، `docs/ARCHITECTURE_DECISIONS.md`، `src/result_v2.py` | `chore: baseline audit and architecture contracts` |
| B · دسکتاپ | طراحی RTL روشن و تیره، ۹ صفحه، پیش‌خوانی، وضعیت واقعی عملیات، بازرسی متن، تشخیص ابزار، بازبینی و تاریخچه نشست | نمایش چیدمان کامل صفحه اصلی PDF، نقش دانشگاهی، چندمانیتوره و آزمون واقعی DPI هر نمایشگر | Qt offscreen ویندوز به معرفی پوشه فونت نیاز دارد. خوانایی به فونت دستگاه وابسته است | smoke Qt و تصویر آزمایشی ۱۳۶۶×۷۶۸ و ۱۰۲۴×۶۴۰، چاپ native Windows | `ui/`، `app.py`، `docs/UI_UX_SPEC.md`، `tests/test_ui_smoke_inspector.py` | `feat(ui): redesign the PyQt5 analysis desktop` |
| C · ورود سند | PDF/DOCX/TXT/paste با محدودیت، بخش، هش، metadata، جداسازی OCR و استخراج opt-in تصویر | کیفیت OCR فارسی و خوانش PDF چندستونه در اسناد واقعی | Tesseract روی میزبان موجود نبود. استخراج مختصات و چیدمان در همه PDFها قابل اتکا نیست | RTL، دو ستون، اسکن مصنوعی، فایل خراب، فایل رمزدار و محدودیت‌ها. اجرای واقعی Poppler | `src/document_*.py`، `src/_document_pdf_worker.py`، `docs/DOCUMENT_INGESTION.md`، `tests/test_document_ingestion.py` | `feat(documents): bound and structure academic ingestion` |
| D · شواهد | PDF/DOCX metadata، C2PA با تفکیک سلامت امضا و اعتماد، ExifTool اختیاری، ظرفیت واترمارک، رسید نشست | اجرای ExifTool واقعی و منبع امضاشده دانشگاهی. detector اختصاصی همراه نسخه نیست | زنجیره در نشست است. لنگر اعتماد سازمانی به مدیریت مستقل نیاز دارد | verifier نسخه ۰٫۳۹٫۰ روی JPEG معتبر محلی، غیرمطمئن، دستکاری‌شده و PDF بدون manifest | `src/provenance.py`، `src/c2pa_worker.py`، `requirements-provenance.txt`، `tests/test_article_services.py` | `feat(provenance): add offline verification and receipts` |
| E · پژوهش تشخیص | split گروهی، ممیزی نشت، تحقیق مقایسه‌ای CPU، کالیبراسیون مستقل، سقف FPR، abstention، کارت داده/مدل و checksum | اعتبارسنجی مقاله دانشگاهی، آزمون تغییر دامنه روی مقاله واقعی و انتخاب مدل عملیاتی | داده مجاز دانشگاهی و داور مستقل لازم‌اند | بازپخش عمومی بدون tuning. FPR فارسی ۱۸ از ۱۴۰ و انگلیسی صفر از ۲۳۷ با محدوده امتناع. آزمون‌های جریان پژوهشی مصنوعی | `src/dataset_loader.py`، `src/evaluation.py`، `src/inference.py`، `training/`، `docs/DETECTOR_RESEARCH.md` | `feat(detector): add leakage-aware research and abstention` |
| F · ارزیابی علمی | الگوی ساختاری فارسی و انگلیسی، بررسی ارجاع و DOI، رابط ارزیاب محلی | ارزیابی معنایی و سنجش توافق دو داور دانشگاهی | نتیجه مقدماتی است. ارجاع نحوی اعتبار منبع را تعیین نمی‌کند | تشخیص بخش روش، حالت غیرقابل ارزیابی، DOI نامعتبر و ارجاع نامنطبق | `src/academic_quality.py`، `docs/ACADEMIC_RUBRIC.md` | `feat(academic): evaluate observable article structure` |
| G · گزارش و تاریخچه | JSON/TXT/CSV/HTML/PDF، ناشناس‌سازی، بازبینی و تاریخچه ماندگار SQLite | رمزنگاری سمت برنامه و retention نهادی | SQLite خام رمزنگاری نشده؛ متن و مسیر کامل سند ذخیره نمی‌شوند | ذخیره/بازیابی، migration v1→v2، فیلترها، حذف گروهی و آزمون عدم ذخیره متن | `src/history_repository.py`، `src/result_v2.py`، `ui/main_window.py` | `feat(history): persist privacy-minimized local reports` |
| H · دسته، شباهت و توسعه | صف محدود دسکتاپ، لغو و retry، مقایسه واژگانی اختیاری محلی، سنجش ظرفیت مصنوعی و طرح پایلوت | صف پایدار، RBAC، API، پنل وب، پایگاه داده مرکزی و نصب‌کننده امضاشده پس از پایلوت | سخت‌افزار و رفتار بار واقعی هنوز اندازه‌گیری نشده‌اند | جریان دسته با فایل صحیح و خراب، شباهت با فیلتر و تست ظرفیت | `ui/workers.py`، `src/similarity.py`، `training/benchmark_desktop.py`، `docs/PILOT_AND_CAPACITY.md` | `feat(desktop): add a bounded local batch queue` |

## Phase 3 — زیرساخت اعتبارسنجی و قفل ایمنی baseline

- پیش از تغییر، audit source، مدل‌ها، preprocessing، داده‌های محلی، پنجره UI، exports و تست‌ها انجام شد. baseline قبل از تغییر ۶۴ passed و ۲ skipped داشت؛ replay مدل و dataset عمومی بر اساس hash ثبت‌شده نیز انجام شد.
- manifest و schema JSON برای corpus پژوهشی افزوده شدند. validator آفلاین CSV/JSONL، منشأ و evidence برچسب، حداقل طول متن، hash فایل، split/duplicate audit و export محلی تبدیل‌شده را کنترل می‌کند.
- harness ارزیابی گزارش machine-readable/CSV/Markdown/HTML، معیارهای per-class و subgroup، FPR انسانی، abstention، ranking/calibration و bootstrap گروهی را تولید می‌کند. هیچ dataset دانشگاهی واقعی وارد نشده و candidate علمی فعال نشده است.
- مدل‌ها به allowlist baseline منتقل شدند؛ آموزش UI/CLI فقط candidate جدا می‌سازد. UI و گزارش‌ها برای مدل خارج از scope نامشخص می‌مانند. SQLite schema v3 وضعیت قدیمی را sanitize می‌کند.
- فایل‌ها و فرمان‌های آزمون، hardware benchmark و تعداد نهایی تست در `docs/PHASE3_TEST_RESULTS.md` ثبت شده‌اند.

بازبینی نهایی در محیط تمیز Windows با lock و C2PA اختیاری ۶۰ آزمون موفق داشت. دوازده سناریوی UI، تولید PDF و اندازه کوچک پنجره را پوشش دادند. بررسی منبع با Ruff طبق گزینه‌های CI و اعتبارسنجی YAML موفق بود. راهنمای نصب، اسکن وابستگی و وضعیت CI در [کنترل کیفیت و وابستگی‌ها](QA_AND_DEPENDENCIES.md) ثبت شده‌اند.

در Phase 2، رابط گزارش و تاریخچه بازطراحی و SQLite محلی با migration و حذف کاربر اضافه شد. آزمون کامل checkout فعلی: ۶۴ موفق و دو skip برای C2PA اختیاریِ نصب‌نشده، در ۴۰٫۳۸ ثانیه. در این مفسر `ruff` نصب نبود؛ `compileall` و اسکن whitespace فایل‌های تغییرکرده موفق بودند. بازبینی تصویری واقعی Qt در ۳ اندازه و هر دو تم انجام شد؛ [گزارش Phase 2](PHASE2_IMPLEMENTATION.md) و [محدودیت‌ها](PHASE2_KNOWN_LIMITATIONS.md) را ببینید.

فایل‌های از پیش موجود و رهگیری‌نشده کاربر در checkout باقی ماندند. وزن‌های مدل محلی و CSVهای خارج مخزن بازنشر نشدند.

## Phase 4 — امنیت و آمادگی نمایش مهندسی محدود

- وضعیت Phase 3 روی checkout بازتولید شد: ۷۷ موفق و دو skip C2PA؛ SHA-256 دو baseline از registry با فایل‌ها تطبیق داشت.
- تنظیمات نامعتبر/بیش‌ازحد بزرگ به مقادیر محدود برمی‌گردند؛ snapshot ورودی symlink و تغییر فایل در زمان خواندن را تا حد identity کنترل می‌کند؛ child processهای محلی در Windows Job Object با memory cap ۵۱۲ MiB اجرا می‌شوند.
- SQLite schema v4 برای ثبت idempotent نتیجه و rollback اتمیک migration افزوده شد. UI splitter بازرس را حفظ/بازنشانی می‌کند و قبل از جایگزینی فایل خروجی تأیید می‌گیرد.
- schema، validator manifest و metadata-only pilot-import preflight governance، protocol پایلوت، threat model، extraction QA، security/privacy، performance، screenshot review، readiness و handoff Phase 5 افزوده شدند.
- runner `training/benchmark_desktop.py` صف ترتیبی ۱/۳/۵/۱۰/۳۰، JSON/CSV، تفکیک PDF/DOCX/TXT و فارسی/انگلیسی، قفل socket آفلاین، p50/p95، زمان CPU/والد، peak RSS والد و startup Qt offscreen را ثبت می‌کند. ورودی‌های benchmark مصنوعی‌اند؛ گزارش نتیجه واقعی در `docs/PHASE4_PERFORMANCE_REPORT.md` است.
- هیچ corpus دانشگاهی، مجوز یا تأیید واقعی برای این اجرا ارائه نشد؛ model promotion و ادعای scientific validity انجام نشده است. SQLite همچنان رمزنگاری نشده است.
- آزمون نهایی checkout: ۹۹ passed و ۳ skipped (دو C2PA نصب‌نشده، یک symlink بدون privilege)، ۰ failed؛ `compileall` و `pip check` موفق. جزئیات در `docs/PHASE4_TEST_RESULTS.md`.
