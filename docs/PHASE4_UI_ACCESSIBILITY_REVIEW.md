# بازبینی UI و دسترس‌پذیری Phase 4

این بازبینی با PyQt5 واقعی و `QMainWindow.grab()` انجام شد؛ mockup نیست. تمام محتوای تصویر از fixture ساختگی محلی است و classifier خاموش بود تا screenshot معیار یا ادعای علمی نشان ندهد. اندازه‌ها اندازه منطقی Qt در offscreen هستند، نه DPI فیزیکی.

## ثبت تصاویر

برای هر اندازه ۱۰۲۴×۷۶۸، ۱۳۶۶×۷۶۸ و ۱۹۲۰×۱۰۸۰، صفحه گزارش و بازرس در تم روشن و تیره ذخیره شد. ۱۲ تصویر بعد از تغییر Phase 4:

- [بازرس ۱۰۲۴ روشن](assets/phase4/ui/inspector-1024x768-light.png) · [گزارش ۱۰۲۴ تیره](assets/phase4/ui/report-1024x768-dark.png)
- [بازرس ۱۳۶۶ تیره](assets/phase4/ui/inspector-1366x768-dark.png) · [گزارش ۱۳۶۶ روشن](assets/phase4/ui/report-1366x768-light.png)
- [بازرس ۱۹۲۰ روشن](assets/phase4/ui/inspector-1920x1080-light.png) · [گزارش ۱۹۲۰ تیره](assets/phase4/ui/report-1920x1080-dark.png)

نسخه‌های قبلی برای مقایسه: `phase2_ui_review/screenshots/contact_1024x768_light_inspector.png` و `phase2_ui_review/screenshots/contact_1366x768_dark_inspector.png`.

## یافته‌ها و تغییرها

| شدت | یافته/سناریو | نتیجه |
|---|---|---|
| بالا/بحرانی | هم‌پوشانی کنترل‌ها، پنجره بسته‌شدن گزارش یا ناوبری غیرقابل دسترس در اندازه‌های هدف | در screenshotهای واقعی offscreen مشاهده نشد؛ تست smoke هر ۹ صفحه را باز می‌کند |
| P2 ـ اصلاح‌شده | اندازه سه پنل بازرس پس از restart ذخیره نمی‌شد و راه بازگشت به layout ساده نداشت | splitter state با `QSettings`، debounce، limit state و دکمه بازنشانی اضافه شد؛ تست persistence/reset دارد |
| P2 ـ اصلاح‌شده | خروجی موجود بدون تأیید صریح می‌توانست جایگزین شود | فایل موجود/symlink پیش از export تأیید Yes/Cancel می‌خواهد؛ تست Cancel محتوای قبلی را نگه می‌دارد |
| P2 ـ باقی‌مانده | در ۱۰۲۴، سه پنل بازرس متراکم‌اند و متن طولانی/گزارش از viewport بلندتر است | scroll عمودی فعال است، محتوای صفحه در دسترس می‌ماند، tooltip در مقدارهای جدولی موجود است؛ بازچینش خودکار پنل‌ها به دو ستون اضافه نشد |
| P3 ـ بررسی‌نشده | کنتراست رنگ، screen reader فارسی، DPI واقعی، multi-monitor و input focus سخت‌افزاری | ابزار سنجش کنتراست و سخت‌افزار/اسکرین‌ریدر موجود نبود؛ برای Phase 5 باز است |

## کنترل‌های اجراشده

- آزمون smoke روی ناوبری RTL، تغییر theme، keyboard shortcut `Ctrl+F`، focus search، صفحه ۶۵۰×۳۵۵ و scroll navigation اجرا شد.
- Zoom با بزرگ/کوچک‌کردن preview بررسی شد؛ نام‌های بلند/یونیکد در UI دارای tooltip یا نشان basename هستند، ولی یک آزمون تصویری جداگانه برای هر نام بسیار بلند انجام نشد.
- رنگ تنها رمز وضعیت نیست؛ state text و status description هم نمایش داده می‌شوند. status/feedbackهای فارسی در UI حضور دارند.
- اسکرین‌شات‌های جدید گزارش محلی را با status «اعتبارسنجی ثبت نشده» و پیام احتیاط نشان می‌دهند؛ متن مقاله ساختگی است و هیچ score واقعی/دستی روی تصویر اضافه نشده.
- از ۱۲ تصویر، سه نماینده به‌صورت دستی زوم و بررسی شدند: inspector روشن ۱۰۲۴×۷۶۸، report تیره ۱۰۲۴×۷۶۸ و inspector تیره ۱۳۶۶×۷۶۸. هر ۱۲ فایل تولید و فهرست شدند، اما بازبینی دستی pixel-by-pixel برای همه انجام نشد.
- ابزار capture: `python -m training.capture_ui_review --output-dir docs/assets/phase4/ui`.

## محدودیت اندازه‌گیری

Qt با platform `offscreen` و فونت‌های موجود Windows اجرا شد. رزولوشن واقعی monitor، scale factor ۱۲۵٪/۱۵۰٪، mixed-DPI multi-monitor، touch، screen reader، high-contrast mode و clean user-profile آزمایش نشده‌اند؛ آن gateها BLOCKED هستند.
