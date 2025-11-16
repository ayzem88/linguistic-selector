# المختار اللغوي / Linguistic Selector

<div dir="rtl">

## نظرة عامة

أداة متقدمة لاستخراج الكلمات من الأوزان الصرفية والجذور والسياقات من المدونات النصية العربية. يعتمد على محتوى المختار الصرفي ومستخرج الفروع والسياقات.

## المميزات

- 🔍 **استخراج كلمات الأوزان الصرفية**: استخرج كلمات أي وزن صرفي تطلبه من أي مدونة تختارها
- 🌳 **استخراج المشتقات من الجذور**: استخرج مشتقات أي جذر تكتبه من أي مدونة تختارها
- 📝 **استخراج السياقات**: استخرج السياقات لأي كلمة تطلبها من أي مدونة تختارها
- 🎛️ **التحكم في النتائج**: تحكم في عدد النتائج ونسخها بسهولة
- 📚 **دعم مدونات متعددة**: يدعم القرآن الكريم والعهد القديم والعهد الجديد
- 🎨 **واجهة مستخدم حديثة**: واجهة رسومية سهلة الاستخدام باستخدام Tkinter

## التثبيت

### المتطلبات

- Python 3.7 أو أحدث
- Tkinter (عادة يأتي مع Python)
- customtkinter
- pandas
- sqlite3 (يأتي مع Python)

### خطوات التثبيت

1. استنسخ المستودع:
```bash
git clone https://github.com/ayzem88/linguistic-selector.git
cd linguistic-selector
```

2. قم بتثبيت المتطلبات:
```bash
pip install -r requirements.txt
```

3. قم بتشغيل البرنامج:
```bash
python "0.1 المختار اللّغويّ.py"
```

## الاستخدام

### استخراج كلمات من وزن صرفي

1. افتح البرنامج
2. اختر "استخراج الأوزان"
3. أدخل الوزن الصرفي المطلوب (مثل: فَعَلَ، مَفْعُول)
4. اختر المدونة
5. اضغط "استخراج"

### استخراج مشتقات من جذر

1. افتح البرنامج
2. اختر "استخراج الجذور"
3. أدخل الجذر المطلوب (مثل: ك ت ب)
4. اختر المدونة
5. اضغط "استخراج"

### استخراج السياقات

1. افتح البرنامج
2. اختر "استخراج السياقات"
3. أدخل الكلمة المطلوبة
4. اختر المدونة
5. حدد عدد السياقات
6. اضغط "استخراج"

## هيكل المشروع

```
المختار اللغوي/
├── 0.1 المختار اللّغويّ.py          # البرنامج الرئيسي
├── 0.1 عن المختار اللغوي.txt         # معلومات عن البرنامج
├── Map.db                            # قاعدة بيانات الخريطة
├── stop_words.txt                     # قائمة الكلمات المستبعدة
├── img-01.png                        # صورة توضيحية 1
├── img-02.png                        # صورة توضيحية 2
├── img-03.png                        # صورة توضيحية 3
├── القران الكريم/
│   └── القرآن الكريم.txt
├── العهد القديم/
│   └── [ملفات النصوص]
├── العهد الجديد/
│   └── [ملفات النصوص]
└── كشكول/
    └── [ملفات إضافية]
```

## الملفات الرئيسية

- **0.1 المختار اللّغويّ.py**: البرنامج الرئيسي
- **Map.db**: قاعدة بيانات الخريطة للرموز العربية
- **stop_words.txt**: قائمة الكلمات المستبعدة من التحليل
- **القرآن الكريم/**: مدونة القرآن الكريم
- **العهد القديم/**: مدونة العهد القديم
- **العهد الجديد/**: مدونة العهد الجديد

## المدونات المدعومة

- القرآن الكريم
- العهد القديم (45 كتاب)
- العهد الجديد (27 كتاب)

## ملاحظات مهمة

⚠️ **ملاحظة**: بعض ملفات المدونات الكبيرة غير مرفوعة في المستودع. يمكنك إضافة ملفاتك الخاصة في المجلدات المناسبة.

## التطوير المستقبلي

- [ ] دعم المزيد من المدونات
- [ ] تحسين واجهة المستخدم
- [ ] إضافة تصدير النتائج بصيغ متعددة
- [ ] إضافة تحليل إحصائي متقدم
- [ ] دعم البحث المتقدم

## المساهمة

نرحب بمساهماتكم! يرجى قراءة [CONTRIBUTING.md](CONTRIBUTING.md) للمزيد من التفاصيل.

## الترخيص

## عن المطور

**أيمن الطيّب بن نجي** ([ayzem88](https://github.com/ayzem88))

خبير لغوي في معجم الدوحة التاريخي للغة العربية، مهتم بالأدوات والبرامج اللغوية، ومبرمج Vibe Coding.

🌐 **الموقع الشخصي**: [aymannji.com](https://www.aymannji.com/)

هذا المشروع مخصص للاستخدام الأكاديمي والبحثي.

## المطور

تم تطوير هذا المشروع بواسطة **أيمن الطيّب بن نجي** ([ayzem88](https://github.com/ayzem88))

---

# [English]

<div dir="ltr">

## Overview

An advanced tool for extracting words from morphological patterns, roots, and contexts from Arabic text corpora. Based on the content of the morphological selector, branch extractor, and context extractor.

## Features

- 🔍 **Extract words from morphological patterns**: Extract words of any morphological pattern you request from any corpus you choose
- 🌳 **Extract derivatives from roots**: Extract derivatives of any root you write from any corpus you choose
- 📝 **Extract contexts**: Extract contexts for any word you request from any corpus you choose
- 🎛️ **Control results**: Control the number of results and copy them easily
- 📚 **Multiple corpus support**: Supports the Holy Quran, Old Testament, and New Testament
- 🎨 **Modern user interface**: Easy-to-use graphical interface using Tkinter

## Installation

### Requirements

- Python 3.7 or later
- Tkinter (usually comes with Python)
- customtkinter
- pandas
- sqlite3 (comes with Python)

### Installation Steps

1. Clone the repository:
```bash
git clone https://github.com/ayzem88/linguistic-selector.git
cd linguistic-selector
```

2. Install requirements:
```bash
pip install -r requirements.txt
```

3. Run the program:
```bash
python "0.1 المختار اللّغويّ.py"
```

## Usage

### Extract Words from Morphological Pattern

1. Open the program
2. Select "Extract Patterns"
3. Enter the required morphological pattern (e.g., فَعَلَ، مَفْعُول)
4. Choose the corpus
5. Click "Extract"

### Extract Derivatives from Root

1. Open the program
2. Select "Extract Roots"
3. Enter the required root (e.g., ك ت ب)
4. Choose the corpus
5. Click "Extract"

### Extract Contexts

1. Open the program
2. Select "Extract Contexts"
3. Enter the required word
4. Choose the corpus
5. Set the number of contexts
6. Click "Extract"

## Project Structure

```
linguistic-selector/
├── 0.1 المختار اللّغويّ.py          # Main program
├── 0.1 عن المختار اللغوي.txt         # Program information
├── Map.db                            # Map database
├── stop_words.txt                     # Stop words list
├── img-01.png                        # Screenshot 1
├── img-02.png                        # Screenshot 2
├── img-03.png                        # Screenshot 3
├── القران الكريم/
│   └── القرآن الكريم.txt
├── العهد القديم/
│   └── [Text files]
├── العهد الجديد/
│   └── [Text files]
└── كشكول/
    └── [Additional files]
```

## Main Files

- **0.1 المختار اللّغويّ.py**: Main program
- **Map.db**: Map database for Arabic symbols
- **stop_words.txt**: List of words excluded from analysis
- **القرآن الكريم/**: Holy Quran corpus
- **العهد القديم/**: Old Testament corpus
- **العهد الجديد/**: New Testament corpus

## Supported Corpora

- Holy Quran
- Old Testament (45 books)
- New Testament (27 books)

## Important Notes

⚠️ **Note**: Some large corpus files are not uploaded to the repository. You can add your own files in the appropriate folders.

## Future Development

- [ ] Support for more corpora
- [ ] Improve user interface
- [ ] Add export results in multiple formats
- [ ] Add advanced statistical analysis
- [ ] Support advanced search

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for more details.

## License

This project is intended for academic and research use.

## About the Developer

**Ayman Atieb ben NJi** ([ayzem88](https://github.com/ayzem88))

Linguistic expert at the Historical Dictionary of the Arabic Language of Qatar (Doha Dictionary), interested in linguistic tools and software, and a Vibe Coding programmer.

🌐 **Personal Website**: [aymannji.com](https://www.aymannji.com/)

## Development Approach

I adopt the Vibe Coding paradigm in my software projects: rather than writing every line manually, I direct AI models with clear natural-language descriptions of the desired functionality, then evaluate and refine the generated code.

This approach accelerates prototype and module creation, allowing me to focus more on concept and design than on low-level implementation details.

In this repository you'll find tools and projects developed with this mindset — feel free to explore and contribute.

## Developer

Developed by **Ayman Atieb ben NJi** ([ayzem88](https://github.com/ayzem88))

</div>

