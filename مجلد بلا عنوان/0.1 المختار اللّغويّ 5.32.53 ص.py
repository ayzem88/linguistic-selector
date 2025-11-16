
import os
import re
import glob
import sqlite3
import ast
import tkinter as tk
from tkinter import ttk, Toplevel, Label, messagebox, filedialog
import customtkinter
import concurrent.futures
import pandas as pd
import math
from collections import Counter, defaultdict

class ArabicProcessor:
    def __init__(self):
        # التعبيرات النمطية للتشكيل والحروف
        self.arabic_diacritics = re.compile(r"[\u064B-\u0652]")
        self.arabic_letters = r'\u0621-\u064A'
        self.arabic_symbols = {}

    def add_optional_tashkeel_and_grouping_weights(self, pattern, letters_match_type='full', diacritics_match_type='full'):
        # معالجة التشكيل حسب الخيار المحدد
        if diacritics_match_type == 'full':
            pattern = re.sub(r"[ًٌٍَُِّْ]", lambda m: f"{m.group()}", pattern)
        elif diacritics_match_type == 'partial':
            pattern = re.sub(r"[ًٌٍَُِّْ]", lambda m: f"[{m.group()}]?", pattern)
        else:
            raise ValueError("نوع مطابقة التشكيل غير معروف. استخدم 'full' أو 'partial'.")

        # معالجة الحروف حسب الخيار المحدد
        if letters_match_type == 'full':
            pattern = f"(?<![{self.arabic_letters}]){pattern}(?![{self.arabic_letters}])"
        elif letters_match_type == 'partial':
            pattern = f"(?<![{self.arabic_letters}])[{self.arabic_letters}]*{pattern}[{self.arabic_letters}]*(?![{self.arabic_letters}])"
        else:
            raise ValueError("نوع مطابقة الحروف غير معروف. استخدم 'full' أو 'partial'.")

        return pattern

    def add_optional_tashkeel_and_grouping_contexts(self, word, letters_match_type='full', diacritics_match_type='full'):
        # إزالة التشكيل من الكلمة إذا كانت المطابقة جزئية للتشكيل
        if diacritics_match_type == 'partial':
            word = re.sub(self.arabic_diacritics, '', word)
            new_word = ''
            for char in word:
                if re.match(f"[{self.arabic_letters}]", char):
                    new_word += char + '[\u064B-\u0652]*'  # تشكيل اختياري بعد الحرف
                else:
                    new_word += re.escape(char)
            word = new_word
        else:
            word = re.escape(word)

        if letters_match_type == 'partial':
            pattern = word
        else:
            pattern = f"\\b{word}\\b"

        return pattern

    def replace_symbols_weights(self, word):
        return ''.join([self.arabic_symbols.get(char, char) for char in word])

    def load_arabic_symbols(self, db_path):
        # الاتصال بقاعدة البيانات وقراءة الرموز العربية
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM map_data")
        rows = cursor.fetchall()
        self.arabic_symbols = {key: value for key, value in rows}
        conn.close()

# الكلاس المشترك لإدارة الملفات
class FileManager:
    @staticmethod
    def search_pattern_in_file(file_path, pattern):
        results = []
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
            matches = re.findall(pattern, content)
            results.extend(matches)
        return results

    @staticmethod
    def read_weights(file_path):
        weights = []
        with open(file_path, 'r', encoding='utf-8') as file:
            for line in file:
                line = line.strip()
                if line and not line.startswith('#'):
                    weights.append(line)
        return weights

# ---------- أدوات المعالجة النصيّة للمختار التركيبي ----------
class TextProcessor:
    DIACRITICS_RE = re.compile(r"[\u0617-\u061A\u064B-\u0652]")
    AR_LETTER_RE  = re.compile(r"[\u0600-\u06FF]+")
    @staticmethod
    def remove_diacritics(text): return TextProcessor.DIACRITICS_RE.sub("", text)
    @staticmethod
    def read_file(path):
        for enc in ("utf-8", "cp1256", "latin-1"):
            try: return open(path, encoding=enc).read()
            except UnicodeDecodeError: continue
        raise UnicodeDecodeError(f"تعذّر فك ترميز {path}")

class StopWords:
    def __init__(self, path):
        raw = TextProcessor.remove_diacritics(TextProcessor.read_file(path))
        self.stops = set(TextProcessor.AR_LETTER_RE.findall(raw))
    def is_stop(self, tok): return TextProcessor.remove_diacritics(tok) in self.stops

# ---------- استخراج التوكنات والمركبات ----------
class TokenExtractor:
    WORD_RE = re.compile(r"^[\u0600-\u06FF]+$")
    def __init__(self, folder, stopwords, match_mode):
        self.folder, self.sw, self.mode = folder, stopwords, match_mode
        if match_mode not in (1, 2, 3): raise ValueError("match_mode يجب أن يكون 1 أو 2 أو 3")
    def norm(self, w): return (TextProcessor.remove_diacritics(w)
                               if self.mode == 2 else w)

    def extract(self):
        uni = Counter(); bi = Counter()
        ctx = defaultdict(lambda: {'L':Counter(), 'R':Counter()})
        files = defaultdict(set)

        for fn in os.listdir(self.folder):
            if not fn.lower().endswith(".txt"): continue
            toks = TextProcessor.AR_LETTER_RE.findall(
                       TextProcessor.read_file(os.path.join(self.folder, fn)))
            toks = [self.norm(w) for w in toks
                    if self.WORD_RE.match(w) and not self.sw.is_stop(w)]
            for i, w in enumerate(toks): uni[w] += 1
            for i in range(len(toks)-1):
                w1, w2 = toks[i], toks[i+1]
                key = f"{w1} {w2}"
                bi[key] += 1; files[key].add(fn)
                if i > 0: ctx[key]['L'][toks[i-1]] += 1
                if i+2 < len(toks): ctx[key]['R'][toks[i+2]] += 1
        return uni, bi, files, ctx

# ---------- المقاييس الإحصائية ----------
class Stats:
    @staticmethod
    def pmi(f12, f1, f2, N): return math.log2((f12/N)/((f1/N)*(f2/N))) if f1 and f2 else 0
    @staticmethod
    def t_score(f12, f1, f2, N):
        exp = (f1 * f2) / N
        return (f12 - exp) / math.sqrt(f12) if f12 else 0
    @staticmethod
    def ll(f12, f1, f2, N):
        k11 = f12; k12 = f1 - f12; k21 = f2 - f12; k22 = N - (f1 + f2 - f12)
        def term(k, m): return k * math.log(k / m) if k and m else 0
        row1, row2 = k11 + k12, k21 + k22
        col1, col2 = k11 + k21, k12 + k22
        m11 = row1 * col1 / N; m12 = row1 * col2 / N
        m21 = row2 * col1 / N; m22 = row2 * col2 / N
        return 2 * sum(term(k, m) for k, m in ((k11, m11), (k12, m12), (k21, m21), (k22, m22)))
    @staticmethod
    def entropy(counter):
        tot = sum(counter.values())
        return -sum((c / tot) * math.log2(c / tot) for c in counter.values()) if tot else 0

# ---------- تصنيف الترشيح ----------
class Classify:
    @staticmethod
    def basic(pmi, t, ll):
        if pmi >= 7 and t >= 5 and ll >= 150: return "ترجيح قوي جدًّا"
        elif pmi >= 6 and t >= 4 and ll >= 100: return "ترجيح قوي"
        elif pmi >= 5 and t >= 3.5 and ll >= 70: return "ترجيح محتمل جدًّا"
        elif pmi >= 4 and t >= 3 and ll >= 50: return "ترجيح محتمل"
        elif pmi >= 3 and t >= 2.5 and ll >= 20: return "تركيب ضعيف"
        else: return "تركيب ضعيف جدًّا"

    @staticmethod
    def comprehensive(pmi, t, ll, spread, density, strong, pmi_ll, entropy):
        score = sum([
            pmi >= 6, t >= 4, ll >= 100,
            spread >= 3, density >= 2,
            strong == "نعم", pmi_ll < 0.15,
            entropy >= 1.0
        ])
        return ("ترجيح قوي جدًّا"     if score >= 8 else
                "ترجيح قوي"         if score >= 6 else
                "ترجيح محتمل جدًّا" if score >= 5 else
                "ترجيح محتمل"       if score >= 4 else
                "تركيب ضعيف"        if score >= 2 else
                "تركيب ضعيف جدًّا")

class MainApplication:
    def __init__(self):
        self.custom_font = ("Sakkal Majalla", 20)
        customtkinter.set_appearance_mode("Dark")
        customtkinter.set_default_color_theme("blue")
        self.window = customtkinter.CTk()
        self.window.title("المختار اللّغوي")
        self.window.geometry("1200x700")
        self.window.resizable(True, True)
        self.window.configure(bg="#2E2E2E")
        self.top_buttons_frame = customtkinter.CTkFrame(self.window, fg_color="#1F1F1F")
        self.top_buttons_frame.pack(side="top", fill="x")
        self.top_buttons = []
        self.create_top_buttons()
        self.content_frame = customtkinter.CTkFrame(self.window, fg_color="#2E2E2E")
        self.content_frame.pack(fill="both", expand=True)
        self.processor = ArabicProcessor()
        self.file_manager = FileManager()
        self.symbols_db_path = r"Map.db"
        self.create_sections()
        self.show_contact()
        self.window.mainloop()
    def create_top_buttons(self):
        buttons = [("الأوزان", self.show_weights),("المشتقّات", self.show_derivatives), ("السّياقات", self.show_contexts),("التركيبات", self.show_compounds),("للتواصل", self.show_contact)]
        for (text, command) in buttons:
            btn = customtkinter.CTkButton(
                self.top_buttons_frame,
                text=text,
                command=lambda c=command, b=text: self.on_top_button_click(c, b),
                font=self.custom_font,
                fg_color="#4B4B4B",
                hover_color="#5A5A5A",
                corner_radius=0,
                text_color="#FFFFFF")
            btn.pack(side="right", padx=2, pady=2, fill="x", expand=True)
            self.top_buttons.append((btn, text))
    def on_top_button_click(self, command, button_text):
        for btn, text in self.top_buttons:
            if text == button_text:
                btn.configure(fg_color="gray")
            else:
                btn.configure(fg_color="#4B4B4B")
        command()
    def create_sections(self):
        self.weights_section = WeightsApp(self.content_frame, self.processor, self.file_manager, self.symbols_db_path)
        self.derivatives_section = DerivativesApp(self.content_frame, self.processor, self.file_manager, self.symbols_db_path)
        self.contexts_section = ContextsApp(self.content_frame, self.processor, self.file_manager, self.symbols_db_path)
        self.compounds_section = CompoundsApp(self.content_frame, self.processor, self.file_manager, self.symbols_db_path)
        self.contact_section = ContactInfo(self.content_frame)
    def hide_all_sections(self):
        for section in [self.weights_section, self.derivatives_section, self.contexts_section, self.compounds_section, self.contact_section]:
            section.frame.pack_forget()
    def show_weights(self):
        self.hide_all_sections()
        self.weights_section.frame.pack(fill="both", expand=True)
    def show_derivatives(self):
        self.hide_all_sections()
        self.derivatives_section.frame.pack(fill="both", expand=True)
    def show_contexts(self):
        self.hide_all_sections()
        self.contexts_section.frame.pack(fill="both", expand=True)
    def show_compounds(self):
        self.hide_all_sections()
        self.compounds_section.frame.pack(fill="both", expand=True)
    def show_contact(self):
        self.hide_all_sections()
        self.contact_section.frame.pack(fill="both", expand=True)
class WeightsApp:
    def __init__(self, parent, processor, file_manager, db_path):
        self.processor = processor
        self.file_manager = file_manager
        self.db_path = db_path
        self.frame = customtkinter.CTkFrame(parent, fg_color="#2E2E2E")
        self.initialize_variables()
        self.initialize_gui()
    def initialize_variables(self):
        self.blog_folder_path = ""
        self.matching_option_var = tk.IntVar()
        self.matching_option_var.set(0)
        self.option_buttons = []
        self.search_type_var = tk.StringVar(value='weights_only')  # إضافة هذا السطر
    def initialize_gui(self):
        self.results_frame = customtkinter.CTkFrame(self.frame, fg_color="#2E2E2E")
        self.results_frame.place(relx=0, rely=0, relwidth=0.7, relheight=1)
        
        # إنشاء Treeview للنتائج
        self.tree_frame = tk.Frame(self.results_frame, bg="#2E2E2E")
        self.tree_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0), pady=10)
        
        # إنشاء Treeview مع أعمدة
        self.tree = ttk.Treeview(self.tree_frame, columns=("weight", "word", "count", "context", "book"), show="headings", height=20)
        
        # تعريف الأعمدة
        self.tree.heading("weight", text="الوزن", anchor="e")
        self.tree.heading("word", text="الكلمة", anchor="e")
        self.tree.heading("count", text="التكرار", anchor="e")
        self.tree.heading("context", text="السياق", anchor="e")
        self.tree.heading("book", text="المصدر", anchor="e")
        
        # تعيين عرض الأعمدة مع مرونة
        total_width = 1000  # العرض الإجمالي
        self.tree.column("weight", width=int(total_width*0.15), anchor="e", stretch=True)
        self.tree.column("word", width=int(total_width*0.20), anchor="e", stretch=True)
        self.tree.column("count", width=int(total_width*0.10), anchor="e", stretch=True)
        self.tree.column("context", width=int(total_width*0.40), anchor="e", stretch=True)
        self.tree.column("book", width=int(total_width*0.15), anchor="e", stretch=True)
        
        # تخصيص مظهر Treeview
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
                       background="#FFFFFF",
                       foreground="#000000",
                       fieldbackground="#FFFFFF",
                       font=("Sakkal Majalla", 14),
                       rowheight=30,
                       borderwidth=1,
                       relief="solid")
        style.configure("Treeview.Heading", 
                       background="#4B4B4B",
                       foreground="#FFFFFF",
                       font=("Sakkal Majalla", 16, "bold"),
                       borderwidth=1,
                       relief="solid")
        style.map("Treeview",
                 background=[("selected", "#0078D7")],
                 foreground=[("selected", "#FFFFFF")])
        
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        
        # إضافة شريط التمرير
        self.scrollbar = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # إضافة شريط التمرير الأفقي
        self.h_scrollbar = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree.configure(xscrollcommand=self.h_scrollbar.set)
        self.options_frame = customtkinter.CTkFrame(self.frame, fg_color="#1F1F1F")
        self.options_frame.place(relx=0.7, rely=0, relwidth=0.3, relheight=1)
        self.main_frame_options = customtkinter.CTkFrame(self.options_frame, fg_color="#1F1F1F")
        self.main_frame_options.pack(fill="both", expand=True, padx=10, pady=10)
        self.browse_button_weights = customtkinter.CTkButton(
            self.main_frame_options,
            text="اختيار مجلد المدونة",
            command=self.browse_blog_folder,
            font=("Sakkal Majalla", 20),
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF"
        )
        self.browse_button_weights.pack(pady=(0, 10), padx=10, fill="x")
        self.folder_status_frame = customtkinter.CTkFrame(
            self.main_frame_options,
            fg_color="transparent",
            width=0,
            height=0
        )
        self.folder_status_frame.pack(pady=(0, 20), padx=10, fill="x")
        self.folder_selected_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="",
            font=("Sakkal Majalla", 18),
            text_color="#FFFFFF",
            bg_color="transparent"
        )
        self.selected_folder_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="",
            font=("Sakkal Majalla", 13),
            fg_color="transparent",
            text_color="#FFFFFF",
            wraplength=250,
            justify="left",
            bg_color="transparent"
        )
        self.weights_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=("Sakkal Majalla", 20),
            placeholder_text="أدخل الأوزان مفصولة بفاصلة",
            corner_radius=8,
            fg_color="#4B4B4B",
            text_color="#FFFFFF",
            border_color="#6C7A89",
            justify="center",
            border_width=1
        )
        self.weights_entry.pack(fill="x", pady=(0, 15), padx=10)
        self.create_matching_options()
        self.contexts_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=("Sakkal Majalla", 20),
            placeholder_text="عدد النتائج المطلوبة",
            corner_radius=8,
            fg_color="#4B4B4B",
            text_color="#FFFFFF",
            border_color="#6C7A89",
            justify="center",
            border_width=1
        )
        self.context_length_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=("Sakkal Majalla", 20),
            placeholder_text="طول السياق المطلوب (مثال: 3-3)",
            corner_radius=8,
            fg_color="#4B4B4B",
            text_color="#FFFFFF",
            border_color="#6C7A89",
            justify="center",
            border_width=1
        )
        self.create_search_type_options()
        self.contexts_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=("Sakkal Majalla", 20),
            placeholder_text="عدد النتائج المطلوبة",
            corner_radius=8,
            fg_color="#4B4B4B",
            text_color="#FFFFFF",
            border_color="#6C7A89",
            justify="center",
            border_width=1
        )
        self.context_length_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=("Sakkal Majalla", 20),
            placeholder_text="طول السياق المطلوب (مثال: 3-3)",
            corner_radius=8,
            fg_color="#4B4B4B",
            text_color="#FFFFFF",
            border_color="#6C7A89",
            justify="center",
            border_width=1
        )
        self.execute_button_weights = customtkinter.CTkButton(
            self.main_frame_options,
            text="ابحث",
            command=self.execute_weights,
            font=("Sakkal Majalla", 20),
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF"
        )
        self.execute_button_weights.pack(pady=20, padx=10, fill="x")
        self.copy_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="نسخ النّتائج",
            command=self.copy_results,
            font=("Sakkal Majalla", 20),
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.copy_button.pack(pady=10, padx=10, anchor='e')
        self.about_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="عن البرنامج",
            command=self.show_about,
            font=("Sakkal Majalla", 20),
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.about_button.pack(pady=10, padx=10, anchor='e')
    def create_matching_options(self):
        options = [
            ("مطابقة تامّة للحروف والتّشكيل", 1),
            ("مطابقة تامّة للحروف، وجزئيّة للتّشكيل", 2),
            ("مطابقة جزئيّة للحروف وتامّة للتّشكيل", 3),
            ("مطابقة جزئيّة للحروف والتّشكيل", 4)
        ]
        for text, value in options:
            button = customtkinter.CTkButton(
                self.main_frame_options,
                text=text,
                command=lambda v=value: self.update_option_selection(v),
                font=("Sakkal Majalla", 18),
                fg_color="#1F1F1F",
                hover_color="#3B3B3B",
                corner_radius=8,
                text_color="#FFFFFF",
                border_width=0,
                anchor="e",
                width=300,
                height=40
            )
            button.pack(anchor="w", pady=5, padx=10, fill="x")
            self.option_buttons.append((button, value))
    def update_option_selection(self, selected_value):
        self.matching_option_var.set(selected_value)
        for btn, val in self.option_buttons:
            if val == selected_value:
                btn.configure(text_color="#FF0000")  # اللون عند التحديد (أحمر كمثال)
            else:
                btn.configure(text_color="#FFFFFF")  # اللون عند عدم التحديد (أبيض)
    def create_search_type_options(self):
        def on_click(value):
            self.search_type_var.set(value)
            self.update_search_type_selection(value)
        self.search_type_buttons = []
        options = [
            ("بحث الأوزان فقط", 'weights_only'),
            ("بحث سياقات الأوزان", 'contexts_of_weights')
        ]
        for text, value in options:
            button = customtkinter.CTkButton(
                self.main_frame_options,
                text=text,
                command=lambda v=value: on_click(v),
                font=("Sakkal Majalla", 18),
                fg_color="#1F1F1F",
                hover_color="#3B3B3B",
                corner_radius=8,
                text_color="#FFFFFF",
                border_width=0,
                anchor="e",
                width=300,
                height=40
            )
            button.pack(anchor="w", pady=5, padx=10, fill="x")
            self.search_type_buttons.append((button, value))
        self.update_search_type_selection(self.search_type_var.get())
    def update_search_type_selection(self, selected_value):
        for btn, val in self.search_type_buttons:
            if val == selected_value:
                btn.configure(text_color="#FF0000")  # اللون عند التحديد
            else:
                btn.configure(text_color="#FFFFFF")  # اللون عند عدم التحديد
        if selected_value == 'contexts_of_weights':
            self.contexts_entry.pack(fill="x", pady=5, padx=10)
            self.context_length_entry.pack(fill="x", pady=5, padx=10)
        else:
            self.contexts_entry.pack_forget()
            self.context_length_entry.pack_forget()
    def browse_blog_folder(self):
        directory_path = filedialog.askdirectory()
        if directory_path:
            self.blog_folder_path = directory_path
            self.folder_selected_label.pack(side="left", padx=(0, 10))
            self.selected_folder_label.pack(side="left")
            self.selected_folder_label.configure(text=self.truncate_path(self.blog_folder_path, 50))
            self.folder_selected_label.bind("<Enter>", lambda e: self.show_tooltip(e, self.blog_folder_path))
            self.folder_selected_label.bind("<Leave>", self.hide_tooltip)
        else:
            self.folder_selected_label.pack_forget()
            self.selected_folder_label.pack_forget()
            self.selected_folder_label.configure(text="")
    def truncate_path(self, path, max_length):
        if len(path) <= max_length:
            return path
        else:
            return "..." + path[-(max_length-3):]
    def show_tooltip(self, event, text):
        tooltip = Toplevel(self.frame)
        tooltip.wm_overrideredirect(True)
        tooltip.geometry(f"+{event.x_root + 10}+{event.y_root + 10}")
        label = Label(tooltip, text=text, background="#E5E5E5", relief="solid", borderwidth=1, font=("Arial", 10))
        label.pack()
        event.widget.tooltip = tooltip
    def hide_tooltip(self, event):
        if hasattr(event.widget, 'tooltip'):
            event.widget.tooltip.destroy()
            del event.widget.tooltip
    def execute_weights(self):
        if not os.path.exists(self.db_path):
            messagebox.showerror("خطأ", "ملف قاعدة البيانات غير موجود في المسار المحدد.")
            return
        self.processor.load_arabic_symbols(self.db_path)
        if not self.blog_folder_path:
            messagebox.showerror("خطأ", "يرجى اختيار مجلد المدونة.")
            return
        weights_input = self.weights_entry.get().strip()
        if not weights_input:
            messagebox.showerror("خطأ", "يرجى إدخال الأوزان.")
            return
        weights = [weight.strip() for weight in re.split('[,،]', weights_input) if weight.strip()]
        if not weights:
            messagebox.showerror("خطأ", "يرجى إدخال أوزان صحيحة.")
            return
        matching_option = self.matching_option_var.get()
        if matching_option == 0:
            messagebox.showerror("خطأ", "يرجى اختيار نوع المطابقة.")
            return
        if matching_option == 1:
            letters_match_type = 'full'
            diacritics_match_type = 'full'
        elif matching_option == 2:
            letters_match_type = 'full'
            diacritics_match_type = 'partial'
        elif matching_option == 3:
            letters_match_type = 'partial'
            diacritics_match_type = 'full'
        elif matching_option == 4:
            letters_match_type = 'partial'
            diacritics_match_type = 'partial'
        else:
            messagebox.showerror("خطأ", "الخيار غير صالح.")
            return
        # مسح الجدول
        for item in self.tree.get_children():
            self.tree.delete(item)
        file_paths = [os.path.join(self.blog_folder_path, file_name)
                      for file_name in os.listdir(self.blog_folder_path)
                      if file_name.endswith('.txt')]
        if not file_paths:
            messagebox.showerror("خطأ", "لا توجد ملفات نصية في مجلد المدونة.")
            return
        search_type = self.search_type_var.get()
        if search_type == 'weights_only':
            # مسح الجدول
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            for weight in weights:
                weight_with_tashkeel = self.processor.replace_symbols_weights(weight)
                pattern = self.processor.add_optional_tashkeel_and_grouping_weights(
                    weight_with_tashkeel,
                    letters_match_type=letters_match_type,
                    diacritics_match_type=diacritics_match_type
                )
                all_results = []
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    futures = [executor.submit(FileManager.search_pattern_in_file, file_path, pattern)
                               for file_path in file_paths]
                    for future in concurrent.futures.as_completed(futures):
                        results = future.result()
                        all_results.extend(results)
                
                counts = {}
                for result in all_results:
                    counts[result] = counts.get(result, 0) + 1
                sorted_results = sorted(counts.items(), key=lambda x: x[1], reverse=True)
                
                for result, count in sorted_results:
                    self.tree.insert("", "end", values=(weight, result, count, "", ""))
        elif search_type == 'contexts_of_weights':
            context_count = self.contexts_entry.get().strip()
            if context_count:
                try:
                    max_results = int(context_count)
                    if max_results <= 0:
                        raise ValueError
                except ValueError:
                    messagebox.showerror("خطأ", "يرجى إدخال عدد صحيح موجب للنتائج المطلوبة.")
                    return
            else:
                max_results = 10  # القيمة الافتراضية
            context_length = self.context_length_entry.get().strip()
            if context_length:
                try:
                    before, after = map(int, context_length.split('-'))
                    if before < 0 or after < 0:
                        raise ValueError
                    if before > 10 or after > 10:
                        messagebox.showwarning("تحذير", "تم تجاوز الحد الأقصى لطول السياق. سيتم تعيينه إلى 10-10.")
                        before = min(before, 10)
                        after = min(after, 10)
                except ValueError:
                    messagebox.showerror("خطأ", "يرجى إدخال طول السياق المطلوب بالشكل الصحيح (مثال: 3-3).")
                    return
            else:
                before, after = 3, 3  # القيم الافتراضية
            
            # مسح الجدول
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            results = {weight: {'sentences': [], 'books': [], 'exact_words': []} for weight in weights}
            for weight in weights:
                weight_with_tashkeel = self.processor.replace_symbols_weights(weight)
                pattern = self.processor.add_optional_tashkeel_and_grouping_weights(
                    weight_with_tashkeel,
                    letters_match_type=letters_match_type,
                    diacritics_match_type=diacritics_match_type
                )
                for file_path in file_paths:
                    try:
                        with open(file_path, 'r', encoding='utf-8') as file:
                            file_text = file.read()
                            book_name = os.path.splitext(os.path.basename(file_path))[0]
                            if len(results[weight]['sentences']) >= max_results:
                                continue
                            matches = re.finditer(pattern, file_text, re.UNICODE)
                            for match in matches:
                                if len(results[weight]['sentences']) >= max_results:
                                    break
                                start = match.start()
                                end = match.end()
                                exact_word = match.group()
                                context = self.extract_context_from_text(
                                    file_text,
                                    start,
                                    end,
                                    before,
                                    after
                                )
                                if context == '':
                                    continue
                                results[weight]['sentences'].append(context)
                                results[weight]['books'].append(book_name)
                                results[weight]['exact_words'].append(exact_word)
                    except Exception as e:
                        print(f"Error processing file {file_path}: {e}")
            
            for weight in weights:
                if len(results[weight]['sentences']) == 0:
                    self.tree.insert("", "end", values=(weight, "لم نجد سياقات", "", "", ""))
                else:
                    for i, (context, book_name) in enumerate(zip(results[weight]['sentences'], results[weight]['books'])):
                        exact_word = results[weight]['exact_words'][i]
                        self.tree.insert("", "end", values=(weight, exact_word, "", context, book_name))
        else:
            messagebox.showerror("خطأ", "نوع البحث غير معروف.")
            return
        # تم الانتهاء من البحث
    def extract_context_from_text(self, text, start_idx, end_idx, n_before, n_after):
        words = []
        word_boundaries = []
        for match in re.finditer(r'\S+', text):
            words.append(match.group())
            word_boundaries.append((match.start(), match.end()))
        word_index = None
        for idx, (start, end) in enumerate(word_boundaries):
            if start <= start_idx < end:
                word_index = idx
                break
        if word_index is None:
            return ''
        start_word = max(0, word_index - n_before)
        end_word = min(len(words), word_index + n_after + 1)
        context_words = words[start_word:end_word]
        context = ' '.join(context_words)
        return context
    def copy_results(self):
        # جمع البيانات من الجدول
        data = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            data.append('\t'.join(str(v) for v in values))
        
        if data:
            # إضافة رؤوس الأعمدة
            headers = "الوزن\tالكلمة\tالتكرار\tالسياق\tالمصدر"
            text = headers + '\n' + '\n'.join(data)
            self.frame.master.clipboard_clear()
            self.frame.master.clipboard_append(text)
            messagebox.showinfo("تم النسخ", "تم نسخ النتائج إلى الحافظة.")
        else:
            messagebox.showwarning("تحذير", "لا توجد نتائج للنسخ.")
    def show_about(self):
        about_text = (
            " يبحث البرنامج في الملفّات الحاسوبيّة بصيغة نصّيّة، سواء أكانت مصدرًا واحدًا أم أكثر من ذلك\n"
            " يستطيع المستعمل البحث عن أي لفظ عن طريق البحث عن إدخال وزنه الصّرفيّ\n"
            " يحوّل البرنامج الوزن الصرفيّ إلى تعابير نمطيّة يفهمها الحاسوب\n"
            " يمكن البحث عن اللّفظ عن طريق المطابقة التّامة للحروف والتّشكيل أو المطابقة الجزئيّة للحروف والتّشكيل\n"
            " يستخرج البرنامج تكرار اللّفظ في المصادر المبحوث فيها، ويعرضها مرتّبة من الأكثر إلى الأقلّ\n\n"
        )
        # مسح الجدول وعرض النص
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # إضافة النص كصف واحد في الجدول
        self.tree.insert("", "end", values=("", about_text, "", "", ""))
class DerivativesApp:
    def __init__(self, parent, processor, file_manager, db_path):
        self.processor = processor
        self.file_manager = file_manager
        self.db_path = db_path
        self.frame = customtkinter.CTkFrame(parent, fg_color="#2E2E2E")
        self.directory_path = ""
        self.enable_vowel_processing = False  # متغير للتحكم في تفعيل معالجة الحروف
        self.initialize_gui()
    def initialize_gui(self):
        self.custom_font = ("Sakkal Majalla", 20)
        self.button_fg_color = "#4B4B4B"
        self.button_hover_color = "#5A5A5A"
        self.entry_bg_color = "#4B4B4B"
        self.entry_border_color = "#6C7A89"
        self.label_text_color = "#FFFFFF"
        self.bg_color = "#2E2E2E"
        self.results_frame = customtkinter.CTkFrame(self.frame, fg_color=self.bg_color)
        self.results_frame.place(relx=0, rely=0, relwidth=0.7, relheight=1)
        
        # إنشاء Treeview للنتائج
        self.tree_frame = tk.Frame(self.results_frame, bg=self.bg_color)
        self.tree_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0), pady=10)
        
        # إنشاء Treeview مع أعمدة
        self.tree = ttk.Treeview(self.tree_frame, columns=("word", "count", "root"), show="headings", height=20)
        
        # تعريف الأعمدة
        self.tree.heading("word", text="الكلمة", anchor="e")
        self.tree.heading("count", text="التكرار", anchor="e")
        self.tree.heading("root", text="الجذر", anchor="e")
        
        # تعيين عرض الأعمدة مع مرونة
        total_width = 650  # العرض الإجمالي
        self.tree.column("word", width=int(total_width*0.46), anchor="e", stretch=True)
        self.tree.column("count", width=int(total_width*0.23), anchor="e", stretch=True)
        self.tree.column("root", width=int(total_width*0.31), anchor="e", stretch=True)
        
        # تخصيص مظهر Treeview
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
                       background="#FFFFFF",
                       foreground="#000000",
                       fieldbackground="#FFFFFF",
                       font=("Sakkal Majalla", 14),
                       rowheight=30,
                       borderwidth=1,
                       relief="solid")
        style.configure("Treeview.Heading", 
                       background="#4B4B4B",
                       foreground="#FFFFFF",
                       font=("Sakkal Majalla", 16, "bold"),
                       borderwidth=1,
                       relief="solid")
        style.map("Treeview",
                 background=[("selected", "#0078D7")],
                 foreground=[("selected", "#FFFFFF")])
        
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        
        # إضافة شريط التمرير
        self.scrollbar = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # إضافة شريط التمرير الأفقي
        self.h_scrollbar = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree.configure(xscrollcommand=self.h_scrollbar.set)
        self.options_frame = customtkinter.CTkFrame(self.frame, fg_color="#1F1F1F")
        self.options_frame.place(relx=0.7, rely=0, relwidth=0.3, relheight=1)
        self.main_frame_options = customtkinter.CTkFrame(self.options_frame, fg_color="#1F1F1F")
        self.main_frame_options.pack(fill="both", expand=True, padx=10, pady=10)
        self.browse_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="اختيار مجلد المدونة",
            command=self.browse_folder,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.browse_button.pack(pady=(0, 10), padx=10, fill="x")
        self.folder_status_frame = customtkinter.CTkFrame(
            self.main_frame_options,
            fg_color="transparent",
            width=0,
            height=0
        )
        self.folder_status_frame.pack(pady=(0, 20), padx=10, fill="x")
        self.folder_selected_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="المجلد المختار:",
            font=("Sakkal Majalla", 18),
            text_color=self.label_text_color,
            bg_color="transparent"
        )
        self.selected_folder_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="",
            font=("Sakkal Majalla", 16),
            fg_color="transparent",
            text_color=self.label_text_color,
            wraplength=250,
            justify="left",
            bg_color="transparent"
        )
        self.root_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="أدخل الجذر",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.root_entry.pack(fill="x", pady=5, padx=10)
        self.excluded_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="الحروف المستثناة",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.excluded_entry.pack(fill="x", pady=5, padx=10)
        self.length_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="طول الكلمة: 3-7",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.length_entry.pack(fill="x", pady=5, padx=10)
        self.execute_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="ابحث",
            command=self.execute,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.execute_button.pack(pady=20, padx=10, fill="x")
        self.toggle_vowel_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="تفعيل المعتلّ",
            command=self.toggle_vowel_processing,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color,
            width=150  # تحديد عرض الزر ليكون أصغر
        )
        self.toggle_vowel_button.pack(pady=10, padx=10, anchor='e')  # محاذاة الزر إلى اليمين
        self.copy_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="نسخ النتائج",
            command=self.copy_results,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150  # تحديد عرض الزر ليكون أصغر
        )
        self.copy_button.pack(pady=10, padx=10, anchor='e')  # محاذاة الزر إلى اليمين
        self.about_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="عن البرنامج",
            command=self.show_about,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.about_button.pack(pady=10, padx=10, anchor='e')  # محاذاة الزر إلى اليمين
    def browse_folder(self):
        directory_path = filedialog.askdirectory()
        if directory_path:
            self.directory_path = directory_path
            self.folder_selected_label.pack(side="left", padx=(0, 10))
            self.selected_folder_label.pack(side="left")
            self.selected_folder_label.configure(text=self.truncate_path(self.directory_path, 50))
            self.folder_selected_label.bind("<Enter>", lambda e: self.show_tooltip(e, self.directory_path))
            self.folder_selected_label.bind("<Leave>", self.hide_tooltip)
        else:
            self.folder_selected_label.pack_forget()
            self.selected_folder_label.pack_forget()
            self.selected_folder_label.configure(text="")
            self.directory_path = ""
    def truncate_path(self, path, max_length):
        if len(path) <= max_length:
            return path
        else:
            return "..." + path[-(max_length-3):]
    def show_tooltip(self, event, text):
        tooltip = tk.Toplevel(self.frame)
        tooltip.wm_overrideredirect(True)
        tooltip.geometry(f"+{event.x_root + 10}+{event.y_root + 10}")
        label = tk.Label(tooltip, text=text, background="#E5E5E5", relief="solid", borderwidth=1, font=("Arial", 10))
        label.pack()
        event.widget.tooltip = tooltip
    def hide_tooltip(self, event):
        if hasattr(event.widget, 'tooltip'):
            event.widget.tooltip.destroy()
            del event.widget.tooltip
    def execute(self):
        if not hasattr(self, 'directory_path') or not self.directory_path:
            messagebox.showwarning("تحذير", "يرجى تحديد مجلد المدونة.")
            return
        root = self.root_entry.get().strip()
        excluded_letters = self.excluded_entry.get().strip()
        length_range = self.length_entry.get().strip()
        if not root:
            messagebox.showwarning("تحذير", "يرجى إدخال الجذر.")
            return
        min_length = max_length = None
        try:
            if '-' in length_range:
                parts = length_range.split('-')
                min_length = int(parts[0].strip())
                max_length = int(parts[1].strip())
            elif length_range.strip():
                min_length = max_length = int(length_range.strip())
            else:
                min_length = 3  # قيمة افتراضية إذا لم يتم إدخال مدى
                max_length = 20
        except ValueError:
            messagebox.showerror("خطأ", "يرجى إدخال مدى أطوال صحيح (مثال: 3-7).")
            return
        self.find_words_with_sequence(self.directory_path, root, excluded_letters, min_length, max_length)
    def find_words_with_sequence(self, directory_path, root, excluded_letters, min_length, max_length):
        allowed_letters = r"أإءئآؤسلتمونيهاةكًٌٍَُِّْ"  # تمت إزالة حرف "ا"
        hamza_variations = ['ء', 'أ', 'إ', 'آ', 'ؤ', 'ئ']
        wawi_variations = ['و', 'ي', 'ا']
        def letter_pattern(letter):
            if self.enable_vowel_processing:
                if letter == 'ء':
                    return '.*[ءأإآؤئ]'
                elif letter == 'و' or letter == 'ي':
                    return '.*[ويا]'
                else:
                    return f'.*{letter}'
            else:
                return f'.*{letter}'
        root_letters = [letter_pattern(letter) for letter in root]
        pattern = f'{"".join(root_letters)}.*'
        allowed_chars = set(root + allowed_letters)
        if self.enable_vowel_processing:
            if 'ء' in root:
                allowed_chars.update(hamza_variations)
            if 'و' in root or 'ي' in root:
                allowed_chars.update(wawi_variations)
        word_counts = {}
        for filename in os.listdir(directory_path):
            if filename.endswith(".txt"):
                file_path = os.path.join(directory_path, filename)
                with open(file_path, 'r', encoding='utf-8') as file:
                    words = file.read().split()
                    for word in words:
                        cleaned_word = re.sub("[ًٌٍَُِّْ]", "", word)
                        if excluded_letters and any(letter in cleaned_word for letter in excluded_letters):
                            continue
                        word_length = len(cleaned_word)
                        if word_length < min_length or word_length > max_length:
                            continue
                        if re.search(pattern, cleaned_word) and set(cleaned_word).issubset(allowed_chars):
                            word_counts[word] = word_counts.get(word, 0) + 1
        sorted_words = sorted(word_counts.items(), key=lambda item: item[1], reverse=True)
        
        # مسح الجدول
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        if sorted_words:
            for word, count in sorted_words:
                self.tree.insert("", "end", values=(word, count, root))
        else:
            self.tree.insert("", "end", values=("لا توجد نتائج مطابقة", "", ""))
    def copy_results(self):
        # جمع البيانات من الجدول
        data = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            data.append('\t'.join(str(v) for v in values))
        
        if data:
            # إضافة رؤوس الأعمدة
            headers = "الكلمة\tالتكرار\tالجذر"
            text = headers + '\n' + '\n'.join(data)
            self.frame.master.clipboard_clear()
            self.frame.master.clipboard_append(text)
            messagebox.showinfo("نسخ", "تم نسخ النتائج إلى الحافظة.")
        else:
            messagebox.showwarning("تحذير", "لا توجد نتائج للنسخ.")
    def toggle_vowel_processing(self):
        self.enable_vowel_processing = not self.enable_vowel_processing
        if self.enable_vowel_processing:
            self.toggle_vowel_button.configure(text="إلغاء المعتلّ")
        else:
            self.toggle_vowel_button.configure(text="تفعيل المعتلّ")
    def show_about(self):
        about_text = (
            " برنامج (المشتقّات) هو أحد أفراد عائلة (المختار اللّغويّ لمعالجة اللّغة العربيّة)\n\n"
            " يبحث البرنامج في الملفّات الحاسوبيّة بصيغة نصّيّة، سواء أكانت مصدرًا واحدًا أم أكثر من ذلك\n"
            " يستطيع المستعمل البحث عن أيّ كلمة عن طريق كتابة جذرها اللّغويّ\n"
            " يبحث البرنامج عن أيّ كلمة تحتوي الجذر المُدخل سواء أكان ثلاثيًّا أم رباعيًّا أم أكثر من ذلك\n"			
            " يراعي البرنامج المهموز  بجميع صوره عند استخراج الكلمات المطلوبة\n"
	    "يراعي البرنامج المعتلّ، بحيث يسمح للمستخدم البحث عن المباني المشتقة من المعتلّ (المثال، الأجوف، النّاقص) بدقّة\n"			
            " يراعي البرنامج أنّ أحرف الزيادة هي (سألتمونيها) فقط، ولا يسمح لأيّ حرف آخر بالظهور في الكلمة المستخرجة\n"			
            " يسمح البرنامج بتحديد طول الكلمة المراد استخراجها من خلال إدخال عدد الحروف المطلوبة\n"			
            " يسمح البرنامج باستثناء أيّ كلمات تحتوي أحرفا محدّدًا، وذلك لتنقية المخرجات من المباني غير المستهدفة\n"	
            " يستخرج البرنامج تكرار الألفاظ في المصادر المبحوث فيها، ويعرضها مرتّبة من الأكثر إلى الأقلّ\n\n"
        )
        # مسح الجدول وعرض النص
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # إضافة النص كصف واحد في الجدول
        self.tree.insert("", "end", values=(about_text, "", ""))
class ContextsApp:
    def __init__(self, parent, processor, file_manager, db_path):
        self.processor = processor
        self.file_manager = file_manager
        self.db_path = db_path
        self.frame = customtkinter.CTkFrame(parent, fg_color="#2E2E2E")
        self.directory_path = ""
        self.initialize_gui()
    def initialize_gui(self):
        self.custom_font = ("Sakkal Majalla", 20)
        self.button_fg_color = "#4B4B4B"
        self.button_hover_color = "#5A5A5A"
        self.entry_bg_color = "#4B4B4B"
        self.entry_border_color = "#6C7A89"
        self.label_text_color = "#FFFFFF"
        self.bg_color = "#2E2E2E"
        self.results_frame = customtkinter.CTkFrame(self.frame, fg_color=self.bg_color)
        self.results_frame.place(relx=0, rely=0, relwidth=0.7, relheight=1)
        
        # إنشاء Treeview للنتائج
        self.tree_frame = tk.Frame(self.results_frame, bg=self.bg_color)
        self.tree_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0), pady=10)
        
        # إنشاء Treeview مع أعمدة
        self.tree = ttk.Treeview(self.tree_frame, columns=("word", "context", "book"), show="headings", height=20)
        
        # تعريف الأعمدة
        self.tree.heading("word", text="الكلمة", anchor="e")
        self.tree.heading("context", text="السياق", anchor="e")
        self.tree.heading("book", text="المصدر", anchor="e")
        
        # تعيين عرض الأعمدة مع مرونة
        total_width = 850  # العرض الإجمالي
        self.tree.column("word", width=int(total_width*0.21), anchor="e", stretch=True)
        self.tree.column("context", width=int(total_width*0.63), anchor="e", stretch=True)
        self.tree.column("book", width=int(total_width*0.16), anchor="e", stretch=True)
        
        # تخصيص مظهر Treeview
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
                       background="#FFFFFF",
                       foreground="#000000",
                       fieldbackground="#FFFFFF",
                       font=("Sakkal Majalla", 14),
                       rowheight=30,
                       borderwidth=1,
                       relief="solid")
        style.configure("Treeview.Heading", 
                       background="#4B4B4B",
                       foreground="#FFFFFF",
                       font=("Sakkal Majalla", 16, "bold"),
                       borderwidth=1,
                       relief="solid")
        style.map("Treeview",
                 background=[("selected", "#0078D7")],
                 foreground=[("selected", "#FFFFFF")])
        
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        
        # إضافة شريط التمرير
        self.scrollbar = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # إضافة شريط التمرير الأفقي
        self.h_scrollbar = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree.configure(xscrollcommand=self.h_scrollbar.set)
        self.options_frame = customtkinter.CTkFrame(self.frame, fg_color="#1F1F1F")
        self.options_frame.place(relx=0.7, rely=0, relwidth=0.3, relheight=1)
        self.main_frame_options = customtkinter.CTkFrame(self.options_frame, fg_color="#1F1F1F")
        self.main_frame_options.pack(fill="both", expand=True, padx=10, pady=10)
        self.browse_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="اختيار مجلد المدونة",
            command=self.browse_folder,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.browse_button.pack(pady=(0, 10), padx=10, fill="x")
        self.folder_status_frame = customtkinter.CTkFrame(
            self.main_frame_options,
            fg_color="transparent",
            width=0,
            height=0
        )
        self.folder_status_frame.pack(pady=(0, 20), padx=10, fill="x")
        self.folder_selected_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="المجلد المختار:",
            font=("Sakkal Majalla", 18),
            text_color=self.label_text_color,
            bg_color="transparent"
        )
        self.selected_folder_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="",
            font=("Sakkal Majalla", 16),
            fg_color="transparent",
            text_color=self.label_text_color,
            wraplength=250,
            justify="left",
            bg_color="transparent"
        )
        self.words_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="الكلمة أو الكلمات المبحوث عنها",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.words_entry.pack(fill="x", pady=5, padx=10)
        self.contexts_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="عدد النتائج المطلوبة",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.contexts_entry.pack(fill="x", pady=5, padx=10)
        self.context_length_entry = customtkinter.CTkEntry(
            self.main_frame_options,
            font=self.custom_font,
            placeholder_text="طول السياق المطلوب (مثال: 3-3)",
            corner_radius=8,
            fg_color=self.entry_bg_color,
            text_color=self.label_text_color,
            border_color=self.entry_border_color,
            border_width=1,
            justify="center"
        )
        self.context_length_entry.pack(fill="x", pady=5, padx=10)
        self.matching_options_frame = customtkinter.CTkFrame(self.main_frame_options, fg_color="transparent")
        self.matching_options_frame.pack(pady=10, padx=10, fill="x")
        self.match_option = 1  # القيمة الافتراضية هي 1
        self.option_buttons = []
        options = [
            ("مطابقة تامّة للحروف والتّشكيل", 1),
            ("مطابقة تامّة للحروف، وجزئيّة للتّشكيل", 2),
            ("مطابقة جزئيّة للحروف وتامّة للتّشكيل", 3),
            ("مطابقة جزئيّة للحروف والتّشكيل", 4)
        ]
        for text, value in options:
            button = customtkinter.CTkButton(
                self.matching_options_frame,
                text=text,
                command=lambda v=value: self.select_option(v),
                font=("Sakkal Majalla", 18),
                fg_color="transparent",
                hover_color=self.button_hover_color,
                text_color=self.label_text_color,
                corner_radius=8,
                anchor='e',  # محاذاة النص إلى اليمين
            )
            button.pack(anchor='e', pady=5, fill='x')
            self.option_buttons.append((button, value))
        self.select_option(self.match_option)
        self.search_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="ابحث",
            command=self.search,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.search_button.pack(pady=20, padx=10, fill="x")
        self.copy_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="نسخ النّتائج",
            command=self.copy_results,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150  # تحديد عرض الزر ليكون أصغر
        )
        self.copy_button.pack(pady=10, padx=10, anchor='e')  # محاذاة الزر إلى اليمين
        self.about_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="عن البرنامج",
            command=self.show_about,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.about_button.pack(pady=10, padx=10, anchor='e')  # محاذاة الزر إلى اليمين
    def select_option(self, value):
        self.match_option = value
        for button, val in self.option_buttons:
            if val == value:
                # هذا هو الزر المحدد
                button.configure(text_color="red")
            else:
                # إعادة تعيين الأزرار الأخرى
                button.configure(text_color=self.label_text_color)
    def browse_folder(self):
        directory_path = filedialog.askdirectory()
        if directory_path:
            self.directory_path = directory_path
            self.folder_selected_label.pack(side="left", padx=(0, 10))
            self.selected_folder_label.pack(side="left")
            self.selected_folder_label.configure(text=self.truncate_path(self.directory_path, 50))
            self.folder_selected_label.bind("<Enter>", lambda e: self.show_tooltip(e, self.directory_path))
            self.folder_selected_label.bind("<Leave>", self.hide_tooltip)
        else:
            self.folder_selected_label.pack_forget()
            self.selected_folder_label.pack_forget()
            self.selected_folder_label.configure(text="")
            self.directory_path = ""
    def truncate_path(self, path, max_length):
        if len(path) <= max_length:
            return path
        else:
            return "..." + path[-(max_length-3):]
    def show_tooltip(self, event, text):
        tooltip = tk.Toplevel(self.frame)
        tooltip.wm_overrideredirect(True)
        tooltip.geometry(f"+{event.x_root + 10}+{event.y_root + 10}")
        label = tk.Label(tooltip, text=text, background="#E5E5E5", relief="solid", borderwidth=1, font=("Arial", 10))
        label.pack()
        event.widget.tooltip = tooltip
    def hide_tooltip(self, event):
        if hasattr(event.widget, 'tooltip'):
            event.widget.tooltip.destroy()
            del event.widget.tooltip
    def search(self):
        selected_folder = getattr(self, 'directory_path', '')
        search_terms = self.words_entry.get().strip()
        context_count = self.contexts_entry.get().strip()
        context_length = self.context_length_entry.get().strip()
        if not selected_folder:
            messagebox.showerror("خطأ", "يرجى اختيار المجلد الذي يحتوي على ملفات النصوص.")
            return
        if not search_terms:
            messagebox.showerror("خطأ", "يرجى إدخال الكلمة أو الكلمات المبحوث عنها.")
            return
        if context_count:
            try:
                max_results = int(context_count)
                if max_results <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("خطأ", "يرجى إدخال عدد صحيح موجب للنتائج المطلوبة.")
                return
        else:
            max_results = 10  # القيمة الافتراضية
        if context_length:
            try:
                before, after = map(int, context_length.split('-'))
                if before < 0 or after < 0:
                    raise ValueError
                if before > 10 or after > 10:
                    messagebox.showwarning("تحذير", "تم تجاوز الحد الأقصى لطول السياق. سيتم تعيينه إلى 10-10.")
                    before = min(before, 10)
                    after = min(after, 10)
            except ValueError:
                messagebox.showerror("خطأ", "يرجى إدخال طول السياق المطلوب بالشكل الصحيح (مثال: 3-3).")
                return
        else:
            before, after = 3, 3  # القيم الافتراضية
        if '-' in search_terms or '،' in search_terms:
            search_words = [word.strip() for word in re.split('[-،]', search_terms) if word.strip()]
        else:
            search_words = [search_terms.strip()]
        if not search_words:
            messagebox.showerror("خطأ", "يرجى إدخال كلمة أو أكثر للبحث عنها، مفصولة بفواصل إذا كانت متعددة.")
            return
        arabic_processor = ArabicProcessor()
        match_option = self.match_option
        if match_option == 1:
            letters_match_type = 'full'
            diacritics_match_type = 'full'
        elif match_option == 2:
            letters_match_type = 'full'
            diacritics_match_type = 'partial'
        elif match_option == 3:
            letters_match_type = 'partial'
            diacritics_match_type = 'full'
        elif match_option == 4:
            letters_match_type = 'partial'
            diacritics_match_type = 'partial'
        else:
            letters_match_type = 'full'
            diacritics_match_type = 'full'
        search_patterns = []
        for word in search_words:
            pattern = arabic_processor.add_optional_tashkeel_and_grouping_contexts(
                word,
                letters_match_type=letters_match_type,
                diacritics_match_type=diacritics_match_type
            )
            search_patterns.append(pattern)
        results = {word: {'sentences': [], 'books': [], 'exact_words': []} for word in search_words}
        max_contexts_per_word = max_results
        for file_path in glob.glob(os.path.join(selected_folder, '*.txt')):
            try:
                with open(file_path, 'r', encoding='utf-8') as file:
                    file_text = file.read()
                    book_name = os.path.splitext(os.path.basename(file_path))[0]
                    for word, pattern in zip(search_words, search_patterns):
                        if len(results[word]['sentences']) >= max_contexts_per_word:
                            continue  # الانتقال إلى الكلمة التالية إذا تم الوصول إلى الحد الأقصى
                        # البحث عن جميع التطابقات في النص
                        matches = re.finditer(pattern, file_text, re.UNICODE)
                        for match in matches:
                            if len(results[word]['sentences']) >= max_contexts_per_word:
                                break  # الخروج من الحلقة إذا تم الوصول إلى الحد الأقصى
                            start = match.start()
                            end = match.end()
                            # الحصول على الكلمة المطابقة كما هي في النص
                            exact_word = match.group()
                            # استخراج السياق
                            context = self.extract_context_from_text(
                                file_text,
                                start,
                                end,
                                before,
                                after
                            )
                            if context == '':
                                continue  # تجاوز إذا لم يتم استخراج السياق بشكل صحيح
                            results[word]['sentences'].append(context)
                            results[word]['books'].append(book_name)
                            results[word]['exact_words'].append(exact_word)
            except Exception as e:
                print(f"Error processing file {file_path}: {e}")
        # مسح الجدول
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for search_word in search_words:
            if len(results[search_word]['sentences']) == 0:
                self.tree.insert("", "end", values=(search_word, "لم نجد سياقات", ""))
            else:
                for i, (result, book_name) in enumerate(zip(results[search_word]['sentences'], results[search_word]['books'])):
                    exact_word = results[search_word]['exact_words'][i]
                    self.tree.insert("", "end", values=(exact_word, result, book_name))
    def extract_context_from_text(self, text, start_idx, end_idx, n_before, n_after):
        words = []
        word_boundaries = []
        for match in re.finditer(r'\S+', text):
            words.append(match.group())
            word_boundaries.append((match.start(), match.end()))
        word_index = None
        for idx, (start, end) in enumerate(word_boundaries):
            if start <= start_idx < end:
                word_index = idx
                break
        if word_index is None:
            return ''
        start_word = max(0, word_index - n_before)
        end_word = min(len(words), word_index + n_after + 1)
        context_words = words[start_word:end_word]
        context = ' '.join(context_words)
        return context
    def copy_results(self):
        try:
            # جمع البيانات من الجدول
            data = []
            for item in self.tree.get_children():
                values = self.tree.item(item)['values']
                data.append('\t'.join(str(v) for v in values))
            
            if data:
                # إضافة رؤوس الأعمدة
                headers = "الكلمة\tالسياق\tالمصدر"
                text = headers + '\n' + '\n'.join(data)
                self.frame.master.clipboard_clear()
                self.frame.master.clipboard_append(text)
                messagebox.showinfo("تم النسخ", "تم نسخ النتائج إلى الحافظة.")
            else:
                messagebox.showwarning("تحذير", "لا توجد نتائج لنسخها.")
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء نسخ النتائج: {e}")
    def show_about(self):
        about_text = (
            " برنامج (السّياقات) هو أحد أفراد عائلة (المختار اللّغويّ لمعالجة اللّغة العربيّة)\n\n"
            " يبحث البرنامج في الملفّات الحاسوبيّة بصيغة نصّيّة، سواء أكانت مصدرًا واحدًا أم أكثر من ذلك\n"
            " يستطيع المستعمل البحث عن سياقات أيّ كلمة في المصادر المختارة (المدوّنة)\n"
            " يمكن تحديد أسماء المصادر الّتي ظهرت فيها السّياقات\n"
            " يمكن البحث عن اللّفظ عن طريق المطابقة التّامة للحروف والتّشكيل أو المطابقة الجزئيّة للحروف والتّشكيل\n"
            " يمكن تحديد عدد النّتائج وطول السّياق المطلوب\n"
        )
        # مسح الجدول وعرض النص
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # إضافة النص كصف واحد في الجدول
        self.tree.insert("", "end", values=(about_text, "", ""))

class CompoundsApp:
    def __init__(self, parent, processor, file_manager, db_path):
        self.processor = processor
        self.file_manager = file_manager
        self.db_path = db_path
        self.frame = customtkinter.CTkFrame(parent, fg_color="#2E2E2E")
        self.directory_path = ""
        self.stop_words_path = ""
        self.initialize_gui()
    
    def initialize_gui(self):
        self.custom_font = ("Sakkal Majalla", 20)
        self.button_fg_color = "#4B4B4B"
        self.button_hover_color = "#5A5A5A"
        self.entry_bg_color = "#4B4B4B"
        self.entry_border_color = "#6C7A89"
        self.label_text_color = "#FFFFFF"
        self.bg_color = "#2E2E2E"
        
        # إطار النتائج
        self.results_frame = customtkinter.CTkFrame(self.frame, fg_color=self.bg_color)
        self.results_frame.place(relx=0, rely=0, relwidth=0.7, relheight=1)
        
        # إنشاء Treeview للنتائج
        self.tree_frame = tk.Frame(self.results_frame, bg=self.bg_color)
        self.tree_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0), pady=10)
        
        # إنشاء Treeview مع أعمدة
        self.tree = ttk.Treeview(self.tree_frame, columns=("compound", "frequency", "pmi", "t_score", "ll", "classification", "spread", "density", "entropy"), show="headings", height=20)
        
        # تعريف الأعمدة
        self.tree.heading("compound", text="المركب", anchor="e")
        self.tree.heading("frequency", text="التكرار", anchor="e")
        self.tree.heading("pmi", text="PMI", anchor="e")
        self.tree.heading("t_score", text="t-score", anchor="e")
        self.tree.heading("ll", text="log-likelihood", anchor="e")
        self.tree.heading("classification", text="التصنيف", anchor="e")
        self.tree.heading("spread", text="الانتشار", anchor="e")
        self.tree.heading("density", text="الكثافة", anchor="e")
        self.tree.heading("entropy", text="الانتروبيا", anchor="e")
        
        # تعيين عرض الأعمدة مع مرونة
        total_width = 1030  # العرض الإجمالي
        self.tree.column("compound", width=int(total_width*0.19), anchor="e", stretch=True)
        self.tree.column("frequency", width=int(total_width*0.10), anchor="e", stretch=True)
        self.tree.column("pmi", width=int(total_width*0.08), anchor="e", stretch=True)
        self.tree.column("t_score", width=int(total_width*0.08), anchor="e", stretch=True)
        self.tree.column("ll", width=int(total_width*0.12), anchor="e", stretch=True)
        self.tree.column("classification", width=int(total_width*0.15), anchor="e", stretch=True)
        self.tree.column("spread", width=int(total_width*0.10), anchor="e", stretch=True)
        self.tree.column("density", width=int(total_width*0.10), anchor="e", stretch=True)
        self.tree.column("entropy", width=int(total_width*0.08), anchor="e", stretch=True)
        
        # تخصيص مظهر Treeview
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
                       background="#FFFFFF",
                       foreground="#000000",
                       fieldbackground="#FFFFFF",
                       font=("Sakkal Majalla", 12),
                       rowheight=25,
                       borderwidth=1,
                       relief="solid")
        style.configure("Treeview.Heading", 
                       background="#4B4B4B",
                       foreground="#FFFFFF",
                       font=("Sakkal Majalla", 14, "bold"),
                       borderwidth=1,
                       relief="solid")
        style.map("Treeview",
                 background=[("selected", "#0078D7")],
                 foreground=[("selected", "#FFFFFF")])
        
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        
        # إضافة شريط التمرير
        self.scrollbar = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # إضافة شريط التمرير الأفقي
        self.h_scrollbar = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree.configure(xscrollcommand=self.h_scrollbar.set)
        
        # إطار الخيارات
        self.options_frame = customtkinter.CTkFrame(self.frame, fg_color="#1F1F1F")
        self.options_frame.place(relx=0.7, rely=0, relwidth=0.3, relheight=1)
        
        self.main_frame_options = customtkinter.CTkFrame(self.options_frame, fg_color="#1F1F1F")
        self.main_frame_options.pack(fill="both", expand=True, padx=10, pady=10)
        
        # زر اختيار مجلد المدونة
        self.browse_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="اختيار مجلد المدونة",
            command=self.browse_folder,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.browse_button.pack(pady=(0, 10), padx=10, fill="x")
        
        # إطار حالة المجلد
        self.folder_status_frame = customtkinter.CTkFrame(
            self.main_frame_options,
            fg_color="transparent",
            width=0,
            height=0
        )
        self.folder_status_frame.pack(pady=(0, 20), padx=10, fill="x")
        
        self.folder_selected_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="المجلد المختار:",
            font=("Sakkal Majalla", 18),
            text_color=self.label_text_color,
            bg_color="transparent"
        )
        
        self.selected_folder_label = customtkinter.CTkLabel(
            self.folder_status_frame,
            text="",
            font=("Sakkal Majalla", 16),
            fg_color="transparent",
            text_color=self.label_text_color,
            wraplength=250,
            justify="left",
            bg_color="transparent"
        )
        
        # زر اختيار ملف الكلمات المستثناة
        self.browse_stopwords_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="اختيار ملف الكلمات المستثناة",
            command=self.browse_stopwords,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.browse_stopwords_button.pack(pady=(0, 10), padx=10, fill="x")
        
        # إطار حالة ملف الكلمات المستثناة
        self.stopwords_status_frame = customtkinter.CTkFrame(
            self.main_frame_options,
            fg_color="transparent",
            width=0,
            height=0
        )
        self.stopwords_status_frame.pack(pady=(0, 20), padx=10, fill="x")
        
        self.stopwords_selected_label = customtkinter.CTkLabel(
            self.stopwords_status_frame,
            text="ملف الكلمات المستثناة:",
            font=("Sakkal Majalla", 18),
            text_color=self.label_text_color,
            bg_color="transparent"
        )
        
        self.selected_stopwords_label = customtkinter.CTkLabel(
            self.stopwords_status_frame,
            text="",
            font=("Sakkal Majalla", 16),
            fg_color="transparent",
            text_color=self.label_text_color,
            wraplength=250,
            justify="left",
            bg_color="transparent"
        )
        
        # خيارات المطابقة
        self.matching_options_frame = customtkinter.CTkFrame(self.main_frame_options, fg_color="transparent")
        self.matching_options_frame.pack(pady=10, padx=10, fill="x")
        
        self.match_option = 2  # القيمة الافتراضية
        self.option_buttons = []
        options = [
            ("مطابقة تامة بالتشكيل", 1),
            ("مطابقة جزئية بلا تشكيل", 2),
            ("نقل الكلمات كما كُتبت", 3)
        ]
        
        for text, value in options:
            button = customtkinter.CTkButton(
                self.matching_options_frame,
                text=text,
                command=lambda v=value: self.select_option(v),
                font=("Sakkal Majalla", 18),
                fg_color="transparent",
                hover_color=self.button_hover_color,
                text_color=self.label_text_color,
                corner_radius=8,
                anchor='e',
            )
            button.pack(anchor='e', pady=5, fill='x')
            self.option_buttons.append((button, value))
        
        self.select_option(self.match_option)
        
        # زر التنفيذ
        self.execute_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="تحليل التركيبات",
            command=self.execute_analysis,
            font=self.custom_font,
            fg_color=self.button_fg_color,
            hover_color=self.button_hover_color,
            corner_radius=8,
            text_color=self.label_text_color
        )
        self.execute_button.pack(pady=20, padx=10, fill="x")
        
        # زر نسخ النتائج
        self.copy_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="نسخ النّتائج",
            command=self.copy_results,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.copy_button.pack(pady=10, padx=10, anchor='e')
        
        # زر عن البرنامج
        self.about_button = customtkinter.CTkButton(
            self.main_frame_options,
            text="عن البرنامج",
            command=self.show_about,
            font=self.custom_font,
            fg_color="#4B4B4B",
            hover_color="#5A5A5A",
            corner_radius=8,
            text_color="#FFFFFF",
            width=150
        )
        self.about_button.pack(pady=10, padx=10, anchor='e')
    
    def select_option(self, value):
        self.match_option = value
        for button, val in self.option_buttons:
            if val == value:
                button.configure(text_color="red")
            else:
                button.configure(text_color=self.label_text_color)
    
    def browse_folder(self):
        directory_path = filedialog.askdirectory()
        if directory_path:
            self.directory_path = directory_path
            self.folder_selected_label.pack(side="left", padx=(0, 10))
            self.selected_folder_label.pack(side="left")
            self.selected_folder_label.configure(text=self.truncate_path(self.directory_path, 50))
            self.folder_selected_label.bind("<Enter>", lambda e: self.show_tooltip(e, self.directory_path))
            self.folder_selected_label.bind("<Leave>", self.hide_tooltip)
        else:
            self.folder_selected_label.pack_forget()
            self.selected_folder_label.pack_forget()
            self.selected_folder_label.configure(text="")
            self.directory_path = ""
    
    def browse_stopwords(self):
        file_path = filedialog.askopenfilename(
            title="اختر ملف الكلمات المستثناة",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if file_path:
            self.stop_words_path = file_path
            self.stopwords_selected_label.pack(side="left", padx=(0, 10))
            self.selected_stopwords_label.pack(side="left")
            self.selected_stopwords_label.configure(text=self.truncate_path(self.stop_words_path, 50))
        else:
            self.stopwords_selected_label.pack_forget()
            self.selected_stopwords_label.pack_forget()
            self.selected_stopwords_label.configure(text="")
            self.stop_words_path = ""
    
    def truncate_path(self, path, max_length):
        if len(path) <= max_length:
            return path
        else:
            return "..." + path[-(max_length-3):]
    
    def show_tooltip(self, event, text):
        tooltip = tk.Toplevel(self.frame)
        tooltip.wm_overrideredirect(True)
        tooltip.geometry(f"+{event.x_root + 10}+{event.y_root + 10}")
        label = tk.Label(tooltip, text=text, background="#E5E5E5", relief="solid", borderwidth=1, font=("Arial", 10))
        label.pack()
        event.widget.tooltip = tooltip
    
    def hide_tooltip(self, event):
        if hasattr(event.widget, 'tooltip'):
            event.widget.tooltip.destroy()
            del event.widget.tooltip
    
    def execute_analysis(self):
        if not self.directory_path:
            messagebox.showerror("خطأ", "يرجى اختيار مجلد المدونة.")
            return
        
        if not self.stop_words_path:
            messagebox.showerror("خطأ", "يرجى اختيار ملف الكلمات المستثناة.")
            return
        
        try:
            # إنشاء كائن StopWords
            stop_words = StopWords(self.stop_words_path)
            
            # إنشاء كائن TokenExtractor
            extractor = TokenExtractor(self.directory_path, stop_words, self.match_option)
            
            # استخراج البيانات
            # مسح الجدول
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            # إضافة رسالة "جاري التحليل"
            self.tree.insert("", "end", values=("جاري تحليل التركيبات...", "", "", "", "", "", "", "", ""))
            self.tree.update()
            
            uni, bi, files, ctx = extractor.extract()
            N = sum(bi.values())
            
            if N == 0:
                # مسح الجدول وإضافة رسالة الخطأ
                for item in self.tree.get_children():
                    self.tree.delete(item)
                self.tree.insert("", "end", values=("لم يتم العثور على أي تركيبات في المدونة المحددة", "", "", "", "", "", "", "", ""))
                return
            
            # مسح رسالة "جاري التحليل"
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            # تحليل التركيبات
            rows = []
            for comp, f12 in bi.items():
                parts = comp.split()
                if len(parts) != 2:
                    continue
                
                w1, w2 = parts
                f1, f2 = uni[w1], uni[w2]
                spread = len(files[comp])
                pmi = Stats.pmi(f12, f1, f2, N)
                t = Stats.t_score(f12, f1, f2, N)
                ll = Stats.ll(f12, f1, f2, N)
                density = round(f12 / spread, 3) if spread else 0
                pmi_ll = round(pmi / ll, 5) if ll else 0
                strong = "نعم" if f1 >= 100 and f2 >= 100 else "لا"
                entL = Stats.entropy(ctx[comp]['L'])
                entR = Stats.entropy(ctx[comp]['R'])
                entropy = round((entL + entR) / 2, 3)
                
                if pmi >= 3 and t >= 2 and ll >= 10 and entropy >= 1.0:
                    rows.append({
                        "المركّب": comp, "التكرار": f12,
                        "الانتشار في الملفات": spread,
                        "الكثافة النسبية": density,
                        "التنوّع السياقي": entropy,
                        "شيوع جزئي المركب": strong,
                        "نسبة الربط النسبي": pmi_ll,
                        "PMI": round(pmi, 3), "t-score": round(t, 3),
                        "log-likelihood": round(ll, 3),
                        "ترجيح 3 معايير": Classify.basic(pmi, t, ll),
                        "ترجيح كل المعايير": Classify.comprehensive(
                            pmi, t, ll, spread, density, strong, pmi_ll, entropy)
                    })
            
            # عرض النتائج في الجدول
            if rows:
                # ترتيب النتائج حسب PMI
                rows.sort(key=lambda x: x["PMI"], reverse=True)
                
                for row in rows[:100]:  # عرض أول 100 نتيجة
                    self.tree.insert("", "end", values=(
                        row['المركّب'],
                        row['التكرار'],
                        row['PMI'],
                        row['t-score'],
                        row['log-likelihood'],
                        row['ترجيح كل المعايير'],
                        row['الانتشار في الملفات'],
                        row['الكثافة النسبية'],
                        row['التنوّع السياقي']
                    ))
                
                # حفظ النتائج في ملف Excel
                try:
                    df = pd.DataFrame(rows)
                    output_file = "التركيبات_المستخرجة.xlsx"
                    df.to_excel(output_file, index=False)
                    # إضافة رسالة نجاح الحفظ
                    self.tree.insert("", "end", values=(f"تم حفظ {len(rows)} تركيبة في ملف: {output_file}", "", "", "", "", "", "", "", ""))
                except Exception as e:
                    self.tree.insert("", "end", values=(f"خطأ في حفظ الملف: {str(e)}", "", "", "", "", "", "", "", ""))
            else:
                self.tree.insert("", "end", values=("لم يتم العثور على تركيبات قوية في المدونة المحددة", "", "", "", "", "", "", "", ""))
            
        except Exception as e:
            # مسح الجدول وإضافة رسالة الخطأ
            for item in self.tree.get_children():
                self.tree.delete(item)
            self.tree.insert("", "end", values=(f"حدث خطأ أثناء التحليل: {str(e)}", "", "", "", "", "", "", "", ""))
    
    def copy_results(self):
        try:
            # جمع البيانات من الجدول
            data = []
            for item in self.tree.get_children():
                values = self.tree.item(item)['values']
                data.append('\t'.join(str(v) for v in values))
            
            if data:
                # إضافة رؤوس الأعمدة
                headers = "المركب\tالتكرار\tPMI\tt-score\tlog-likelihood\tالتصنيف\tالانتشار\tالكثافة\tالانتروبيا"
                text = headers + '\n' + '\n'.join(data)
                self.frame.master.clipboard_clear()
                self.frame.master.clipboard_append(text)
                messagebox.showinfo("تم النسخ", "تم نسخ النتائج إلى الحافظة.")
            else:
                messagebox.showwarning("تحذير", "لا توجد نتائج لنسخها.")
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء نسخ النتائج: {e}")
    
    def show_about(self):
        about_text = (
            " برنامج (التركيبات) هو أحد أفراد عائلة (المختار اللّغويّ لمعالجة اللّغة العربيّة)\n\n"
            " يبحث البرنامج في الملفّات الحاسوبيّة بصيغة نصّيّة، سواء أكانت مصدرًا واحدًا أم أكثر من ذلك\n"
            " يستخرج البرنامج المركبات اللغوية (الكلمات المركبة) من النصوص العربية\n"
            " يحسب البرنامج المقاييس الإحصائية المختلفة لتقييم قوة التركيبات:\n"
            "   - PMI (Pointwise Mutual Information)\n"
            "   - t-score\n"
            "   - log-likelihood\n"
            "   - الانتروبيا السياقية\n"
            "   - الكثافة النسبية والانتشار\n"
            " يصنف البرنامج التركيبات حسب قوتها من 'ترجيح قوي جداً' إلى 'تركيب ضعيف جداً'\n"
            " يمكن اختيار طريقة المطابقة: تامة بالتشكيل، جزئية بلا تشكيل، أو نقل الكلمات كما كُتبت\n"
            " يحفظ البرنامج النتائج في ملف Excel مع جميع التفاصيل الإحصائية\n\n"
        )
        # مسح الجدول وعرض النص
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # إضافة النص كصف واحد في الجدول
        self.tree.insert("", "end", values=(about_text, "", "", "", "", "", "", "", ""))

class ContactInfo:
    def __init__(self, parent):
        self.frame = customtkinter.CTkFrame(parent, fg_color="#2E2E2E")
        self.initialize_gui()
    def initialize_gui(self):
        self.results_frame = customtkinter.CTkFrame(self.frame, fg_color="#2E2E2E")
        self.results_frame.place(relx=0, rely=0, relwidth=0.7, relheight=1)
        
        # إنشاء Treeview للنتائج
        self.tree_frame = tk.Frame(self.results_frame, bg="#2E2E2E")
        self.tree_frame.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0), pady=10)
        
        # إنشاء Treeview مع أعمدة
        self.tree = ttk.Treeview(self.tree_frame, columns=("info"), show="headings", height=10)
        
        # تعريف الأعمدة
        self.tree.heading("info", text="معلومات التواصل", anchor="e")
        
        # تعيين عرض الأعمدة مع مرونة
        total_width = 600  # العرض الإجمالي
        self.tree.column("info", width=total_width, anchor="e", stretch=True)
        
        # تخصيص مظهر Treeview
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", 
                       background="#FFFFFF",
                       foreground="#000000",
                       fieldbackground="#FFFFFF",
                       font=("Sakkal Majalla", 16),
                       rowheight=40,
                       borderwidth=1,
                       relief="solid")
        style.configure("Treeview.Heading", 
                       background="#4B4B4B",
                       foreground="#FFFFFF",
                       font=("Sakkal Majalla", 18, "bold"),
                       borderwidth=1,
                       relief="solid")
        style.map("Treeview",
                 background=[("selected", "#0078D7")],
                 foreground=[("selected", "#FFFFFF")])
        
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        
        # إضافة شريط التمرير
        self.scrollbar = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=self.scrollbar.set)
        
        # إضافة معلومات التواصل
        contact_info = [
            "فكرة وتصميم وتنفيذ",
            "أبو الطّيّب أيمن الطّيّب بن نجي",
            "للتّواصل:",
            "البريد الشّبكيّ: aymen.nji@gmail.com",
            "",
            "حقوق النشر محفوظة للمبرمج  © 2024"
        ]
        
        for info in contact_info:
            self.tree.insert("", "end", values=(info,))
if __name__ == "__main__":
    app = MainApplication()
