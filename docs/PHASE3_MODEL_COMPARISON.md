# مقایسه مدل‌های Phase 3

**وضعیت دانشگاهی: not evaluated.** هیچ corpus طلایی دانشگاهی دارای مجوز، label verification، consent scope و نگهداری مورد تأیید برای این پروژه ارائه نشده است. بنابراین مدل نامزد، fine-tune، threshold دانشگاهی یا ادعای عملکرد روی مقاله دانشگاهی نداریم.

## خط مبنا روی public test ثبت‌شده

این جدول بازپخش frozen modelها روی split عمومی قبلی با abstention ثابت است، نه ارزیابی مستقل دانشگاهی. Accuracy در این ماتریس abstention را درست نمی‌شمارد. CI با bootstrap گروهی روی article/topic-document groups است.

| مدل/زبان | n test (human/AI) | Accuracy | Macro-F1 | human FPR | Abstention | ۹۵٪ CI برای FPR انسانی | وضعیت |
|---|---:|---:|---:|---:|---:|---:|---|
| char TF-IDF + Logistic Regression / فارسی | 560 (140/420) | 0.754 | 0.729 | 0.129 (18/140) | 0.207 | 0.079–0.186 | مرجع عمومی ثابت؛ خارج از دامنه مقاله دانشگاهی |
| char TF-IDF + Logistic Regression / انگلیسی HC3 open_qa | 943 (237/706) | 0.774 | 0.875 | 0 observed (0/237) | 0.207 | برآورد bootstrap بدون تغییر؛ CI قابل اتکا به‌دست نیامد | مرجع عمومی ثابت؛ خارج از دامنه مقاله دانشگاهی |
| word+char TF-IDF / فارسی یا انگلیسی | — | — | — | — | — | — | not evaluated؛ candidate نیازمند corpus مجاز |
| calibrated Logistic Regression research pipeline | — | — | — | — | — | — | not evaluated روی corpus دانشگاهی |
| lexical gradient boosting | — | — | — | — | — | — | not evaluated روی corpus دانشگاهی |
| encoder محلی (ParsBERT/XLM-R) | — | — | — | — | — | — | وزن آفلاین/مجوز/benchmark در دسترس نیست؛ فعال نشده |

یکسانی امتیاز برخی معیارها با metadata تاریخی به معنی تکرار آزمایش مستقل نیست؛ این بازپخش از همان مدل و همان public split استفاده می‌کند. معیارهای انسانی در داده عمومی نرخ کاربرد واقعی دانشگاه را تخمین نمی‌زنند. مجوز/حق بازتوزیع snapshot عمومی نیز در repo مستند نیست و در registry نیازمند بازبینی است.

**تصمیم فعلی:** baseline فقط به‌عنوان comparator محلی ثابت بماند. فعال‌سازی دانشگاهی، پایلوت تصمیم‌یار یا نتیجه قطعی انسانی/AI توصیه نمی‌شود.

