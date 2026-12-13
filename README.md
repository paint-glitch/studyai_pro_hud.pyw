

https://github.com/user-attachments/assets/0e749e28-5be6-4c4e-8716-b22fdd18c4e6

# StudyAI Studio

https://github.com/user-attachments/assets/a008ff88-8ede-4f13-918d-d99debbcb740



A lightweight, frameless desktop HUD for Windows 11 built with Python, Tkinter, and the Google Gemini Vision API. Designed with a custom rounded Chroma Glass interface, **StudyAI Studio** adapts dynamically across multiple study workflows with live telemetry, capture exclusion, and persistent local memory.

---

## Powershell Command

POWERSHELL COMMAND TO INSTALL ALL DEPENDENCIES (copy and paste into powershell)

pip install google-genai pydantic pillow pyautogui; Invoke-WebRequest "https://githubusercontent.com" -OutFile "$env:USERPROFILE\Desktop\studyai_pro_hud.pyw"; Start-Process "$env:USERPROFILE\Desktop\studyai_pro_hud.pyw"


## Key Features

- **Chroma Glass Frameless HUD:** Custom canvas-rendered rounded interface with dynamic accent borders, live session clock, solved counter, token tracker, adjustable glass opacity slider (`65%–100%`), and a collapsible floating mini-pill mode.
- **Unified Subject Switcher:**
  - **Computer Science Mode:** Automated multiple-choice solving with smart countdown timer detection, plus **Casual** and **Ultra Deep** multi-paragraph study note generation.
  - **Sparx Reader Mode:** Automated smooth-scrolling passage capture at 100% zoom with visual context retention and comprehension verification.
  - **Sparx Maths Mode:** Multi-step equation and slot-picker solving with a persistent **Bookwork Vault** (`sparx_bookwork.json`) that logs and recalls bookwork codes automatically.
- **Built-In API Key Manager:** Configure and save your Gemini API key directly from the in-app settings gear (`⚙`) without editing source code.
- **Capture Exclusion & Safety:** Uses Windows `SetWindowDisplayAffinity` (`WDA_EXCLUDEFROMCAPTURE`) so the HUD stays invisible to screen grabs while remaining visible on your desktop.

---

## Quick Setup (Windows 11)

1. **Install Python 3** from [python.org](https://python.org) (make sure to check **"Add python.exe to PATH"** during installation).
2. **Install dependencies** in Command Prompt:
   ```cmd
   pip install google-genai pydantic pillow pyautogui
   ```
3. **Download `studyai_pro_hud.pyw`** to your Desktop and double-click to launch.
4. Click the **`⚙` gear icon** in the top-right corner of the HUD, paste your Gemini API key, and click **OK**.
# StudyAI Studio

A lightweight, frameless desktop HUD for Windows 11 built with Python, Tkinter, and the Google Gemini Vision API. Designed with a custom rounded Chroma Glass interface, **StudyAI Studio** adapts dynamically across multiple study workflows with live telemetry, capture exclusion, and persistent local memory.

---

## Key Features

- **Chroma Glass Frameless HUD:** Custom canvas-rendered rounded interface with dynamic accent borders, live session clock, solved counter, token tracker, adjustable glass opacity slider (`65%–100%`), and a collapsible floating mini-pill mode.
- **Unified Subject Switcher:**
  - **Computer Science Mode:** Automated multiple-choice solving with smart countdown timer detection, plus **Casual** and **Ultra Deep** multi-paragraph study note generation.
  - **Sparx Reader Mode:** Automated smooth-scrolling passage capture at 100% zoom with visual context retention and comprehension verification.
  - **Sparx Maths Mode:** Multi-step equation and slot-picker solving with a persistent **Bookwork Vault** (`sparx_bookwork.json`) that logs and recalls bookwork codes automatically.
- **Built-In API Key Manager:** Configure and save your Gemini API key directly from the in-app settings gear (`⚙`) without editing source code.
- **Capture Exclusion & Safety:** Uses Windows `SetWindowDisplayAffinity` (`WDA_EXCLUDEFROMCAPTURE`) so the HUD stays invisible to screen grabs while remaining visible on your desktop.

---

## Quick Setup (Windows 11)

1. **Install Python 3** from [python.org](https://python.org) (make sure to check **"Add python.exe to PATH"** during installation).
2. **Install dependencies** in Command Prompt:
   ```cmd
   pip install google-genai pydantic pillow pyautogui
   ```
3. **Download `studyai_pro_hud.pyw`** to your Desktop and double-click to launch.
4. Click the **`⚙` gear icon** in the top-right corner of the HUD, paste your Gemini API key, and click **OK**.
