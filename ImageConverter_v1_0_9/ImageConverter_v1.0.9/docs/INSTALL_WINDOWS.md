# Installation and launch guide (Windows) - v1.0.8

## 1. What you need
| Software | Needed for | Required? |
|---|---|---|
| **Python 3.10 or newer** (python.org, tick "Add python.exe to PATH") | Running the app | Yes |
| **Microsoft Edge or Google Chrome** (already installed on Windows) | Resume Studio PDF export and exact preview | Yes for resume PDF; DOCX/TXT/MD export work without it |
| **LibreOffice** (libreoffice.org, free, optional) | Word/PowerPoint/Excel to PDF in the Office tools, and fallback PDF engine for resumes | Only for the Office-to-PDF tools |
| **Tesseract OCR** (github.com/UB-Mannheim/tesseract/wiki) | OCR of scanned PDFs (import and OCR tool) | Optional |
| **Ghostscript** (ghostscript.com) | PDF to PDF/A | Optional |
| **Microsoft Edge or Chrome** | HTML to PDF | Optional (Edge is already on Windows) |

## 2. Install and run
1. Unzip `ImageConverter_v1.0.8.zip` into a **clean folder** (for example `D:\Tools\ImageConverter_v1.0.8`). Do not unzip over an older version.
2. Double-click **`run.bat`**. The first run creates a private Python environment (`.venv`) and installs the packages in `requirements.txt` (several minutes: PDF to Word pulls in OpenCV). Later runs start in seconds.
3. Your browser opens automatically. The application picks the first free port starting at **5009** (it skips ports in use or reserved) and prints the address, e.g. `http://127.0.0.1:5009`.
4. Click **Resume Studio** on the home page, or go to `/resume`.
Close the black window to stop the application.

## 3. Where your data lives
`data\` next to the application: `resumes\resume_studio.db` (SQLite), `resume_uploads\` (photos, logos, attachments, imported originals), `resume_exports\` (generated files, deleted after 7 days). Back up by copying `data\`. Delete everything: Resume Studio > Privacy and data > Delete ALL resume data. Set the environment variable `RESUME_DATA_DIR` to store data elsewhere.

## 4. Upgrading from v1.0.7
Nothing in v1.0.7 is removed. Install v1.0.8 into a new folder; Resume Studio creates its own `data\` folder. Delete the old folder when satisfied.

## 5. Troubleshooting
* **"PDF export needs LibreOffice"**: install LibreOffice, restart the app. Check `C:\Program Files\LibreOffice\program\soffice.exe` exists.
* **First start is slow / pip errors**: re-run `run.bat`; check your internet connection (needed only for installing packages).
* **Port already in use**: nothing to do, the app moves to the next free port.
* **Browser shows an old page**: press Ctrl+F5.
* **Folder "Browse..." button does nothing**: type the folder path instead (full path, e.g. `C:\Users\you\Documents`).

## 6. Developer setup and tests
`pip install -r requirements-dev.txt`, then `python -m pytest tests -q` (LibreOffice-dependent tests skip automatically if it is missing). Browser test: start the app with `RESUME_DATA_DIR` set to a temporary folder and run `python tests/ui_resume.py <port>` (needs `playwright install chromium`).
