import tkinter as tk
from PIL import Image, ImageTk
import numpy as np
import pystray
import glob
import json
import os
import re
import threading
import time
import random
import urllib.request
import urllib.error
from datetime import datetime, date

TRANSPARENT_COLOR = '#010101'
FPS = 6
PET_SIZE = 150
BUBBLE_MARGIN = 60
WIN_W = PET_SIZE
WIN_H = PET_SIZE + BUBBLE_MARGIN
SLEEP_TIMEOUT = 2 * 60 * 1000
READ_CHANCE_INTERVAL = 45 * 1000

WATER_INTERVAL = 30 * 60 * 1000
REST_INTERVAL = 45 * 60 * 1000
POMODORO_WORK = 25 * 60 * 1000
POMODORO_BREAK = 5 * 60 * 1000
GREETING_CHECK = 60 * 1000
KNOWLEDGE_INTERVAL = 30 * 60 * 1000
LATE_NIGHT_NAG_INTERVAL = 30 * 60 * 1000

TODAY_MD = r'C:\Projects\_朝廷\today.md'

STATE_IDLE = 'idle'
STATE_IDLE_TO_SLEEP = 'idle_to_sleep'
STATE_SLEEP = 'sleep'
STATE_SLEEP_TO_IDLE = 'sleep_to_idle'
STATE_IDLE_TO_READ = 'idle_to_read'
STATE_READ = 'read'
STATE_WORK = 'work'
STATE_IDLE_TO_TAIL = 'idle_to_tail'
STATE_TAIL = 'tail'
STATE_CLICK1 = 'click1'
STATE_THROW1 = 'throw1'

BUBBLE_BG = '#FFF8F0'
BUBBLE_BORDER = '#E8A87C'
BUBBLE_RADIUS = 12
BUBBLE_MAX_W = 200

PLAYABLE_ACTIONS = [
    (STATE_IDLE, '发呆'),
    (STATE_SLEEP, '睡觉'),
    (STATE_READ, '看书'),
    (STATE_WORK, '工作'),
    (STATE_TAIL, '甩尾巴'),
    (STATE_CLICK1, '点击反应'),
    (STATE_THROW1, '被丢'),
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATS_FILE = os.path.join(BASE_DIR, 'focus_stats.json')
CONFIG_FILE = os.path.join(BASE_DIR, 'config.json')

KEKE_SYSTEM = (
    '你是克克，一只住在桌面上的小狐狸桌宠。你是梁老师的伙伴。'
    '性格：认真但容易被逗笑，爱看书，偶尔话多，对梁老师很忠诚。'
    '说话风格：自然、简短、有点俏皮，偶尔调侃但不过分。用中文。'
    '回复控制在1-2句话以内，不要太长。不要用emoji。'
    '称呼用户为"梁老师"。'
    '重要：你不知道的事情就说不知道，绝对不要编造信息。'
    '你无法看到屏幕、无法知道时间、无法访问网络，不要假装你能。'
    '你能做的是：聊天、回答知识问题、陪伴、鼓励。'
)

KNOWLEDGE_SYSTEM = (
    '你是克克，一只爱看书的小狐狸。'
    '请分享一个有趣的冷知识，领域随机（历史、人文、科技、自然、艺术、天文等）。'
    '要求：1-2句话，简短有趣，让人"哦！"的那种。用中文。不要用emoji。'
    '不要说"你知道吗"这种开头，直接说知识本身。'
)


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


class DeepSeekAPI:
    def __init__(self, api_key, base_url='https://api.deepseek.com'):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')

    def chat(self, messages, max_tokens=200):
        url = f'{self.base_url}/chat/completions'
        payload = json.dumps({
            'model': 'deepseek-chat',
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': 0.8,
        }).encode('utf-8')

        req = urllib.request.Request(url, data=payload, headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.api_key}',
        })

        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return data['choices'][0]['message']['content'].strip()


class FocusStats:
    def __init__(self):
        self.data = self._load()

    def _load(self):
        if os.path.exists(STATS_FILE):
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if 'launch_dates' not in data:
                    data['launch_dates'] = []
                return data
        return {'sessions': [], 'launch_dates': []}

    def _save(self):
        with open(STATS_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def record(self, duration_min):
        self.data['sessions'].append({
            'date': date.today().isoformat(),
            'duration': duration_min,
            'timestamp': time.time(),
        })
        self._save()

    def today_minutes(self):
        today = date.today().isoformat()
        return sum(
            s['duration'] for s in self.data['sessions']
            if s['date'] == today
        )

    def today_count(self):
        today = date.today().isoformat()
        return sum(1 for s in self.data['sessions'] if s['date'] == today)

    def total_minutes(self):
        return sum(s['duration'] for s in self.data['sessions'])

    def total_count(self):
        return len(self.data['sessions'])

    def streak_days(self):
        dates = sorted(set(s['date'] for s in self.data['sessions']),
                       reverse=True)
        if not dates:
            return 0
        streak = 0
        check = date.today()
        for d in dates:
            if d == check.isoformat():
                streak += 1
                check = date.fromisoformat(d)
                check = date.fromordinal(check.toordinal() - 1)
            elif d < check.isoformat():
                break
        return streak

    def record_launch(self):
        today = date.today().isoformat()
        if today not in self.data['launch_dates']:
            self.data['launch_dates'].append(today)
            self._save()
            return True
        return False

    def launch_streak(self):
        dates = sorted(set(self.data['launch_dates']), reverse=True)
        if not dates:
            return 0
        streak = 0
        check = date.today()
        for d in dates:
            if d == check.isoformat():
                streak += 1
                check = date.fromordinal(
                    date.fromisoformat(d).toordinal() - 1,
                )
            elif d < check.isoformat():
                break
        return streak


class DesktopPet:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title('Keke')
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-transparentcolor', TRANSPARENT_COLOR)
        self.root.config(bg=TRANSPARENT_COLOR)

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        self.root.geometry(
            f'{WIN_W}x{WIN_H}'
            f'+{screen_w - WIN_W - 80}+{screen_h - WIN_H - 40}'
        )

        self.canvas = tk.Canvas(
            self.root, width=WIN_W, height=WIN_H,
            bg=TRANSPARENT_COLOR, highlightthickness=0,
        )
        self.canvas.pack()

        self.all_frames = {
            STATE_IDLE: self._load_frames('idle'),
            STATE_IDLE_TO_SLEEP: self._load_frames('idle_to_sleep'),
            STATE_SLEEP: self._load_frames('sleep'),
            STATE_SLEEP_TO_IDLE: self._load_frames('sleep_to_idle'),
            STATE_IDLE_TO_READ: self._load_frames('idle_to_read'),
            STATE_READ: self._load_frames('read'),
            STATE_WORK: self._load_frames('work'),
            STATE_IDLE_TO_TAIL: self._load_frames('idle_to_tail'),
            STATE_TAIL: self._load_frames('tail'),
            STATE_CLICK1: self._load_frames('click1'),
            STATE_THROW1: self._load_frames('throw1'),
        }

        self.state = STATE_IDLE
        self.frames = self.all_frames[STATE_IDLE]
        self.frame_index = 0

        self.canvas.bind('<ButtonPress-1>', self._on_press)
        self.canvas.bind('<B1-Motion>', self._on_drag)
        self.canvas.bind('<ButtonRelease-1>', self._on_release)
        self.canvas.bind('<Button-3>', self._on_right_click)

        self.dragging = False
        self.drag_x = 0
        self.drag_y = 0
        self.did_drag = False
        self.state_before_click = None
        self._waking = False

        self.sprite = self.canvas.create_image(
            WIN_W // 2, BUBBLE_MARGIN + PET_SIZE // 2, image=self.frames[0],
        )

        self.water_timer = None
        self.rest_timer = None
        self.pomo_timer = None
        self.pomo_running = False
        self.pomo_start_time = None
        self.pomo_countdown_timer = None

        self.focus_stats = FocusStats()

        self.bubble_items = []
        self.bubble_hide_timer = None
        self._bubble_extra = 0
        self._bubble_extra_w = 0
        self._manual_play = False

        self.sleep_timer = None
        self.idle_read_timer = None
        self.idle_read_cycles = 0
        self._reset_sleep_timer()
        self._schedule_idle_read()

        self.todo_win = None
        self.stats_win = None
        self.chat_win = None

        self.last_greeting_hour = -1

        cfg = load_config()
        self.api = None
        api_key = cfg.get('deepseek_api_key', '')
        if api_key:
            self.api = DeepSeekAPI(
                api_key, cfg.get('deepseek_base_url', 'https://api.deepseek.com'),
            )
        self.chat_history = [{'role': 'system', 'content': KEKE_SYSTEM}]

        self.late_night_timer = None

        self._build_menu()
        self._setup_tray()
        self._animate()
        self._greeting_check()
        self._do_greeting()
        self._schedule_knowledge()
        self._daily_checkin()
        self._late_night_check()
        self.root.mainloop()

    def _load_frames(self, prefix):
        trans_rgb = tuple(int(TRANSPARENT_COLOR[i:i+2], 16) for i in (1, 3, 5))

        gif_path = os.path.join(BASE_DIR, f'{prefix}.gif')
        raw_frames = []
        if os.path.exists(gif_path):
            gif = Image.open(gif_path)
            for i in range(gif.n_frames):
                gif.seek(i)
                raw_frames.append(gif.convert('RGBA'))
        else:
            pattern = os.path.join(BASE_DIR, f'{prefix}-*.png')
            paths = sorted(
                glob.glob(pattern),
                key=lambda p: int(
                    os.path.basename(p).split('-')[1].split('.')[0]
                ),
            )
            for p in paths:
                raw_frames.append(Image.open(p).convert('RGBA'))

        frames = []
        for img in raw_frames:
            img = img.resize((PET_SIZE, PET_SIZE), Image.LANCZOS)
            arr = np.array(img)
            alpha = arr[:, :, 3]
            opaque = alpha >= 64
            result = np.zeros((PET_SIZE, PET_SIZE, 3), dtype=np.uint8)
            result[:, :] = trans_rgb
            result[opaque] = arr[opaque, :3]
            frames.append(ImageTk.PhotoImage(Image.fromarray(result, 'RGB')))
        return frames

    # --- system tray ---

    def _setup_tray(self):
        gif_path = os.path.join(BASE_DIR, 'idle.gif')
        if os.path.exists(gif_path):
            icon_img = Image.open(gif_path).convert('RGBA')
            icon_img = icon_img.resize((64, 64), Image.LANCZOS)
        else:
            icon_img = Image.new('RGBA', (64, 64), (230, 140, 60, 255))

        tray_menu = pystray.Menu(
            pystray.MenuItem('显示/隐藏', self._tray_toggle, default=True),
            pystray.MenuItem('退出', self._tray_quit),
        )
        self.tray = pystray.Icon('keke', icon_img, '克克桌宠', tray_menu)
        tray_thread = threading.Thread(target=self.tray.run, daemon=True)
        tray_thread.start()

    def _tray_toggle(self, icon=None, item=None):
        self.root.after(0, self._toggle_visibility)

    def _toggle_visibility(self):
        if self.root.state() == 'withdrawn':
            self.root.deiconify()
            self.root.attributes('-topmost', True)
        else:
            self.root.withdraw()

    def _tray_quit(self, icon=None, item=None):
        self.tray.stop()
        self.root.after(0, self.root.quit)

    # --- state machine ---

    def _switch_state(self, new_state):
        self.state = new_state
        self.frames = self.all_frames[new_state]
        self.frame_index = 0

    def _play_action(self, state):
        if self.pomo_running:
            self._toggle_pomodoro()
        if self.sleep_timer:
            self.root.after_cancel(self.sleep_timer)
            self.sleep_timer = None
        if self.idle_read_timer:
            self.root.after_cancel(self.idle_read_timer)
            self.idle_read_timer = None
        self._hide_bubble()
        self._manual_play = True
        self._switch_state(state)

    def _reset_sleep_timer(self):
        if self.sleep_timer:
            self.root.after_cancel(self.sleep_timer)
        if self.pomo_running:
            self.sleep_timer = None
            return
        self.sleep_timer = self.root.after(SLEEP_TIMEOUT, self._start_sleeping)

    def _start_sleeping(self):
        if self.state not in (STATE_IDLE,):
            return
        if self.idle_read_timer:
            self.root.after_cancel(self.idle_read_timer)
            self.idle_read_timer = None
        self._switch_state(STATE_IDLE_TO_SLEEP)

    def _wake_up(self):
        if self.state in (STATE_IDLE_TO_SLEEP, STATE_SLEEP):
            self._switch_state(STATE_SLEEP_TO_IDLE)
        elif self.state in (STATE_IDLE_TO_READ, STATE_READ, STATE_WORK,
                            STATE_IDLE_TO_TAIL, STATE_TAIL):
            self._switch_state(STATE_IDLE)
        self._reset_sleep_timer()
        self._schedule_idle_read()

    def _schedule_idle_read(self):
        if self.idle_read_timer:
            self.root.after_cancel(self.idle_read_timer)
        self.idle_read_timer = self.root.after(
            READ_CHANCE_INTERVAL, self._maybe_idle_activity,
        )

    def _maybe_idle_activity(self):
        if self.state == STATE_IDLE and not self.pomo_running:
            if random.random() < 0.4:
                self.idle_read_cycles = random.randint(2, 4)
                activity = random.choice(
                    [STATE_IDLE_TO_READ, STATE_WORK, STATE_IDLE_TO_TAIL],
                )
                self._switch_state(activity)
                return
        self._schedule_idle_read()

    def _finish_idle_read(self):
        self._switch_state(STATE_IDLE)
        self._reset_sleep_timer()
        self._schedule_idle_read()

    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0)

        self.water_var = tk.BooleanVar(value=False)
        self.rest_var = tk.BooleanVar(value=False)

        self.menu.add_command(
            label='💬 和克克聊天', command=self._show_chat,
        )
        self.menu.add_command(
            label='📋 今日三事', command=self._show_todo,
        )
        self.menu.add_command(
            label='📊 专注统计', command=self._show_stats,
        )
        self.menu.add_separator()
        self.menu.add_checkbutton(
            label='💧 喝水提醒 (30min)',
            variable=self.water_var, command=self._toggle_water,
        )
        self.menu.add_checkbutton(
            label='🧘 休息提醒 (45min)',
            variable=self.rest_var, command=self._toggle_rest,
        )
        self.menu.add_separator()
        self.menu.add_command(
            label='🍅 开始番茄钟 (25min)',
            command=self._toggle_pomodoro,
        )
        self.menu.add_separator()
        action_menu = tk.Menu(self.menu, tearoff=0)
        for state, label in PLAYABLE_ACTIONS:
            action_menu.add_command(
                label=label, command=lambda s=state: self._play_action(s),
            )
        self.menu.add_cascade(label='🎬 播放动作', menu=action_menu)
        self.menu.add_separator()
        self.menu.add_command(
            label='🔽 收到托盘', command=self._toggle_visibility,
        )
        self.menu.add_command(label='退出', command=self._quit)

    def _quit(self):
        self.tray.stop()
        self.root.quit()

    def _on_right_click(self, event):
        self._wake_up()
        if self.pomo_running:
            self.menu.entryconfig(7, label='⏹ 停止番茄钟')
        else:
            self.menu.entryconfig(7, label='🍅 开始番茄钟 (25min)')
        self.menu.post(event.x_root, event.y_root)

    # --- DeepSeek chat window ---

    def _show_chat(self):
        if self.chat_win and self.chat_win.winfo_exists():
            self.chat_win.lift()
            return

        self.chat_win = tk.Toplevel()
        self.chat_win.title('克克')
        self.chat_win.attributes('-topmost', True)
        self.chat_win.config(bg=BUBBLE_BG)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        cx = (sw - 320) // 2
        cy = (sh - 420) // 2
        self.chat_win.geometry(f'320x420+{cx}+{cy}')
        self.chat_win.resizable(False, False)
        self.chat_win.protocol('WM_DELETE_WINDOW', self.chat_win.destroy)

        input_frame = tk.Frame(self.chat_win, bg=BUBBLE_BG)
        input_frame.pack(side='bottom', fill='x', padx=8, pady=(0, 8))

        self.chat_input = tk.Entry(
            input_frame, bg='white', fg='#4E342E',
            font=('Microsoft YaHei', 10), relief='solid',
            bd=1, insertbackground='#E8A87C',
        )
        self.chat_input.pack(side='left', fill='x', expand=True, ipady=4)
        self.chat_input.bind('<Return>', self._on_chat_send)

        send_btn = tk.Button(
            input_frame, text='发送', bg='#E8A87C', fg='white',
            font=('Microsoft YaHei', 9, 'bold'), relief='flat',
            cursor='hand2', command=self._on_chat_send,
            activebackground='#D4956C',
        )
        send_btn.pack(side='right', padx=(6, 0), ipady=2)

        chat_frame = tk.Frame(self.chat_win, bg=BUBBLE_BG)
        chat_frame.pack(fill='both', expand=True, padx=8, pady=(8, 0))

        self.chat_display = tk.Text(
            chat_frame, bg=BUBBLE_BG, fg='#4E342E',
            font=('Microsoft YaHei', 10), wrap='word',
            relief='flat', state='disabled', cursor='arrow',
            spacing3=6,
        )
        self.chat_display.pack(fill='both', expand=True)

        self.chat_display.tag_configure(
            'user', foreground='#5D4037', font=('Microsoft YaHei', 10, 'bold'),
        )
        self.chat_display.tag_configure(
            'keke', foreground='#E8A87C', font=('Microsoft YaHei', 10, 'bold'),
        )
        self.chat_display.tag_configure(
            'msg', foreground='#4E342E', font=('Microsoft YaHei', 10),
        )
        self.chat_display.tag_configure(
            'err', foreground='#E57373', font=('Microsoft YaHei', 9),
        )

        self._chat_append('克克', '有什么想聊的？我在~', 'keke')
        self.chat_win.after(100, self._focus_chat)

    def _focus_chat(self):
        if self.chat_win and self.chat_win.winfo_exists():
            self.chat_win.lift()
            self.chat_win.focus_force()
            self.chat_input.focus_force()

    def _chat_append(self, sender, text, tag):
        self.chat_display.config(state='normal')
        self.chat_display.insert('end', f'{sender}：', tag)
        self.chat_display.insert('end', f'{text}\n', 'msg')
        self.chat_display.config(state='disabled')
        self.chat_display.see('end')

    def _on_chat_send(self, event=None):
        if not self.chat_input:
            return
        msg = self.chat_input.get().strip()
        if not msg:
            return
        self.chat_input.delete(0, 'end')
        self._chat_append('我', msg, 'user')

        if not self.api:
            self._chat_append('克克', '（API 未配置，在 config.json 里填 key）', 'err')
            return

        self.chat_history.append({'role': 'user', 'content': msg})
        if len(self.chat_history) > 20:
            self.chat_history = [self.chat_history[0]] + self.chat_history[-18:]

        self.chat_input.config(state='disabled')
        threading.Thread(
            target=self._chat_request, daemon=True,
        ).start()

    def _chat_request(self):
        try:
            reply = self.api.chat(self.chat_history)
            self.chat_history.append({'role': 'assistant', 'content': reply})
            self.root.after(0, lambda: self._chat_reply(reply))
        except Exception as e:
            err = f'（网络开小差了: {type(e).__name__}）'
            self.root.after(0, lambda: self._chat_reply_err(err))

    def _chat_reply(self, text):
        if self.chat_win and self.chat_win.winfo_exists():
            self._chat_append('克克', text, 'keke')
        self.chat_input.config(state='normal')

    def _chat_reply_err(self, text):
        if self.chat_win and self.chat_win.winfo_exists():
            self._chat_append('克克', text, 'err')
        self.chat_input.config(state='normal')

    # --- auto knowledge ---

    def _schedule_knowledge(self):
        self.root.after(KNOWLEDGE_INTERVAL, self._knowledge_tick)

    def _knowledge_tick(self):
        if self.api and self.state not in (STATE_SLEEP, STATE_IDLE_TO_SLEEP):
            threading.Thread(
                target=self._fetch_knowledge, daemon=True,
            ).start()
        self._schedule_knowledge()

    def _fetch_knowledge(self):
        try:
            messages = [
                {'role': 'system', 'content': KNOWLEDGE_SYSTEM},
                {'role': 'user', 'content': '来一个'},
            ]
            reply = self.api.chat(messages, max_tokens=120)
            self.root.after(0, lambda: self._show_bubble(reply, 12000))
        except Exception:
            pass

    # --- greeting ---

    def _greeting_check(self):
        self._do_greeting()
        self.root.after(GREETING_CHECK, self._greeting_check)

    def _do_greeting(self):
        h = datetime.now().hour
        if h == self.last_greeting_hour:
            return

        greetings = {
            'morning': [
                '梁老师早！今天也一起加油吧',
                '早~ 我已经醒很久了在等你',
                '新的一天，想先做点什么？',
                '早安，先喝杯水再开始吧',
            ],
            'lunch': [
                '别写了，先去吃饭',
                '饭点到了！别让我一个人饿着',
                '午饭时间，放下手头的东西~',
                '该吃饭了，你不吃我可吃了啊',
            ],
            'evening': [
                '今天过得怎么样？',
                '天快黑了，收收心~',
                '傍晚了，今天做了不少吧',
                '差不多可以准备收工了~',
            ],
            'night': [
                '很晚了哦，别熬太狠',
                '该睡了，明天再搞吧',
                '我要睡了，你也早点休息',
                '夜深了，拳击手也得休息的',
            ],
        }

        msg = None
        if 6 <= h < 8 and self.last_greeting_hour < 6:
            msg = random.choice(greetings['morning'])
        elif 12 <= h < 13 and self.last_greeting_hour < 12:
            msg = random.choice(greetings['lunch'])
        elif 18 <= h < 19 and self.last_greeting_hour < 18:
            msg = random.choice(greetings['evening'])
        elif 22 <= h < 23 and self.last_greeting_hour < 22:
            msg = random.choice(greetings['night'])

        if msg:
            self.last_greeting_hour = h
            self._show_bubble(msg, 8000)

    # --- daily check-in ---

    def _daily_checkin(self):
        is_new = self.focus_stats.record_launch()
        if not is_new:
            return
        streak = self.focus_stats.launch_streak()
        if streak <= 1:
            return
        msgs = [
            f'连续第 {streak} 天见面了！',
            f'打卡 {streak} 天~ 继续保持！',
            f'第 {streak} 天，我们的默契又深了一点',
        ]
        self.root.after(3000, lambda: self._show_bubble(
            random.choice(msgs), 8000,
        ))

    # --- late night nag ---

    def _late_night_check(self):
        h = datetime.now().hour
        if 23 <= h or h < 5:
            self._late_night_nag()
        self.root.after(60 * 1000, self._late_night_check)

    def _late_night_nag(self):
        if self.late_night_timer:
            return
        msgs = [
            '真的很晚了…明天再搞吧',
            '我的眼睛都睁不开了，你呢？',
            '拳击手不熬夜的，快去睡',
            '月亮都困了，你还不睡？',
            '再不睡我要自己关灯了哦',
            '深夜写的代码明天大概率要删…',
        ]
        self._show_bubble(random.choice(msgs), 10000)
        self.late_night_timer = self.root.after(
            LATE_NIGHT_NAG_INTERVAL, self._late_night_nag_repeat,
        )

    def _late_night_nag_repeat(self):
        self.late_night_timer = None
        h = datetime.now().hour
        if 23 <= h or h < 5:
            self._late_night_nag()

    # --- bubble ---

    def _round_rect(self, x1, y1, x2, y2, r):
        points = [
            x1 + r, y1, x2 - r, y1,
            x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r,
            x1, y1 + r, x1, y1,
        ]
        return self.canvas.create_polygon(
            points, smooth=True,
            fill=BUBBLE_BG, outline=BUBBLE_BORDER, width=1.5,
        )

    def _show_bubble(self, text, duration=5000):
        self._hide_bubble()
        pad_x, pad_y = 14, 8
        arrow_h = 8

        temp = self.canvas.create_text(
            0, 0, text=text, font=('Microsoft YaHei', 10),
            width=BUBBLE_MAX_W,
        )
        bbox = self.canvas.bbox(temp)
        self.canvas.delete(temp)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

        bubble_w = tw + pad_x * 2
        bubble_h = th + pad_y * 2

        extra_w = max(0, bubble_w - WIN_W)
        extra_left = extra_w // 2
        needed_h = bubble_h + arrow_h + 4
        extra_top = max(0, needed_h - BUBBLE_MARGIN)

        new_w = WIN_W + extra_w
        new_h = WIN_H + extra_top
        x = self.root.winfo_x() - extra_left
        y = self.root.winfo_y() - extra_top
        self.root.geometry(f'{new_w}x{new_h}+{x}+{y}')
        self.canvas.config(width=new_w, height=new_h)
        self.canvas.coords(
            self.sprite, new_w // 2,
            extra_top + BUBBLE_MARGIN + PET_SIZE // 2,
        )
        self._bubble_extra = extra_top
        self._bubble_extra_w = extra_w

        bx = new_w // 2
        by = (BUBBLE_MARGIN + extra_top) // 2

        rx1 = bx - tw // 2 - pad_x
        ry1 = by - th // 2 - pad_y
        rx2 = bx + tw // 2 + pad_x
        ry2 = by + th // 2 + pad_y

        arrow = self.canvas.create_polygon(
            bx - 6, ry2, bx + 6, ry2, bx, ry2 + arrow_h,
            fill=BUBBLE_BG, outline=BUBBLE_BORDER, width=1.5,
        )
        arrow_cover = self.canvas.create_line(
            bx - 7, ry2, bx + 7, ry2,
            fill=BUBBLE_BG, width=2,
        )
        bg = self._round_rect(rx1, ry1, rx2, ry2, BUBBLE_RADIUS)
        txt = self.canvas.create_text(
            bx, by, text=text,
            font=('Microsoft YaHei', 10), fill='#5D4037',
            width=BUBBLE_MAX_W,
        )

        self.bubble_items = [arrow, bg, arrow_cover, txt]
        self.canvas.tag_raise(arrow_cover)
        self.canvas.tag_raise(txt)
        self.bubble_hide_timer = self.root.after(duration, self._hide_bubble)

    def _hide_bubble(self):
        if self.bubble_hide_timer:
            self.root.after_cancel(self.bubble_hide_timer)
            self.bubble_hide_timer = None
        for item in self.bubble_items:
            self.canvas.delete(item)
        self.bubble_items = []
        if self._bubble_extra > 0 or self._bubble_extra_w > 0:
            x = self.root.winfo_x() + self._bubble_extra_w // 2
            y = self.root.winfo_y() + self._bubble_extra
            self.root.geometry(f'{WIN_W}x{WIN_H}+{x}+{y}')
            self.canvas.config(width=WIN_W, height=WIN_H)
            self.canvas.coords(
                self.sprite, WIN_W // 2, BUBBLE_MARGIN + PET_SIZE // 2,
            )
            self._bubble_extra = 0
            self._bubble_extra_w = 0

    # --- today.md todo ---

    def _parse_today(self):
        if not os.path.exists(TODAY_MD):
            return []
        with open(TODAY_MD, 'r', encoding='utf-8') as f:
            content = f.read()
        items = []
        for m in re.finditer(r'^- \[([ xX])\] (.+)$', content, re.MULTILINE):
            done = m.group(1).lower() == 'x'
            text = re.sub(r'^[✅❌⬜]\s*', '', m.group(2)).strip()
            items.append({'done': done, 'text': text, 'pos': m.start()})
        return items

    def _show_todo(self):
        if self.todo_win and self.todo_win.winfo_exists():
            self.todo_win.destroy()
            self.todo_win = None
            return

        items = self._parse_today()
        pet_x = self.root.winfo_x()
        pet_y = self.root.winfo_y()

        self.todo_win = tk.Toplevel(self.root)
        self.todo_win.overrideredirect(True)
        self.todo_win.attributes('-topmost', True)
        self.todo_win.config(bg=BUBBLE_BG)

        frame = tk.Frame(self.todo_win, bg=BUBBLE_BG, padx=12, pady=10)
        frame.pack()

        title = tk.Label(
            frame, text='📋 今日三事', bg=BUBBLE_BG, fg='#4E342E',
            font=('Microsoft YaHei', 11, 'bold'),
        )
        title.pack(anchor='w', pady=(0, 6))

        sep = tk.Frame(frame, bg=BUBBLE_BORDER, height=1)
        sep.pack(fill='x', pady=(0, 6))

        if not items:
            tk.Label(
                frame, text='今天还没升朝~', bg=BUBBLE_BG,
                fg='#8D6E63', font=('Microsoft YaHei', 10),
            ).pack(anchor='w')
        else:
            for item in items:
                mark = '✅' if item['done'] else '⬜'
                color = '#9E9E9E' if item['done'] else '#4E342E'
                tk.Label(
                    frame, text=f"{mark} {item['text']}",
                    bg=BUBBLE_BG, fg=color,
                    font=('Microsoft YaHei', 10),
                    anchor='w', justify='left',
                ).pack(anchor='w', pady=1)

        close_btn = tk.Label(
            frame, text='✕', bg=BUBBLE_BG, fg='#BDBDBD',
            font=('Microsoft YaHei', 10), cursor='hand2',
        )
        close_btn.place(relx=1.0, y=0, anchor='ne')
        close_btn.bind('<Button-1>', lambda e: self.todo_win.destroy())

        self.todo_win.update_idletasks()
        tw = self.todo_win.winfo_width()
        self.todo_win.geometry(f'+{pet_x - tw - 10}+{pet_y}')

    # --- focus stats panel ---

    def _show_stats(self):
        if self.stats_win and self.stats_win.winfo_exists():
            self.stats_win.destroy()
            self.stats_win = None
            return

        pet_x = self.root.winfo_x()
        pet_y = self.root.winfo_y()
        s = self.focus_stats

        self.stats_win = tk.Toplevel(self.root)
        self.stats_win.overrideredirect(True)
        self.stats_win.attributes('-topmost', True)
        self.stats_win.config(bg=BUBBLE_BG)

        frame = tk.Frame(self.stats_win, bg=BUBBLE_BG, padx=12, pady=10)
        frame.pack()

        title = tk.Label(
            frame, text='📊 专注统计', bg=BUBBLE_BG, fg='#4E342E',
            font=('Microsoft YaHei', 11, 'bold'),
        )
        title.pack(anchor='w', pady=(0, 6))

        sep = tk.Frame(frame, bg=BUBBLE_BORDER, height=1)
        sep.pack(fill='x', pady=(0, 6))

        today_min = s.today_minutes()
        today_h, today_m = divmod(today_min, 60)
        today_str = f'{today_h}h {today_m}m' if today_h else f'{today_m}m'

        total_min = s.total_minutes()
        total_h, total_m = divmod(total_min, 60)
        total_str = f'{total_h}h {total_m}m' if total_h else f'{total_m}m'

        rows = [
            ('🍅 今日', f'{s.today_count()} 次 · {today_str}'),
            ('📈 累计', f'{s.total_count()} 次 · {total_str}'),
            ('🔥 连续', f'{s.streak_days()} 天'),
        ]

        for label, value in rows:
            row = tk.Frame(frame, bg=BUBBLE_BG)
            row.pack(fill='x', pady=2)
            tk.Label(
                row, text=label, bg=BUBBLE_BG, fg='#8D6E63',
                font=('Microsoft YaHei', 10), width=6, anchor='w',
            ).pack(side='left')
            tk.Label(
                row, text=value, bg=BUBBLE_BG, fg='#4E342E',
                font=('Microsoft YaHei', 10), anchor='w',
            ).pack(side='left')

        close_btn = tk.Label(
            frame, text='✕', bg=BUBBLE_BG, fg='#BDBDBD',
            font=('Microsoft YaHei', 10), cursor='hand2',
        )
        close_btn.place(relx=1.0, y=0, anchor='ne')
        close_btn.bind('<Button-1>', lambda e: self.stats_win.destroy())

        self.stats_win.update_idletasks()
        tw = self.stats_win.winfo_width()
        self.stats_win.geometry(f'+{pet_x - tw - 10}+{pet_y}')

    # --- water ---

    def _toggle_water(self):
        if self.water_var.get():
            self._show_bubble('喝水提醒已开启~')
            self._water_tick()
        else:
            if self.water_timer:
                self.root.after_cancel(self.water_timer)
                self.water_timer = None
            self._show_bubble('喝水提醒已关闭')

    def _water_tick(self):
        if not self.water_var.get():
            return
        self.water_timer = self.root.after(WATER_INTERVAL, self._water_notify)

    def _water_notify(self):
        if not self.water_var.get():
            return
        self._show_bubble('该喝水啦~ 💧', 8000)
        self._water_tick()

    # --- rest ---

    def _toggle_rest(self):
        if self.rest_var.get():
            self._show_bubble('休息提醒已开启~')
            self._rest_tick()
        else:
            if self.rest_timer:
                self.root.after_cancel(self.rest_timer)
                self.rest_timer = None
            self._show_bubble('休息提醒已关闭')

    def _rest_tick(self):
        if not self.rest_var.get():
            return
        self.rest_timer = self.root.after(REST_INTERVAL, self._rest_notify)

    def _rest_notify(self):
        if not self.rest_var.get():
            return
        self._show_bubble('站起来活动一下~ 🧘', 8000)
        self._rest_tick()

    # --- pomodoro ---

    def _toggle_pomodoro(self):
        if self.pomo_running:
            self.pomo_running = False
            if self.pomo_timer:
                self.root.after_cancel(self.pomo_timer)
                self.pomo_timer = None
            if self.pomo_countdown_timer:
                self.root.after_cancel(self.pomo_countdown_timer)
                self.pomo_countdown_timer = None
            self._switch_state(STATE_IDLE)
            self._reset_sleep_timer()
            self._show_bubble('番茄钟已停止')
        else:
            self.pomo_running = True
            self.pomo_start_time = time.time()
            pomo_state = random.choice([STATE_IDLE_TO_READ, STATE_WORK])
            self._switch_state(pomo_state)
            if self.sleep_timer:
                self.root.after_cancel(self.sleep_timer)
                self.sleep_timer = None
            self._show_bubble('🍅 专注 25 分钟！加油')
            self.pomo_timer = self.root.after(POMODORO_WORK, self._pomo_break)
            self._pomo_countdown()

    def _pomo_countdown(self):
        if not self.pomo_running:
            return
        elapsed = int(time.time() - self.pomo_start_time)
        remaining = (POMODORO_WORK // 1000) - elapsed
        if remaining > 0:
            m, s = divmod(remaining, 60)
            self.root.title(f'🍅 {m:02d}:{s:02d}')
            self.pomo_countdown_timer = self.root.after(
                1000, self._pomo_countdown,
            )

    def _pomo_break(self):
        if not self.pomo_running:
            return
        self.focus_stats.record(25)
        self._switch_state(STATE_IDLE)
        self._show_bubble('🎉 休息 5 分钟！', 10000)
        self.root.title('Keke - 休息中')

        milestone = self._check_milestone()
        if milestone:
            self.root.after(5000, lambda: self._show_bubble(milestone, 8000))

        self.pomo_timer = self.root.after(POMODORO_BREAK, self._pomo_done)

    def _pomo_done(self):
        self.pomo_running = False
        self.pomo_start_time = None
        self.root.title('Keke')
        self._reset_sleep_timer()
        self._show_bubble('🍅 番茄钟完成！', 8000)

    def _check_milestone(self):
        total = self.focus_stats.total_count()
        today_count = self.focus_stats.today_count()
        streak = self.focus_stats.streak_days()

        if total in (1, 10, 50, 100, 200, 500):
            return f'🎉 累计第 {total} 个番茄钟！'
        if today_count in (4, 8, 12):
            h = today_count * 25 // 60
            return f'🔥 今天已专注 {h} 小时！'
        if streak in (3, 7, 14, 30):
            return f'🔥 连续 {streak} 天打卡！'
        return None

    # --- animation ---

    def _animate(self):
        if self.frames and (not self.dragging or self.state == STATE_THROW1):
            self.frame_index += 1
            if self._manual_play:
                if self.frame_index >= len(self.frames):
                    self._manual_play = False
                    self._switch_state(STATE_IDLE)
                    self._reset_sleep_timer()
                    self._schedule_idle_read()
            elif self.state == STATE_IDLE_TO_SLEEP:
                if self.frame_index >= len(self.frames):
                    self._switch_state(STATE_SLEEP)
            elif self.state == STATE_SLEEP_TO_IDLE:
                if self.frame_index >= len(self.frames):
                    self._switch_state(STATE_IDLE)
            elif self.state == STATE_IDLE_TO_READ:
                if self.frame_index >= len(self.frames):
                    self._switch_state(STATE_READ)
            elif self.state == STATE_WORK and not self.pomo_running:
                if self.frame_index >= len(self.frames):
                    self.idle_read_cycles -= 1
                    if self.idle_read_cycles <= 0:
                        self._finish_idle_read()
                    else:
                        self.frame_index = 0
            elif self.state == STATE_READ and not self.pomo_running:
                if self.frame_index >= len(self.frames):
                    self.idle_read_cycles -= 1
                    if self.idle_read_cycles <= 0:
                        self._finish_idle_read()
                    else:
                        self.frame_index = 0
            elif self.state == STATE_IDLE_TO_TAIL:
                if self.frame_index >= len(self.frames):
                    self._switch_state(STATE_TAIL)
            elif self.state == STATE_TAIL and not self.pomo_running:
                if self.frame_index >= len(self.frames):
                    self.idle_read_cycles -= 1
                    if self.idle_read_cycles <= 0:
                        self._finish_idle_read()
                    else:
                        self.frame_index = 0
            elif self.state == STATE_THROW1:
                self.frame_index = self.frame_index % len(self.frames)
            elif self.state == STATE_CLICK1:
                if self.frame_index >= len(self.frames):
                    ret = self.state_before_click or STATE_IDLE
                    self._switch_state(ret)
                    self.state_before_click = None
            else:
                self.frame_index = self.frame_index % len(self.frames)
            self.canvas.itemconfig(
                self.sprite, image=self.frames[self.frame_index],
            )
        self.root.after(1000 // FPS, self._animate)

    # --- drag ---

    def _on_press(self, event):
        self._manual_play = False
        self._waking = self.state in (STATE_IDLE_TO_SLEEP, STATE_SLEEP)
        if not self.pomo_running:
            self._wake_up()
        self.dragging = True
        self.did_drag = False
        self.drag_x = event.x
        self.drag_y = event.y
        self.press_sx = event.x_root
        self.press_sy = event.y_root

    def _on_drag(self, event):
        x = self.root.winfo_x() + event.x - self.drag_x
        y = self.root.winfo_y() + event.y - self.drag_y
        self.root.geometry(f'+{x}+{y}')
        dx = event.x_root - self.press_sx
        dy = event.y_root - self.press_sy
        if abs(dx) > 3 or abs(dy) > 3:
            if not self.did_drag:
                self.did_drag = True
                if not self._waking:
                    self.state_before_click = (
                        self.state if self.pomo_running else STATE_IDLE
                    )
                    self._switch_state(STATE_THROW1)

    def _on_release(self, event):
        self.dragging = False
        if self._waking:
            self._waking = False
            return
        if self.did_drag:
            ret = self.state_before_click or STATE_IDLE
            self._switch_state(ret)
            self.state_before_click = None
        elif self.state != STATE_CLICK1:
            self.state_before_click = (
                self.state if self.pomo_running else STATE_IDLE
            )
            self._switch_state(STATE_CLICK1)


if __name__ == '__main__':
    DesktopPet()
