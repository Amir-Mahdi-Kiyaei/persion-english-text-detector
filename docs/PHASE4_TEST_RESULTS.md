# نتایج آزمون Phase 4

آخرین بازاجرای کامل: ۲۴ نوامبر ۲۰۲۶، همان checkout Windows موجود؛ نه venv تازه. هیچ داده مقاله دانشگاهی وارد آزمون نشد.

## Regression suite

| فرمان | نتیجه واقعی |
|---|---|
| `python -m pytest -q -rs` | **۹۹ passed، ۳ skipped، ۰ failed، ۱۸٫۴۹ s** |
| `python -m compileall -q src ui tests training` | exit code 0 |
| `python -m pip check` | `No broken requirements found.` |
| `git diff --check` | خطای whitespace گزارش نشد؛ فقط هشدار Git درباره تبدیل LF به CRLF برای README موجود بود |
| `python -m training.benchmark_desktop --help` | گزینه‌های CLI/benchmark در دسترس بود، exit code 0 |
| `python -m training.validate_pilot_manifest --help` | CLI حاکمیت در دسترس بود، exit code 0 |
| `python -m training.validate_pilot_import --help` | CLI metadata-only import preflight در دسترس بود، exit code 0 |
| `python -m pytest -q tests/test_pilot_manifest.py -rs` | ۶ passed؛ manifest پیش‌نویس، شروط approval، مسیر/پسوند/نامعتبر بودن ورودی پوشش داده شد |
| `python -m training.benchmark_desktop --offline --queue-sizes 1,3,5,10,30 --output-json docs/assets/phase4/benchmark.json --output-csv docs/assets/phase4/benchmark.csv` | exit code 0؛ صف‌ها و ۳۰ سند synthetic اجرا شدند؛ تمام رکوردها `analyzed`، socket guard روشن |
| `python -m training.benchmark_desktop --offline --startup-only --output-json docs/assets/phase4/startup.json` | exit code 0؛ Qt offscreen ready measurement ثبت شد |
| `python -m training.capture_ui_review --output-dir docs/assets/phase4/ui` | ۱۲ screenshot واقعی PyQt5، در ۳ اندازه منطقی × ۲ تم × صفحه گزارش/بازرس، تولید شد |

دو تست focused برای PDF فارسی بعد از اصلاح fixture هم اجرا شدند؛ در اجرای نهایی full suite همان تست **passed** است. تصاویر شامل محتوای synthetic هستند؛ سه نماینده به‌صورت دستی بازبینی شدند: inspector روشن ۱۰۲۴×۷۶۸، report تیره ۱۰۲۴×۷۶۸، inspector تیره ۱۳۶۶×۷۶۸.

## Skipها

1. `tests/test_article_services.py:168`: وابستگی اختیاری `c2pa` نصب نبود.
2. `tests/test_article_services.py:198`: وابستگی اختیاری `c2pa` نصب نبود.
3. `tests/test_phase4_security.py:57`: حساب Windows فعلی مجوز ساخت symlink برای تست ندارد.

این موارد failure نیستند. آزمون حافظه PDF worker روی Windows اجرا شد و worker آزمایشی که از cap کوچک‌ترِ تست عبور کرد متوقف شد.

## محیط و baseline

- Windows 11 build 26300، Python 3.12.10، PyQt5 5.15.11، pytest 8.4.2، pypdf 6.21.2، python-docx 1.2.0، scikit-learn 1.9.1، NumPy 2.5.4، joblib 1.6.0، Hazm 0.12.1.
- baseline پیش از تغییر Phase 4: **۷۷ passed، ۲ skipped، ۰ failed، ۳۱٫۷۰ s**؛ دو skip C2PA.
- SHA-256 baselineها قبل از اجرا با `config/model_registry.json` منطبق بودند: FA `fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f`; EN `efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca`.
- lock ویندوز با محیط فعال دقیقاً یکی نیست: pypdf lock=`6.21.4`, active=`6.21.2`; قید pytest پایه `>=9.0.3`, active=`8.4.2`. `pip check` سلامت dependency graph فعلی را نشان می‌دهد، نه انطباق با lock.

## بررسی‌هایی که ابزار/محیط نداشتند

- `ruff`, `pip-audit`, `pyinstaller` و `pyinstaller-hooks-contrib` نصب/قابل اجرا نبودند؛ wheel آفلاین در cache موجود نبود و نصب شبکه‌ای انجام نشد. بنابراین lint تخصصی، vulnerability scan و packaging preflight اجرا نشدند.
- repository در این checkout فایل `pyproject.toml`, `setup.py`, `setup.cfg` یا PyInstaller `.spec` ندارد؛ executable packaging در Phase 5 است.
- نصب clean Windows، حساب تازه بدون admin، Windows Firewall packet capture، physical DPI/multi-monitor, screen reader, OCR Tesseract بومی و ExifTool/C2PA اختیاری اجرا نشدند.
- `pypdf`, pytest, SQLite و Python integration tests از همین working interpreter استفاده کردند؛ تست عایق clean venv انجام نشد.
- پرشدن واقعی دیسک، بستن اجباری برنامه در میانه کار (بیرون از cooperative cancel)، ACL revoke واقعی و recovery از خرابی فیزیکی DB شبیه‌سازی نشد. خطای export به مقصد نامعتبر و cancellation همکاری‌محور آزموده شدند.
- نام بسیار بلند Unicode، هر حالت focus/keyboard در همه ۱۲ screenshot و کل کاتالوگ مشکلات PDF واقعی به‌صورت جامع پوشش داده نشده‌اند؛ تست‌های موجود، اندازه‌ها و مسیرهای منتخب را پوشش می‌دهند.

## دامنه

این نتایج correctness مهندسی روی کد و fixtureهای حاضر را می‌سنجند. **۹۶ آزمون موفق شواهد دقت علمی، منشأ نویسندگی یا صلاحیت دانشگاهی detector نیستند.**
