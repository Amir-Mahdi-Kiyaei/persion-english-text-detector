# گام‌های بعدی Phase 3

## وضعیت فعلی

Phase 3A/3B در زیرساخت، governance و بازپخش public baseline انجام شده‌اند. validator، manifest، schema، split/duplicate audit، abstention، baseline comparator و گزارش‌های reproducible اضافه شده‌اند. Phase 3C برای داده دانشگاهی **not evaluated** است. هیچ فایل corpus دانشگاهی یا تأیید مجوز/label gold برای پروژه تحویل نشد؛ بنابراین model پیش‌فرض تغییر نکرده است.

## برای شروع مطالعه مجاز

1. مسئول پژوهش/حریم خصوصی corpus، منبع، مجوز/authorization، consent scope، retention، label evidence، subgroups، واحد تحلیل و سقف مجاز human FPR را پیش از دیدن test تعیین کند.
2. داده انسانی را pseudonymize کند و CSV/JSONL و manifest را در پوشه کنترل‌شده خارج از repo بسازد. نگه‌داری متن از SQLite تاریخچه جدا بماند.
3. `training/validate_academic_dataset.py` را اجرا و خطاهای schema، hash، طول و group leakage را رفع کند. validator تأیید حقوقی یا scientific truth انجام نمی‌دهد.
4. یک candidate و baseline را روی همان test مستقل مقایسه کند، اما انتخاب variant/threshold فقط با train/calibration/validation باشد. پس از انتخاب نهایی، test استفاده‌نشده یا external test تازه برای برآورد final بسازد.
5. خطاهای انسانی و موارد abstain را با دو داور مستقل و سازوکار اعتراض بررسی کند. نرخ‌ها و CI را برای زبان، رشته، سطح تحصیلات، طول، کیفیت OCR، human edited AI، ترجمه و generatorهایی که واقعاً در داده حضور دارند گزارش کند.
6. پیش از هر activation احتمالی، license، dataset governance، تغییر FPR/coverage، عملکرد CPU/RAM، agreement و rollback را ذی‌نفعان تصویب کنند. هیچ تصمیم انضباطی خودکار مجاز نیست.

## مواردی که همچنان نیازمند داده/تصمیم بیرونی‌اند

- corpus دانشگاهی مجاز دو زبانه با label evidence معتبر و گروه‌های کافی برای split؛
- تعریف کاربرد و base-rate واقعی و قبول‌پذیری coverage/abstention برای هر زیرگروه؛
- مجوز بازتوزیع artifacts/datasets عمومی؛
- وزن encoder محلی دارای مجوز، اگر قرار باشد پس از benchmark بررسی شود؛
- بررسی مستقل انصاف، داوری و فرایند استفاده نهادی.

