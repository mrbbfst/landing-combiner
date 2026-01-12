# Site Optimizer v8.0 Pro

Site Optimizer is a powerful, all-in-one desktop application designed for web developers and SEO specialists to optimize, manage, and edit web projects with ease. It features a modern dark-themed UI and a robust backend for handling complex optimization tasks.

## 🚀 Key Features

-   **🌐 Website Downloader**: Download entire websites or specific pages by URL, including all assets (images, CSS, JS).
-   **🖼 Image Manager**: Batch convert images to **WebP** for superior compression. Replace images from local files or directly from a URL.
-   **📜 Script & Style Optimization**: Minify CSS and JavaScript files. Easily enable/disable specific scripts or inline code snippets.
-   **📝 Form Editor**: Analyze and modify HTML forms. Remove hidden inputs or clear action attributes in bulk.
-   **🔍 SEO & Text Manager**: Perform project-wide search and replace with regex support to quickly update keywords or tracking IDs.
-   **📂 Integrated Code Editor**: A full-featured editor with syntax highlighting (Pygments), file tree navigation, and alphabetical sorting.
-   **⚡ Live Server**: Instant local preview of your project with support for PHP-as-HTML rendering.
-   **📦 One-Click Export**: Build and zip your optimized project with automated lazy-loading for images and unified file renaming.

## 🛠 Tech Stack

-   **Language**: Python 3.x
-   **UI**: Tkinter (Modernized with custom styles)
-   **Parsing**: BeautifulSoup4
-   **Processing**: Pillow (Images), rcssmin (CSS), rjsmin (JS)
-   **Syntax Highlighting**: Pygments (Optional)

## 📥 Installation

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/yourusername/site-optimizer.git
    cd site-optimizer
    ```

2.  **Create and activate a virtual environment**:
    ```bash
    python -m venv .venv
    source .venv/bin/activate  # On Windows: .venv\Scripts\activate
    ```

3.  **Install dependencies**:
    ```bash
    pip install beautifulsoup4 pillow rjsmin rcssmin pygments
    ```

## 🖥 Usage

Run the main application:
```bash
python main.py
```

1.  **Load a Project**: Choose a local folder, a ZIP archive, or enter a URL to download a site.
2.  **Optimize**: Use the Sidebar to navigate between different optimization modules (Images, Scripts, SEO).
3.  **Edit**: Use the **EDITOR** tab to modify source files directly.
4.  **Preview**: Start the **Live Server** to see changes in real-time.
5.  **Export**: Head to the **EXPORT** tab to build your production-ready site.

## � Building Standalone Executable

You can bundle the application into a single executable file using `PyInstaller`. This allows you to run the app without a Python environment.

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile --icon="icon.ico" --add-data "icon.ico:." --hidden-import="pygments.lexers" --hidden-import="pygments.formatters" --name "SiteOptimizer_V8" main.py
```

> [!NOTE]
> On Windows, use `;` instead of `:` in the `--add-data` argument.

## �📜 Terms of Use & License

This software is open-source and free to use, modify, and distribute.

**Condition of use**: You must provide attribution to the original author. Please include a link to [affi.blog](https://affi.blog) in derivative works or distributed versions.

---
Created by [mrbbfst](https://affi.blog)
