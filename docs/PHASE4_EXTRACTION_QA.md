# ماتریس QA ورود و استخراج مقاله

هیچ مقاله دانشگاهی مجاز/دارای ground truth در این اجرا ارائه نشد. fixtureهای آزمون، synthetic و local هستند. خروجی این بخش صرفاً correctness مهندسی روی fixtureهای محدود است.

## ماتریس و شواهد

| سناریو | پوشش/نتیجه واقعی | محدودیت |
|---|---|---|
| TXT UTF-8/UTF-16، متن فارسی و آمیخته، offset بخش‌ها | `tests/test_document_ingestion.py` و `test_phase4_extraction.py` | متن مستقیم؛ encoding حدس‌زده‌شده هشدار می‌دهد |
| DOCX پاراگراف، heading، جدول، header/footer و metadata | `test_docx_keeps_body_order_and_extracts_metadata_and_extra_parts` و fixture جدید exact-content | کادر متن، nested layout و tracked changes ممکن است ناقص باشند؛ Word pagination ندارد |
| DOCX خارجی URL relationship | fixture ZIP بازنویسی‌شده با `TargetMode=External`؛ با socket deny به‌صورت موفق parse شد و هیچ درخواست Python انجام نشد | تست نشان می‌دهد parser این رابطه را دنبال نمی‌کند؛ دفاع OS-level packet trace نیست |
| PDF دو ستون، متن، metadata و reading-order warning | fixture pypdf با دو text object/ستون؛ متن مورد انتظار stream-order استخراج شد و هشدار بازبینی ترتیب صادر شد | آزمون فقط ترتیب stream این PDF را اثبات می‌کند، نه ترتیب درست روی همه PDFهای چندستونه/RTL |
| PDF رمزدار، خراب، timeout و page limit | تست‌های `test_pdf_page_limit_encryption_and_deadline`, `test_subprocess_input_output_bounds_and_real_cancellation`؛ childهای PDF در Windows با Job Object محدودیت ۵۱۲ MiB و kill-on-close دارند | worker sandbox دسترسی فایل/شبکه مستقل ندارد؛ peak RSS فرزند جداگانه نمونه‌برداری نشد |
| PDF اسکن‌شده و mixed OCR | fake OCR در `test_pdf_scan_and_separate_ocr_text`; متن OCR از ورودی detector جدا ماند | OCR بومی Tesseract و کیفیت OCR فارسی روی اسکن واقعی در میزبان حاضر ارزیابی نشد |
| DOCX traversal/macro/archive expansion | `test_rejects_malformed_macro_and_unsafe_archive_entries`, `test_docx_expanded_size_limit_applies_before_content_parsing` | حداکثر archive limits در source اعمال می‌شود؛ corpus مخرب مستقل/شخص ثالث استفاده نشد |
| signature، extension و max file bytes | `test_rejects_spoofed_content_and_size_limit`; Phase 4 snapshot symlink/identity test | symlink test در Windows skip شد چون حساب ایجاد symlink نداشت |
| very long document/chunks/time | bounds در `src/document_reader.py`: ۱۰ MiB پیش‌فرض، ۳۰۰ صفحه PDF، ۲,۰۰۰,۰۰۰ character، ۶۰,۰۰۰ block، ۲۵s استخراج PDF/DOCX، خروجی child حداکثر ۲۴ MiB؛ PDF/Tesseract/ExifTool/C2PA worker روی Windows Job Object memory cap ۵۱۲ MiB دارد | سقف‌ها ظرفیت صف سازمانی را ثابت نمی‌کنند؛ peak RAM واقعی PDF child در benchmark نمونه‌برداری نشد؛ limit آزمایشی ۹۶ MiB در تست oversize worker اعمال شد |
| OCR tool missing/configuration | `test_ocr_unavailable_and_tsv_parsing`; UI خاموش/مسیرها نامعتبر پیام واضح نشان می‌دهد | Tesseract واقعی نصب نبود؛ language data/binary redistribution در scope نیست |
| unsupported/no text/empty/encrypted | errors قابل اقدام در `DocumentReadError` و تست‌های empty/encrypted/corrupt | ترجمه error library raw به UI عمدی نیست؛ پیام‌ها فارسی و کلی هستند |

## اندازه‌گیری agreement روی fixture معلوم

در `tests/test_phase4_extraction.py`، expected body برای TXT و DOCX برابر «Synthetic expected content for extraction verification.» است: هر دو **۶ از ۶ واژه** و متن دقیق یکسان (**۱۰۰٪ agreement** در این fixture). PDF ساختگی انگلیسی یک‌صفحه‌ای expected stream order دارد؛ بعد از یکسان‌سازی whitespace متن دقیق برابر و **۱۰ از ۱۰ واژه** استخراج شد. PDF فارسی synthetic با Type0/ToUnicode، **۱۰۸ از ۱۰۸ واژه** و جریان تمام نویسه‌های متنی برابر پس از حذف whitespace/نشانه‌گذاری داشت. pypdf در heuristic راست‌به‌چپ نشانهٔ پایانی را جابه‌جا/حذف کرد؛ بنابراین آزمون agreement علائم را نادیده می‌گیرد و این رفتار محدود را پنهان نمی‌کند. این fixtureها خودتولیدشده و غیرحساس‌اند؛ درصدها به PDF/DOCX واقعی یا OCR تعمیم‌پذیر نیستند.

بنچمارک نهایی `docs/assets/phase4/benchmark.json` برای TXT/DOCX/PDF فارسی و انگلیسی ورودی مصنوعی دارد. در صف ۳۰تایی، تعداد sampleها برای p95 در `format_language_latency` برابر ۶ برای هر DOCX، ۷ برای هر TXT و فقط ۲ برای هر PDF است؛ p95های PDF صرفاً توصیفی و کم‌نمونه‌اند.

OCR error rate محاسبه نشد چون ground truth اسکن نداریم. نرخ خطای section detection روی مقالات واقعی نیز `not evaluated` است؛ fixtureهای آزمون فقط مثبت‌های مشخص و جداشدن مراجع/جدول/نقل‌قول را می‌سنجند.

## رفتارهای fail-closed و UI

- OCR پیش‌فرض خاموش است و متن OCR فقط preview/warning است، به classifier وارد نمی‌شود.
- اگر PDF text خالی/اسکن‌شده باشد و OCR واقعی در دسترس نباشد، پیام اسکن‌شده/متن موجود نیست و نتیجه `insufficient_evidence` می‌ماند.
- extraction quality غیر از `text_available` باعث نامشخص شدن نتیجه سطح سند می‌شود.
- مسیر فایل در ورودی به‌صورت یک snapshot محدود خوانده می‌شود؛ بررسی identity زمان بازشدن و تغییر موقت size/mtime حین خواندن اضافه شد. provenance نیز پیش از ابزار خارجی، فایل را دوباره hash و snapshot می‌کند.
- CSV/HTML/TXT/JSON/PDF خروجی برای متن untrusted markup escaping یا formula-prefix protection دارند و نتیجه unvalidated را نامشخص نگه می‌دارند.
