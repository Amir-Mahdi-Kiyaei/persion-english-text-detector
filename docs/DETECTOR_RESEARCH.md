# ارزیابی پژوهشی تشخیص آماری

## کارت مدل مرجع و داده عمومی

مدل‌های محلی فارسی و انگلیسی، TF-IDF کاراکتری ۳ تا ۵ نویسه و Logistic Regression هستند. قابلیت sigmoid و آستانه‌های مدل از اجرای قبلی روی متن عمومی آمده‌اند. فارسی از Persian AI-Text Corpus و انگلیسی از زیرمجموعه `open_qa` دیتاست HC3 استفاده کرده‌اند. تعداد داده، نسخه کتابخانه، SHA-256 فایل‌ها و بازتولید عددهای قبلی در [ممیزی خط مبنا](BASELINE_AUDIT.md) ثبت شده‌اند. بازنشر به بررسی مجوز و attribution منبع نیاز دارد.

بازآزمایی همان تقسیم test عمومی با مدل ثابت و محدوده abstention ذخیره‌شده انجام شد. ردیف‌های ماتریس ترتیب انسانی و AI و ستون‌ها ترتیب انسانی، AI و نامشخص دارند. در accuracy، پاسخ نامشخص به‌عنوان پاسخ صحیح حساب نمی‌شود.

| زبان | تعداد test | ماتریس | FPR انسانی | abstention | macro F1 | ECE |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| فارسی | 560 | `[[54, 18, 68], [4, 368, 48]]` | 12.86% (18/140) | 20.71% | 0.7293 | 0.02737 |
| انگلیسی | 943 | `[[209, 0, 28], [18, 521, 167]]` | 0 مشاهده (0/237) | 20.68% | 0.8750 | 0.02899 |

بازه تجربی bootstrap گروهی ۹۵٪ برای FPR فارسی حدود ۷٫۸۶٪ تا ۱۸٫۵۹٪ بود. به‌دلیل صفر بودن خطای مثبت مشاهده‌شده انگلیسی، bootstrap این نمونه تنوعی برای برآورد FPR ایجاد نمی‌کند. این اجرا از همان نمونه عمومی و همان مرزهای قبلی استفاده می‌کند. عدد ۲۵٪ FPR فارسی در متادیتای اولیه مربوط به تصمیم دودویی تاریخی است. نتیجه بازآزمایی فقط tradeoff همان مدل را با قابلیت abstention در واحد رکورد داده عمومی نشان می‌دهد. هیچ داده دانشگاهی یا تأیید مستقل دانشگاهی در این اجرا به‌کار نرفت.

```powershell
$metadata = Get-Content models/model_metadata.json -Raw | ConvertFrom-Json
$data = $metadata.languages.fa.dataset_path
python training/evaluate.py --language fa --replay-public-test $data --dataset-sha256 0f7d0233aad341970289696d706e4df4a4d54ef1418e15f2c5bc2f5039cdf861
```

برای انگلیسی `--language en`، مسیر CSV انگلیسی و SHA-256 ثبت‌شده در ممیزی را وارد کنید. فرمان `python training/evaluate.py --language fa --full` فقط metadata مدل را نمایش می‌دهد و بازآزمایی انجام نمی‌دهد.

## کارت داده دانشگاهی و قرارداد ورودی

داده دانشگاهی مجاز پیش از اجرای مطالعه در فضای محلی کنترل‌شده تهیه می‌شود. استفاده از هر مقاله دانشجویی در آموزش به مجوز و مبنای پردازش ثبت‌شده نیاز دارد. schema رکورد و manifest در `docs/schemas/` هستند و توضیح کامل در [فرهنگ داده](DATA_DICTIONARY.md) و [سیاست فارسی](DATASET_POLICY_FA.md) آمده است.

```text
text,label,language,source,topic_id,document_id,author_id_pseudonymous,
discipline,education_level,license,collection_date,generator_family,
generator_version,prompt_family,edit_level,human_verified,source_hash,
consent_basis,document_variant,origin_label,label_evidence,assistance_type
```

- `label` و `origin_label` باید یکی از `human` و `ai` و برابر باشند. label evidence برای human باید author confirmation یا editorial history و برای AI باید creation trace یا controlled generation باشد. رکورد unresolved یا mixed/unknown برای gold دودویی رد می‌شود.
- رکورد انسانی دارای شناسه مستعار و `human_verified=true` است. رکورد AI دارای خانواده و نسخه مولد و خانواده prompt است. برای فیلدهای نامربوط، مقدار `not_applicable` مجاز است. برای هر ردیف، مجوز استفاده، مبنای پردازش، تاریخ ISO و SHA-256 سند منبع ثبت می‌شود.
- `document_variant` شامل `human`، `ai`، `edited`، `translated`، `paraphrased`، `ocr_noisy`، `abstract`، `research_methods`، `generated_citations`، `formula_heavy` و `full_article` است. برچسب‌های ردیف و واحد تحلیل مطالعه پیش از split تعریف می‌شوند. برای رکوردهای ویرایش‌شده و مختلط، `edit_level` و معیار برچسب‌گذاری را در پروتکل مطالعه ثبت کنید.
- از مقادیر متعارف برای `discipline` استفاده کنید زیرا گروه‌بندی رشته در خروجی پژوهش می‌آید. هر `source` نماینده مجموعه یا منبع واقعی گردآوری است. تکرار منبع یا وابستگی به یک نویسنده، موضوع یا پرامپت نمونه‌ها را در یک گروه نگه می‌دارد.
- جفت‌های نزدیک با شباهت Jaccard حداقل ۰٫۸۵ روی مجموعه سه‌واژه‌ای و برای متن‌های دست‌کم ۸ واژه‌ای به یک گروه متصل می‌شوند. این ممیزی محدودیت واژگانی دارد و بازنویسی معنایی را با قطعیت شناسایی نمی‌کند. موارد یکسان با برچسب متناقض به بازبینی نیاز دارند.

## اجرای مطالعه

```powershell
python training/validate_academic_dataset.py --language fa --data 'X:/authorized/corpus.csv' --manifest 'X:/authorized/corpus.manifest.json' --report 'X:/authorized/validation.json'
python training/train.py --language fa --data 'X:/authorized/corpus.csv' --dataset-manifest 'X:/authorized/corpus.manifest.json' --model-dir 'X:/authorized/research-candidate-fa' --academic-corpus --confirm-authorized --maximum-human-fpr 0.05 --calibrate --variant char_logreg --seed 42 --public-model-dir models
python training/evaluate.py --language fa --model-dir 'X:/authorized/research-candidate-fa' --full
```

سه روش CPU در دسترس‌اند: `char_logreg`، `word_char_logreg` و `lexical_gradient_boosting`. گزینه `--public-model-dir` مدل عمومی پین‌شده را با سیاست ثابت روی همان test دانشگاهی می‌سنجد. انتخاب روش، ساختار داده و سقف FPR پیش از دیدن نتیجه test ثبت می‌شوند. برای مقایسه چند روش، test باید برای اجرای نهایی هر روش قفل بماند. انتخاب روش پس از مشاهده test برای ادعای مستقل به مجموعه آزمون تازه نیاز دارد.

داده به چهار قسمت train، calibration، validation آستانه و test تقسیم می‌شود. نسبت هدف ۶۰/۱۵/۱۰/۱۵ است و تعداد واقعی با اندازه گروه‌ها تغییر می‌کند. هر قسمت باید هر دو کلاس را داشته باشد. اگر وابستگی‌های واقعی داده تقسیم را ناممکن کنند، مطالعه به منابع مستقل بیشتری نیاز دارد. کالیبراسیون، در صورت درخواست، روی calibration و انتخاب آستانه فقط روی validation انجام می‌شود. آستانه همراه با abstention برای macro F1 و سقف تجربی FPR انسانی validation انتخاب می‌شود. برآورده‌شدن سقف روی validation ضمانت نرخ خطا برای test یا جامعه هدف ایجاد نمی‌کند.

خروجی پژوهشی شامل FPR انسانی، abstention، معیارهای هر کلاس، ماتریس، Brier و ECE و reliability bin برای مدل کالیبره، bootstrap گروهی، تعداد و عملکرد زیرگروه‌های زبان/رشته/طول/نوع متن، زمان و throughput است. در گروه‌های کم یا bootstrap بدون تنوع، بازه گزارش نمی‌شود. مدل، نسخه کتابخانه، SHA-256 مدل و داده، seed و گزارش ممیزی در metadata ذخیره می‌شوند. مسیر داده دانشگاهی، متن، نام نویسنده و شناسه موارد خام در metadata منتشر نمی‌شوند.

در پوشه `evaluation/` گزارش آفلاین run به JSON، CSV، Markdown و HTML مستقل ذخیره می‌شود. validator امکان خروجی تبدیل‌شده `--export normalized.jsonl` یا CSV و manifest تازه را دارد. فقط نتایج فنی corpus مجاز را در این پوشه قرار دهید؛ نمونه‌های ساختگی unit test نتیجه پژوهشی نیستند.

نتیجه پژوهش با `validation_scope=academic_research` و وضعیت در انتظار اعتبارسنجی مستقل ثبت می‌شود. تست‌های مصنوعی فقط صحت جریان و قرارداد را بررسی می‌کنند. برای پذیرش عملیاتی، مجموعه دانشگاهی دارای مجوز، ارزیابی مستقل دامنه و واحد پیش‌بینی، بررسی انصاف و نرخ خطا، و سنجش توافق و بازبینی انسانی لازم‌اند. مدل encoder انتخاب نشده است.

ورود مدل پژوهشی به ابزار دسکتاپ با هش مورد اعتماد فایل مدل انجام می‌شود. نمایش احتمال در دامنه دانشگاهی به تأیید مستقل و pin جداگانه متادیتای همان مدل در تنظیمات نیاز دارد. درج عبارت `academic_article` در متادیتا به‌تنهایی قابلیت نمایش احتمال را فعال نمی‌کند. در این تحویل هیچ مدلی برای نمایش احتمال دانشگاهی تأیید نشده است.
