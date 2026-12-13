import os
import re
import json
import ctypes
import time
import math
import threading
import tkinter as tk
from tkinter import scrolledtext, simpledialog
import pyautogui
from PIL import ImageGrab, ImageChops, ImageStat
from pydantic import BaseModel, Field
from google import genai

pyautogui.FAILSAFE = False

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

DESKTOP_DIR = os.path.join(os.path.expanduser("~"), "Desktop")
CONFIG_FILE = os.path.join(DESKTOP_DIR, "studyai_config.json")
BOOKWORK_FILE = os.path.join(DESKTOP_DIR, "sparx_bookwork.json")

def load_json_file(path, default):
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default

def save_json_file(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

app_config = load_json_file(CONFIG_FILE, {"api_key": os.environ.get("GEMINI_API_KEY", "YOUR_API_KEY_HERE")})
MODELS = ["gemini-2.5-flash", "gemini-3.5-flash-lite"]

def get_client():
    return genai.Client(api_key=app_config.get("api_key", "YOUR_API_KEY_HERE"))

# --- CHROMA GLASS PALETTE ---
TRANS_KEY = "#010101"      # Windows transparent chroma key for true rounded corners
BG_SHELL = "#0b0c10"       # Deep space obsidian shell
BG_CARD = "#13151c"        # Inner elevated glass card
BG_PILL = "#1b1e28"        # Resting pill surface
BG_PILL_HOVER = "#262b38"  # Hover pill surface
BORDER_DIM = "#252936"     # Subtle glass edge
TEXT_MAIN = "#f8fafc"
TEXT_MUTED = "#94a3b8"
COL_CS = "#10b981"         # Emerald
COL_READER = "#0ea5e9"     # Cyan Sky
COL_MATHS = "#8b5cf6"      # Electric Violet
COL_INDIGO = "#6366f1"
COL_ROSE = "#f43f5e"
COL_AMBER = "#f59e0b"

class QuizSolution(BaseModel):
    screen_type: str = Field(description="Must be 'MCQ', 'LEARNING_MOMENT', or 'OTHER'.")
    step_by_step_work: str = Field(description="Step-by-step calculation verifying exact answer BEFORE choosing.")
    correct_option: str = Field(description="The number (1-4) and full text of the correct answer.")
    ymin: int = Field(ge=0, le=1000, description="Normalized Y (0-1000) of center of correct answer card.")
    xmin: int = Field(ge=0, le=1000, description="Normalized X (0-1000) of center of correct answer card.")
    explanation: str = Field(description="Short 2-sentence explanation.")

class StudyNoteSolution(BaseModel):
    needs_expand_click: bool = Field(description="True ONLY if target box is collapsed ('Click to answer inline'); False if open editor is visible.")
    ymin: int = Field(ge=150, le=960, description="Normalized Y (150-960) of center of text editor box or 'Click to answer inline'.")
    xmin: int = Field(ge=150, le=950, description="Normalized X (150-950) of center of text editor box or 'Click to answer inline'.")
    note_text: str = Field(description="Complete answer matching requested style and covering all marks/vocabulary.")

class PassageExtraction(BaseModel):
    has_stop_button: bool = Field(description="True if 'Stop reading here' or 'I have read up to here' button is visible.")
    button_ymin: int = Field(ge=0, le=1000, description="Normalized Y (0-1000) of center of 'I have read up to here' button.")
    button_xmin: int = Field(ge=0, le=1000, description="Normalized X (0-1000) of center of 'I have read up to here' button.")


class SparxAction(BaseModel):
    screen_state: str = Field(description="'CONFIRM_POPUP', 'QUESTION', 'SUMMARY_NEXT', 'RATING_SCREEN', 'READING_NEXT', or 'OTHER'.")
    evidence_from_passage: str = Field(description="Brief 1-sentence summary in your own words (no verbatim quotes) explaining why the option is right or 'Not in story'.")
    selected_option: str = Field(description="Exact text of the button to click.")
    ymin: int = Field(ge=0, le=1000, description="Normalized Y (0-1000) of center of target button.")
    xmin: int = Field(ge=0, le=1000, description="Normalized X (0-1000) of center of target button.")

class CoordPoint(BaseModel):
    ymin: int = Field(ge=0, le=1000, description="Normalized Y (0-1000) of center of target element.")
    xmin: int = Field(ge=0, le=1000, description="Normalized X (0-1000) of center of target element.")

class TextBoxEntry(BaseModel):
    ymin: int = Field(ge=0, le=1000, description="Normalized Y (0-1000) of center of this input box.")
    xmin: int = Field(ge=0, le=1000, description="Normalized X (0-1000) of center of this input box.")
    text_to_type: str = Field(description="Exact text to type into this specific box (use '/' for fractions, '^' for powers, and '{RIGHT}' to exit an exponent/denominator).")

class SparxMathsAction(BaseModel):
    screen_state: str = Field(
        description="'TASK_MENU', 'QUESTION_VIEW', 'MULTI_TEXT_INPUT', 'SLOT_PICKER', 'FLASHCARD_INTRO', 'CARD_SELECT', 'BOOKWORK_CHECK', 'GREEN_CONTINUE', 'RETRY_BANNER', 'NEEDS_SCROLL', 'UNSUPPORTED', or 'DONE'."
    )
    bookwork_code: str = Field(description="Active dark-blue Bookwork code pill at top (e.g. '1A', '2B') or requested in Bookwork check, or '' if none.")
    step_by_step_math: str = Field(description="Full step-by-step mathematical working verifying the exact answer.")
    answer_text: str = Field(description="Full readable final answer summary.")
    text_entries: list[TextBoxEntry] = Field(description="For MULTI_TEXT_INPUT: list of every input box and exact string to type into each.")
    click_points: list[CoordPoint] = Field(description="List of (ymin, xmin) coordinates to click in exact order.")
    submit_point: CoordPoint = Field(description="Coordinates of 'Submit answer' button if present, else ymin=0, xmin=0.")

MCQ_PROMPT = (
    "Look at this screenshot carefully. Identify screen_type: 'MCQ' if active multiple-choice with cards 1-4; "
    "'LEARNING_MOMENT' if header says 'Learning Moment'; else 'OTHER'. If 'MCQ', work out logic or binary/hex "
    "conversion step-by-step in step_by_step_work FIRST, then provide center coordinates (ymin, xmin 0-1000) "
    "of matching card. If 'LEARNING_MOMENT', provide coordinates of 'Continue' or 'Keep Going' button."
)

CASUAL_NOTE_PROMPT = (
    "Find the active study note or exam question in the main center panel (ignore left sidebar and top browser bar). "
    "If editor is open (showing B I U toolbar), target middle of text box below toolbar (needs_expand_click=False). "
    "If collapsed, target 'Click to answer inline' (needs_expand_click=True). Write a smart, accurate 3-to-4 sentence answer "
    "nailing every mark and TARGET VOCABULARY word like a sharp student typing naturally. Use periods and apostrophes only, "
    "no bullets, standard ASCII only."
)

ULTRA_NOTE_PROMPT = (
    "Find the active study note or exam question in the main center panel (ignore left sidebar and top browser bar). "
    "If editor is open (showing B I U toolbar), target middle of text box below toolbar (needs_expand_click=False). "
    "If collapsed, target 'Click to answer inline' (needs_expand_click=True). Write a thorough, full-marks explanation in pure "
    "natural paragraph prose separated by blank lines (\\n\\n). No symbols, headers, brackets, or bullets—just 2 to 3 rich paragraphs "
    "covering every mark, step-by-step math, and TARGET VOCABULARY words. Standard ASCII only."
)

SPARX_EXTRACT_PROMPT = (
    "Look ONLY at the purple 'I have read up to here' button in this screenshot. "
    "Do NOT transcribe or quote any book text. Just set has_stop_button=True if that button is visible "
    "and provide its exact center coordinates (button_ymin, button_xmin 0-1000)."
)

state_lock = threading.Lock()
auto_running = False
loop_session_id = 0
busy_action = None
current_subject = "CS"
ultra_mode = False
solved_count = 0
total_tokens = 0
hud_visible = True
compact_mode = False
capture_excluded = False
memorized_captures = []
bookwork_memory = load_json_file(BOOKWORK_FILE, {})
pending_maths_answer = ""
pending_maths_code = ""
session_start_time = time.monotonic()


WIN_W, WIN_H = 468, 520
MINI_W, MINI_H = 468, 62

root = tk.Tk()
root.title("StudyAI Studio")
root.geometry(f"{WIN_W}x{WIN_H}+60+60")
root.overrideredirect(True)
root.attributes("-topmost", True)
root.configure(bg=TRANS_KEY)
try:
    root.wm_attributes("-transparentcolor", TRANS_KEY)
except Exception:
    root.configure(bg=BG_SHELL)

def ui_call(fn, *args, **kwargs):
    try:
        root.after(0, lambda: fn(*args, **kwargs))
    except Exception:
        pass

def verify_and_enable_capture_exclusion():
    global capture_excluded
    try:
        root.update_idletasks()
        user32 = ctypes.windll.user32
        raw_hwnd = root.winfo_id()
        top_hwnd = user32.GetAncestor(raw_hwnd, 2) or raw_hwnd
        if user32.SetWindowDisplayAffinity(top_hwnd, 0x00000011) != 0:
            aff = ctypes.c_uint(0)
            capture_excluded = (aff.value == 0x00000011) if user32.GetWindowDisplayAffinity(top_hwnd, ctypes.byref(aff)) != 0 else True
        else:
            capture_excluded = False
    except Exception:
        capture_excluded = False

canvas = tk.Canvas(root, width=WIN_W, height=WIN_H, bg=TRANS_KEY, highlightthickness=0, bd=0)
canvas.pack(fill="both", expand=True)

def round_rect_pts(x1, y1, x2, y2, r):
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1
    ]

def draw_round_box(x1, y1, x2, y2, r, fill, outline="", width=1, tags="ui"):
    return canvas.create_polygon(round_rect_pts(x1, y1, x2, y2, r), smooth=True, fill=fill, outline=outline, width=width, tags=tags)

def make_pill_button(x1, y1, x2, y2, text, fill, hover_fill, text_col, command, font=("Segoe UI", 9, "bold"), r=12):
    tag = f"btn_{id(command)}_{x1}_{y1}"
    bg_id = draw_round_box(x1, y1, x2, y2, r, fill=fill, outline=BORDER_DIM, width=1, tags=("ui", tag))
    txt_id = canvas.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=text, fill=text_col, font=font, tags=("ui", tag))
    canvas.tag_bind(tag, "<Enter>", lambda e: (canvas.itemconfig(bg_id, fill=hover_fill), canvas.config(cursor="hand2")))
    canvas.tag_bind(tag, "<Leave>", lambda e: (canvas.itemconfig(bg_id, fill=fill), canvas.config(cursor="")))
    canvas.tag_bind(tag, "<Button-1>", lambda e: command())

# --- WINDOW DRAG SUPPORT ---
_drag_data = {"x": 0, "y": 0}
def start_drag(event):
    if event.y <= 48:
        _drag_data["x"] = event.x
        _drag_data["y"] = event.y

def do_drag(event):
    if _drag_data["y"] <= 48:
        nx = root.winfo_x() + (event.x - _drag_data["x"])
        ny = root.winfo_y() + (event.y - _drag_data["y"])
        root.geometry(f"+{nx}+{ny}")

canvas.bind("<ButtonPress-1>", start_drag)
canvas.bind("<B1-Motion>", do_drag)

# --- EMBEDDED GLASS OUTPUT VIEWPORT & OPACITY SLIDER ---
text_box = scrolledtext.ScrolledText(
    root, wrap=tk.WORD, font=("Segoe UI", 10), padx=12, pady=10,
    bg=BG_CARD, fg=TEXT_MAIN, borderwidth=0, highlightthickness=0, insertbackground=COL_INDIGO
)
text_box.tag_config("answer", foreground=COL_CS, font=("Segoe UI", 11, "bold"))
text_box.tag_config("label", foreground="#38bdf8", font=("Segoe UI", 9, "bold"))
text_box.tag_config("error", foreground=COL_ROSE, font=("Segoe UI", 10, "bold"))
text_box.tag_config("subtle", foreground=TEXT_MUTED, font=("Segoe UI", 9))

opacity_scale = tk.Scale(
    root, from_=65, to=100, orient="horizontal", showvalue=False, length=68,
    bg=BG_SHELL, fg=TEXT_MUTED, troughcolor=BG_PILL, highlightthickness=0, bd=0, sliderrelief="flat",
    command=lambda v: root.attributes("-alpha", int(v) / 100.0)
)
opacity_scale.set(100)

status_text_var = "Ready"
footer_text_var = "Idle"
pulse_phase = 0.0

def active_accent():
    return COL_CS if current_subject == "CS" else (COL_READER if current_subject == "READER" else COL_MATHS)

def render_hud():
    canvas.delete("ui")
    w = WIN_W
    h = MINI_H if compact_mode else WIN_H
    acc = active_accent()

    # Outer glowing glass shell
    draw_round_box(2, 2, w - 2, h - 2, 22, fill=BG_SHELL, outline=acc, width=2)

    # Top Header Bar (Draggable)
    canvas.create_oval(18, 22, 28, 32, fill=acc, outline="", tags="ui")
    canvas.create_text(36, 27, text="StudyAI", anchor="w", fill=TEXT_MAIN, font=("Segoe UI", 12, "bold"), tags="ui")

    # Live Telemetry Pills (Clock • Solved • Tokens)
    mins, secs = divmod(int(time.monotonic() - session_start_time), 60)
    tok_k = f"{total_tokens / 1000:.1f}k" if total_tokens >= 1000 else str(total_tokens)
    draw_round_box(112, 14, 294, 40, 12, fill=BG_PILL, outline=BORDER_DIM)
    canvas.create_text(203, 27, text=f"{mins:02d}:{secs:02d}  •  {solved_count} Solved  •  {tok_k} tok", fill=TEXT_MUTED, font=("Consolas", 8, "bold"), tags="ui")

    # Status Pill
    draw_round_box(300, 14, 376, 40, 12, fill=BG_PILL, outline=acc, width=1)
    canvas.create_text(338, 27, text=status_text_var[:10], fill=acc, font=("Segoe UI", 8, "bold"), tags="ui")

    # Window Controls: Mini-Pill (—), Gear (⚙), Close (✕)
    make_pill_button(382, 14, 406, 40, "+" if compact_mode else "—", BG_PILL, BG_PILL_HOVER, TEXT_MAIN, toggle_compact_mode, r=10)
    make_pill_button(410, 14, 434, 40, "⚙", BG_PILL, BG_PILL_HOVER, TEXT_MUTED, prompt_api_key, r=10)
    make_pill_button(438, 14, 458, 40, "✕", BG_PILL, COL_ROSE, TEXT_MUTED, root.destroy, font=("Segoe UI", 8, "bold"), r=10)

    if compact_mode:
        text_box.place_forget()
        opacity_scale.place_forget()
        return

    # Animated Pulse Bar
    bar_w = int((w - 36) * (0.25 + 0.75 * abs(math.sin(pulse_phase)))) if busy_action or auto_running else (w - 36)
    canvas.create_line(18, 49, w - 18, 49, fill=BORDER_DIM, width=2, tags="ui")
    canvas.create_line(18, 49, 18 + bar_w, 49, fill=acc, width=2, tags="ui")

    # Subject Switcher Segmented Capsule
    draw_round_box(16, 58, w - 16, 94, 15, fill=BG_CARD, outline=BORDER_DIM)
    tabs = [("CS", "Computer Science", 20, 162), ("READER", "Sparx Reader", 166, 308), ("MATHS", "Sparx Maths", 312, w - 20)]
    for code, label, x1, x2 in tabs:
        is_sel = (current_subject == code)
        t_col = acc if is_sel else BG_CARD
        h_col = acc if is_sel else BG_PILL
        make_pill_button(x1, 62, x2, 90, label, t_col, h_col, "white" if is_sel else TEXT_MUTED, lambda c=code: switch_subject(c), font=("Segoe UI", 8, "bold"), r=11)

    # Dynamic Action Deck
    if current_subject == "CS":
        l_txt = "Stop Auto-Loop" if auto_running else "Start Auto-Loop"
        l_col = COL_ROSE if auto_running else COL_CS
        make_pill_button(16, 102, 168, 138, l_txt, l_col, l_col, "white", toggle_auto_loop, r=13)
        make_pill_button(174, 102, 304, 138, "Scan Once", BG_PILL, BG_PILL_HOVER, TEXT_MAIN, trigger_manual_scan, r=13)
        make_pill_button(310, 102, w - 16, 138, "Write Note", COL_INDIGO, "#4f46e5", "white", trigger_type_note, r=13)

        draw_round_box(16, 144, w - 16, 174, 12, fill=BG_CARD, outline=BORDER_DIM)
        make_pill_button(20, 147, 232, 171, "Casual Student Prose", BG_CARD if ultra_mode else BG_PILL, BG_PILL_HOVER, TEXT_MUTED if ultra_mode else TEXT_MAIN, lambda: set_note_mode(False), font=("Segoe UI", 8, "bold"), r=9)
        make_pill_button(236, 147, w - 20, 171, "Ultra Deep Paragraphs", COL_INDIGO if ultra_mode else BG_CARD, "#4f46e5" if ultra_mode else BG_PILL_HOVER, "white" if ultra_mode else TEXT_MUTED, lambda: set_note_mode(True), font=("Segoe UI", 8, "bold"), r=9)
        card_top = 182
    elif current_subject == "READER":
        make_pill_button(16, 102, 336, 142, "Auto-Read & Answer Chapter", COL_READER, "#0369a1", "white", trigger_sparx_reader, r=14)
        make_pill_button(342, 102, w - 16, 142, "Clear Mem", BG_PILL, BG_PILL_HOVER, TEXT_MUTED, clear_reader_memory, font=("Segoe UI", 8, "bold"), r=14)
        card_top = 152
    else:
        make_pill_button(16, 102, 326, 142, "Start Sparx Maths Solver", COL_MATHS, "#6d28d9", "white", trigger_sparx_maths, r=14)
        make_pill_button(332, 102, w - 16, 142, f"Vault ({len(bookwork_memory)})", BG_PILL, BG_PILL_HOVER, TEXT_MAIN, open_bookwork_vault, font=("Segoe UI", 8, "bold"), r=14)
        card_top = 152

    # Inner Glass Output Card
    draw_round_box(16, card_top, w - 16, h - 38, 16, fill=BG_CARD, outline=BORDER_DIM)
    text_box.place(x=24, y=card_top + 8, width=w - 48, height=(h - 38) - (card_top + 16))

    # Footer Telemetry & Opacity Slider
    canvas.create_text(20, h - 19, text=footer_text_var, anchor="w", fill=TEXT_MUTED, font=("Segoe UI", 8), tags="ui")
    canvas.create_text(w - 92, h - 19, text="Glass", anchor="e", fill=TEXT_MUTED, font=("Segoe UI", 7), tags="ui")
    opacity_scale.place(x=w - 86, y=h - 29)


def _set_badge(t, c=None):
    global status_text_var
    status_text_var = t
    render_hud()

def _set_footer(t):
    global footer_text_var
    footer_text_var = t
    render_hud()

def _increment_solved():
    global solved_count
    solved_count += 1
    render_hud()

def _add_tokens(n):
    global total_tokens
    if n:
        total_tokens += int(n)
        render_hud()

def _update_card(title_text="", body_sections=None, is_error=False, bring_to_front=True):
    text_box.config(state=tk.NORMAL)
    text_box.delete(1.0, tk.END)
    if is_error:
        text_box.insert(tk.END, title_text + "\n", "error")
    elif title_text:
        text_box.insert(tk.END, title_text + "\n\n", "answer")
    if body_sections:
        for h, c in body_sections:
            if h:
                text_box.insert(tk.END, h + "\n", "label")
            text_box.insert(tk.END, c + "\n\n", "subtle" if not h else "")
    text_box.config(state=tk.DISABLED)
    if bring_to_front and hud_visible and not compact_mode:
        root.deiconify()
        root.lift()

def tick_hud_animation():
    global pulse_phase
    if busy_action or auto_running:
        pulse_phase += 0.35
    render_hud()
    root.after(250 if (busy_action or auto_running) else 1000, tick_hud_animation)

def switch_subject(subj):
    global current_subject
    current_subject = subj
    _set_footer(f"Active workspace: {subj}")

def toggle_compact_mode():
    global compact_mode
    compact_mode = not compact_mode
    root.geometry(f"{WIN_W}x{MINI_H if compact_mode else WIN_H}")
    render_hud()

def prompt_api_key():
    new_key = simpledialog.askstring("API Key Settings", "Paste your Gemini API Key:", parent=root)
    if new_key and new_key.strip():
        app_config["api_key"] = new_key.strip()
        save_json_file(CONFIG_FILE, app_config)
        _set_footer("API key saved to studyai_config.json")

def clear_reader_memory():
    global memorized_captures
    memorized_captures = []
    _update_card("Chapter Memory Cleared", [("", "Ready for a new reading section at 100% zoom.")])

def open_bookwork_vault():
    formatted = "\n".join(f"• Code {k}:  {v}" for k, v in sorted(bookwork_memory.items())) or "No Bookwork codes logged yet."
    _update_card(f"Bookwork Vault ({len(bookwork_memory)} Codes)", [("SAVED CODES & ANSWERS", formatted)])

def set_note_mode(enable_ultra):
    global ultra_mode
    ultra_mode = enable_ultra
    _set_footer("Mode: Ultra Deep Paragraphs" if ultra_mode else "Mode: Casual Student Prose")

def grab_clean_screen():
    if capture_excluded:
        return ImageGrab.grab()
    done = threading.Event()
    def _hide():
        if hud_visible:
            root.withdraw()
        done.set()
    ui_call(_hide)
    done.wait(timeout=0.5)
    time.sleep(0.14)
    img = ImageGrab.grab()
    def _restore():
        if hud_visible:
            root.deiconify()
            root.lift()
    ui_call(_restore)
    return img

def norm_to_pixels(xmin, ymin, w, h):
    cx = max(2, min(w - 3, int((max(0, min(1000, xmin)) / 1000.0) * w)))
    cy = max(2, min(h - 3, int((max(0, min(1000, ymin)) / 1000.0) * h)))
    return cx, cy

def call_gemini_with_fallback(contents, schema, temp):
    last_error = None
    c = get_client()
    for _ in range(3):
        for model_name in MODELS:
            try:
                resp = c.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config={"response_mime_type": "application/json", "response_schema": schema, "temperature": temp},
                )
                if not resp or not resp.text:
                    raise RuntimeError(f"Empty response from {model_name}")
                usage = getattr(resp, "usage_metadata", None)
                if usage and getattr(usage, "total_token_count", None):
                    ui_call(_add_tokens, usage.total_token_count)
                return resp.text, model_name
            except Exception as e:
                last_error = e
                if any(k in str(e).lower() for k in ("503", "unavailable", "high demand", "404", "empty response")):
                    time.sleep(1.2)
                    continue
                raise e
        time.sleep(1.5)
    raise last_error

def get_right_zone_fp(img):
    w, h = img.size
    return img.crop((int(w * 0.50), int(h * 0.15), int(w * 0.96), int(h * 0.92))).resize((160, 160)).convert("L")

def get_question_card_fp(img):
    w, h = img.size
    return img.crop((int(w * 0.22), int(h * 0.20), int(w * 0.50), int(h * 0.88))).resize((120, 120)).convert("L")

def get_center_fp(img):
    w, h = img.size
    return img.crop((int(w * 0.25), int(h * 0.15), int(w * 0.75), int(h * 0.92))).resize((140, 140)).convert("L")

def image_diff(t1, t2):
    return ImageStat.Stat(ImageChops.difference(t1, t2)).mean[0]

def is_session_valid(session):
    return auto_running and loop_session_id == session

def sees_purple_stop_button(img):
    w, h = img.size
    center = img.crop((int(w * 0.30), int(h * 0.25), int(w * 0.70), int(h * 0.92))).resize((160, 160)).convert("RGB")
    purple_pixels = sum(1 for r, g, b in center.getdata() if r > 90 and g < 85 and b > 140)
    return purple_pixels > 180

def run_sparx_worker():
    global busy_action, memorized_captures
    ui_call(_set_badge, "Reading")
    ui_call(_set_footer, "Scrolling & capturing Sparx passage...")
    try:
        first_img = grab_clean_screen()
        w, h = first_img.size
        captures = [first_img.resize((1024, int(1024 * h / w)))]
        prev_fp = get_center_fp(first_img)

        pyautogui.moveTo(int(w * 0.50), int(h * 0.50))
        for step in range(12):
            if step >= 1 and sees_purple_stop_button(captures[-1]):
                break
            ui_call(_set_footer, f"Reading passage chunk {step + 2}...")
            pyautogui.scroll(-420)
            time.sleep(0.35)
            curr_img = grab_clean_screen()
            curr_fp = get_center_fp(curr_img)
            if image_diff(prev_fp, curr_fp) < 0.75:
                break
            captures.append(curr_img.resize((1024, int(1024 * h / w))))
            prev_fp = curr_fp
            if sees_purple_stop_button(curr_img):
                break

        memorized_captures = captures
        ui_call(_set_footer, "Locating 'I have read up to here' button...")
        raw_pass, used_model = call_gemini_with_fallback([captures[-1], SPARX_EXTRACT_PROMPT], PassageExtraction, 0.1)
        extracted = PassageExtraction.model_validate_json(raw_pass)
        ui_call(_update_card, f"Captured {len(captures)} Pages", [("READY", "Full passage images locked in memory.")], False, True)

        if extracted.has_stop_button:
            ui_call(_set_footer, "Clicking 'I have read up to here'...")
            pyautogui.click(*norm_to_pixels(extracted.button_xmin, extracted.button_ymin, w, h))
            time.sleep(1.1)

        ui_call(_set_badge, "Answering")
        for q_turn in range(16):
            screen = grab_clean_screen()
            sw, sh = screen.size
            old_fp = get_center_fp(screen)
            sparx_prompt = (
                f"The first {len(memorized_captures)} images are the exact pages of the story the student just read. "
                "The FINAL image is the current Sparx Reader screen.\n"
                "1) If final image shows 'Did you read carefully?' with 'Yes, take me to the questions', set screen_state='CONFIRM_POPUP' and give that button's coordinates.\n"
                "2) If it shows a multiple-choice question card (with options including 'Not in story'), set screen_state='QUESTION', verify the exact answer against the earlier story pages, and give that option button's coordinates.\n"
                "3) If it shows 'Well done!' (+SRP) or 'Task progress' (%) with a purple 'Next >' button, set screen_state='SUMMARY_NEXT' and give 'Next >' coordinates.\n"
                "4) If it shows 'How much do you like this book?' / 'How easy or difficult is this book?', set screen_state='RATING_SCREEN' and give 'About right' smiley coordinates.\n"
                "5) If the book reading page ('Start reading here') has returned, set screen_state='READING_NEXT'."
            )
            raw_act, used_model = call_gemini_with_fallback(memorized_captures + [screen, sparx_prompt], SparxAction, 0.1)
            act = SparxAction.model_validate_json(raw_act)

            if act.screen_state == "READING_NEXT" or act.screen_state == "OTHER":
                ui_call(_set_badge, "Ready")
                ui_call(_set_footer, "Next Sparx chapter ready!")
                ui_call(_update_card, "Chapter Complete", [("", "You are on the next reading section. Click Auto-Read whenever ready.")], False, True)
                break

            if act.screen_state == "RATING_SCREEN":
                ui_call(_set_footer, "Submitting book feedback...")
                pyautogui.click(*norm_to_pixels(535, 392, sw, sh))
                time.sleep(0.2)
                pyautogui.click(*norm_to_pixels(act.xmin, act.ymin, sw, sh))
                time.sleep(0.25)
                pyautogui.click(*norm_to_pixels(500, 667, sw, sh))
                time.sleep(1.0)
                continue

            pyautogui.click(*norm_to_pixels(act.xmin, act.ymin, sw, sh))
            pyautogui.moveTo(int(sw * 0.20), int(sh * 0.20))

            if act.screen_state == "QUESTION":
                ui_call(_increment_solved)
                ui_call(_set_footer, f"Answered via {used_model}")
                ui_call(_update_card, act.selected_option, [("STORY PROOF", act.evidence_from_passage)], False, True)
            elif act.screen_state == "SUMMARY_NEXT":
                ui_call(_set_footer, "Advancing past progress screen...")
            else:
                ui_call(_set_footer, "Opening questions...")

            for _ in range(14):
                time.sleep(0.3)
                if image_diff(old_fp, get_center_fp(grab_clean_screen())) > 0.6:
                    time.sleep(0.35)
                    break
    except Exception as e:
        ui_call(_set_badge, "Error")
        ui_call(_update_card, f"Error: {e}", None, True, True)
    finally:
        with state_lock:
            if busy_action == "sparx":
                busy_action = None

def release_all_modifiers():
    """Forces Windows OS to release Ctrl, Alt, and Shift via Win32 keybd_event so typing never zooms or switches tabs."""
    user32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    for vk in (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5):
        try:
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        except Exception:
            pass

def safe_maths_click(xmin, ymin, w, h):
    if xmin <= 5 and ymin <= 5:
        return
    clamped_y = max(95, min(975, ymin))
    clamped_x = max(30, min(970, xmin))
    release_all_modifiers()
    pyautogui.click(*norm_to_pixels(clamped_x, clamped_y, w, h))

def wait_for_stable_page(old_fp, max_wait=4.5):
    start = time.monotonic()
    saw_change = False
    prev_fp = old_fp
    while (time.monotonic() - start) < max_wait:
        time.sleep(0.28)
        curr_fp = get_center_fp(grab_clean_screen())
        if not saw_change and image_diff(old_fp, curr_fp) > 0.55:
            saw_change = True
            prev_fp = curr_fp
            continue
        if saw_change and image_diff(prev_fp, curr_fp) < 0.15:
            time.sleep(0.2)
            return
        prev_fp = curr_fp

def type_math_expression(expr):
    release_all_modifiers()
    tokens = re.split(r"(\{RIGHT\}|\^|/)", expr)
    for tok in tokens:
        if not tok:
            continue
        if tok == "{RIGHT}":
            pyautogui.press("right")
            time.sleep(0.05)
        elif tok in ("^", "/"):
            pyautogui.write(tok, interval=0.02)
            time.sleep(0.08)
        else:
            pyautogui.write(tok, interval=0.018)
    release_all_modifiers()

def run_sparx_maths_worker():
    global busy_action, bookwork_memory, pending_maths_answer, pending_maths_code
    ui_call(_set_badge, "Maths")
    ui_call(_set_footer, "Scanning Sparx Maths...")
    try:
        for step in range(60):
            screen = grab_clean_screen()
            sw, sh = screen.size
            old_fp = get_center_fp(screen)
            bw_str = json.dumps(bookwork_memory) if bookwork_memory else "{}"
            maths_prompt = (
                f"Saved Bookwork Code Memory: {bw_str}\n"
                f"Pre-solved answer from previous screen: '{pending_maths_answer}' (Code: '{pending_maths_code}')\n\n"
                "Classify this Sparx Maths / Flashcards screenshot accurately:\n"
                "1) 'TASK_MENU': Homework list (Task 1..6, Flashcards). Put ONLY the first incomplete 'Start >' or 'Continue >' button in click_points (IGNORE 'Times Tables').\n"
                "2) 'QUESTION_VIEW': Maths problem screen with a blue 'Answer' button in the bottom-right AND NO input box/option cards visible yet. Solve EVERY part/box step-by-step in step_by_step_math, put ALL final answers in order in answer_text (e.g. '6, 14, 22' for 3 boxes), read dark-blue top Bookwork code pill (e.g. '3H'), and put the blue 'Answer' button in click_points.\n"
                "3) 'MULTI_TEXT_INPUT': Answer screen with 1 or more typed input boxes ('Enter number', etc.). IMPORTANT: Look at the top of the card—if the question text is hidden/blank AND Pre-solved answer is empty, put the bottom-left '< Back' button in click_points and set submit_point=(0,0) so we can read the question first! Otherwise, populate text_entries with EVERY input box's center (ymin, xmin) and exact text_to_type (use '/' for fraction bar, '^' for exponent, '{RIGHT}' to exit exponent/denominator). Put 'Submit answer' in submit_point.\n"
                "4) 'SLOT_PICKER': Empty dashed-border boxes [  ] [  ]. If tile tray is NOT open yet, put ONLY the first dashed box in click_points and submit_point=(0,0). If tile tray IS open, put coordinates in alternating order [Box 1, Tile 1, Box 2, Tile 2, ...] in click_points and 'Submit answer' in submit_point.\n"
                "5) 'FLASHCARD_INTRO': 'Let's go >' button in click_points.\n"
                "6) 'CARD_SELECT': Multiple-choice or 'Select all correct answers' cards. Put ALL right option cards in click_points and 'Submit answer' in submit_point. If options are cut off at the bottom, return screen_state='NEEDS_SCROLL'.\n"
                "7) 'BOOKWORK_CHECK': Look up the requested Bookwork code in Saved Bookwork Code Memory and put the matching card in click_points.\n"
                "8) 'GREEN_CONTINUE': Green 'Correct!' bar with 'Continue', or 'Summary' screen with 'Continue'/'Back to tasks' -> put that button in click_points.\n"
                "9) 'RETRY_BANNER': Red/orange 'Try again' or 'Incorrect' prompt -> put 'Try again' (or '< Back') in click_points.\n"
                "10) 'UNSUPPORTED': Interactive protractor/compass/draggable graph points. 'DONE': All Tasks 1..6 and Flashcards are 100%."
            )
            raw_m, used_model = call_gemini_with_fallback([screen, maths_prompt], SparxMathsAction, 0.1)
            m = SparxMathsAction.model_validate_json(raw_m)


            if m.screen_state == "DONE":
                ui_call(_set_badge, "Ready")
                ui_call(_set_footer, "All Sparx Maths tasks & flashcards complete!")
                ui_call(_update_card, "Homework Complete", [("BOOKWORK LOG", json.dumps(bookwork_memory, indent=2))], False, True)
                break

            if m.screen_state == "UNSUPPORTED":
                ui_call(_set_badge, "Manual")
                ui_call(_set_footer, "Interactive tool — complete manually then click Start")
                ui_call(_update_card, "Interactive Step", [("ANSWER & WORKING", f"{m.answer_text}\n\n{m.step_by_step_math}")], False, True)
                break

            if m.screen_state == "NEEDS_SCROLL":
                ui_call(_set_footer, "Scrolling options...")
                pyautogui.moveTo(int(sw * 0.50), int(sh * 0.50))
                pyautogui.scroll(-380)
                time.sleep(0.45)
                continue

            if m.screen_state == "QUESTION_VIEW":
                pending_maths_answer = m.answer_text.strip()
                pending_maths_code = m.bookwork_code.strip().upper()
                if pending_maths_code and pending_maths_answer:
                    bookwork_memory[pending_maths_code] = pending_maths_answer
                    save_json_file(BOOKWORK_FILE, bookwork_memory)
                ui_call(_update_card, f"[{pending_maths_code}]  {pending_maths_answer}", [("WORKING", m.step_by_step_math)], False, True)
                ui_call(_set_footer, "Opening answer screen...")
                if m.click_points:
                    safe_maths_click(m.click_points[0].xmin, m.click_points[0].ymin, sw, sh)
                    wait_for_stable_page(old_fp)
                continue

            if m.screen_state == "MULTI_TEXT_INPUT":
                if not m.text_entries and m.click_points and m.submit_point.ymin == 0:
                    ui_call(_set_footer, "Going back to read question...")
                    safe_maths_click(m.click_points[0].xmin, m.click_points[0].ymin, sw, sh)
                    wait_for_stable_page(old_fp)
                    continue

                ans_fallback = pending_maths_answer or m.answer_text.strip()
                code_label = pending_maths_code or m.bookwork_code.strip().upper()
                if code_label and ans_fallback:
                    bookwork_memory[code_label] = ans_fallback
                    save_json_file(BOOKWORK_FILE, bookwork_memory)
                entries = m.text_entries or ([TextBoxEntry(ymin=m.click_points[0].ymin, xmin=m.click_points[0].xmin, text_to_type=ans_fallback)] if m.click_points else [])
                for entry in entries:
                    safe_maths_click(entry.xmin, entry.ymin, sw, sh)
                    time.sleep(0.18)
                    release_all_modifiers()
                    for _ in range(12):
                        pyautogui.press("backspace")
                    type_math_expression(entry.text_to_type)
                    time.sleep(0.15)
                if m.submit_point.ymin > 0:
                    safe_maths_click(m.submit_point.xmin, m.submit_point.ymin, sw, sh)
                else:
                    pyautogui.press("enter")
                ui_call(_increment_solved)
                ui_call(_set_footer, f"Submitted [{code_label}] = {ans_fallback}")
                pending_maths_answer = ""
            elif m.screen_state == "SLOT_PICKER":
                ui_call(_set_footer, f"Filling slots [{pending_maths_code}]...")
                for pt in m.click_points:
                    safe_maths_click(pt.xmin, pt.ymin, sw, sh)
                    time.sleep(0.26)
                if m.submit_point.ymin > 0:
                    time.sleep(0.2)
                    safe_maths_click(m.submit_point.xmin, m.submit_point.ymin, sw, sh)
                    ui_call(_increment_solved)
                    pending_maths_answer = ""
                else:
                    time.sleep(0.45)
                    continue
            else:
                if m.bookwork_code and m.answer_text and m.screen_state == "CARD_SELECT":
                    bw_c = m.bookwork_code.strip().upper()
                    bookwork_memory[bw_c] = m.answer_text.strip()
                    save_json_file(BOOKWORK_FILE, bookwork_memory)
                for pt in m.click_points:
                    safe_maths_click(pt.xmin, pt.ymin, sw, sh)
                    time.sleep(0.18)
                if m.submit_point.ymin > 0:
                    time.sleep(0.18)
                    safe_maths_click(m.submit_point.xmin, m.submit_point.ymin, sw, sh)
                if m.screen_state in ("CARD_SELECT", "BOOKWORK_CHECK"):
                    ui_call(_increment_solved)
                ui_call(_update_card, m.answer_text or m.screen_state, [("WORKING", m.step_by_step_math)] if m.step_by_step_math else [], False, True)
                ui_call(_set_footer, f"Step: {m.screen_state} ({used_model})")

            pyautogui.moveTo(int(sw * 0.15), int(sh * 0.25))
            wait_for_stable_page(old_fp)
    except Exception as e:
        ui_call(_set_badge, "Error")
        ui_call(_update_card, f"Error: {e}", None, True, True)
    finally:
        release_all_modifiers()
        with state_lock:
            if busy_action == "maths":
                busy_action = None



def trigger_sparx_reader():
    global auto_running, loop_session_id, busy_action
    with state_lock:
        if busy_action is not None:
            ui_call(_set_footer, f"Busy ({busy_action})")
            return
        if auto_running:
            auto_running = False
            loop_session_id += 1
            ui_call(render_hud)
        busy_action = "sparx"
    threading.Thread(target=run_sparx_worker, daemon=True).start()

def trigger_sparx_maths():
    global auto_running, loop_session_id, busy_action
    with state_lock:
        if busy_action is not None:
            ui_call(_set_footer, f"Busy ({busy_action})")
            return
        if auto_running:
            auto_running = False
            loop_session_id += 1
            ui_call(render_hud)
        busy_action = "maths"
    threading.Thread(target=run_sparx_maths_worker, daemon=True).start()

def hold_until_buttons_ready(locked_fp, session):
    start_wait = time.monotonic()
    saw_unlock = False
    still_count = 0
    prev_fp = locked_fp
    while is_session_valid(session) and (time.monotonic() - start_wait) < 25.0:
        ui_call(_set_footer, f"Answer ready — holding for timer ({int(time.monotonic() - start_wait)}s)...")
        time.sleep(0.35)
        if not is_session_valid(session):
            return False
        curr_fp = get_right_zone_fp(grab_clean_screen())
        if not saw_unlock and image_diff(locked_fp, curr_fp) > 1.2:
            saw_unlock = True
            still_count = 0
        elif saw_unlock and image_diff(prev_fp, curr_fp) < 0.06:
            still_count += 1
            if still_count >= 3:
                time.sleep(0.85)
                return is_session_valid(session)
        else:
            still_count = 0
        prev_fp = curr_fp
    return False

def wait_for_next_question(old_q_fp, session):
    start_wait = time.monotonic()
    while is_session_valid(session) and (time.monotonic() - start_wait) < 20.0:
        ui_call(_set_footer, f"Waiting for next question ({int(time.monotonic() - start_wait)}s)...")
        time.sleep(0.4)
        if not is_session_valid(session):
            return None
        if image_diff(old_q_fp, get_question_card_fp(grab_clean_screen())) > 1.2:
            time.sleep(0.35)
            return grab_clean_screen() if is_session_valid(session) else None
    return None

def type_multiline_text(text, char_interval=0.004):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line:
            pyautogui.write(line, interval=char_interval)
        if i < len(lines) - 1:
            pyautogui.press("enter")
            time.sleep(0.03)

def solve_and_click_step(screenshot, session=None, wait_for_timer=False):
    global auto_running
    if session is not None and not is_session_valid(session):
        return False, None
    w, h = screenshot.size
    locked_fp = get_right_zone_fp(screenshot)
    ui_call(_set_badge, "Pre-Solving" if wait_for_timer else "Analyzing")
    ui_call(_set_footer, "Pre-solving while timer runs..." if wait_for_timer else "Verifying answer logic...")
    raw_json, used_model = call_gemini_with_fallback([screenshot, MCQ_PROMPT], QuizSolution, 0.1)
    if session is not None and not is_session_valid(session):
        return False, None
    result = QuizSolution.model_validate_json(raw_json)

    if result.screen_type == "LEARNING_MOMENT":
        ui_call(_set_footer, "Continuing past Learning Moment...")
        pyautogui.moveTo(int(w * 0.70), int(h * 0.50))
        pyautogui.scroll(-500)
        time.sleep(0.5)
        if session is not None and not is_session_valid(session):
            return False, None
        img2 = grab_clean_screen()
        w2, h2 = img2.size
        raw2, _ = call_gemini_with_fallback([img2, MCQ_PROMPT], QuizSolution, 0.1)
        if session is not None and not is_session_valid(session):
            return False, None
        res2 = QuizSolution.model_validate_json(raw2)
        pyautogui.click(*norm_to_pixels(res2.xmin, res2.ymin, w2, h2))
        time.sleep(1.0)
        return True, None

    if result.screen_type != "MCQ":
        with state_lock:
            if session is None or is_session_valid(session):
                auto_running = False
                ui_call(_set_badge, "Paused")
                ui_call(_set_footer, "No active question detected")
                ui_call(_update_card, "Loop Paused", [("", "No multiple-choice question detected.")], False, True)
        return False, None

    sections = [("LOGIC & WORK", result.step_by_step_work), ("EXPLANATION", result.explanation)]
    ui_call(_update_card, f"Target: {result.correct_option}", sections, False, True)
    if wait_for_timer and session is not None:
        if not hold_until_buttons_ready(locked_fp, session):
            with state_lock:
                if is_session_valid(session):
                    auto_running = False
                    ui_call(_set_badge, "Paused")
                    ui_call(_set_footer, "Timer timed out — paused safely")
            return False, None
        if not is_session_valid(session):
            return False, None

    post_img = grab_clean_screen()
    wn, hn = post_img.size
    old_q_fp = get_question_card_fp(post_img)
    pyautogui.click(*norm_to_pixels(result.xmin, result.ymin, wn, hn))
    pyautogui.moveTo(int(wn * 0.50), int(hn * 0.25))
    ui_call(_increment_solved)
    ui_call(_set_footer, f"Solved via {used_model}")
    ui_call(_update_card, result.correct_option, sections, False, True)
    return True, old_q_fp

def run_auto_loop(session):
    global busy_action, auto_running
    try:
        current_screen = grab_clean_screen()
        while is_session_valid(session):
            with state_lock:
                if not is_session_valid(session) or busy_action is not None:
                    break
                busy_action = "loop_step"
            try:
                keep_going, old_q_fp = solve_and_click_step(current_screen, session=session, wait_for_timer=True)
            finally:
                with state_lock:
                    if busy_action == "loop_step":
                        busy_action = None
            if not keep_going or not is_session_valid(session):
                break
            ui_call(_set_badge, "Active")
            time.sleep(1.0)
            if not is_session_valid(session):
                break
            if old_q_fp is not None:
                next_img = wait_for_next_question(old_q_fp, session)
                if next_img is None:
                    with state_lock:
                        if is_session_valid(session):
                            auto_running = False
                            ui_call(_set_badge, "Paused")
                            ui_call(_set_footer, "No new question — loop paused")
                    break
                current_screen = next_img
            else:
                current_screen = grab_clean_screen()
    except Exception as e:
        with state_lock:
            if is_session_valid(session):
                auto_running = False
                ui_call(_set_badge, "Error")
                ui_call(_update_card, f"Error: {e}", None, True, True)


def toggle_auto_loop():
    global auto_running, loop_session_id
    with state_lock:
        if not auto_running and busy_action in ("manual", "note", "sparx", "maths"):
            ui_call(_set_footer, f"Wait — {busy_action} in progress")
            return
        auto_running = not auto_running
        loop_session_id += 1
        session = loop_session_id
    if auto_running:
        ui_call(_set_badge, "Active")
        ui_call(_set_footer, "Pre-solving & monitoring...")
        threading.Thread(target=run_auto_loop, args=(session,), daemon=True).start()
    else:
        ui_call(_set_badge, "Paused")
        ui_call(_set_footer, "Loop stopped")

def trigger_manual_scan():
    global auto_running, loop_session_id, busy_action
    with state_lock:
        if busy_action is not None:
            ui_call(_set_footer, f"Busy ({busy_action})")
            return
        if auto_running:
            auto_running = False
            loop_session_id += 1
        busy_action = "manual"
    def run_once():
        global busy_action
        try:
            ok, _ = solve_and_click_step(grab_clean_screen(), session=None, wait_for_timer=False)
            if ok:
                ui_call(_set_badge, "Ready")
        except Exception as e:
            ui_call(_set_badge, "Error")
            ui_call(_update_card, f"Error: {e}", None, True, True)
        finally:
            with state_lock:
                if busy_action == "manual":
                    busy_action = None
    threading.Thread(target=run_once, daemon=True).start()

def write_study_note_worker():
    global busy_action
    screenshot = grab_clean_screen()
    w, h = screenshot.size
    mode_name = "Ultra Deep" if ultra_mode else "Casual"
    active_prompt = ULTRA_NOTE_PROMPT if ultra_mode else CASUAL_NOTE_PROMPT
    ui_call(_set_badge, "Writing")
    ui_call(_set_footer, f"Drafting {mode_name} note...")
    try:
        raw_json, used_model = call_gemini_with_fallback([screenshot, active_prompt], StudyNoteSolution, 0.3)
        result = StudyNoteSolution.model_validate_json(raw_json)
        clean_text = result.note_text.encode("ascii", "ignore").decode("ascii")
        if not ultra_mode:
            clean_text = clean_text.replace(",", "").replace(";", "").replace(":", "").replace("-", "")
        safe_y = max(160, min(950, result.ymin))
        safe_x = max(160, min(940, result.xmin))
        pyautogui.click(*norm_to_pixels(safe_x, safe_y, w, h))
        time.sleep(0.35)
        if result.needs_expand_click:
            time.sleep(0.45)
            img2 = grab_clean_screen()
            w2, h2 = img2.size
            raw2, _ = call_gemini_with_fallback([img2, active_prompt], StudyNoteSolution, 0.3)
            res2 = StudyNoteSolution.model_validate_json(raw2)
            pyautogui.click(*norm_to_pixels(max(160, res2.xmin), max(160, res2.ymin), w2, h2))
            time.sleep(0.3)
        ui_call(_set_footer, "Typing into editor...")
        type_multiline_text(clean_text, char_interval=0.004)
        ui_call(_set_badge, "Ready")
        ui_call(_set_footer, f"Finished {mode_name} note ({used_model})")
        ui_call(_update_card, f"{mode_name} Note Complete", [("SUBMITTED TEXT", clean_text)], False, True)
    except Exception as e:
        ui_call(_set_badge, "Error")
        ui_call(_update_card, f"Error: {e}", None, True, True)
    finally:
        with state_lock:
            if busy_action == "note":
                busy_action = None

def trigger_type_note():
    global auto_running, loop_session_id, busy_action
    with state_lock:
        if busy_action is not None:
            ui_call(_set_footer, f"Busy ({busy_action})")
            return
        if auto_running:
            auto_running = False
            loop_session_id += 1
        busy_action = "note"
    threading.Thread(target=write_study_note_worker, daemon=True).start()

switch_subject("CS")
_update_card("StudyAI Chroma Glass Ready", [("", "Drag the top bar anywhere, slide Glass opacity at the bottom, click — to collapse into a floating pill, or switch subjects above.")])
root.after(100, verify_and_enable_capture_exclusion)
root.after(250, tick_hud_animation)
root.mainloop()

