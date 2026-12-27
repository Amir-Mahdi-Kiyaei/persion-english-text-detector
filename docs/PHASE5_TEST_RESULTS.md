# نتایج آزمون Phase 5

تاریخ اجرا: ۲۴ نوامبر ۲۰۲۶. محیط build/test: Windows 11 x64 (build 26300)، Python 3.12.10، محیط مجازی قفل‌شده؛ نسخه نهایی محصول 0.1.0 با کانال `professor-demo`. این گزارش نتیجه مهندسی است و اعتبار علمی را اثبات نمی‌کند.

## اجرای نهایی خودکار

| آزمون | فرمان/روش | نتیجه |
|---|---|---|
| Regression کامل | `python -m pytest -q -rs` با Python محیط قفل‌شده | **103 passed، 3 skipped، 0 failed**؛ 55.44 ثانیه |
| بررسی وابستگی‌ها | `python -m pip check` در محیط قفل‌شده | **PASS**؛ No broken requirements found |
| نحو فایل‌های پروژه | `python -m compileall -q src ui tests training app.py` | **PASS** |
| self-test منبع | `python app.py --release-self-test-json release/Source-Self-Test-Final.json` با Qt offscreen | **PASS**؛ دو مدل و hash، سه fixture، startup پنجره PyQt5، SQLite و پنج خروجی گزارش |
| self-test بستهٔ Windows | `scripts/verify_release.ps1` | **PASS**؛ PEهای AMD64، metadata نسخهٔ 0.1.0، runtime و دو مدل کنترل شدند؛ 17 check گذشت |
| اجرای تعاملی build بسته‌شده | اجرای EXE و مشاهدهٔ نمای کلی و Settings/Diagnostics | **PASS**؛ نسخهٔ محصول، hash مدل، وضعیت OCR/C2PA/ExifTool و افشای SQLite دیده شد؛ فقط همان میزبان |
| PDF مستندات | تولید با `scripts/render_release_pdfs.py`، `pdfinfo` و `pdftoppm` | **PASS**؛ چهار PDF و همهٔ 10 صفحه به PNG تبدیل و بازبینی بصری شدند؛ نمونهٔ مسیر به بلوک LTR اصلاح شد |
| استخراج ZIP در مسیر فارسی و دارای فاصله | `Expand-Archive` و سپس `scripts/verify_release.ps1` از مسیر استخراج‌شده | **PASS**؛ پوشهٔ تصادفی تازه با حروف فارسی/فاصله؛ 17 check self-test و PE x64 گذشتند |
| یکپارچگی archive | SHA-256 بیرونی و manifest درونی | **PASS**؛ checksum بیرونی **2/2** و فایل‌های package **2581/2581**؛ آرشیو نهایی پس از استخراج و اجرای آزمون بررسی شد |
| نمایش پنجره پس از استخراج | Computer Use روی فایل استخراج‌شده | process و پنجره ثبت شدند، اما API فعال‌سازی/تصویر صفحه دو بار خطا داد؛ screenshot واقعی از پنجرهٔ استخراج‌شده **NOT_TESTED** |

### Skipها

1. `tests/test_article_services.py:168`: بسته اختیاری `c2pa` نصب نیست؛ آزمون verifier واقعی اجرا نشد.
2. `tests/test_article_services.py:198`: بسته اختیاری `c2pa` نصب نیست؛ آزمون verifier واقعی اجرا نشد.
3. `tests/test_phase4_security.py:57`: حساب Windows اجازه ایجاد symbolic link آزمایشی ندارد.

این موارد شکست آزمون محسوب نمی‌شوند؛ اما پشتیبانی/اعتبار C2PA و رفتار symlink در این سناریوها تأیید نشده است.

## دامنه self-test بسته

اسکریپت `src/release_self_test.py` به‌صورت محلی و در پوشه موقت اجرا می‌شود. موارد زیر را کنترل می‌کند:

- وجود فایل‌های synthetic فارسی TXT، انگلیسی DOCX و انگلیسی PDF و استخراج دست‌کم ۹۰ واژه از هر کدام.
- بارگذاری مدل فارسی و انگلیسی و تطبیق SHA-256 با registry مورد اعتماد.
- اجرای تحلیل روی هر سه ورودی و startup تمام ۹ صفحهٔ رابط PyQt5.
- round-trip تاریخچه در SQLite موقت.
- تولید و بررسی غیرخالی بودن JSON، TXT، CSV، HTML و PDF؛ بررسی redaction نام فایل در JSON.

این fixtureها ساختگی‌اند و برای سنجش دقت یا اعتبار مدل استفاده نشده‌اند. self-test بسته شبکهٔ سیستم‌عامل، OCR واقعی، امضای C2PA، فایل خراب/رمزدار، migration روی تاریخچه واقعی کاربر یا Windows پاک را شبیه‌سازی نمی‌کند.

## بررسی تعاملی و بسته‌بندی

- پنجرهٔ واقعی PyQt5 در build بسته‌شده باز شد؛ عنوان محصول و صفحه‌های نمای کلی و تنظیمات/Diagnostics دیده شدند. وضعیت‌های مدل، نسخه‌ها، مسیرهای OCR، نبود C2PA/ExifTool و افشای SQLite رمزنگاری‌نشده نمایش داده شد.
- بازبینی بصری دستی فقط روی نمای واقعی موجود انجام شد؛ آزمون DPI سخت‌افزاری 100/125/150 درصد یا screen reader نبود. پوشش screenshotهای مرحله چهارم و محدودیت‌های آن در `PHASE4_TEST_RESULTS.md` و `PHASE4_UI_ACCESSIBILITY_REVIEW.md` ثبت شده است.
- تطبیق فایل‌های PE با معماری AMD64 و metadata نسخه، وجود runtime و مدل‌ها و اجرای 17 check خودآزمایی روی بسته **PASS** شد.
- ZIP نهایی در پوشهٔ تصادفی تازه دارای فاصله و نویسه‌های فارسی استخراج شد؛ از همان پوشه PE x64، 17 check self-test و 2581 hash داخلی **PASS** شدند. SHA-256 هر دو ZIP با `SHA256SUMS.txt` تطبیق داشت.
- static scan کد اجرایی هیچ Qwen، OpenAI/API، HTTP client، telemetry یا updater پیدا نکرد. نام وابستگی‌های transitive/اختیاری در lock/license inventory وجود دارد، اما PyInstaller آن‌ها را در باینری حذف می‌کند؛ firewall/packet capture اجرا نشد.
- محیط سیستم Windows 11 واقعی است اما VM/حساب تمیز بدون Python نیست. وجود Python در میزبان مانع نتیجه‌گیری قطعی درباره اجرای clean-machine می‌شود.
- آزمون firewall/packet capture و خاموش‌کردن شبکه اجرا نشده است؛ بررسی منبع/بسته به‌تنهایی جای آزمون offline سیستم‌عامل را نمی‌گیرد.
- OCR، ExifTool و C2PA در binary همراه نیستند. استخراج متنی PDF و DOCX بدون OCR در self-test پوشش داده می‌شود.

## ارزیابی‌های مرحله پیشین

گزارش Phase 4 ثبت کرده است: **99 passed، 3 skipped، 0 failed**؛ benchmark آفلاین با ۳۰ ورودی ساختگی و UI smokeهای منتخب اجرا شدند. همان گزارش محدودیت‌های CPU/RAM، صف ترتیبی، OCR، C2PA، شبکهٔ سیستم‌عامل و clean install را توضیح می‌دهد. جزئیات در `PHASE4_TEST_RESULTS.md` و `PHASE4_PERFORMANCE_REPORT.md` است.

## خارج از دامنهٔ آزمون

- corpus مستقل، مجاز و نماینده از مقاله‌های واقعی دانشگاهی وجود نداشت؛ هیچ معیار جدید علمی تولید نشده است.
- آزمون clean Windows، Windows 10 جداگانه، حساب non-admin تازه، شبکهٔ مسدود، performance روی دستگاه کم‌منبع، OCR، ExifTool و C2PA انجام نشد.
- lint/vulnerability scanner مستقل در محیط قفل‌شده نصب/پیکربندی نشده است؛ `pip check` بررسی آسیب‌پذیری امنیتی نیست.
- پنجرهٔ واقعی و خودآزمایی‌ها در همین Windows میزبان اجرا شدند؛ این کار جای پذیرش رسمی روی رایانه استاد را نمی‌گیرد.
