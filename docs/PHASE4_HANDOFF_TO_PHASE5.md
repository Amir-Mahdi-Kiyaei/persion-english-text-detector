# تحویل به Phase 5

Phase 4 آمادگی **نمایش مهندسی محدود** را روی محیط فعلی نشان داد. این بسته هنوز نصب‌کننده یا مجوز پایلوت نیست. کار Phase 5 باید از محیط clean و دامنه واقعی که مجاز شده است آغاز شود.

## کارهای لازم برای release ویندوز

1. یک Windows 11 VM/دستگاه تمیز، حساب عادی بدون admin و profile تازه بسازید. lock را در venv واقعی نصب کنید، ناسازگاری pypdf 6.21.2/6.21.4 و pytest فعال 8.4.2/قید حداقل 9.0.3 را حل و اجرای قفل‌شده را ثبت کنید.
2. packaging PyQt5 را برای platform plugins، Qt native DLLها، scikit-learn/NumPy، مدل‌های baseline و تنظیم مسیر resource بررسی کنید. شروع/خروج، import، inference، history، export، PDF و fallback اختیاری را روی نصب بسته‌بندی‌شده اجرا کنید.
3. پیش از bundling مدل و هر داده/fixture، مجوزهای مدل، source dataset و license بازتوزیع را تأیید و فایل‌های license/notice را همراه release قرار دهید. hash artifactها را به registry امن بسته متصل کنید؛ هیچ corpus واقعی یا secret وارد artifact نشود.
4. برای هر ابزار اختیاری (Tesseract و `fas+eng`, Poppler/pdftoppm, ExifTool, C2PA) binary/version/license/hash و نصب آفلاین را روشن کنید. گزینه missing/unavailable را روی bundle بدون آن ابزار نیز آزمایش کنید؛ دانلود خودکار هنگام اجرا اضافه نشود.
5. بسته و update را امضا کنید و رفتار آفلاین را با Windows firewall/ETW/proxy یا packet capture هنگام startup، import، inference، provenance و تمام exportها بسنجید. امضای ناشر و certificate rotation را مستند کنید.
6. Job Object ۵۱۲ MiB و `KILL_ON_JOB_CLOSE` را در دستگاه تمیز، worker failure، cancellation، parent exit و فشار حافظه آزمایش کنید. محدودیت‌ها باید در UI actionable باشند و crash یا job orphan باقی نماند.
7. آزمون UI روی نمایشگر حقیقی در ۱۰۲۴×۷۶۸، ۱۳۶۶×۷۶۸ و ۱۹۲۰×۱۰۸۰، DPI ۱۰۰/۱۲۵/۱۵۰٪، جابه‌جایی بین چندنمایشگر، keyboard-only، focus، screen reader و theme contrast را ثبت کنید. مسئله تراکم inspector در ۱۰۲۴×۷۶۸ را بازبینی کنید.
8. ترجیحاً schema SQLite را با مجوز نهادی مرور کنید. اگر داده حساس وارد می‌شود، تصمیم مکتوب retention/deletion، backup، دسترسی و encryption at rest/key management لازم است. پایگاه فعلی **unencrypted** است؛ ACL پیش‌فرض سیستم و `secure_delete` رمزنگاری نیستند.
9. توافق کنید آیا batch بعد از بستن برنامه باید ادامه پیدا کند. صف فعلی فقط در حافظه است و پس از restart باقی نمی‌ماند. اگر persistence خواسته شد، state transition، بازیابی/تکرار امن و duplicate idempotency را طراحی و آزمایش کنید.

## Gateهای علمی و governance قبل از پایلوت واقعی

- مسئول مجازکننده، حدود اختیار، تماس بازبین، داده/مجوز منبع، مبنای پردازش، رضایت یا مبنای قابل‌اعمال، توافق‌نامه، retention، deletion و reviewer training را در manifest واقعی محلی ثبت و مستقل تأیید کنید. manifest قابل‌ساخت نیست تا این مدارک واقعاً وجود داشته باشند.
- پیش از هر corpus intake، `python -m training.validate_pilot_import <manifest> <documents...>` را اجرا کنید. این preflight فقط status/ساختار governance و metadata مسیر/پسوند فایل را می‌سنجد و محتوا را نمی‌خواند؛ جای parser یا بررسی اصالت مدارک approval را نمی‌گیرد.
- corpus دانشگاهی دارای حق پردازش و gold labels مستقل را تعریف کنید؛ label evidence، نویسنده/منبع، split گروهی، contamination، sealed holdout و معیار FPR/abstention را طبق Phase 3 ثبت کنید.
- ارزیابی frozen روی holdout را با reviewer مستقل و intervalهای عدم‌قطعیت اجرا کنید. هیچ tuning روی test، مقالات عمومی دانلودی یا synthetic fixture انجام نشود. تا پایان این gate، نتیجه دانشگاهی و scope تشخیص نامشخص باقی بماند.
- روی اسناد مجاز و de-identified، extraction، OCR فارسی/انگلیسی، فونت/ستون/جدول/پاورقی و متوسط/بدترین resource را بازبینی کنید. synthetic benchmark Phase 4 معیار پذیرش علمی نیست.

## وضعیت فعلی برای handoff

Regression مهندسی روی checkout جاری PASS است. Engineering demo با fixture مصنوعی PASS محدود دارد. Offline OS-level، GUI hardware/DPI، clean Windows package، pilot capacity، governance و validation علمی BLOCKED می‌مانند. Phase 5 نباید این gateها را با scoreهای عمومی یا کیفیت ظاهری screenshot جایگزین کند.
