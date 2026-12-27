# آزمون و بازسازی محیط

خط مبنای Windows x64 روی Python 3.12.10 ثبت شده است. `requirements-win-py312.lock` نسخه‌های مستقیم و گذرای فعال در این محیط را از `importlib.metadata` و markerهای بسته‌ها ثبت می‌کند. این lock مربوط به Windows x64 و Python 3.12 است. نصب Linux از رنج‌های `requirements.txt` حل می‌شود.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-win-py312.lock
.\.venv\Scripts\python.exe -m pip check
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = Join-Path $env:WINDIR 'Fonts'
.\.venv\Scripts\python.exe -m pytest -q -rs
```

در محیط تمیز Windows، هر ۴۵ نسخه با lock مطابقت داشتند و `pip check` موفق بود. مجموعه نهایی پایه ۵۸ موفق و ۲ skip داشت. هر دو skip مربوط به نصب‌نبودن C2PA اختیاری بودند. با `c2pa-python 0.39.0` در مسیر آزمایشی جدا، ۶۰ تست موفق شدند.

برای نصب آفلاین Windows، اپراتور wheelhouse را روی محیط Windows x64/Python 3.12 از فهرست نسخه‌های ثبت‌شده تهیه می‌کند.

```powershell
python -m pip wheel --wheel-dir X:/reviewed-wheelhouse -r requirements.txt -c requirements-win-py312.lock
python -m pip install --no-index --find-links X:/reviewed-wheelhouse -r requirements.txt -c requirements-win-py312.lock
```

ماتریس GitHub Actions اجراهای Windows و Ubuntu با Python 3.12، تست آفلاین Qt، `pip check`، Ruff و اسکن advisories را تعریف می‌کند. Ruff با مجموعه قواعد `E4,E7,E9,F` اجرا شد و موفق بود. ساختار YAML بررسی شد. اجرای Ubuntu و workflow راه دور در انتظار runner است.

در ممیزی اولیه lock، `pip-audit 2.10.1` روی pypdf 6.21.2 هفت advisory و روی pytest 8.4.2 یک advisory با دو ردیف گزارش کرد. pypdf به 6.21.4 و pytest به 9.0.3 به‌روزرسانی شدند. اسکن lock اصلاح‌شده و اسکن جداگانه `requirements-provenance.txt` advisory شناخته‌شده‌ای گزارش نکردند. این اسکن بسته‌های Python فهرست‌شده را از پایگاه advisory بررسی می‌کند. پوشش کتابخانه‌های بومی، parserهای خارجی و اسکن کد وابسته به آزمون‌های مستقل است. [انتشار pypdf 6.21.4](https://github.com/py-pdf/pypdf/releases/tag/6.21.4) [انتشار pytest 9.0.3](https://pypi.org/project/pytest/9.0.3/)

نصب وابستگی و اسکن advisory در ماشین توسعه یا CI ممکن است به شبکه نیاز داشته باشد. پردازش سند و test کاربردی پس از نصب از مسیرهای محلی اجرا می‌شوند. هیچ داده سند در ورودی اسکن وابستگی وجود ندارد.
