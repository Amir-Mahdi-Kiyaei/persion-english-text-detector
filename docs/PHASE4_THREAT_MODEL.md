# مدل تهدید و مرزهای اعتماد

## مرزها و دارایی‌ها

- **ورودی غیرقابل اعتماد:** PDF/DOCX/TXT محلی، ZIP/XML، metadata، روابط خارجی، رشته‌های متن، تصاویر، آرشیو و مدل‌های `.joblib`.
- **اعتمادهای محلی:** سورس نصب‌شده، `config/model_registry.json`، تنظیمات محلی، Python و کتابخانه‌های نصب‌شده. hash از artifact محافظت می‌کند تا زمانی که خود trust root عوض نشده باشد؛ این برنامه sandbox ویندوز یا امضای دیجیتال manifest ندارد.
- **داده حساس:** مقاله اصلی، مسیر/name فایل، SHA-256، metadata، یادداشت بازبین، نتیجه و manifest تماس‌ها.
- **سطح خروجی:** SQLite در پوشه per-user، فایل‌های گزارش در مسیر انتخاب‌شده کاربر، حافظه worker و temporary directoryهای کوتاه‌عمر.
- **مدل اجرا:** برنامه محلی، یک کاربر/یک میزبان، صف batch یک worker ترتیبی؛ دسترسی kernel برابر همان کاربر است. مهاجم با دسترسی اجرای کد/نوشتن در پوشه برنامه می‌تواند از مرزهای همین حساب عبور کند.

## تهدید، کنترل و ریسک باقی‌مانده

| تهدید | کنترل حاضر/Phase 4 | محدودیت یا ریسک باقی‌مانده |
|---|---|---|
| PDF خراب، حلقه ساختار، فایل بسیار بزرگ، صفحات زیاد یا stream فشرده | تشخیص signature/extension، سقف ورودی ۱۰ MiB پیش‌فرض، ۳۰۰ صفحه، حدود ۲ میلیون نویسه، سقف stream/output، timeout و PDF در subprocess با argv ثابت؛ در POSIX RLIMIT_AS و در Windows Job Object با سقف ۵۱۲ MiB/kill-on-close به کار می‌رود؛ تست Windows فرایند ۱۲۸ MiB را زیر limit آزمایشی ۹۶ MiB متوقف کرد | worker sandbox/low-integrity نیست و همان دسترسی حساب کاربر را دارد؛ peak RSS child در benchmark اندازه‌گیری نشد؛ pypdf فعال از pin lock قدیمی‌تر است |
| DOCX archive/zip bomb، path داخل ZIP، ماکرو، XML entity و رابطه خارجی | سقف ۲۰۰۰ عضو، ۱۲ MiB عضو، ۴۰ MiB بازشده، compression ratio ۲۵۰، duplicate/absolute/`..`/backslash رد می‌شود، DOCTYPE/entity رد می‌شود، macro رد می‌شود، ZIP در حافظه باز می‌شود، external relationship به شبکه resolve نمی‌شود | `python-docx`/lxml در فرایند UI و با سقف زمان تعاونی اجرا می‌شود؛ DTD/schemaهای پیچیده خارج از fixture کامل پوشش داده نشده‌اند |
| فایل با پسوند جعلی، symlink یا تعویض فایل هنگام خواندن | signature محتوا با پسوند تطبیق می‌شود؛ symlink پایانی رد؛ device/inode قبل و بعد از بازشدن مقایسه و تغییر اندازه/mtime حین snapshot خطا می‌دهد؛ فرایند provenance دوباره hash snapshot را می‌سنجد | تست symlink به دلیل مجوز حساب ویندوز اجرا نشد؛ بازدارنده کامل reparse pointهای همه ancestorها یا تغییر خصمانه در سطح kernel نیست |
| متن سند به HTML/JavaScript یا URL تعبیه‌شده تبدیل شود | متن HTML در `render_html` escape می‌شود؛ HTML self-contained است، resource/URL کاربر را fetch نمی‌کند؛ PDF از همان HTML escape‌شده ساخته می‌شود؛ test متن script/img را کنترل می‌کند | بازکردن دستی فایل خروجی در مرورگر یا واردکردن آن به ابزار دیگر خارج از کنترل برنامه است |
| CSV formula injection | فیلد string با `=`, `+`, `-`, `@` پس از whitespace با apostrophe prefix می‌گیرد؛ مقادیر خام segment score منتشر نمی‌شوند | رفتار بعضی spreadsheetها ممکن است متفاوت باشد؛ CSV متن قابل اعتماد/امضاشده نیست |
| overwrite گزارش یا symlink مقصد | UI در صورت وجود فایل/لینک مقصد، نام فایل را نشان می‌دهد و تأیید جایگزینی می‌خواهد؛ محتوای JSON/TXT/CSV/HTML ابتدا در temp همان پوشه نوشته و atomically replace می‌شود؛ PDF نیز temp محلی دارد | dialog در فاصله پرسش تا جایگزینی در برابر race یک پردازش محلی هم‌سطح کاربر تضمین کامل نمی‌دهد؛ مستقیم‌خواننده APIهای export باید مسیر را آگاهانه انتخاب کند |
| کد اجرایی از pickle/joblib | default registry فقط baseline hash ثابت را مجاز می‌کند؛ بایت مدل تا بررسی SHA و metadata/version خوانده و سپس از `BytesIO` deserialize می‌شود؛ test شکست hash قبل deserialize دارد | مدل عمداً pin‌شده در تنظیمات اعتماد صریح کاربر است؛ تغییر malicious تنظیمات/registry توسط فرایندی با دسترسی نوشتن به همان حساب در مرز اعتماد قرار می‌گیرد؛ hash بدون امضای ناشر authenticity کامل نیست |
| command injection از Tesseract/ExifTool/C2PA | argv جدا از shell، مسیر باینری محلی absolute، timeout، سقف stdout، `stderr=DEVNULL`، `-config ""` برای ExifTool، temp snapshot با hash؛ OCR فقط در صورت تنظیم مسیر و داده زبان | ابزارها در sandbox جدا اجرا نمی‌شوند؛ Tesseract واقعی در این میزبان نصب/آزموده نشد؛ C2PA اختیاری بود |
| برقراری تماس شبکه/بارگذاری URL | grep سورس runtime درخواست HTTP/socket client نشان نداد؛ inference، parsing، provenance محلی‌اند؛ `--offline` و تست socket-deny برای تحلیل/خروجی و رابطه خارجی DOCX وجود دارد؛ C2PA remote lookup غیرفعال | Windows firewall trace/proxy/network monitor هنگام اجرای GUI واقعی ثبت نشد؛ ابزارهای محلی کاربر می‌توانند خارج از برنامه شبکه داشته باشند |
| خواندن SQLite توسط حساب دیگر، پاک‌سازی یا فساد DB | مسیر per-user در LocalAppData/XDG data؛ متن کامل و full path ذخیره نمی‌شود؛ transaction، WAL، `synchronous=FULL`، `secure_delete=ON`، logical deletion و checkpoint؛ migration v4 اتمیک/تست rollback؛ گزارش DB خراب error محدود می‌دهد | SQLite رمزنگاری نشده؛ ACL اختصاصی Windows ساخته/ممیزی نشده و به ACL پیش‌فرض profile تکیه می‌کند؛ retention خودکار ندارد؛ حذف secure از SSD، backup، WAL snapshot یا recovery تضمین نمی‌شود؛ backup خودکار migration ساخته نمی‌شود |
| ثبت path/متن در log/crash output | برنامه log خام سند/متن را عمداً ثبت نمی‌کند؛ خطاهای UI عمومی/فارسی‌اند؛ workerها متن را در exception نشان نمی‌دهند؛ history حداقل‌سازی شده | stdlib logging startup فعال است، dump خارج از برنامه/Crash reporter خارجی کنترل نشده؛ manifest محلی تماس خصوصی دارد و نباید export/Git شود |
| dependency supply chain/known CVE | version package ثبت و `pip check` اجرا شد؛ CI workflow upstream دارای Ruff و pip-audit است | Ruff و pip-audit روی interpreter جاری نصب نبودند و offline scanner اجرا نشد؛ hash/pin lock با محیط فعال کامل منطبق نیست؛ نسخه‌های native Qt/Poppler/Tesseract و مجوز بازتوزیع باید Phase 5 بررسی شوند |

## سیاست نگه‌داری داده

- پیش‌فرض history فقط structured result، نام پایه فایل و hash را نگه می‌دارد؛ body متن، segment متن و مسیر کامل فایل در SQLite ذخیره نمی‌شود. یادداشت بازبین ممکن است اطلاعات شخصی داشته باشد و حداکثر ۲۰۰۰ نویسه است.
- SQLite **رمزنگاری‌نشده** است. `secure_delete`, WAL checkpoint و file permission معادل رمزنگاری نیستند.
- retention خودکار وجود ندارد. کاربر با UI می‌تواند رکوردها را حذف کند. حذف logical، erasure رسانه/backup نیست.
- parser PDF با stdin به فرایند فرزند می‌دهد؛ فایل اصلی در temp ذخیره نمی‌شود. provenance temp snapshot کوتاه‌عمر دارد و `TemporaryDirectory` پاک می‌کند. benchmark ثبت کرد reader در مسیر بدون OCR/C2PA فایل اضافه‌ای در fixture workspace نساخت؛ OS-level temp tree پایش فراگیر نشد.
- گزارش‌ها فقط با اقدام کاربر در مقصد انتخابی نوشته می‌شوند؛ نام سند، metadata، یادداشت یا شناسه در خروجی غیر-redacted می‌تواند شناسایی‌پذیر باشد. گزینه redaction باید برای ارائه بیرونی روشن بماند.

## offline verification

`python -m training.benchmark_desktop --offline` و تست‌های `tests/test_phase4_security.py` socketهای Python را deny می‌کنند. اجرای offline به معنی firewall deny-all یا بررسی packet-level نیست؛ آن آزمون روی میزبان انجام نشد و در readiness با همین دامنه ذکر شده است.
