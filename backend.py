import os
import shutil
import tempfile
import zipfile
import re
import socket
import threading
import urllib.request
import urllib.parse
import http.server
import socketserver
import rjsmin
import rcssmin
from bs4 import BeautifulSoup, Comment
from PIL import Image

# --- CONFIG ---
WEBP_QUALITY = 75
SKIP_FIRST_IMAGES = 2
DELETE_ORIGINALS = True

class PHPAsHTMLHandler(http.server.SimpleHTTPRequestHandler):
    """Obrobka PHP yak HTML dlya Live Server"""
    
    def do_GET(self):
        if self.path.endswith('/'):
            base_path = self.translate_path(self.path)
            index_html = os.path.join(base_path, 'index.html')
            index_php = os.path.join(base_path, 'index.php')
            if not os.path.exists(index_html) and os.path.exists(index_php):
                self.path = self.path + 'index.php'
        return super().do_GET()

    def guess_type(self, path):
        base, ext = os.path.splitext(path)
        if ext.lower() == '.php': return 'text/html'
        return super().guess_type(path)

    def log_message(self, format, *args): pass

class SiteOptimizerBackend:
    def __init__(self, log_callback=None):
        self.work_dir = None
        self.temp_root = None
        self.log_callback = log_callback
        self.server_thread = None
        self.httpd = None
        self.server_port = 8000
        self.is_server_running = False
        
        self.stats_orig_size = 0
        self.stats_new_size = 0
        self.renamed_files_map = {}

    def log(self, msg):
        if self.log_callback: self.log_callback(msg)
        else: print(msg)

    # --- LOADING ---
    def load_from_zip(self, zip_path):
        self._init_workspace()
        with zipfile.ZipFile(zip_path, 'r') as z: z.extractall(self.work_dir)
        return self.work_dir

    def load_from_folder(self, folder_path):
        self._init_workspace()
        shutil.copytree(folder_path, self.work_dir, dirs_exist_ok=True)
        return self.work_dir

    def load_from_url(self, url, proxy=None, headers=None):
        self._init_workspace()
        if not url.startswith("http"): url = "https://" + url
        
        # Default Headers
        if not headers:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
                'Referer': 'https://www.google.com/'
            }
        try:
            handlers = []
            if proxy: handlers.append(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
            opener = urllib.request.build_opener(*handlers)
            opener.addheaders = [(k, v) for k, v in headers.items()]
            urllib.request.install_opener(opener)
            
            os.makedirs(self.work_dir, exist_ok=True)
            assets_dir = os.path.join(self.work_dir, "assets")
            os.makedirs(assets_dir, exist_ok=True)
            
            self.log(f"Downloading {url}...")
            with urllib.request.urlopen(url, timeout=30) as response: html_content = response.read()
            
            soup = BeautifulSoup(html_content, 'html.parser')
            base_url = url
            
            def download_asset(asset_url):
                try:
                    abs_url = urllib.parse.urljoin(base_url, asset_url)
                    filename = os.path.basename(urllib.parse.urlparse(abs_url).path) or "asset.bin"
                    filename = filename.split('?')[0][-50:]
                    save_path = os.path.join(assets_dir, filename)
                    req = urllib.request.Request(abs_url)
                    with urllib.request.urlopen(req, timeout=10) as r:
                         with open(save_path, 'wb') as f: f.write(r.read())
                    return f"assets/{filename}"
                except: return asset_url 
            
            for img in soup.find_all('img'):
                if img.get('src'): img['src'] = download_asset(img['src'])
                if img.get('data-src'): img['data-src'] = download_asset(img['data-src'])
            for link in soup.find_all('link', rel='stylesheet'):
                if link.get('href'): link['href'] = download_asset(link['href'])
            for script in soup.find_all('script'):
                if script.get('src'): script['src'] = download_asset(script['src'])
            for link in soup.find_all('link', rel='icon'):
                 if link.get('href'): link['href'] = download_asset(link['href'])

            with open(os.path.join(self.work_dir, "index.html"), 'w', encoding='utf-8') as f:
                f.write(soup.prettify())
            return self.work_dir
        except Exception as e:
            raise Exception(f"Download Failed: {e}")

    def _init_workspace(self):
        self.temp_root = tempfile.mkdtemp()
        self.work_dir = os.path.join(self.temp_root, "working_copy")
        os.makedirs(self.work_dir, exist_ok=True)

    # --- SCANNING ---
    def scan_workspace(self):
        data = {'images': [], 'scripts': [], 'forms': [], 'inputs': []}
        if not self.work_dir: return data

        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                path = os.path.join(root, file)
                rel = os.path.relpath(path, self.work_dir)
                ext = os.path.splitext(file)[1].lower()
                
                if ext in ['.jpg', '.png', '.webp', '.jpeg']:
                    data['images'].append({'p': path, 'r': rel})
                elif ext == '.js':
                    data['scripts'].append({'type': 'file', 'p': path, 'name': rel, 'ext': '.js', 'enabled': True})
                elif file.endswith('.js.disabled'):
                     data['scripts'].append({'type': 'file', 'p': path, 'name': f"[DISABLED] {rel}", 'ext': '.js', 'enabled': False})
                elif ext in ['.html', '.php']:
                    self._scan_html_file(path, rel, data)
        return data

    def _scan_html_file(self, path, rel, data):
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')
                
                # Scripts
                for i, script in enumerate(soup.find_all('script')):
                    if not script.get('src') and script.string:
                        preview = script.string.strip()[:30].replace('\n', '')
                        name = f"[INLINE] {rel} (#{i}) {preview}"
                        data['scripts'].append({'type': 'inline', 'p': path, 'index': i, 'name': name, 'ext': '.js', 'enabled': True})
                
                # Disabled Scripts
                comments = soup.find_all(string=lambda text: isinstance(text, Comment))
                for i, comment in enumerate(comments):
                    c_text = comment.strip()
                    if c_text.lower().startswith('<script') and c_text.lower().endswith('</script>'):
                        name = f"[DISABLED] {rel} (C#{i})"
                        data['scripts'].append({'type': 'disabled', 'p': path, 'index': i, 'name': name, 'ext': '.js', 'enabled': False, 'content': c_text})

                # Forms
                for i, f in enumerate(soup.find_all('form')):
                    data['forms'].append({'p': path, 'index': i, 'action': f.get('action', ''), 'rel': rel})

                # Inputs
                for i, inp in enumerate(soup.find_all('input')):
                    t = inp.get('type', 'text')
                    name = inp.get('name', f"Input #{i}")
                    if inp.get('id'): selector = f"#{inp['id']}"
                    elif inp.get('name'): selector = f"input[name='{inp['name']}']"
                    else: selector = f"input (index {i})"
                    data['inputs'].append({
                        'p': path, 'index': i, 'type': t, 'name': name, 'rel': rel,
                        'tag': str(inp)[:50] + "...", 'selector': selector, 'full_tag': str(inp)
                    })
        except: pass

    # --- FILE OPS ---
    def read_file(self, path):
        with open(path, 'r', encoding='utf-8', errors='ignore') as f: return f.read()

    def write_file(self, path, content):
        with open(path, 'w', encoding='utf-8') as f: f.write(content)

    def delete_file(self, path):
        if os.path.exists(path): os.remove(path)

    def toggle_script(self, script_data):
        sd = script_data
        if sd['type'] == 'file':
            new_p = sd['p'] + ".disabled" if sd['enabled'] else sd['p'].replace(".disabled", "")
            os.rename(sd['p'], new_p)
        elif sd['type'] in ['inline', 'disabled']:
             with open(sd['p'], 'r+', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')
                if sd['enabled']: # Disable
                    scripts = soup.find_all('script')
                    if len(scripts) > sd['index']: scripts[sd['index']].replace_with(Comment(str(scripts[sd['index']])))
                else: # Enable
                    comments = soup.find_all(string=lambda t: isinstance(t, Comment))
                    if len(comments) > sd['index']:
                        new_tag = BeautifulSoup(str(comments[sd['index']]).strip(), 'html.parser')
                        if new_tag: comments[sd['index']].replace_with(new_tag)
                f.seek(0); f.write(soup.encode(formatter=None).decode('utf-8')); f.truncate()

    def download_image_to_path(self, url, path):
         req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
         with urllib.request.urlopen(req, timeout=10) as response:
             data = response.read()
         with open(path, 'wb') as f: f.write(data)

    # --- SEARCH & REPLACE ---
    def search_text(self, query):
        results = []
        total = 0
        escaped = re.escape(query)
        pattern = re.compile(escaped.replace(r'\ ', r'[\s\n\r\t]+'), re.IGNORECASE)
        
        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                if os.path.splitext(file)[1].lower() in ['.html', '.php', '.js', '.txt', '.json', '.css']:
                    fp = os.path.join(root, file)
                    try:
                        with open(fp, 'r', encoding='utf-8', errors='ignore') as f: content = f.read()
                        matches = len(re.findall(pattern, content))
                        if matches:
                            results.append((os.path.relpath(fp, self.work_dir), matches))
                            total += matches
                    except: pass
        return total, results

    def replace_text(self, old, new):
        count = 0
        escaped = re.escape(old)
        pattern = re.compile(escaped.replace(r'\ ', r'[\s\n\r\t]+'), re.IGNORECASE)
        for root, dirs, files in os.walk(self.work_dir):
            for file in files:
                if os.path.splitext(file)[1].lower() in ['.html', '.php', '.js', '.json', '.css']:
                    fp = os.path.join(root, file)
                    try:
                        with open(fp, 'r', encoding='utf-8', errors='ignore') as f: content = f.read()
                        new_c, n = re.subn(pattern, new, content)
                        if n > 0:
                            with open(fp, 'w', encoding='utf-8') as f: f.write(new_c)
                            count += n
                    except: pass
        return count

    # --- SERVER ---
    def start_server(self):
        if self.is_server_running: return self.server_port
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(('localhost', 0)); self.server_port = sock.getsockname()[1]; sock.close()
        
        def run():
            with socketserver.ThreadingTCPServer(("localhost", self.server_port), PHPAsHTMLHandler) as httpd:
                self.httpd = httpd; os.chdir(self.work_dir); httpd.serve_forever()
        
        threading.Thread(target=run, daemon=True).start()
        self.is_server_running = True
        return self.server_port

    def stop_server(self):
        if self.httpd: self.httpd.shutdown(); self.httpd = None
        self.is_server_running = False

    # --- BUILD ---
    def export_project(self, save_path, opts={'img':True, 'css':True, 'js':True, 'zip':True}):
        self.renamed_files_map = {}
        self.stats_orig_size = 0
        self.stats_new_size = 0
        
        self.log("=== STARTING EXPORT ===")
        if opts['img']:
            for r, _, fs in os.walk(self.work_dir):
                for f in fs: 
                    if f.lower().endswith(('.jpg', '.jpeg', '.png')): self._convert_webp(os.path.join(r, f))
        
        for r, _, fs in os.walk(self.work_dir):
            for f in fs:
                if f.lower().endswith(('.html', '.php', '.css', '.js')): self._process_code_file(os.path.join(r, f), opts)

        if opts['zip']: 
            shutil.make_archive(save_path.replace('.zip', ''), 'zip', self.work_dir)
        else:
            if os.path.exists(save_path): shutil.rmtree(save_path)
            shutil.copytree(self.work_dir, save_path)
        
        self.log("=== SUCCESS ===")
        return self.stats_orig_size, self.stats_new_size

    def _convert_webp(self, fp):
        try:
            old_size = os.path.getsize(fp)
            new_path = os.path.splitext(fp)[0]+".webp"
            with Image.open(fp) as im: im.save(new_path, "WEBP", quality=WEBP_QUALITY)
            new_size = os.path.getsize(new_path)
            savings = old_size - new_size
            pct = (savings / old_size) * 100 if old_size > 0 else 0
            self.log(f"[IMG] {os.path.basename(fp)} -> .webp | {old_size//1024}KB -> {new_size//1024}KB (Saved {pct:.1f}%)")
            self.stats_orig_size += old_size
            self.stats_new_size += new_size
            if DELETE_ORIGINALS: os.remove(fp)
            self.renamed_files_map[os.path.basename(fp)] = os.path.basename(new_path)
        except Exception as e: self.log(f"[ERR] {e}")

    def _process_code_file(self, fp, opts):
        try:
            with open(fp, 'r', encoding='utf-8', errors='ignore') as f: c = f.read()
            orig_len = len(c.encode('utf-8'))
            orig = c
            
            for o, n in self.renamed_files_map.items(): c = c.replace(o, n)
            
            ext = os.path.splitext(fp)[1].lower()
            if ext == '.css' and opts['css']: c = rcssmin.cssmin(c)
            elif ext == '.js' and opts['js'] and not fp.endswith('.min.js'): c = rjsmin.jsmin(c)
            elif ext in ['.html', '.php']:
                soup = BeautifulSoup(c, 'html.parser')
                if opts['img']:
                   for i, img in enumerate(soup.find_all('img')): 
                       if i >= SKIP_FIRST_IMAGES and not img.has_attr('loading'): img['loading'] = 'lazy'
                c = soup.encode(formatter=None).decode('utf-8')
                if ext == '.html': c = re.sub(r'>\s+<', '><', re.sub(r'<!--.*?-->', '', c, flags=re.DOTALL)).strip()
            
            new_len = len(c.encode('utf-8'))
            self.stats_orig_size += orig_len
            self.stats_new_size += new_len

            if c != orig: 
                with open(fp, 'w', encoding='utf-8') as f: f.write(c)
                savings = orig_len - new_len
                pct = (savings / orig_len) * 100 if orig_len > 0 else 0
                self.log(f"[CODE] {os.path.basename(fp)} | {orig_len}B -> {new_len}B (Saved {pct:.1f}%)")
            else: self.log(f"[SKIP] {os.path.basename(fp)} (No changes)")
        except Exception as e: self.log(f"Err {fp}: {e}")
