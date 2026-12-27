# نتایج آزمون و سنجش Phase 3

تاریخ نهایی اجرا: ۲۴ نوامبر ۲۰۲۶. محیط Windows 11 build 26300، Python 3.12.10، PyQt5 offscreen؛ شرط فونت `QT_QPA_FONTDIR` روی Windows تنظیم شد.

## آزمون‌ها

| اجرا | دستور | نتیجه |
|---|---|---|
| baseline پیش از تغییر | `python -m pytest -q -rs` | ۶۴ passed، ۲ skipped، ۰ failed، ۵۴٫۷۱ ثانیه |
| نهایی پس از Phase 3 | `python -m compileall -q src ui tests training` | موفق |
| نهایی پس از Phase 3 | `python -m pytest -q -rs` | **۷۷ passed، ۲ skipped، ۰ failed، ۴۴٫۸۱ ثانیه** |
| پیش از اصلاح edge case | اجرای کامل پس از تغییرها | یک شکست status out-of-scope و ۷۴ موفق؛ edge case اصلاح و اجرای نهایی مجدد سبز شد |

دو skip نهایی در `tests/test_article_services.py` به آزمون‌های optional C2PA مربوط‌اند؛ package `c2pa` در interpreter فعال نصب نیست. این شکست محسوب نمی‌شود؛ verifierهای fake و رفتار unavailable در تست‌های دیگر پوشش داده می‌شوند.

پوشش جدید: hash-bound manifest و record-count، برچسب unresolved/mismatched، طول زیر ۳۵ واژه، CSV/JSONL import/export، leakage/exact/near-duplicate grouping، majority baseline و معنای human FPR، threshold/abstention، گزارش چهارفرمتی و حذف امتیاز مدل خارج از scope، migration SQLite v2→v3، allowlist artifact، ممانعت از overwrite مدل فعال و عدم اعتماد خودکار candidate در UI.

`--help` برای `training/validate_academic_dataset.py`، `training/benchmark_inference.py`، `training/evaluate.py` و `training/train.py` روی Windows با UTF-8 بررسی و اجرا شد.

## بازپخش public baseline

هر دو فرمان `training/evaluate.py --replay-public-test` با SHA-256 ثبت‌شده dataset و baseline موفق شدند. جزئیات و معیارها در [مقایسه مدل](PHASE3_MODEL_COMPARISON.md) هستند. فارسی ۵۶۰ ردیف/۱۴۰ human و انگلیسی ۹۴۳ ردیف/۲۳۷ human داشتند. بازپخش‌ها از corpus عمومی هستند و معیار دانشگاهی نیستند.

## سنجش فنی محلی

فرمان: `python training/benchmark_inference.py --iterations 5`. این سنجش فقط `AnalysisAgent` و ورودی متنی را با عبارت‌های خنثی و تکراری بررسی می‌کند؛ هیچ label یا کیفیت تشخیصی اندازه‌گیری نشد.

محیط اندازه‌گیری: Intel Core 7 150U، ۱۰ هسته فیزیکی / ۱۲ logical CPU، Windows 11 build 26300، Python 3.12.10، RAM قابل مشاهده ۷٫۶۱ GiB، بدون GPU. process peak RSS با هر دو مدل loaded برابر ۵۰۱٬۷۳۹٬۵۲۰ بایت (حدود ۴۷۸٫۵ MiB) بود؛ این مقدار کل runtime و کتابخانه‌ها را شامل می‌شود.

| زبان | اندازه تقریبی متن | latency میانگین | CPU زمان/سند | سند بر ثانیه |
|---|---:|---:|---:|---:|
| فارسی | ۹۰ واژه | ۹۹٫۴۳ ms | ۰٫۱۰۰ s | ۱۰٫۰۶ |
| فارسی | ۵۰۰ واژه | ۱۵۱٫۶۰ ms | ۰٫۱۴۷ s | ۶٫۶۰ |
| فارسی | ۲۰۰۰ واژه | ۱۶۳٫۴۶ ms | ۰٫۱۶۳ s | ۶٫۱۲ |
| انگلیسی | ۹۰ واژه | ۷۰٫۲۷ ms | ۰٫۰۶۹ s | ۱۴٫۲۳ |
| انگلیسی | ۵۰۰ واژه | ۹۰٫۴۱ ms | ۰٫۰۸۸ s | ۱۱٫۰۶ |
| انگلیسی | ۲۰۰۰ واژه | ۱۰۸٫۴۴ ms | ۰٫۱۰۳ s | ۹٫۲۲ |

این مقدارها تنها benchmark یک میزبان‌اند؛ parser فایل، PDF/OCR، ماشین با حافظه بیشتر/کمتر، GPU، بار هم‌زمان و ورودی واقعی دانشگاهی را پوشش نمی‌دهند. `pypdf` فعال در این محیط 6.21.2 بود، درحالی‌که lock ویندوز 6.21.4 را ثبت کرده است؛ پس این خروجی Windows clean-environment/lock-complete محسوب نمی‌شود.

## نتایج علمی و release gate

- هیچ داده دانشگاهی مجاز/مستقل در اختیار این اجرا نبود. candidate دانشگاهی روی fixtureها فقط برای صحت نرم‌افزار آزموده شد؛ metric آن‌ها در این گزارش علمی ارائه نمی‌شود.
- مدل baseline فارسی/انگلیسی و registry ثابت باقی ماند. UI و گزارش دانشجو برای مدل خارج از scope نامشخص می‌مانند.
- هیچ مدل جدیدی promote نشد. توصیه: **baseline فقط به‌عنوان comparator محلی نگه داشته شود؛ استقرار/پایلوت دانشگاهی تأیید نمی‌شود** تا corpus، labelها، consent/license و ارزیابی مستقل فراهم شوند.
