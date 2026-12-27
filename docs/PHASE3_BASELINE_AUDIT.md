# ممیزی خط مبنا و نقشه تغییر Phase 3

تاریخ ممیزی: ۲۴ نوامبر ۲۰۲۶. درخواست مستقیم کاربر اجرای دقیق پیوست Phase 3 و بررسی قبلی پروژه بود؛ متن پیوست به‌عنوان مشخصات کار استفاده شد، نه مجوز استفاده از داده دانشگاهی.

## وضعیت مخزن و محیط

- پروژه Python/PyQt5 موجود و قابلیت‌های Phase 1/2 حفظ شدند. در checkout حاضر، فقط `README.md` فایل ثبت‌شده در Git با تغییر محلی بود و کد، تست‌ها، مستندات و artifacts به شکل فایل‌های محلی untracked دیده شدند. هیچ فایل stage یا commit نشد.
- اجرای baseline پیش از تغییرهای Phase 3: `python -m pytest -q -rs`؛ **۶۴ passed، ۲ skipped، صفر failed، ۵۴٫۷۱ ثانیه**. دو skip به نبود بسته اختیاری `c2pa` مربوط بودند.
- محیط فعال: Windows 11 build 26300، Python 3.12.10، PyQt5 5.15.11، NumPy 2.5.4، scikit-learn 1.9.1، joblib 1.6.0، Hazm 0.12.1، pytest 8.4.2، pypdf 6.21.2 و psutil 7.2.2. نسخه فعال pypdf پایین‌تر از pin موجود در `requirements-win-py312.lock` است؛ اجرای تست روی همین محیط است، نه ادعای نصب پاک و lock-complete.
- تست پایه مسیرهای preprocessing، گروه‌بندی، inference، ورودی سند، تاریخچه SQLite، exports و smoke رابط را دارد. کد از `AnalysisService` و `AnalysisAgent` به سه موتور جداگانه منشأ، مدل آماری و کیفیت ساختاری می‌رود. استخراج PDF/DOCX در worker و OCR خارج از classifier است.

## خط مبنا و artifacts

- هر دو زبان از TF-IDF کاراکتری ۳ تا ۵ نویسه و Logistic Regression استفاده می‌کنند. ترتیب کلاس‌ها از metadata خوانده می‌شود؛ فارسی/انگلیسی مستقل‌اند و متن ترکیبی در قطعه‌های زبان‌دار مسیر جداگانه دارد. normalizer داخل pipeline ذخیره‌شده است.
- فایل‌های baseline: فارسی `persian_detector.joblib` و انگلیسی `english_detector.joblib`. SHA-256 آن‌ها به‌ترتیب `fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f` و `efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca` است. metadataهای خام baseline هش‌های ثبت‌شده در `docs/BASELINE_AUDIT.md` دارند؛ registry جدید فقط دو artifact ثابت و مجاز را در حالت پیش‌فرض allowlist می‌کند.
- snapshotهای عمومی پردازش‌شده بیرون مخزن پیدا شدند و هش فایل با ثبت قبلی برابر است: فارسی `0f7d0233aad341970289696d706e4df4a4d54ef1418e15f2c5bc2f5039cdf861`؛ انگلیسی HC3 open_qa `43b6afb0da5e210bc670b0ca37f1dbd2a45213b3337af001e189c7aea3899272`. `data/` داخل مخزن فقط راهنما و `sample_demo.csv` دارد. اسناد مجوز دقیق این snapshotها در مخزن موجود نیست؛ registry این نیاز به بازبینی را صریح ثبت می‌کند.
- بازآزمایی واقعی CLI روی test عمومی هر دو زبان با هش داده و مدل پین‌شده موفق شد. seed برابر ۴۲ بود. نتیجه و دامنه محدود آن در [مقایسه مدل](PHASE3_MODEL_COMPARISON.md) ثبت شده است. این اجرا به مقاله دانشگاهی مجوزدار تعلق ندارد.

## ممیزی نشت و ایمنی

- split قدیمی عمومی `topic_id` و `document_id` را نگه می‌دارد؛ جداسازی author، مشتق/ترجمه، source یا generator تضمین نمی‌کند. برای آزمایش دانشگاهی، `src/corpus_split.py` همه وابستگی‌های قابل شناسایی، hash دقیق متن و near-duplicateهای trigram را به connected group تبدیل می‌کند و کل گروه را در یک partition می‌گذارد. شباهت معنایی/paraphrase را تضمین نمی‌کند.
- `source`، خانواده generator، سال گردآوری و discipline وقتی دست‌کم چهار مقدار مستقل دارند به محورهای holdout اضافه می‌شوند؛ اگر ابعاد با هم تعداد groupهای ممکن را کم کنند، split رد می‌شود. audit وضعیت هر بعد را ثبت می‌کند. با منبع/خانواده یگانه، holdout همان بعد از نظر داده ممکن نیست و باید محدودیت در تفسیر مطالعه بماند.
- joblib قبل از deserialize به سقف حجم، SHA-256 فهرست مورد اعتماد، metadata و نسخه کتابخانه‌ها بررسی می‌شود. baseline در `config/model_registry.json` ثابت است. candidateها از UI/CLI به پوشه جدا می‌روند؛ آموزش مستقیم روی پوشه فعال رد می‌شود و هش candidate خودکار pin نمی‌شود.
- نمره خام یا احتمال کالیبره در گزارش دانشجو، CSV، HTML، TXT و JSON خروجی نشان داده نمی‌شود. مدل خارج از scope به `insufficient_evidence` abstain می‌کند. schema نتیجه ۲٫۱ شد و migration SQLite از schema ۲، برچسب و امتیاز قدیمی اعتبارسنجی‌نشده را به وضعیت نامشخص تبدیل می‌کند.
- `normalize_persian` حروف ی/ک عربی، ارقام عربی، نیم‌فاصله و نشانه‌گذاری را با احتیاط نگه می‌دارد؛ Hazm نیم‌فاصله را با marker محافظت می‌کند. routing زبان مبتنی بر سهم حروف است و آستانه ترکیبی ۲۰٪ تا ۸۰٪ دارد. ارزیابی جداگانه code-switching/ارجاع/فرمول/OCR هنوز داده واقعی ندارد.

## ریسک‌ها و اثر تغییر

| ریسک/تغییر | اثر در Phase 3 | پوشش |
|---|---|---|
| نبود gold دانشگاهی مجاز | هیچ نتیجه اعتبار دانشگاهی یا مدل جدید تولید نمی‌شود | وضعیت candidate و توصیه نگه‌داشتن baseline |
| برچسب قطعه‌ای/امتیاز خارج از scope | به نامشخص تبدیل و از exports حذف می‌شود | tests سریال‌سازی و UI |
| داده ارزیابی فاقد منشأ/مجوز | پیش از split/train رد می‌شود | schema رکورد، manifest و validator آفلاین |
| نسخه‌های قدیمی گزارش | فیلد وضعیت پیش‌فرض‌گذاری و نتایج قبلی sanitize می‌شوند | SQLite schema v3 و migration test |
| حذف ناخواسته baseline با آموزش | آموزش روی پوشه فعال ممنوع؛ UI candidate جدا دارد | تست عدم جایگزینی و registry allowlist |
| محدودیت duplicate check | trigram راهنماست و paraphrase را تشخیص قطعی نمی‌دهد | محدودیت در audit و protocol |
| مجوز مدل/داده عمومی نامستند | کاربرد توزیعی/دانشگاهی مجاز تلقی نمی‌شود | registry و risk report |

