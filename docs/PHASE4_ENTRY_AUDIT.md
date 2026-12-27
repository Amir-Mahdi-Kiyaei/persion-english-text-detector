# ممیزی ورود Phase 4 و تحویل Phase 3

تاریخ ممیزی: ۲۴ نوامبر ۲۰۲۶. سند Phase 4 به‌عنوان مشخصات اجرا در مخزن موجود اعمال شد؛ فایل‌های پیوست، خودبه‌خود مجوز استفاده از داده یا تأیید دانشگاه محسوب نمی‌شوند.

## وضعیت واقعی در شروع فاز

| قابلیت ادعاشده | شاهد در checkout | نتیجه ورود |
|---|---|---|
| قرارداد داده دانشگاهی و ثبت منشأ برچسب | `src/dataset_governance.py`، `docs/schemas/academic_dataset_record.schema.json` و `academic_dataset_manifest.schema.json`، فرمان `training/validate_academic_dataset.py` | موجود؛ مجوز واقعی را validator اثبات نمی‌کند |
| کنترل leakage و near-duplicate | `src/corpus_split.py` و تست‌های `tests/test_academic_research.py` | موجود؛ paraphrase معنایی/ترجمه را تضمیناً پیدا نمی‌کند |
| مدل‌های baseline ثابت | `config/model_registry.json` و `src/inference.py` | hashها در شروع با artifactها تطبیق داشتند؛ جزئیات پایین |
| گیت پیش از deserialize مدل | `src/inference.py`، `src/model_registry.py` و تست `test_package_candidate_without_explicit_pin_never_deserializes` | موجود؛ hash پیش از `joblib.load` بررسی می‌شود |
| رفتار abstention و دامنه مدل | `src/analysis_agent.py`، `src/schemas.py`، `src/result_v2.py` | مدل خارج از دامنه نامشخص می‌ماند؛ نتیجه دانشگاهی تأیید نشده |
| محدودکردن داده در SQLite | `src/history_repository.py`، تست‌های `tests/test_history_repository.py` | متن کامل و مسیر کامل فایل ذخیره نمی‌شود؛ نام فایل، hash و نتیجه ساختاریافته می‌مانند |
| خروجی با افشای محدودیت | `src/report.py` و `ui/main_window.py` | HTML escape می‌شود؛ CSV فرمول‌پیشوند را escape می‌کند؛ امتیاز خام برای دامنه تأییدنشده منتشر نمی‌شود |
| ingestion و OCR اختیاری | `src/document_reader.py`، `_document_pdf_worker.py`، `document_ocr.py` | PDF/DOCX/TXT و سقف‌ها موجود؛ OCR فقط با مسیرهای محلی تنظیم‌شده |
| بنچمارک Phase 3 | `training/benchmark_inference.py` و `training/benchmark_desktop.py` | inference و پردازش ترتیبی مصنوعی موجود؛ صف/استارت‌آپ/CSV و گارد آفلاین در Phase 4 کامل شد |
| نتایج واقعی Phase 3 | `docs/PHASE3_TEST_RESULTS.md` و `PHASE3_MODEL_COMPARISON.md` | تست عمومی baseline موجود؛ دانشگاهی `ACADEMIC_VALIDATION_NOT_COMPLETED` |

## baseline بازتولیدشده

- فرمان شروع: `python -m pytest -q -rs`؛ **۷۷ passed، ۲ skipped، ۰ failed، ۳۱٫۷۰ ثانیه**. دو skip نبود `c2pa` بود. بعداً اجرای Phase 4 جداگانه ثبت شده است.
- محیط: Windows 11 build 26300، Python 3.12.10، PyQt5 5.15.11، pytest 8.4.2، pypdf 6.21.2، python-docx 1.2.0، scikit-learn 1.9.1، NumPy 2.5.4، joblib 1.6.0، Hazm 0.12.1.
- مدل فارسی `models/fa_pipeline.joblib`: `fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f`.
- مدل انگلیسی `models/en_pipeline.joblib`: `efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca`.
- hashها در `config/model_registry.json` ثبت شده‌اند و هر دو با فایل جاری یکسان‌اند. مدل جدید، train یا pin پژوهشی در این ممیزی انجام نشد.
- محیط با `requirements-win-py312.lock` کاملاً منطبق نیست: pypdf نصب‌شده 6.21.2 است، pin ثبت‌شده 6.21.4. pytest فعال 8.4.2 است، درحالی‌که requirements پایه `pytest>=9.0.3` می‌خواهد. پس این اجرای checkout یک Windows clean-venv نیست.

## موارد باز تحویل Phase 3

| مورد باز | مالک اقدام بعدی | اثر |
|---|---|---|
| corpus دانشگاهی مجاز، مستقل و gold-labeled ارائه نشده | مسئول پژوهش/مجوز دانشگاه | ارزیابی علمی و تأیید دامنه BLOCKED می‌ماند |
| مجوز snapshotهای عمومی موجود در metadata/registry برای بازتوزیع کامل مستند نیست | مالک داده/مجوز | بسته‌سازی مدل/داده نیازمند بازبینی مجوز است |
| split گروهی paraphrase و ترجمه را به‌طور کامل تشخیص نمی‌دهد | پژوهشگر داده | group idهای منبع/نویسنده/ترجمه باید تأمین شوند |
| SQLite رمزنگاری نشده و retention خودکار ندارد | مالک محصول/کاربر میزبان | برای سیاست الزام‌آور نگه‌داری/رمزنگاری سازمانی کافی نیست |
| OCR و C2PA بومی در این میزبان کامل فعال نبودند | مسئول بسته‌بندی Phase 5 | آزمون واقعی OCR/C2PA و مجوز باینری‌ها لازم است |
| پیکربندی Windows/DPI/چندمانیتوره واقعی و حساب تازه/بدون admin آزمایش نشده | QA روی دستگاه تمیز | سازگاری نهایی Windows BLOCKED است |

## وضعیت Git

در شروع، `README.md` تغییر محلی و کد/مستندات/مدل‌ها به شکل untracked در checkout بودند؛ این وضعیت ورودی حفظ شد و هیچ stage یا commit انجام نشد. فایل‌های شخصی corpus یا مقاله به مخزن اضافه نشدند.
