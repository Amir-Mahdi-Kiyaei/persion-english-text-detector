# ممیزی خط مبنای پروژه

این گزارش وضعیت مخزن محلی را در ۲۴ نوامبر ۲۰۲۶، پیش از تغییر کد، ثبت می‌کند. هنگام شروع کار، `README.md` تنها فایل ثبت‌شده در Git بود و تغییر محلی داشت. کد برنامه، تست‌ها و تنظیمات در درخت کاری موجود بودند. فایل‌های مدل و داده‌های پردازش‌شده به‌صورت محلی نگهداری می‌شدند.

## محیط و آزمون

- Windows 11 Enterprise نسخه ۶۴ بیتی، build 26300، PowerShell 7.6.9، Python 3.12.10 و pip 25.0.1.
- نسخه‌های نصب‌شده شامل PyQt5 5.15.11، pandas 2.3.3، NumPy 2.5.4، scikit-learn 1.9.1، joblib 1.6.0، python-docx 1.2.0، pypdf 6.21.2، charset-normalizer 3.5.2، Hazm 0.12.1 و pytest 8.4.2 بودند.
- `python -m pytest -q` در اجرای ممیزی ۱۳ موفق، صفر ناموفق و صفر skip در ۲۲٫۳۶ ثانیه داشت. اجرای مستقل دوم ۱۳ موفق در ۱۵٫۸۵ ثانیه داشت.
- تست‌ها normalization فارسی و نیم‌فاصله، زبان و قطعه‌بندی، TXT و DOCX و PDF خراب، نبود مدل، split گروهی، ترتیب کلاس‌ها، آموزش روی داده مصنوعی، گزارش پایه و بازشدن پنجره Qt را پوشش می‌دادند. تست PDF متن‌دار، CSV با قطعه‌های واقعی و مسیر UI از انتخاب فایل تا export وجود نداشت.
- محیط بازسازی با `python -m venv .venv` و `python -m pip install -r requirements.txt` آماده می‌شود. بسته‌های اختیاری `requirements-advanced.txt` مسیر اجرای اصلی را تشکیل نمی‌دادند. فایل lock و CI در خط مبنا وجود نداشت.

## جریان داده و رابط

1. `python app.py` یک `QApplication` و `MainWindow` می‌سازد. پنجره چهار تب تحلیل، جزئیات، مدل و دیتاست، و راهنما دارد. `ui/styles.qss` واقعاً وجود داشت و اندازه آن ۱۰۲۹ بایت بود.
2. `src/document_reader.py` فایل TXT، DOCX یا PDF را بر اساس پسوند تنظیم می‌کند. سقف فایل ۱۰ MiB است. خروجی `DocumentReadResult` شامل نوع، نام، متن خام، متن پاک‌شده و هشدارهاست. DOCX پاراگراف‌ها و سپس جدول‌ها را استخراج می‌کند. PDF با pypdf متن صفحات را به‌هم متصل می‌کند و درباره ترتیب متن فارسی هشدار می‌دهد. اجرای خواندن فایل در رشته رابط انجام می‌شد.
3. `ui/workers.py` تحلیل و آموزش را با `QThread` اجرا می‌کند. برای تحلیل متنی، `src/analysis_agent.py` زبان، آمار توصیفی، آستانه طول، قطعه‌بندی و مدل مختص زبان را هماهنگ می‌کند. `src/inference.py` بر اساس امتیاز و محدوده عدم قطعیت هر قطعه تصمیم می‌گیرد. متن ترکیبی فقط در سطح قطعه تحلیل می‌شود.
4. `src/report.py` JSON، TXT و CSV محلی صادر می‌کند. مسیر آموزش از `training/prepare_datasets.py`، `training/train.py` و `src/evaluation.py` می‌گذرد. `training/evaluate.py` در خط مبنا معیارهای ذخیره‌شده را می‌خواند. UI وضعیت مدل را بر اساس وجود زوج canonical و JSON نشان می‌داد.

## قرارداد خروجی نسخه موجود

`AnalysisAgent.analyze(text, input_type="text", source_name=None, language_override="auto")` یک `AnalysisResult` از `src/schemas.py` برمی‌گرداند. فیلدهای payload عبارت‌اند از:

```text
input_type, language, character_count, word_count, status, classification,
estimated_ai_probability, score_kind, model_name, model_version,
model_evaluation_summary, linguistic_observations, segments, limitations,
raw_score, source_name, timestamp
```

هر `TextSegment` فیلدهای `segment_id`، `text`، `language`، `word_count`، `analyzable`، `classification`، `score`، `score_kind`، `estimated_ai_probability` و `limitation` را دارد. وضعیت Agent یکی از `insufficient`، `analyzed` یا `model_unavailable` و برچسب یکی از `ai_like`، `human_like`، `inconclusive` یا `unavailable` است. `score_kind` شامل `none`، `raw_score` یا `calibrated_probability` است.

کنترل حریم خصوصی خروجی سابق نیازمند اصلاح است. سریال‌سازی پیش‌فرض JSON متن هر قطعه را صادر می‌کند و مجموع قطعه‌ها می‌تواند بخش عمده سند را بازسازی کند. آزمون موجود فقط نبود کلید متن در سطح اول JSON را بررسی می‌کند. CSV نیز کلید `analyzable` را به `DictWriter` می‌دهد، در حالی که ستون متناظر تعریف نشده است.

## فایل‌های مدل موجود

| فایل | بایت | SHA-256 |
| --- | ---: | --- |
| `persian_detector.joblib` و `fa_pipeline.joblib`، هر فایل | 7,439,584 | `fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f` |
| `english_detector.joblib` و `en_pipeline.joblib`، هر فایل | 8,036,128 | `efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca` |
| `fa_metadata.json` | 1,806 | `31eadf1dd1d01ffd7b95b5123b94eaeb8450c04d0ccd4c8170c589956ac7a657` |
| `en_metadata.json` | 1,822 | `9170fb8bf2f7efaeed811b8b3174414d14603bc2676fe40330ffc075f0ef75d1f` |
| `model_metadata.json` | 4,260 | `2bdb5c8aa688a07491ae98f30b98dae2e3e081365a17f80ded97d3a8dd5f4d2` |

یکسان بودن بایت‌های دو نام هر زبان تأیید شد. رویه خط مبنا ابتدا زوج canonical و JSON مشترک و سپس زوج قدیمی `{lang}_pipeline.joblib` و `{lang}_metadata.json` را بررسی می‌کرد. بارگذاری joblib پیش از بررسی ساختار، زبان، وجود normalizer و نسخه اصلی وابستگی‌ها انجام می‌شد. checksum یا منبع مورد اعتماد قبل از deserialize کنترل نمی‌شد. ممیزی اولیه فقط metadata و hash فایل‌های نصب‌شده را خواند.

## ارزیابی و بازسازی نتایج گزارش‌شده

مدل مرجع TF-IDF کاراکتری ۳ تا ۵ نویسه، به‌همراه Logistic Regression و در اجرای ثبت‌شده کالیبراسیون sigmoid سه‌تایی است. split با seed 42 روی زوج `topic_id` و `document_id` انجام می‌شود. آستانه و فاصله عدم قطعیت از validation به دست می‌آیند، ولی جدول test قدیمی آستانه دودویی را گزارش می‌کند و نرخ abstain ندارد. رقم‌های زیر از metadata اجرای ۲۴ اکتبر ۲۰۲۶ آمده‌اند.

| زبان | داده عمومی گزارش‌شده | train / validation / test | accuracy | recall انسانی | FPR انسانی | Brier |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| فارسی | Persian AI-Text Corpus | 1680 / 560 / 560 | 90.71% | 75.00% | 25.00% (35/140) | 0.07188 |
| انگلیسی | HC3، زیرمجموعه open_qa | 2844 / 946 / 943 | 95.86% | 96.20% | 3.80% (9/237) | 0.03649 |

هر دو CSV عمومی پردازش‌شده از مسیرهای ثبت‌شده در metadata به‌صورت محلی در دسترس بودند. برای شناسایی نسخه فارسی (۲٬۱۰۳٬۳۸۶ بایت) از SHA-256 برابر `0f7d0233aad341970289696d706e4df4a4d54ef1418e15f2c5bc2f5039cdf861` و برای نسخه انگلیسی (۳٬۴۲۴٬۷۵۰ بایت) از `43b6afb0da5e210bc670b0ca37f1dbd2a45213b3337af001e189c7aea3899272` استفاده شد. مسیر اجرای بازسازی مدل از پوشه مدل‌های فعال جدا بود.

```powershell
$auditMetadata = Get-Content models/model_metadata.json -Raw | ConvertFrom-Json
$auditOutput = Join-Path ([System.IO.Path]::GetTempPath()) ('inspector-baseline-' + [guid]::NewGuid().ToString('N'))
python training/train.py --language fa --data $auditMetadata.languages.fa.dataset_path --model-dir $auditOutput --calibrate
python training/train.py --language en --data $auditMetadata.languages.en.dataset_path --model-dir $auditOutput --calibrate
python training/evaluate.py --language fa --model-dir $auditOutput
python training/evaluate.py --language en --model-dir $auditOutput
```

هر چهار فرمان موفق بودند. برای هر زبان، شیء `evaluation_summary`، آستانه‌ها و SHA-256 فایل joblib بازآموزی‌شده با نسخه اولیه دقیقاً برابری داشتند. داده ارزیابی دانشگاهی یا مجوز پردازش داده دانشجویی در مخزن یافت نشد. کاربرد این معیارها مقایسه پژوهشی در مجموعه‌های عمومی ثبت‌شده است.

## بدهی‌ها و ریسک ثبت‌شده

| شدت | مشاهده | اقدام قابل آزمون |
| --- | --- | --- |
| بالا | پیش‌بینی بخش‌های متن با میانگین وزن‌دار به احتمال سطح سند تبدیل و در UI درصدی نمایش داده می‌شد. | خروجی دانشگاهی نسخه‌دار، امتیاز خام و حالت نامشخص را به‌کار گیرد. احتمال سند نیازمند اعتبارسنجی مستقل در دامنه و واحد ارزیابی مناسب است. |
| بالا | FPR انسانی فارسی روی داده عمومی ۲۵٪ بود. split فقط زوج topic/document را ثابت نگه می‌داشت و ممکن بود topic یا author مستقل بین splitها تکرار شود. | ارزیابی مجموعه دانشگاهی مجاز، جداسازی چندمحوری، ممیزی نشت، abstention و گزارش عدم قطعیت را شرط پذیرش مدل قرار دهید. |
| بالا | JSON به‌طور پیش‌فرض متن قطعه‌ها را در بر داشت. | redaction پیش‌فرض و آزمون واقعی روی نتیجه دارای قطعه. |
| بالا | joblib قبل از بررسی metadata deserialize می‌شد. | اعتبار منبع، checksum و سازگاری محیط را پیش از بارگذاری بررسی کنید. |
| بالا | سقف فایل تنها بر اندازه فشرده استوار بود. استخراج PDF و DOCX در رشته UI اجرا می‌شد. | preflight، بودجه استخراج، تشخیص نوع، parser مجزا، و worker قابل لغو در مرزهای قابل کنترل. |
| متوسط | آزمون دودویی آزمون abstention زمان inference را بازتاب نمی‌دهد؛ گزارش CSV نیز روی قطعه واقعی خطا می‌دهد. | ثبت معیارهای abstention و آزمون قرارداد JSON/TXT/CSV با UI. |
| متوسط | منبع سند، صحت ادعای C2PA و کیفیت علمی مدل جداگانه نداشتند. | شواهد و محدودیت‌های هر موتور را با قرارداد نسخه‌دار مستقل ثبت کنید. |
| متوسط | Qt، CI، وابستگی‌ها و بسته‌بندی در محیط‌های دیگر تأیید نشده‌اند. | پیش از توزیع نهادی، نسخه‌ها و مجوز PyQt5 و داده/مدل بازبینی شوند و ماتریس اجرا ثبت شود. |
