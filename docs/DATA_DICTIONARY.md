# فرهنگ داده corpus و manifest

ورودی پژوهشی نسخه `academic-corpus-v1` به شکل CSV با header یا JSONL (یک object در هر خط) خوانده می‌شود. قالب‌های عمومی قدیمی جداگانه در `data/README.md` تعریف شده‌اند. JSON schemaهای این قرارداد در `docs/schemas/` هستند؛ کنترل‌های بین‌فیلدی نیز در `src/dataset_loader.py` اجرا می‌شوند.

| فیلد | نوع/مقادیر | الزام و تفسیر |
|---|---|---|
| `text` | رشته | متن مجاز برای پژوهش؛ در SQLite گزارش ذخیره نمی‌شود |
| `label` | `human` / `ai` | هدف دودویی مستقل از classifier؛ برای mixed/unknown قابل آموزش نیست |
| `origin_label` | `human` / `ai` / `mixed` / `unknown` | برچسب منشأ؛ در gold دودویی باید دقیقاً با `label` برابر باشد |
| `label_evidence` | `author_confirmation`, `controlled_generation`, `creation_trace`, `editorial_history`, `unresolved` | منشأ حقیقت برچسب؛ `unresolved` برای gold رد می‌شود |
| `language` | `fa` / `en` | زبان مورد ارزیابی؛ manifest نیز به همان زبان محدود است |
| `source` | شناسه منبع/مجموعه | باید provenance واقعی را نمایندگی کند؛ مسیر فایل نباشد |
| `topic_id` | شناسه موضوع | رکوردهای وابسته در گروه split نگه داشته می‌شوند |
| `document_id` | شناسه مقاله/سند | کل مقاله و مشتقات نباید بین partitionها پخش شوند |
| `author_id_pseudonymous` | شناسه مستعار یا `not_applicable` | برای human باید مقدار مستعار واقعی و غیرخالی باشد |
| `discipline` | رشته/واژگان کنترل‌شده | رشته علمی برای زیرگروه؛ از دسته‌بندی پس از دیدن test پرهیز شود |
| `education_level` | رشته | فقط در صورت مجاز بودن و نیاز پژوهش ثبت شود |
| `license` | شناسه مجوز/متن authorization | مقدار unknown/n/a پذیرفته نیست |
| `collection_date` | تاریخ ISO `YYYY-MM-DD` | تاریخ لازم؛ برای گزارش بازه‌ای تاریخ به‌صورت bucket کافی است |
| `generator_family`, `generator_version` | رشته یا `not_applicable` | برای AI منشأ مولد الزامی است؛ برای human نامربوط ثبت شود |
| `prompt_family` | شناسه خانواده prompt | برای AI جهت جلوگیری از نشت prompt لازم است؛ prompt خصوصی کامل ثبت نشود |
| `edit_level`, `assistance_type` | رشته | نوع/شدت ویرایش یا کمک؛ فقط اگر با شواهد ثبت می‌شود |
| `human_verified` | boolean | human باید true باشد؛ به‌تنهایی جایگزین label evidence نیست |
| `source_hash` | SHA-256 | هش منبع دقیق جهت وصل کردن variantها، با حفاظت از امکان تطبیق |
| `consent_basis` | رشته | مجوز/مبنای پردازش غیرمبهم و متناسب با هدف |
| `document_variant` | `human`, `ai`, `edited`, `translated`, `paraphrased`, `ocr_noisy`, `abstract`, `research_methods`, `generated_citations`, `formula_heavy`, `full_article` | نوع واحد متن؛ subgroupهای بعدی از همین و discipline/length ساخته می‌شوند |
| `quality_flags` | آرایه اختیاری؛ در CSV به شکل JSON array | `ocr_damaged`, `extraction_low_confidence`, `references_only`, `too_short`, `non_article`, `duplicate`, `mixed_language`, `formula_heavy`, `table_heavy`. موارد references-only، too-short، non-article، duplicate و mixed-language از gold دودویی رد می‌شوند؛ پرچم OCR/استخراج برای subgroup گزارش می‌شود. |

## manifest

`academic_dataset_manifest.schema.json` فیلدهای `dataset_id`, `dataset_version`, `language`, `format`, `dataset_sha256`, `record_count`, `owner_group`, `license_or_authorization`, `consent_scope`, `retention_policy`, `authorization_attested`, `created_at` و `source_provenance` را تعریف می‌کند. هر منبع در manifest دارای نوع، توصیف provenance، مجوز/authorization و scope است. manifest متن مقاله یا مسیر محلی را دریافت نمی‌کند.

## فیلدهای محاسبه‌شده در run

- `split`: توسط الگوریتم، نه از ورودی، روی connected group کامل تعیین می‌شود: `train`, `calibration`, `validation`, `test`.
- `near_duplicate_group_id`: شناسه عددی فقط در audit همان run؛ بر اساس source/doc/author/topic/prompt/hash و exact/near duplicateهای trigram ساخته می‌شود. source، generator family، year و discipline اگر چهار مقدار مستقل یا بیشتر داشته باشند نیز محور holdout گروهی‌اند.
- `quality_flags` و `document_variant` داده خام هستند؛ تعداد زیرگروه کم در گزارش باید به‌عنوان `small_subgroup` علامت بخورد.
- `evaluation_run_id`: hash تنظیمات تعیین‌شده پیش از test شامل hash داده، زبان، variant، seed و سقف FPR است؛ متن یا مسیر corpus را در خود ندارد.

