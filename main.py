import os
import re
import shutil
import threading
import zipfile
import tempfile
import sys
import time
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox, ttk, simpledialog
import webbrowser
import socket
from PIL import Image, ImageTk
from bs4 import BeautifulSoup, Comment

# --- ПІДКЛЮЧЕННЯ PYGMENTS (Для підсвітки) ---
try:
    from pygments import lex
    from pygments.lexers import get_lexer_by_name, guess_lexer_for_filename
    from pygments.styles import get_style_by_name
    from pygments.token import Token
    PYGMENTS_AVAILABLE = True
except ImportError:
    PYGMENTS_AVAILABLE = False
    print("УВАГА: Встановіть бібліотеку pygments для підсвітки коду: pip install pygments")



def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# ==========================================
# КЛАС РЕДАКТОРА КОДУ З ПІДСВІТКОЮ
# ==========================================
class CodeEditor(tk.Frame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.lexer = None
        self.content_changed = False
        
        # Стилізація (Monokai colors)
        self.bg_color = "#272822"
        self.fg_color = "#F8F8F2"
        self.font = ("Consolas", 10)
        
        # Мапа кольорів Pygments -> Tkinter tags
        self.tag_colors = {
            Token.Keyword: "#F92672",       # function, var, if
            Token.Keyword.Type: "#66D9EF",  # int, float
            Token.Name: "#F8F8F2",          # змінні
            Token.Name.Function: "#A6E22E", # funcName
            Token.Name.Class: "#A6E22E",
            Token.Name.Tag: "#F92672",      # html tags
            Token.Name.Attribute: "#A6E22E",# html attributes
            Token.String: "#E6DB74",        # "string"
            Token.Number: "#AE81FF",        # 123
            Token.Comment: "#75715E",       # // comment
            Token.Operator: "#F92672",      # = + -
            Token.Punctuation: "#F8F8F2",   # ; {}
        }

        # 1. Номери рядків
        self.linenumbers = tk.Text(self, width=4, padx=4, highlightthickness=0, takefocus=0, bd=0,
                                   background="#3e3d32", foreground="#888888", font=self.font, state='disabled')
        self.linenumbers.pack(side=tk.LEFT, fill=tk.Y)

        # 2. Основне поле
        self.text = tk.Text(self, wrap=tk.NONE, undo=True, highlightthickness=0, bd=0,
                            background=self.bg_color, foreground=self.fg_color, 
                            insertbackground="white", font=self.font)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 3. Скрол
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.on_scroll_y)
        self.vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.configure(yscrollcommand=self.vsb.set)
        
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.hsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.text.configure(xscrollcommand=self.hsb.set)

        # 4. Події
        self.text.bind("<KeyRelease>", self.on_key_release)
        self.text.bind("<MouseWheel>", self.on_scroll_wheel) # Windows
        self.text.bind("<Button-4>", self.on_scroll_wheel)   # Linux
        self.text.bind("<Button-5>", self.on_scroll_wheel)   # Linux

        # Реєстрація тегів кольорів
        for token, color in self.tag_colors.items():
            self.text.tag_configure(str(token), foreground=color)

        # Таймер для відкладеної підсвітки (щоб не лагало при наборі)
        self.highlight_timer = None

    def on_scroll_y(self, *args):
        self.text.yview(*args)
        self.linenumbers.yview(*args)

    def on_scroll_wheel(self, event):
        self.linenumbers.yview_moveto(self.text.yview()[0])

    def on_key_release(self, event=None):
        self.update_linenumbers()
        if PYGMENTS_AVAILABLE:
            if self.highlight_timer:
                self.after_cancel(self.highlight_timer)
            self.highlight_timer = self.after(300, self.highlight_syntax) # Debounce 300ms

    def update_linenumbers(self):
        self.linenumbers.config(state='normal')
        self.linenumbers.delete('1.0', tk.END)
        lines = self.text.index('end-1c').split('.')[0]
        line_content = "\n".join(str(i) for i in range(1, int(lines) + 1))
        self.linenumbers.insert('1.0', line_content)
        self.linenumbers.yview_moveto(self.text.yview()[0])
        self.linenumbers.config(state='disabled')

    def set_text(self, content, file_ext=".js"):
        self.text.delete('1.0', tk.END)
        self.text.insert('1.0', content)
        self.update_linenumbers()
        
        if PYGMENTS_AVAILABLE:
            try:
                # Обираємо лексер
                if file_ext == '.js': self.lexer = get_lexer_by_name("javascript")
                elif file_ext in ['.html', '.php']: self.lexer = get_lexer_by_name("html")
                elif file_ext == '.css': self.lexer = get_lexer_by_name("css")
                else: self.lexer = get_lexer_by_name("text")
            except:
                self.lexer = None
            
            # Defer highlighting to prevent freeze
            if len(content) > 100_000:
                self.lexer = None
            
            if self.highlight_timer: 
                self.after_cancel(self.highlight_timer)
            
            if self.lexer:
                self.highlight_timer = self.after(50, self.highlight_syntax)

    def get_text(self):
        return self.text.get('1.0', 'end-1c')

    def highlight_syntax(self):
        if not self.lexer: return
        
        content = self.text.get("1.0", tk.END)
        self.text.mark_set("range_start", "1.0")
        
        # Очистка старих тегів
        for token in self.tag_colors:
            self.text.tag_remove(str(token), "1.0", tk.END)

        # Прохід лексером Pygments
        for token, text in lex(content, self.lexer):
            self.text.mark_set("range_end", f"range_start + {len(text)} chars")
            
            # Шукаємо точний або батьківський токен
            t_type = token
            while t_type.parent:
                if t_type in self.tag_colors:
                    self.text.tag_add(str(t_type), "range_start", "range_end")
                    break
                t_type = t_type.parent
            
            self.text.mark_set("range_start", "range_end")

from backend import SiteOptimizerBackend

# ==========================================
# ОСНОВНИЙ ДОДАТОК (MODERN UI)
# ==========================================
class OptimizerApp:
    @property
    def work_dir(self):
        return self.backend.work_dir

    def __init__(self, root):
        self.root = root
        self.root.title("Landing IDE & Optimizer V8 (Modern UI)")
        self.root.geometry("1200x800")
        
        try:
            self.root.iconbitmap(resource_path("app_icon.ico"))
        except: pass
        
        # --- THEME COLORS (Dark Mode) ---
        self.colors = {
            "bg_main":     "#1e1e1e", # Main background (VS Code dark)
            "bg_sidebar":  "#252526", # Sidebar background
            "bg_content":  "#1e1e1e", # Content background
            "fg_text":     "#cccccc", # Main text
            "fg_dim":      "#888888", # Dimmed text
            "accent":      "#007acc", # Blue accent
            "accent_hvr":  "#0098ff", # Hover accent
            "btn_default": "#3c3c3c", # Default button
            "btn_hover":   "#505050", # Hover button
            "border":      "#3f3f46", # Border color
            "success":     "#4ec9b0", # Success green
            "warning":     "#ce9178", # Warning orange
            "error":       "#f48771", # Error red
            "input_bg":    "#3c3c3c", # Input field bg
            "input_fg":    "#ffffff",
        }
        
        self.setup_styles()
        self.setup_global_shortcuts()
        self.root.configure(bg=self.colors["bg_main"])

        self.backend = SiteOptimizerBackend(log_callback=self.log_build)
        
        # STATE
        self.is_project_loaded = False

        self.current_view_frame = None

        # Build Options
        self.var_img = tk.BooleanVar(value=True)
        self.var_css = tk.BooleanVar(value=True)
        self.var_js = tk.BooleanVar(value=True)
        self.var_php_force = tk.BooleanVar(value=False)
        self.var_make_archive = tk.BooleanVar(value=True)

        # --- LAYOUT ---
        # 1. SIDEBAR (Left)
        self.sidebar = tk.Frame(root, bg=self.colors["bg_sidebar"], width=250)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False) # Fixed width

        # 2. SEPARATOR
        tk.Frame(root, bg=self.colors["border"], width=1).pack(side=tk.LEFT, fill=tk.Y)

        # 3. CONTENT (Right)
        self.content_area = tk.Frame(root, bg=self.colors["bg_content"])
        self.content_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Build Sidebar
        self.setup_sidebar()
        
        # Default View
        self.show_view("project")

        # Timer vars
        self.search_timer = None

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        # Colors
        bg = self.colors["bg_main"]
        fg = self.colors["fg_text"]
        input_bg = self.colors["input_bg"]
        accent = self.colors["accent"]
        sidebar = self.colors["bg_sidebar"]
        
        # Configure common styles
        style.configure(".", 
            background=bg, 
            foreground=fg,
            troughcolor=sidebar,
            focuscolor=accent,
            borderwidth=0
        )
        
        # Treeview
        style.configure("Treeview", 
            background=input_bg,
            foreground="white", 
            fieldbackground=input_bg,
            borderwidth=0
        )
        style.map("Treeview", background=[('selected', accent)], foreground=[('selected', 'white')])
        
        # Combobox
        style.configure("TCombobox", 
            fieldbackground=input_bg,
            background=sidebar,
            foreground="white",
            arrowcolor="white",
            borderwidth=0
        )
        style.map("TCombobox", 
            fieldbackground=[('readonly', input_bg)], 
            selectbackground=[('readonly', accent)],
            selectforeground=[('readonly', 'white')],
            foreground=[('readonly', 'white')]
        )
        
        # Scrollbars
        style.configure("Vertical.TScrollbar", background=sidebar, troughcolor=bg, borderwidth=0, arrowcolor="white")
        
        # Checkbuttons
        style.configure("TCheckbutton", background=bg, foreground=fg)
        style.map("TCheckbutton", background=[('active', bg)])

        # Buttons
        style.configure("TButton", 
            background=self.colors["btn_default"], 
            foreground="white", 
            borderwidth=0, 
            focuscolor=self.colors["accent"],
            padding=6
        )
        style.map("TButton", background=[('active', self.colors["btn_hover"])])

        # Accent Button
        style.configure("Accent.TButton", 
            background=self.colors["accent"], 
            foreground="white"
        )
        style.map("Accent.TButton", background=[('active', self.colors["accent_hvr"])])

        # Stop Button (for Server)
        style.configure("Stop.TButton", 
            background=self.colors["error"], 
            foreground="white"
        )
        style.map("Stop.TButton", background=[('active', "#d32f2f")])

        # Sidebar Button
        style.configure("Nav.TButton",
            background=sidebar,
            foreground=fg,
            anchor="w",
            padding=10
        )
        style.map("Nav.TButton", 
            background=[('active', bg)], 
            foreground=[('active', 'white')]
        )
        
        style.configure("NavActive.TButton",
            background=accent,
            foreground="white",
            anchor="w",
            padding=10
        )

    def setup_global_shortcuts(self):
        # Map physical keys to virtual events (fixes doubling and adds cross-platform support)
        self.root.event_add("<<Copy>>", "<Control-c>", "<Command-c>", "<Control-с>", "<Command-с>")
        self.root.event_add("<<Cut>>", "<Control-x>", "<Command-x>", "<Control-ч>", "<Command-ч>")
        self.root.event_add("<<Paste>>", "<Control-v>", "<Command-v>", "<Control-м>", "<Command-м>")
        self.root.event_add("<<SelectAll>>", "<Control-a>", "<Command-a>", "<Control-ф>", "<Command-ф>")

        # Handle Select All for Text and Entry widgets
        def handle_select_all(event):
            widget = event.widget
            if isinstance(widget, tk.Text):
                widget.tag_add("sel", "1.0", "end")
                return "break"
            elif hasattr(widget, "select_range"):
                widget.select_range(0, "end")
                widget.icursor("end")
                return "break"
        
        self.root.bind_all("<<SelectAll>>", handle_select_all)


    def setup_sidebar(self):
        # App Title / Logo Area
        title_frame = tk.Frame(self.sidebar, bg=self.colors["bg_sidebar"], pady=20)
        title_frame.pack(fill=tk.X)
        tk.Label(title_frame, text="SITE\nOPTIMIZER", font=("Segoe UI", 16, "bold"), fg="white", bg=self.colors["bg_sidebar"]).pack()
        tk.Label(title_frame, text="v8.0 Pro", font=("Segoe UI", 9), fg=self.colors["fg_dim"], bg=self.colors["bg_sidebar"]).pack()

        # Nav Buttons
        self.nav_buttons = {}
        nav_items = [
            ("project", "📂 PROJECT"),
            ("files", "📂 EDITOR"),
            ("text", "📝 TEXT SEO"),
            ("forms", "📝 FORMS"),
            ("images", "🖼 IMAGES"),
            ("scripts", "📜 SCRIPTS"),
            ("export", "🚀 EXPORT"),
            ("about", "ℹ️ ABOUT")
        ]

        for key, text in nav_items:
            btn = ttk.Button(self.sidebar, text=text, style="Nav.TButton", cursor="hand2",
                             command=lambda k=key: self.show_view(k))
            btn.pack(fill=tk.X)
            self.nav_buttons[key] = btn

        # Spacer
        tk.Frame(self.sidebar, bg=self.colors["bg_sidebar"]).pack(fill=tk.BOTH, expand=True)

        # Live Server Controls in Sidebar
        srv_frame = tk.LabelFrame(self.sidebar, text="Live Server", bg=self.colors["bg_sidebar"], fg=self.colors["fg_dim"], padx=10, pady=10, bd=1, relief="flat")
        srv_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=20)

        self.lbl_server_status = tk.Label(srv_frame, text="🔴 Offline", fg=self.colors["fg_dim"], bg=self.colors["bg_sidebar"])
        self.lbl_server_status.pack(pady=(0, 5))

        self.btn_server = ttk.Button(srv_frame, text="▶ START", style="TButton", cursor="hand2", command=self.toggle_server)
        self.btn_server.pack(fill=tk.X)

    def show_view(self, view_name):
        # Update Nav Buttons Style
        for k, btn in self.nav_buttons.items():
            if k == view_name:
                btn.configure(style="NavActive.TButton")
            else:
                btn.configure(style="Nav.TButton")

        # Clear Content Area
        if self.current_view_frame:
            self.current_view_frame.destroy()
        
        self.current_view_frame = tk.Frame(self.content_area, bg=self.colors["bg_content"])
        self.current_view_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # Render View
        # Render View
        if view_name == "project":
            self.create_view_project(self.current_view_frame)
        elif view_name == "files":
            self.create_view_editor(self.current_view_frame)
        elif view_name == "text":
            self.create_view_text(self.current_view_frame)
        elif view_name == "forms":
            self.create_view_forms(self.current_view_frame)
        elif view_name == "images":
            self.create_view_images(self.current_view_frame)
        elif view_name == "scripts":
            self.create_view_scripts(self.current_view_frame)
        elif view_name == "export":
            self.create_view_export(self.current_view_frame)
        elif view_name == "about":
            self.create_view_about(self.current_view_frame)

    # ==========================
    # VIEW: PROJECT
    # ==========================
    def create_view_project(self, parent):
        tk.Label(parent, text="Manage Project", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        # Setup Card
        card = tk.Frame(parent, bg=self.colors["bg_sidebar"], padx=30, pady=30)
        card.pack(fill=tk.X)
        
        tk.Label(card, text="Source Selection", font=("Segoe UI", 14, "bold"), bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w", pady=(0, 15))

        self.mode_combo = ttk.Combobox(card, values=["📂 Local Folder", "📦 ZIP Archive", "🌐 Download Site"], state="readonly", font=("Segoe UI", 12))
        self.mode_combo.current(1)
        self.mode_combo.pack(fill=tk.X, pady=5)
        self.mode_combo.bind("<<ComboboxSelected>>", self.update_select_btn)

        # URL / Proxy Inputs (Hidden by default)
        self.frame_url = tk.Frame(card, bg=self.colors["bg_sidebar"])
        
        tk.Label(self.frame_url, text="Target URL:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.ent_url = tk.Entry(self.frame_url, bg=self.colors["input_bg"], fg="white", insertbackground="white")
        self.ent_url.pack(fill=tk.X, pady=(0, 10))

        tk.Label(self.frame_url, text="Proxy (optional) [http://user:pass@ip:port]:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.ent_proxy = tk.Entry(self.frame_url, bg=self.colors["input_bg"], fg="white", insertbackground="white")
        self.ent_proxy.pack(fill=tk.X, pady=(0, 10))

        tk.Label(self.frame_url, text="User-Agent:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.ent_ua = tk.Entry(self.frame_url, bg=self.colors["input_bg"], fg="white", insertbackground="white")
        self.ent_ua.insert(0, "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        self.ent_ua.pack(fill=tk.X, pady=(0, 10))

        tk.Label(self.frame_url, text="Accept-Language:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.ent_lang = tk.Entry(self.frame_url, bg=self.colors["input_bg"], fg="white", insertbackground="white")
        self.ent_lang.insert(0, "en-US,en;q=0.9")
        self.ent_lang.pack(fill=tk.X, pady=(0, 10))

        tk.Label(self.frame_url, text="Referer:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.ent_ref = tk.Entry(self.frame_url, bg=self.colors["input_bg"], fg="white", insertbackground="white")
        self.ent_ref.insert(0, "https://www.google.com/")
        self.ent_ref.pack(fill=tk.X)

        self.btn_select = ttk.Button(card, text="📦 Choose ZIP Archive...", style="TButton", command=self.select_source)
        self.btn_select.pack(fill=tk.X, pady=10)
        
        self.lbl_path = tk.Label(card, text="No file selected", bg=self.colors["bg_sidebar"], fg=self.colors["fg_dim"], wraplength=600)
        self.lbl_path.pack(pady=5)

        self.btn_load = ttk.Button(card, text="LOAD PROJECT WORKSPACE", style="Accent.TButton", command=self.load_project, state=tk.DISABLED)
        self.btn_load.pack(fill=tk.X, pady=(20, 0))

        if self.is_project_loaded:
             tk.Label(parent, text="✅ Project is currently loaded.", fg=self.colors["success"], bg=self.colors["bg_content"]).pack(pady=10)

    def update_select_btn(self, event=None):
        mode = self.mode_combo.get()
        if "ZIP" in mode:
            self.btn_select.pack(fill=tk.X, pady=10)
            self.lbl_path.pack(pady=5)
            self.frame_url.pack_forget()
            self.btn_select.config(text="📦 Choose ZIP Archive...")
            self.btn_load.config(text="LOAD PROJECT WORKSPACE")
        elif "Local" in mode:
            self.btn_select.pack(fill=tk.X, pady=10)
            self.lbl_path.pack(pady=5)
            self.frame_url.pack_forget()
            self.btn_select.config(text="📂 Choose Folder...")
            self.btn_load.config(text="LOAD PROJECT WORKSPACE")
        elif "Download" in mode:
            self.btn_select.pack_forget()
            self.lbl_path.pack_forget()
            self.frame_url.pack(fill=tk.X, pady=10, after=self.mode_combo)
            self.btn_load.config(text="🚀 START DOWNLOAD", state=tk.NORMAL)

    def select_source(self):
        path = filedialog.askopenfilename(filetypes=[("ZIP", "*.zip")]) if "ZIP" in self.mode_combo.get() else filedialog.askdirectory()
        if path:
            self.source_path = path
            self.lbl_path.config(text=path)
            self.btn_load.config(state=tk.NORMAL)

    def load_project(self):
        try:
            mode = self.mode_combo.get()
            if "Download" in mode:
                self.perform_site_download()
                return 

            if "ZIP" in mode:
                self.backend.load_from_zip(self.source_path)
            elif "Local" in mode:
                self.backend.load_from_folder(self.source_path)
            
            self.is_project_loaded = True
            
            # Auto-Scan
            self.scan_project_data()
            
            self.show_view("text") # Jump to editing
            messagebox.showinfo("Success", "Project Loaded Successfully!")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def perform_site_download(self):
        url = self.ent_url.get().strip()
        proxy = self.ent_proxy.get().strip()
        if not url: raise Exception("Please enter a URL")
        
        self.btn_load.config(text="Downloading...", state=tk.DISABLED)
        self.root.update()
        
        try:
            headers = {
                'User-Agent': self.ent_ua.get().strip(),
                'Accept-Language': self.ent_lang.get().strip(),
                'Referer': self.ent_ref.get().strip(),
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8'
            }
            self.backend.load_from_url(url, proxy, headers=headers)
            self.is_project_loaded = True
            self.scan_project_data()
            self.show_view("text")
            messagebox.showinfo("Success", "Site Downloaded Successfully!")
        except Exception as e:
            try: self.btn_load.config(text="🚀 START DOWNLOAD", state=tk.NORMAL)
            except: pass
            raise Exception(f"Download Failed: {e}")

    def scan_project_data(self):
        data = self.backend.scan_workspace()
        self.found_imgs = data.get('images', [])
        self.found_scripts = data.get('scripts', [])
        self.found_forms = data.get('forms', [])
        self.found_inputs = data.get('inputs', [])

    # ==========================
    # VIEW: FILE EDITOR
    # ==========================
    def create_view_editor(self, parent):
        tk.Label(parent, text="Source Code Editor", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        paned = tk.PanedWindow(parent, orient=tk.HORIZONTAL, bg=self.colors["bg_content"], sashwidth=4)
        paned.pack(fill=tk.BOTH, expand=True)

        # LEFT: File Tree
        left_frame = tk.Frame(paned, bg=self.colors["bg_sidebar"])
        paned.add(left_frame, minsize=250)
        
        tk.Label(left_frame, text="Project Explorer", bg=self.colors["bg_sidebar"], fg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=5, pady=5)
        
        # File Search
        self.tree_search_var = tk.StringVar()
        self.tree_search_var.trace_add("write", self.filter_tree)
        tk.Entry(left_frame, textvariable=self.tree_search_var, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat").pack(fill=tk.X, padx=5, pady=(0, 5))
        
        self.tree = ttk.Treeview(left_frame, show="tree")
        self.tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.tree.bind("<Double-1>", self.on_tree_double_click)
        
        # Populate Tree
        self.populate_tree("", self.work_dir)

        # RIGHT: Editor + Toolbar
        right_frame = tk.Frame(paned, bg=self.colors["bg_content"], padx=10)
        paned.add(right_frame)
        
        # Toolbar
        toolbar = tk.Frame(right_frame, bg=self.colors["bg_content"])
        toolbar.pack(fill=tk.X, pady=(0, 10))
        
        # Save Button
        ttk.Button(toolbar, text="💾 SAVE", style="Accent.TButton", command=self.save_current_file).pack(side=tk.LEFT, padx=(0, 20))

        # Find/Replace
        tk.Label(toolbar, text="Find:", bg=self.colors["bg_content"], fg="white").pack(side=tk.LEFT)
        self.ed_find_var = tk.StringVar()
        tk.Entry(toolbar, textvariable=self.ed_find_var, width=15, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat").pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="⬇", width=3, style="TButton", command=self.editor_find_next).pack(side=tk.LEFT)
        
        tk.Label(toolbar, text="Replace:", bg=self.colors["bg_content"], fg="white").pack(side=tk.LEFT, padx=(10,0))
        self.ed_replace_var = tk.StringVar()
        tk.Entry(toolbar, textvariable=self.ed_replace_var, width=15, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat").pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Rep", width=4, style="TButton", command=self.editor_replace).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="All", width=4, style="TButton", command=self.editor_replace_all).pack(side=tk.LEFT)

        # Current File Label
        self.lbl_curr_file = tk.Label(right_frame, text="No file selected", bg=self.colors["bg_content"], fg=self.colors["fg_dim"], font=("Consolas", 10))
        self.lbl_curr_file.pack(anchor="w")

        # CodeEditor Instance
        self.full_editor = CodeEditor(right_frame, height=20)
        self.full_editor.pack(fill=tk.BOTH, expand=True)

        self.current_editor_file = None

    def populate_tree(self, parent_node, path):
        try:
            items = os.listdir(path)
            items.sort(key=lambda x: (not os.path.isdir(os.path.join(path, x)), x.lower()))
            
            for item in items:
                if item.startswith('.') or item == "__pycache__": continue
                full_path = os.path.join(path, item)
                isdir = os.path.isdir(full_path)
                
                oid = self.tree.insert(parent_node, tk.END, text=f"📁 {item}" if isdir else f"📄 {item}", open=False)
                self.tree.item(oid, values=(full_path,))
                
                if isdir:
                    self.populate_tree(oid, full_path)
        except: pass

    def filter_tree(self, *args):
        query = self.tree_search_var.get().lower()
        self.tree.delete(*self.tree.get_children())
        
        if not query:
            self.populate_tree("", self.work_dir)
            return

        # Flat search
        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                if query in file.lower():
                    full_path = os.path.join(root, file)
                    rel = os.path.relpath(full_path, self.work_dir)
                    oid = self.tree.insert("", tk.END, text=f"📄 {rel}")
                    self.tree.item(oid, values=(full_path,))

    def on_tree_double_click(self, event):
        item_id = self.tree.selection()[0]
        path = self.tree.item(item_id, "values")[0]
        
        if os.path.isfile(path):
            self.load_editor_file(path)

    def load_editor_file(self, path):
        self.current_editor_file = path
        self.lbl_curr_file.config(text=f"Editing: {os.path.relpath(path, self.work_dir)}")
        
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            ext = os.path.splitext(path)[1]
            self.full_editor.set_text(content, ext)
        except Exception as e:
            messagebox.showerror("Error", f"Could not read file: {e}")

    def save_current_file(self):
        if not self.current_editor_file: return
        
        try:
            content = self.full_editor.text.get("1.0", tk.END + "-1c")
            with open(self.current_editor_file, 'w', encoding='utf-8') as f:
                f.write(content)
            messagebox.showinfo("Saved", f"Saved: {os.path.basename(self.current_editor_file)}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not save file: {e}")

    def editor_find_next(self):
        target = self.ed_find_var.get()
        if not target: return
        
        text = self.full_editor.text
        start_pos = text.search(target, "insert+1c", stopindex=tk.END)
        
        if not start_pos:
            start_pos = text.search(target, "1.0", stopindex=tk.END)
            
        if start_pos:
            end_pos = f"{start_pos}+{len(target)}c"
            text.tag_remove("sel", "1.0", tk.END)
            text.tag_add("sel", start_pos, end_pos)
            text.mark_set("insert", end_pos)
            text.see(start_pos)
            return True
        return False

    def editor_replace(self):
        if self.full_editor.text.tag_ranges("sel"):
            self.full_editor.text.replace("sel.first", "sel.last", self.ed_replace_var.get())
            self.editor_find_next()

    def editor_replace_all(self):
        target = self.ed_find_var.get()
        repl = self.ed_replace_var.get()
        if not target: return
        
        text = self.full_editor.text
        count = 0
        
        # Scan from top
        text.mark_set("insert", "1.0")
        while True:
            pos = text.search(target, "insert", stopindex=tk.END)
            if not pos: break
            
            end_pos = f"{pos}+{len(target)}c"
            text.delete(pos, end_pos)
            text.insert(pos, repl)
            
            # Move insert after replacement
            text.mark_set("insert", f"{pos}+{len(repl)}c")
            count += 1
            
        messagebox.showinfo("Replace All", f"Replaced {count} occurrences.")

    # ==========================
    # VIEW: TEXT EDITOR
    # ==========================
    def create_view_text(self, parent):
        tk.Label(parent, text="Search & Replace (SEO)", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))

        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        # Controls Frame
        ctrl = tk.Frame(parent, bg=self.colors["bg_sidebar"], padx=20, pady=20)
        ctrl.pack(fill=tk.X)

        tk.Label(ctrl, text="Find String:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.entry_old = tk.Entry(ctrl, font=("Consolas", 12), bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat")
        self.entry_old.pack(fill=tk.X, pady=(5, 15), ipady=5)
        self.entry_old.bind("<KeyRelease>", self.on_search_key_release)

        tk.Label(ctrl, text="Replace With:", bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        self.entry_new = tk.Entry(ctrl, font=("Consolas", 12), bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat")
        self.entry_new.pack(fill=tk.X, pady=(5, 15), ipady=5)

        ttk.Button(ctrl, text="✨ REPLACE ALL OCCURRENCES", style="Accent.TButton", command=self.apply_replace).pack(fill=tk.X)

        # Results
        tk.Label(parent, text="Live Results:", bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(20, 5))
        self.lbl_search_status = tk.Label(parent, text="Ready...", fg=self.colors["fg_dim"], bg=self.colors["bg_content"])
        self.lbl_search_status.pack(anchor="w")

        # Treeview styled
        style = ttk.Style()
        style.configure("Custom.Treeview", background=self.colors["input_bg"], foreground="white", fieldbackground=self.colors["input_bg"], borderwidth=0, rowheight=25)
        style.configure("Custom.Treeview.Heading", background=self.colors["bg_sidebar"], foreground="black", borderwidth=0)
        
        cols = ("file", "count")
        self.search_tree = ttk.Treeview(parent, columns=cols, show="headings", style="Custom.Treeview")
        self.search_tree.heading("file", text="File Path")
        self.search_tree.heading("count", text="Matches")
        self.search_tree.column("file", width=500)
        self.search_tree.column("count", width=100, anchor="center")
        self.search_tree.pack(fill=tk.BOTH, expand=True, pady=10)

    def on_search_key_release(self, event):
        if self.search_timer: self.root.after_cancel(self.search_timer)
        self.search_timer = self.root.after(500, self.perform_live_search)

    def perform_live_search(self):
        query = self.entry_old.get().strip()
        for item in self.search_tree.get_children(): self.search_tree.delete(item)
        if not query or len(query) < 2:
            self.lbl_search_status.config(text="Type at least 2 chars...", fg=self.colors["fg_dim"])
            return
        threading.Thread(target=self.run_search_thread, args=(query,), daemon=True).start()

    def run_search_thread(self, query):
        self.lbl_search_status.config(text="Searching...", fg=self.colors["accent"])
        total, results = self.backend.search_text(query)
        self.root.after(0, lambda: self.update_search_ui(total, results))

    def update_search_ui(self, total, results):
        if total == 0: self.lbl_search_status.config(text="No matches found.", fg=self.colors["error"])
        else:
            self.lbl_search_status.config(text=f"Found {total} matches in {len(results)} files.", fg=self.colors["success"])
            for f, c in results: self.search_tree.insert("", tk.END, values=(f, c))

    def apply_replace(self):
        old, new = self.entry_old.get().strip(), self.entry_new.get().strip()
        if not old: return
        count = self.backend.replace_text(old, new)
        messagebox.showinfo("Done", f"Replaced {count} occurrences.")
        self.perform_live_search()

    # ==========================
    # VIEW: FORMS
    # ==========================
    def create_view_forms(self, parent):
        tk.Label(parent, text="Form Manager", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        # Bulk Actions
        actions = tk.Frame(parent, bg=self.colors["bg_sidebar"], padx=20, pady=20)
        actions.pack(fill=tk.X)
        
        tk.Label(actions, text="Bulk Actions:", bg=self.colors["bg_sidebar"], fg="white", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 10))
        
        btn_row = tk.Frame(actions, bg=self.colors["bg_sidebar"])
        btn_row.pack(fill=tk.X)
        
        ttk.Button(btn_row, text="🗑 Remove All Hidden Inputs", style="Stop.TButton", command=self.bulk_remove_hidden).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="⚡ Clear All Form Actions", style="Stop.TButton", command=self.bulk_clear_actions).pack(side=tk.LEFT)

        # Editor Layout
        paned = tk.PanedWindow(parent, orient=tk.HORIZONTAL, bg=self.colors["bg_content"], sashwidth=4)
        paned.pack(fill=tk.BOTH, expand=True, pady=20)
        
        # List of Inputs
        left = tk.Frame(paned, bg=self.colors["bg_sidebar"])
        paned.add(left, minsize=400)
        
        tk.Label(left, text="Detected Inputs", bg=self.colors["bg_sidebar"], fg=self.colors["fg_dim"]).pack(fill=tk.X, padx=5, pady=5)
        
        self.input_list = tk.Listbox(left, bg=self.colors["input_bg"], fg="white", bd=0, highlightthickness=0, selectbackground=self.colors["accent"])
        self.input_list.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.input_list.bind('<<ListboxSelect>>', self.on_input_select)
        
        self.refresh_input_list()

        # Input Editor
        right = tk.Frame(paned, bg=self.colors["bg_content"], padx=20)
        paned.add(right)
        
        tk.Label(right, text="Edit Input Attributes", font=("Segoe UI", 16), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        # CSS Selector (Read-only)
        tk.Label(right, text="CSS Selector (for browser):", bg=self.colors["bg_content"], fg=self.colors["accent"]).pack(anchor="w")
        
        sel_frame = tk.Frame(right, bg=self.colors["bg_content"])
        sel_frame.pack(fill=tk.X, pady=(5, 15))
        
        self.inp_selector = tk.Entry(sel_frame, bg=self.colors["bg_sidebar"], fg=self.colors["accent"], insertbackground="white", relief="flat", font=("Consolas", 11, "bold"))
        self.inp_selector.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        ttk.Button(sel_frame, text="➜ Go to File", style="TButton", command=self.go_to_input_editor).pack(side=tk.LEFT, padx=(5, 0))
        
        # Name
        tk.Label(right, text="Name:", bg=self.colors["bg_content"], fg=self.colors["fg_dim"]).pack(anchor="w")
        self.inp_name = tk.Entry(right, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat", font=("Consolas", 12))
        self.inp_name.pack(fill=tk.X, pady=(5, 15))
        
        # Pattern
        tk.Label(right, text="Pattern (Regex):", bg=self.colors["bg_content"], fg=self.colors["fg_dim"]).pack(anchor="w")
        self.inp_pattern = tk.Entry(right, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat", font=("Consolas", 12))
        self.inp_pattern.pack(fill=tk.X, pady=(5, 15))
        
        # Events
        tk.Label(right, text="Event Handlers (Clear to remove):", bg=self.colors["bg_content"], fg="white", pady=10).pack(anchor="w")
        
        self.inp_events = {}
        for ev in ['onchange', 'onkeyup', 'onkeydown', 'onclick']:
            f = tk.Frame(right, bg=self.colors["bg_content"])
            f.pack(fill=tk.X, pady=2)
            tk.Label(f, text=f"{ev}:", width=10, anchor="w", bg=self.colors["bg_content"], fg=self.colors["fg_dim"]).pack(side=tk.LEFT)
            e = tk.Entry(f, bg=self.colors["input_bg"], fg="white", insertbackground="white", relief="flat")
            e.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.inp_events[ev] = e
            
        ttk.Button(right, text="💾 SAVE ATTRIBUTES", style="Accent.TButton", command=self.save_input_attributes).pack(fill=tk.X, pady=30)

    def refresh_input_list(self):
        self.input_list.delete(0, tk.END)
        for i, inp in enumerate(self.found_inputs):
            name = f"[{inp['type']}] {inp['name']} ({inp['rel']})"
            self.input_list.insert(tk.END, name)

    def on_input_select(self, e):
        idx = self.input_list.curselection()
        if not idx: return
        d = self.found_inputs[idx[0]]
        
        try:
            with open(d['p'], 'r', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')
                inputs = soup.find_all('input')
                if len(inputs) > d['index']:
                    tag = inputs[d['index']]
                    self.inp_name.delete(0, tk.END); self.inp_name.insert(0, tag.get('name', ''))
                    self.inp_pattern.delete(0, tk.END); self.inp_pattern.insert(0, tag.get('pattern', ''))
                    
                    # Selector
                    self.inp_selector.delete(0, tk.END)
                    self.inp_selector.insert(0, d.get('selector', ''))
                    
                    for ev, widget in self.inp_events.items():
                        widget.delete(0, tk.END)
                        widget.insert(0, tag.get(ev, ''))
        except: pass

    def save_input_attributes(self):
        idx = self.input_list.curselection()
        if not idx: return
        d = self.found_inputs[idx[0]]
        
        try:
            with open(d['p'], 'r+', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')
                inputs = soup.find_all('input')
                if len(inputs) > d['index']:
                    tag = inputs[d['index']]
                    
                    # Name
                    val = self.inp_name.get().strip()
                    if val: tag['name'] = val
                    elif 'name' in tag.attrs: del tag['name']
                    
                    # Pattern
                    val = self.inp_pattern.get().strip()
                    if val: tag['pattern'] = val
                    elif 'pattern' in tag.attrs: del tag['pattern']
                    
                    # Events
                    for ev, widget in self.inp_events.items():
                        val = widget.get().strip()
                        if val: tag[ev] = val
                        elif ev in tag.attrs: del tag[ev]
                    
                    f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()
            
            messagebox.showinfo("Saved", "Attributes updated.")
            self.scan_project_data()
            self.refresh_input_list()
        except Exception as e: messagebox.showerror("Error", str(e))

    def go_to_input_editor(self):
        idx = self.input_list.curselection()
        if not idx: return
        d = self.found_inputs[idx[0]]
        
        self.show_view("files")
        self.load_editor_file(d['p'])
        
        # Try to find the tag
        text = self.full_editor.text
        start_pos = text.search(d['full_tag'], "1.0", stopindex=tk.END)
        
        # Fallback: Search by name if full tag match fails (due to formatting)
        if not start_pos:
             name_attr = f'name="{d["name"]}"'
             start_pos = text.search(name_attr, "1.0", stopindex=tk.END)

        if start_pos:
            text.see(start_pos)
            text.tag_add("sel", start_pos, f"{start_pos} lineend")
            text.mark_set("insert", start_pos)

    def bulk_remove_hidden(self):
        if not messagebox.askyesno("Confirm", "Delete ALL hidden inputs?"): return
        count = 0
        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                if file.lower().endswith(('.html', '.php')):
                    fp = os.path.join(root, file)
                    try:
                        with open(fp, 'r+', encoding='utf-8', errors='ignore') as f:
                            soup = BeautifulSoup(f.read(), 'html.parser')
                            hidden = soup.find_all('input', type='hidden')
                            if hidden:
                                for h in hidden: h.decompose()
                                f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()
                                count += len(hidden)
                    except: pass
        self.scan_project_data()
        self.refresh_input_list()
        messagebox.showinfo("Done", f"Removed {count} hidden inputs.")

    def bulk_clear_actions(self):
        if not messagebox.askyesno("Confirm", "Clear action=\"...\" from ALL forms?"): return
        count = 0
        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                if file.lower().endswith(('.html', '.php')):
                    fp = os.path.join(root, file)
                    try:
                        with open(fp, 'r+', encoding='utf-8', errors='ignore') as f:
                            soup = BeautifulSoup(f.read(), 'html.parser')
                            forms = soup.find_all('form')
                            changed = False
                            for form in forms:
                                if form.get('action'):
                                    form['action'] = ""
                                    changed = True
                                    count += 1
                            if changed:
                                f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()
                    except: pass
        self.scan_project_data()
        self.refresh_input_list()
        messagebox.showinfo("Done", f"Cleared actions from {count} forms.")

    # ==========================
    # VIEW: IMAGES
    # ==========================
    def create_view_images(self, parent):
        tk.Label(parent, text="Image Manager", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        paned = tk.PanedWindow(parent, orient=tk.HORIZONTAL, bg=self.colors["bg_content"], sashwidth=4, sashrelief="flat")
        paned.pack(fill=tk.BOTH, expand=True)

        list_frame = tk.Frame(paned, bg=self.colors["bg_sidebar"])
        paned.add(list_frame, minsize=250)
        
        self.img_list = tk.Listbox(list_frame, bg=self.colors["input_bg"], fg="white", bd=0, highlightthickness=0, selectbackground=self.colors["accent"])
        self.img_list.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.img_list.bind('<<ListboxSelect>>', self.on_img_select)
        
        if not hasattr(self, 'found_imgs'): self.scan_project_data()
        for i in self.found_imgs: self.img_list.insert(tk.END, i['r'])

        preview_frame = tk.Frame(paned, bg=self.colors["bg_content"])
        paned.add(preview_frame)
        
        self.lbl_prev = tk.Label(preview_frame, text="Select an image", bg=self.colors["bg_content"], fg=self.colors["fg_dim"])
        self.lbl_prev.pack(expand=True)
        
        self.btn_frame = tk.Frame(preview_frame, bg=self.colors["bg_content"])
        self.btn_frame.pack(pady=20)

        self.btn_rep_file = ttk.Button(self.btn_frame, text="📂 From File...", style="TButton", command=self.replace_img, state="disabled")
        self.btn_rep_file.pack(side=tk.LEFT, padx=5)

        self.btn_rep_url = ttk.Button(self.btn_frame, text="🌐 From URL...", style="TButton", command=self.replace_img_url, state="disabled")
        self.btn_rep_url.pack(side=tk.LEFT, padx=5)

    def on_img_select(self, e):
        idx = self.img_list.curselection()
        if not idx: return
        path = self.found_imgs[idx[0]]['p']
        try:
            im = Image.open(path)
            im.thumbnail((400, 400))
            self.tk_im = ImageTk.PhotoImage(im)
            self.lbl_prev.config(image=self.tk_im, text="")
            self.btn_rep_file.config(state="normal")
            self.btn_rep_url.config(state="normal")
            self.curr_img_path = path
        except: pass

    def replace_img(self):
        f = filedialog.askopenfilename(filetypes=[("Img", "*.jpg *.png *.webp")])
        if f:
            shutil.copy2(f, self.curr_img_path)
            self.on_img_select(None)
            messagebox.showinfo("OK", "Image Replaced!")

    def replace_img_url(self):
        url = simpledialog.askstring("Image URL", "Enter Direct Image URL:")
        if not url: return
        try:
            self.backend.download_image_to_path(url, self.curr_img_path)
            self.on_img_select(None)
            messagebox.showinfo("OK", "Image Downloaded & Replaced!")
        except Exception as e:
            messagebox.showerror("Download Error", f"Could not download image:\n{e}")

    # ==========================
    # VIEW: SCRIPTS
    # ==========================
    def create_view_scripts(self, parent):
        tk.Label(parent, text="Script Editor & Toggler", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))

        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        paned = tk.PanedWindow(parent, orient=tk.HORIZONTAL, bg=self.colors["bg_content"], sashwidth=4)
        paned.pack(fill=tk.BOTH, expand=True)
        
        # List
        left = tk.Frame(paned, bg=self.colors["bg_sidebar"])
        paned.add(left, minsize=300)
        
        self.script_list = tk.Listbox(left, bg=self.colors["input_bg"], fg="white", bd=0, highlightthickness=0, selectbackground=self.colors["accent"])
        self.script_list.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.script_list.bind('<<ListboxSelect>>', self.on_script_select)
        
        if not hasattr(self, 'found_scripts'): self.scan_project_data()
        for s in self.found_scripts: self.script_list.insert(tk.END, s['name'])
        
        btn_box = tk.Frame(left, bg=self.colors["bg_sidebar"])
        btn_box.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_box, text="👁 Enable/Disable", command=self.toggle_script, style="TButton").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0,2))
        ttk.Button(btn_box, text="🗑 Delete", command=self.del_script, style="TButton").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2,0))

        # Editor
        right = tk.Frame(paned, bg=self.colors["bg_content"])
        paned.add(right)
        
        self.code_editor = CodeEditor(right, bg=self.colors["bg_content"])
        self.code_editor.pack(fill=tk.BOTH, expand=True)
        
        ttk.Button(right, text="💾 SAVE CHANGES", command=self.save_script, style="Accent.TButton").pack(fill=tk.X)

    def on_script_select(self, e):
        idx = self.script_list.curselection()
        if not idx: return
        d = self.found_scripts[idx[0]]
        
        content = ""
        try:
            if d['type'] == 'file':
                with open(d['p'], 'r', encoding='utf-8', errors='ignore') as f: content = f.read()
            elif d['type'] == 'inline':
                with open(d['p'], 'r', encoding='utf-8', errors='ignore') as f:
                    soup = BeautifulSoup(f.read(), 'html.parser')
                    scripts = soup.find_all('script')
                    if len(scripts) > d['index']: content = scripts[d['index']].string or ""
            elif d['type'] == 'disabled':
                content = d.get('content', '')
        except Exception as ex: content = f"// Error reading content: {ex}"
        
        self.code_editor.set_text(content, d['ext'])

    def save_script(self):
        idx = self.script_list.curselection()
        if not idx: return
        d = self.found_scripts[idx[0]]
        if not d['enabled'] and d['type'] != 'file':  # Can't edit disabled inline easily
             messagebox.showinfo("Info", "Enable the script to edit it.")
             return

        new_content = self.code_editor.get_text()
        try:
            if d['type'] == 'file':
                with open(d['p'], 'w', encoding='utf-8') as f: f.write(new_content)
            elif d['type'] == 'inline':
                with open(d['p'], 'r+', encoding='utf-8', errors='ignore') as f:
                    soup = BeautifulSoup(f.read(), 'html.parser')
                    scripts = soup.find_all('script')
                    if len(scripts) > d['index']:
                        scripts[d['index']].string = new_content
                        f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()
            messagebox.showinfo("Saved", "Changes saved.")
        except Exception as e: messagebox.showerror("Error", str(e))

    def del_script(self):
        idx = self.script_list.curselection()
        if not idx: return
        d = self.found_scripts[idx[0]]
        if messagebox.askyesno("Confirm", "Permanently delete this script?"):
             try:
                if d['type'] == 'file': os.remove(d['p'])
                elif d['type'] == 'inline':
                    with open(d['p'], 'r+', encoding='utf-8', errors='ignore') as f:
                        soup = BeautifulSoup(f.read(), 'html.parser')
                        scripts = soup.find_all('script')
                        if len(scripts) > d['index']:
                            scripts[d['index']].decompose()
                            f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()
                self.scan_project_data()
                self.show_view("scripts") # Refresh
             except Exception as e: messagebox.showerror("Error", str(e))

    def toggle_script(self):
        idx = self.script_list.curselection()
        if not idx: return
        d = self.found_scripts[idx[0]]
        try:
            self.backend.toggle_script(d)
            self.scan_project_data()
            self.show_view("scripts")
        except Exception as e: messagebox.showerror("Toggle Error", str(e))

    # ==========================
    # VIEW: EXPORT
    # ==========================
    def create_view_export(self, parent):
        tk.Label(parent, text="Export & Build", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        if not self.is_project_loaded:
             tk.Label(parent, text="⚠️ Load a project first.", fg=self.colors["warning"], bg=self.colors["bg_content"]).pack(); return

        # Options
        opts = tk.Frame(parent, bg=self.colors["bg_sidebar"], padx=20, pady=20)
        opts.pack(fill=tk.X)
        
        style = ttk.Style()
        style.configure("TCheckbutton", background=self.colors["bg_sidebar"], foreground="white", font=("Segoe UI", 11))

        ttk.Checkbutton(opts, text="Convert Images to WebP", variable=self.var_img).pack(anchor="w", pady=2)
        ttk.Checkbutton(opts, text="Minify CSS", variable=self.var_css).pack(anchor="w", pady=2)
        ttk.Checkbutton(opts, text="Minify JS", variable=self.var_js).pack(anchor="w", pady=2)
        ttk.Checkbutton(opts, text="Create ZIP Archive", variable=self.var_make_archive).pack(anchor="w", pady=(10, 2))

        ttk.Button(opts, text="🚀 START EXPORT", style="Accent.TButton", command=self.start_build).pack(fill=tk.X, pady=(20, 0))

        # Log
        tk.Label(parent, text="Build Log:", bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(20, 5))
        self.build_log = scrolledtext.ScrolledText(parent, height=15, bg="#000000", fg="#00ff00", font=("Consolas", 10), bd=0)
        self.build_log.pack(fill=tk.BOTH, expand=True)

    # ==========================
    # VIEW: ABOUT
    # ==========================
    def create_view_about(self, parent):
        tk.Label(parent, text="About Site Optimizer", font=("Segoe UI", 24), bg=self.colors["bg_content"], fg="white").pack(anchor="w", pady=(0, 20))
        
        card = tk.Frame(parent, bg=self.colors["bg_sidebar"], padx=30, pady=30)
        card.pack(fill=tk.BOTH, expand=True)

        tk.Label(card, text="Site Optimizer v8.0 Pro", font=("Segoe UI", 16, "bold"), bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        
        desc = ("A powerful tool for optimizing, editing, and managing your web projects.\n"
                "Features include: Web Scraping, Image Optimization (WebP), Code Minification, "
                "Live Server, and SEO Tools.")
        tk.Label(card, text=desc, bg=self.colors["bg_sidebar"], fg=self.colors["fg_dim"], justify=tk.LEFT, wraplength=600).pack(anchor="w", pady=(10, 20))

        # Terms
        tk.Label(card, text="Terms of Use:", font=("Segoe UI", 12, "bold"), bg=self.colors["bg_sidebar"], fg="white").pack(anchor="w")
        terms = ("This software is free to use, modify, and distribute.\n"
                 "Condition: You must provide attribution to the original author (mrbbfst) using the link below.")
        tk.Label(card, text=terms, bg=self.colors["bg_sidebar"], fg="white", justify=tk.LEFT, wraplength=600).pack(anchor="w", pady=(5, 20))

        # Link
        link = tk.Label(card, text="🔗 Visit Author's Website", font=("Segoe UI", 11, "underline"), bg=self.colors["bg_sidebar"], fg=self.colors["accent"], cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open("https://affi.blog")) # Placeholder URL, will ask user or use generic if not provided? User said 'refer tool', I will use a placeholder or ask. Wait, user said 'link to MY site'. I don't know the site. I'll use a placeholder and notify to change it. Actually, I'll use a generic text and ask user for the URL.
        # User said "link to my site". I will use google.com as placeholder and tell them. Or better, I'll assume they want to edit it.
        
    # --- SERVER LOGIC ---
    def toggle_server(self):
        if self.backend.is_server_running: 
            self.backend.stop_server()
            self.btn_server.config(text="▶ START", style="TButton")
            self.lbl_server_status.config(text="🔴 Offline", fg=self.colors["fg_dim"])
        else: 
            port = self.backend.start_server()
            if port:
                self.btn_server.config(text="⏹ STOP", style="Stop.TButton")
                self.lbl_server_status.config(text=f"🟢 Online:\nlocalhost:{port}", fg=self.colors["success"])
                webbrowser.open(f"http://localhost:{port}")
            else: messagebox.showerror("Err", "Could not start server")

    # --- BUILD HELPERS (Same as before, simplified) ---
    def log_build(self, msg):
        if hasattr(self, 'build_log'): self.build_log.insert(tk.END, msg + "\n"); self.build_log.see(tk.END)
        else: print(msg)

    def start_build(self):
        path = filedialog.asksaveasfilename(defaultextension=".zip") if self.var_make_archive.get() else filedialog.askdirectory()
        if not path: return
        
        opts = {
            'img': self.var_img.get(),
            'css': self.var_css.get(),
            'js': self.var_js.get(),
            'zip': self.var_make_archive.get()
        }
        threading.Thread(target=self.run_build_thread, args=(path, opts)).start()

    def run_build_thread(self, path, opts):
        try:
            orig, new = self.backend.export_project(path, opts)
            total_saved = orig - new
            total_pct = (total_saved / orig) * 100 if orig > 0 else 0
            
            self.log_build(f"\n--- FINAL STATS ---")
            self.log_build(f"Original Size: {orig / 1024 / 1024:.2f} MB")
            self.log_build(f"Optimized Size: {new / 1024 / 1024:.2f} MB")
            self.log_build(f"Total Saved: {total_saved / 1024 / 1024:.2f} MB ({total_pct:.1f}%)")
            
            messagebox.showinfo("Done", f"Export Finished!\nSaved: {total_pct:.1f}%")
        except Exception as e: self.log_build(f"CRITICAL: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = OptimizerApp(root)
    root.mainloop()