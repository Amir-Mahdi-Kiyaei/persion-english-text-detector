# نتایج آزمون Phase 2

محیط اجرا: Windows 11، Python 3.12.10، PowerShell و PyQt5. اجرای کامل پس از تغییرهای اصلی در ۲۴ نوامبر ۲۰۲۶:

```text
python -m pytest -q -rs
64 passed, 2 skipped in 40.38s
```

دو skip در `tests/test_article_services.py` برای بررسی وابسته به `c2pa` هستند؛ package اختیاری در interpreter فعال نصب نیست. این‌ها failure نیستند و آزمون‌های دیگر C2PA را با fake verifier پوشش می‌دهند.

آزمون‌های جدید Repository شامل این مواردند:

- بستن/بازکردن SQLite و بازیابی گزارش بدون متن قطعه؛ ذخیره وضعیت و یادداشت بازبین.
- نبود متن کامل و مسیر کامل ورودی در فایل پایگاه و محدودشدن نام منبع به basename.
- فیلتر تاریخ، زبان، وضعیت، جست‌وجوی escape‌شده و حذف انتخابی/گروهی.
- migration از schema v1 به v2 و پیام محدود برای گزارش خراب.

آزمون رابط، بازکردن گزارش پس از ساخت پنجره جدید، نبود متن سند آرشیوی، clipboard شناسه فنی، حذف تأییدشده تاریخچه و metadata صف دسته‌ای را بررسی می‌کند. آزمون‌های قبلی export JSON/PDF، redaction، پردازش و retry حفظ شدند.

`python -m compileall -q src ui tests` موفق بود. `git diff --check` بدون خطای whitespace برای فایل tracked جاری بود؛ از آنجا که کد پایه در checkout به صورت untracked تحویل شده، `git diff` به‌تنهایی آن فایل‌ها را اسکن نمی‌کند. `ruff check src ui tests` اجرا نشد چون Ruff در interpreter فعال نصب نیست.

Baseline Phase 1 ثبت‌شده پیش از این فاز: ۵۸ موفق و ۲ skip. آزمون Phase 2 در همین checkout: ۶۴ موفق و ۲ skip.
