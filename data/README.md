# داده

قالب استاندارد CSV باید این ستون‌ها را داشته باشد:

```text
text,label,language,source,topic_id,document_id,author_or_generator,domain
```

`label` فقط `human` یا `ai` و `language` فقط `fa` یا `en` است. `source`، `topic_id` و `document_id` برای provenance و جلوگیری از نشت داده الزامی‌اند.

`sample_demo.csv` فقط چند رکورد برای تست جریان برنامه است و برای آموزش یا ادعای علمی مناسب نیست. داده واقعی را به‌دلیل مجوز و حریم خصوصی داخل مخزن قرار ندهید؛ از `training/prepare_datasets.py` برای آماده‌سازی نسخه محلی استفاده کنید.

برای داده دانشگاهی پژوهشی، این قالب عمومی کافی نیست. از schemaها و manifest لازم در `docs/DATA_DICTIONARY.md` و `docs/DATASET_POLICY_FA.md` استفاده کنید. corpus را با `python training/validate_academic_dataset.py --data <local.csv-or-jsonl> --manifest <local.manifest.json> --language <fa|en>` اعتبارسنجی کنید. این validator دانلود یا تأیید حقوقی انجام نمی‌دهد.
