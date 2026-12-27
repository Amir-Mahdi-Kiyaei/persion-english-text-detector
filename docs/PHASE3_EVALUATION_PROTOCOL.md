# پروتکل ارزیابی Phase 3

این پروتکل پیش از انتخاب candidate یا threshold نهایی است. تست عمومی frozen baseline برای بازتولید است؛ شواهد آمادگی دامنه دانشگاهی نیست.

## پذیرش corpus

1. فایل محلی CSV/JSONL باید مطابق `docs/schemas/academic_dataset_record.schema.json` باشد. برچسب مستقل از مدل و evidence آن الزامی است؛ رکورد ambiguous یا `origin_label=mixed/unknown` وارد gold دودویی نمی‌شود.
2. manifest محلی مطابق `docs/schemas/academic_dataset_manifest.schema.json` باشد و هش SHA-256 دقیق فایل و تعداد ردیف‌ها را بدهد. فرمان validator مجوز را از نظر حقوقی تأیید نمی‌کند؛ اپراتور مسئول attestation است.
3. اجرای بازتولیدپذیر:

```powershell
python training/validate_academic_dataset.py --data X:/authorized/corpus.csv --manifest X:/authorized/corpus.manifest.json --language fa --report X:/authorized/validation.json
```

گزارش validation فقط schema، تعداد/کلاس و leakage audit را می‌دهد و متن خام را در گزارش کپی نمی‌کند. در صورت نیاز `--export X:/authorized/normalized.jsonl` یک نسخه محلی می‌سازد و manifest تازه با hash جدید کنار آن می‌نویسد.

## گروه‌بندی و partition

- ابتدا رکوردهای کل مقاله، نویسنده مستعار، topic، خانواده prompt، hash منبع، متن دقیق و near duplicate به connected groups تبدیل می‌شوند. اگر حداقل چهار مقدار مستقل باشد، source، خانواده generator، سال گردآوری و discipline نیز به‌عنوان محورهای holdout گروه می‌شوند؛ وضعیت هر محور در leakage audit ثبت می‌شود. اگر ترکیب ابعاد همه داده را به چند گروه محدود کند، split رد می‌شود و مطالعه به رکورد/منبع مستقل بیشتری نیاز دارد.
- near-duplicate guard از Jaccard روی word trigram با threshold پیش‌فرض ۰٫۸۵ و حداقل ۸ واژه استفاده می‌کند. این روش ساده است؛ بازنویسی معنایی، ترجمه و paraphrase را به‌طور قطعی نمی‌یابد. variantهای شناخته‌شده باید با شناسه مشترک source/document/author گروه شوند.
- source به‌عنوان گروه مستقل وقتی حداقل چهار منبع متمایز داریم اعمال می‌شود. generator family، سال و discipline نیز به همین شرط چهار گروه مستقل نیاز دارند. با مقدار کمتر، holdout آن بعد ممکن نیست و audit این محدودیت را ثبت می‌کند.
- هر connected group کامل در یک partition قرار می‌گیرد: train ۶۰٪، calibration ۱۵٪، validation ۱۰٪، test ۱۵٪ به‌عنوان هدف. اندازه گروه‌ها باعث اختلاف نسبت واقعی می‌شود. هر partition باید هر دو class داشته باشد.
- seed پیش‌فرض ۴۲ است و در manifest نتیجه ثبت می‌شود. calibrator فقط calibration را می‌بیند؛ threshold و سقف FPR فقط در validation تنظیم می‌شوند؛ test تا پایان انتخاب pipeline/آستانه باز نمی‌شود. مقایسه چند روش روی یک test برای انتخاب مدل مستقل نیست؛ پس از انتخاب candidate، test تازه یا external test لازم است.
- dataset hash و split audit باید قبل از نتیجه نگه‌داری شوند. fragment/chunkهای یک مقاله نمونه مستقل به حساب نمی‌آیند؛ واحد CI، connected group/مقاله است.

## معیارها و معنا

ماتریس سطرهای واقعیت `human, ai` و ستون‌های پیش‌بینی `human, ai, inconclusive` دارد. تعریف‌ها:

- `human-text FPR = human→ai / تعداد همه human`؛ abstention در مخرج می‌ماند و در صورت کسر نیست.
- `abstention/coverage`: فراوانی پیش‌بینی نامشخص و مکمل آن پوشش تصمیم آماری است.
- `accuracy`: فقط human→human و ai→ai در صورت کسر؛ abstention خطای پوشش است و درست شمرده نمی‌شود.
- precision/recall/F1 برای هر کلاس جدا؛ macro-F1 میانگین کلاس‌ها؛ balanced accuracy میانگین recall human و AI، با abstention به‌عنوان پاسخ غلط.
- AUROC و average-precision PR-AUC از امتیاز پیوسته روی test؛ Brier و ECE فقط برای خروجی probability کالیبره که calibration آن جدا از test آموزش یافته باشد. ECE ده bin هم‌عرض دارد؛ reliability bins و نمودار در گزارش فنی‌اند.
- majority-class baseline از class پرتکرار train می‌آید و بدون threshold روی validation/test گزارش می‌شود؛ classifier کاراکتری ثابت comparator دوم است. candidateهای واژه/کاراکتر و gradient boosting فقط با corpus مجاز مقایسه می‌شوند.
- ۹۵٪ بازه‌ها با bootstrap گروهی (۴۰۰ تکرار، seed ثبت‌شده) محاسبه می‌شوند. اگر گروه مستقل کم باشد یا بازنمونه‌ها تغییری در metric ندهند، بازه `null` و دلیل ثبت می‌شود؛ صفر خطای مشاهده‌شده به معنی صفر خطای جمعیت نیست.
- count و class prevalence واقعی کنار هر نتیجه ثبت می‌شود؛ نسبت طبیعی کاربرد از نسبت corpus استنتاج نمی‌شود. تصمیم threshold باید حساسیت prevalence را جداگانه بررسی کند.
- subgroupهای discipline، زبان، طول، variant و کیفیت OCR در حد موجود گزارش می‌شوند. `n<30` یا کمتر از ۱۰ گروه مستقل به‌عنوان کوچک/ناپایدار علامت می‌خورد و برای قضاوت مستقل کافی نیست.
- رکورد test واحد سند است؛ نمره قطعات به‌عنوان درصد متن تولیدشده یا نسبت AI/human تجمیع نمی‌شود. Mixed/edited AI، ترجمه/بازنویسی، field خارج دامنه، generator ناشناخته و OCR فقط وقتی با برچسب قابل اتکا فراهم باشند subgroup می‌شوند.

## اجرا و artifactهای خروجی

```powershell
python training/train.py --language fa --data X:/authorized/corpus.csv --dataset-manifest X:/authorized/corpus.manifest.json --model-dir X:/authorized/candidate-fa --academic-corpus --confirm-authorized --maximum-human-fpr 0.05 --variant char_logreg --seed 42 --calibrate --public-model-dir models
python training/evaluate.py --language fa --model-dir X:/authorized/candidate-fa --full
```

پوشه مدل فعال `models/` فقط خواندنی است و train.py نوشتن به آن را رد می‌کند. هر خروجی training `activation_status=candidate` دارد. برای مدل پژوهشی، `evaluation/` شامل `run.json`, `metrics.csv`, `reliability.csv`, `report.md`, `report.html` است. run شامل hashهای داده/manifest/model، نسخه کتابخانه، seed، زمان fit/score، محیط CPU و تنظیمات است؛ مسیر کامل corpus و متن مقاله در metadata قرار نمی‌گیرد.

تست‌های کوچک ساختگی فقط loader، split، metric، serializer و مسیرهای امنیتی را بررسی می‌کنند؛ در هیچ جدول معیار علمی به‌عنوان corpus واقعی شمرده نمی‌شوند.

