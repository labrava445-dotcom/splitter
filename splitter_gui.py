import os
import re
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# Sembunyikan jendela CMD saat subprocess dipanggil (Windows only)
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


# ─────────────────────────── FFmpeg helpers ────────────────────────────────

def ffprobe_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE,
                                      creationflags=_NO_WINDOW).strip()
        return float(out)
    except FileNotFoundError:
        raise RuntimeError("FFmpeg/FFprobe tidak ditemukan. Pastikan sudah terinstall dan ada di PATH.")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"FFprobe gagal membaca file:\n{e.stderr}")


def detect_silence_boundaries(path: str, noise_db: float, min_silence_d: float):
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats",
        "-i", path,
        "-af", f"silencedetect=noise={noise_db}dB:d={min_silence_d}",
        "-f", "null", "-",
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       creationflags=_NO_WINDOW)
    log = p.stderr

    starts, ends = [], []
    for line in log.splitlines():
        if "silence_start:" in line:
            m = re.search(r"silence_start:\s*([0-9.]+)", line)
            if m:
                starts.append(float(m.group(1)))
        if "silence_end:" in line:
            m = re.search(r"silence_end:\s*([0-9.]+)", line)
            if m:
                ends.append(float(m.group(1)))

    # Use midpoint of silence for more accurate cuts
    boundaries = []
    for s, e in zip(starts, ends):
        boundaries.append((s + e) / 2.0)

    # Fallback: if starts not captured, use ends only
    if not boundaries and ends:
        boundaries = ends

    return sorted(set(boundaries)), log


def merge_boundaries(boundaries, min_gap=1.0):
    if not boundaries:
        return []
    merged = [boundaries[0]]
    for t in boundaries[1:]:
        if t - merged[-1] >= min_gap:
            merged.append(t)
    return merged


def unique_output_dir(base_path: str) -> str:
    """Return base_path if it doesn't exist, else base_path (2), (3), etc."""
    if not os.path.exists(base_path):
        return base_path
    counter = 2
    while True:
        candidate = f"{base_path} ({counter})"
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def split_segments(
    path: str,
    out_dir: str,
    boundaries,
    min_track_len=30.0,
    reencode=True,
    output_format="mp3",
    progress_callback=None,
):
    os.makedirs(out_dir, exist_ok=True)
    dur = ffprobe_duration(path)

    cuts = [0.0] + [t for t in boundaries if 0 < t < dur] + [dur]
    segments = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)
                if cuts[i + 1] - cuts[i] >= min_track_len]

    if not segments:
        raise ValueError(
            "Tidak ada segmen valid.\n"
            "Coba turunkan 'Min track length' atau ubah parameter deteksi silence."
        )

    base = os.path.splitext(os.path.basename(path))[0]

    for idx, (a, b) in enumerate(segments, start=1):
        if progress_callback:
            progress_callback(idx, len(segments), a, b)

        out_name = f"{idx:02d} - {base}.{output_format}"
        out_path = os.path.join(out_dir, out_name)

        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", str(a), "-i", path, "-t", str(b - a), "-vn",
        ]

        fmt = output_format.lower()
        if fmt == "mp3":
            cmd += (["-c:a", "libmp3lame", "-q:a", "2"] if reencode else ["-c:a", "copy"])
        elif fmt == "m4a":
            cmd += (["-c:a", "aac", "-b:a", "192k"] if reencode else ["-c:a", "copy"])
        elif fmt == "wav":
            cmd += ["-c:a", "pcm_s16le"]
        else:
            raise ValueError("Format output hanya: mp3 / m4a / wav")

        cmd.append(out_path)
        subprocess.check_call(cmd, creationflags=_NO_WINDOW)

    return len(segments), dur


# ─────────────────────────────── GUI ───────────────────────────────────────

BG       = "#0f0f0f"
SURFACE  = "#1a1a1a"
SURFACE2 = "#242424"
BORDER   = "#333333"
ACCENT   = "#f0a500"
ACCENT2  = "#d4910a"
FG       = "#e8e8e8"
FG_MUT   = "#888888"
FG_DIM   = "#555555"
SUCCESS  = "#3dba7a"
DANGER   = "#e05252"
FONT     = ("Consolas", 10)
FONT_SML = ("Consolas", 9)
FONT_LRG = ("Consolas", 12, "bold")
FONT_TTL = ("Consolas", 11, "bold")


def styled_entry(parent, textvariable, width=None):
    e = tk.Entry(
        parent, textvariable=textvariable,
        bg=SURFACE2, fg=FG, insertbackground=ACCENT,
        relief="flat", font=FONT,
        highlightthickness=1, highlightcolor=ACCENT,
        highlightbackground=BORDER,
        **({"width": width} if width else {}),
    )
    return e


def styled_button(parent, text, command, accent=False, small=False):
    f = FONT_SML if small else FONT
    bg = ACCENT if accent else SURFACE2
    fg = "#0f0f0f" if accent else FG
    abg = ACCENT2 if accent else "#2e2e2e"
    b = tk.Button(
        parent, text=text, command=command,
        bg=bg, fg=fg, activebackground=abg, activeforeground=fg,
        relief="flat", font=f, cursor="hand2",
        padx=12 if not small else 8,
        pady=6 if not small else 4,
        bd=0,
    )
    b.bind("<Enter>", lambda e: b.config(bg=abg))
    b.bind("<Leave>", lambda e: b.config(bg=bg))
    return b


class Separator(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, height=1, bg=BORDER, **kw)


class LabeledParam(tk.Frame):
    """A label + entry pair for parameters."""
    def __init__(self, parent, label, variable, width=10):
        super().__init__(parent, bg=SURFACE)
        tk.Label(self, text=label, bg=SURFACE, fg=FG_MUT, font=FONT_SML,
                 anchor="w").pack(anchor="w", pady=(0, 3))
        styled_entry(self, variable, width=width).pack(fill="x")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SPLITTER  //  Auto Track Cutter")
        self.geometry("860x700")
        self.configure(bg=BG)
        self.resizable(True, True)

        self.inp         = tk.StringVar()
        self.out_dir     = tk.StringVar(value="")
        self.noise_db    = tk.DoubleVar(value=-30.0)
        self.min_silence = tk.DoubleVar(value=0.8)
        self.min_gap     = tk.DoubleVar(value=1.0)
        self.min_track   = tk.DoubleVar(value=30.0)
        self.reencode    = tk.BooleanVar(value=True)
        self.out_fmt     = tk.StringVar(value="mp3")

        self._build_ui()

    # ── Layout ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Header bar
        hdr = tk.Frame(self, bg=SURFACE, height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="◈  SPLITTER", bg=SURFACE, fg=ACCENT,
                 font=("Consolas", 14, "bold")).pack(side="left", padx=18, pady=12)
        tk.Label(hdr, text="silence-based audio track cutter  •  ffmpeg", bg=SURFACE,
                 fg=FG_DIM, font=FONT_SML).pack(side="left", pady=12)
        Separator(self).pack(fill="x")

        # ── Body (left params + right log)
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=0, pady=0)

        left = tk.Frame(body, bg=BG, width=320)
        left.pack(side="left", fill="y", padx=0)
        left.pack_propagate(False)

        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        tk.Frame(body, bg=BORDER, width=1).place(relx=0, rely=0)  # divider

        self._build_left(left)
        self._build_right(right)

        # ── Status bar
        Separator(self).pack(fill="x")
        bar = tk.Frame(self, bg=SURFACE, height=34)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        self.status_var = tk.StringVar(value="ready.")
        self.status_lbl = tk.Label(bar, textvariable=self.status_var,
                                   bg=SURFACE, fg=FG_MUT, font=FONT_SML, anchor="w")
        self.status_lbl.pack(side="left", padx=14, pady=8)

        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=140)
        self.progress.pack(side="right", padx=14, pady=8)

    def _build_left(self, parent):
        pad = {"padx": 18}

        # Section: Files
        self._section(parent, "INPUT / OUTPUT")

        # Input file
        f_inp = tk.Frame(parent, bg=BG)
        f_inp.pack(fill="x", **pad, pady=(0, 10))
        tk.Label(f_inp, text="source file", bg=BG, fg=FG_MUT,
                 font=FONT_SML).pack(anchor="w", pady=(0, 1))
        tk.Label(f_inp, text="mp3 · mp4 · wav · flac · mkv · m4a · aac · ogg · opus · wma · avi · mov · webm · …",
                 bg=BG, fg=FG_DIM, font=("Consolas", 7)).pack(anchor="w", pady=(0, 3))
        row = tk.Frame(f_inp, bg=BG)
        row.pack(fill="x")
        styled_entry(row, self.inp).pack(side="left", fill="x", expand=True)
        styled_button(row, "…", self.pick_input, small=True).pack(side="left", padx=(6, 0))

        # Output folder
        f_out = tk.Frame(parent, bg=BG)
        f_out.pack(fill="x", **pad, pady=(0, 16))
        tk.Label(f_out, text="output folder  (auto dari nama file, bisa diubah manual)",
                 bg=BG, fg=FG_MUT, font=FONT_SML).pack(anchor="w", pady=(0, 3))
        row2 = tk.Frame(f_out, bg=BG)
        row2.pack(fill="x")
        styled_entry(row2, self.out_dir).pack(side="left", fill="x", expand=True)
        styled_button(row2, "…", self.pick_outdir, small=True).pack(side="left", padx=(6, 0))

        Separator(parent).pack(fill="x", **pad, pady=(0, 14))

        # Section: Detection params
        self._section(parent, "SILENCE DETECTION")

        pg = tk.Frame(parent, bg=BG)
        pg.pack(fill="x", **pad, pady=(0, 14))
        pg.columnconfigure((0, 1), weight=1, uniform="col")

        p1 = LabeledParam(pg, "noise threshold (dB)", self.noise_db)
        p1.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        p2 = LabeledParam(pg, "min silence (sec)", self.min_silence)
        p2.grid(row=0, column=1, sticky="ew")

        Separator(parent).pack(fill="x", **pad, pady=(0, 14))

        # Section: Cut params
        self._section(parent, "CUT SETTINGS")

        pg2 = tk.Frame(parent, bg=BG)
        pg2.pack(fill="x", **pad, pady=(0, 14))
        pg2.columnconfigure((0, 1), weight=1, uniform="col")

        p3 = LabeledParam(pg2, "merge gap < (sec)", self.min_gap)
        p3.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        p4 = LabeledParam(pg2, "min track length (sec)", self.min_track)
        p4.grid(row=0, column=1, sticky="ew")

        Separator(parent).pack(fill="x", **pad, pady=(0, 14))

        # Section: Output
        self._section(parent, "OUTPUT FORMAT")

        fmt_frame = tk.Frame(parent, bg=BG)
        fmt_frame.pack(fill="x", **pad, pady=(0, 6))

        for fmt in ("mp3", "m4a", "wav"):
            rb = tk.Radiobutton(
                fmt_frame, text=fmt.upper(), variable=self.out_fmt, value=fmt,
                bg=BG, fg=FG, activebackground=BG, activeforeground=ACCENT,
                selectcolor=SURFACE2, font=FONT,
                indicatoron=False, relief="flat",
                padx=12, pady=5, cursor="hand2",
                bd=1,
            )
            rb.pack(side="left", padx=(0, 6))
            rb.bind("<Enter>", lambda e, b=rb: b.config(fg=ACCENT))
            rb.bind("<Leave>", lambda e, b=rb, v=fmt: b.config(
                fg=ACCENT if self.out_fmt.get() == v else FG))

        re_frame = tk.Frame(parent, bg=BG)
        re_frame.pack(fill="x", **pad, pady=(8, 16))
        ck = tk.Checkbutton(
            re_frame, text="re-encode (accurate cuts)",
            variable=self.reencode,
            bg=BG, fg=FG_MUT, activebackground=BG,
            selectcolor=SURFACE2, font=FONT_SML,
        )
        ck.pack(side="left")

        # Run button
        btn_frame = tk.Frame(parent, bg=BG)
        btn_frame.pack(fill="x", padx=18, pady=(4, 18), side="bottom")
        styled_button(
            btn_frame, "▶  DETECT + SPLIT", self.on_run, accent=True
        ).pack(fill="x", ipady=4)

    def _build_right(self, parent):
        hdr = tk.Frame(parent, bg=BG)
        hdr.pack(fill="x", padx=14, pady=(14, 6))
        tk.Label(hdr, text="DETECTION LOG", bg=BG, fg=FG_MUT,
                 font=FONT_SML).pack(side="left")
        styled_button(hdr, "clear", lambda: self.log.delete("1.0", "end"),
                      small=True).pack(side="right")

        self.log = tk.Text(
            parent,
            bg=SURFACE, fg="#7ec87e",
            font=("Consolas", 9),
            relief="flat", bd=0,
            wrap="word",
            insertbackground=ACCENT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            selectbackground=SURFACE2,
            padx=12, pady=10,
        )
        self.log.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        # tag colours
        self.log.tag_config("info",    foreground="#7ec87e")
        self.log.tag_config("accent",  foreground=ACCENT)
        self.log.tag_config("muted",   foreground=FG_DIM)
        self.log.tag_config("danger",  foreground=DANGER)
        self.log.tag_config("success", foreground=SUCCESS)

    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=BG, fg=FG_DIM,
                 font=("Consolas", 8, "bold")).pack(
            anchor="w", padx=18, pady=(0, 8))

    # ── File pickers ────────────────────────────────────────────────────────

    def pick_input(self):
        p = filedialog.askopenfilename(
            filetypes=[
                ("Audio", "*.mp3 *.m4a *.wav *.flac *.aac *.ogg *.opus *.wma *.aiff *.aif *.ape *.alac *.amr *.mp2"),
                ("Video", "*.mp4 *.mkv *.webm *.avi *.mov *.wmv *.flv *.ts *.mts *.m2ts *.3gp *.ogv"),
                ("All Media", "*.mp3 *.mp4 *.m4a *.wav *.flac *.aac *.mkv *.ogg *.opus *.wma *.aiff *.aif *.ape *.alac *.amr *.mp2 *.webm *.avi *.mov *.wmv *.flv *.ts *.mts *.m2ts *.3gp *.ogv"),
                ("All Files", "*.*"),
            ]
        )
        if p:
            self.inp.set(p)
            # Auto-update output dir based on filename
            base = os.path.splitext(os.path.basename(p))[0]
            # Sanitize folder name (remove chars invalid in folder names)
            safe_base = re.sub(r'[\\/*?:"<>|]', '_', base).strip()
            base_dir = os.path.abspath("./output_auto")
            auto_out = os.path.join(base_dir, safe_base)
            self.out_dir.set(auto_out)

    def pick_outdir(self):
        d = filedialog.askdirectory()
        if d:
            self.out_dir.set(d)

    # ── Logging helpers ─────────────────────────────────────────────────────

    def log_write(self, text, tag="info"):
        self.log.insert("end", text, tag)
        self.log.see("end")

    def set_status(self, text, color=FG_MUT):
        self.status_var.set(text)
        self.status_lbl.config(fg=color)

    # ── Run ─────────────────────────────────────────────────────────────────

    def on_run(self):
        inp = self.inp.get().strip()
        out_dir = self.out_dir.get().strip()

        if not inp or not os.path.isfile(inp):
            messagebox.showerror("Error", "Pilih file input yang valid.")
            return

        out_dir = self.out_dir.get().strip()
        if not out_dir:
            # fallback: derive from input path
            base = os.path.splitext(os.path.basename(inp))[0]
            safe_base = re.sub(r'[\\/*?:"<>|]', '_', base).strip()
            out_dir = os.path.join(os.path.abspath("./output_auto"), safe_base)
            self.out_dir.set(out_dir)

        self.log.delete("1.0", "end")
        self.log_write("// SPLITTER started\n", "muted")
        self.log_write(f"// source : {inp}\n", "muted")
        self.log_write(f"// output : {out_dir}\n\n", "muted")

        self.progress.start(12)
        self.set_status("detecting silence…", ACCENT)

        threading.Thread(target=self._run_worker,
                         args=(inp, out_dir), daemon=True).start()

    def _run_worker(self, inp, out_dir):
        try:
            boundaries, rawlog = detect_silence_boundaries(
                inp,
                noise_db=float(self.noise_db.get()),
                min_silence_d=float(self.min_silence.get()),
            )
            self.after(0, self.log_write, rawlog + "\n", "muted")

            boundaries = merge_boundaries(boundaries, min_gap=float(self.min_gap.get()))

            self.after(0, self.log_write,
                       f"\n── boundaries after merge ({len(boundaries)} points) ──\n",
                       "accent")
            self.after(0, self.log_write,
                       "  " + "  ".join(f"{t:.2f}s" for t in boundaries) + "\n\n",
                       "info")

            if not boundaries:
                self.after(0, self._on_no_boundaries)
                return

            self.after(0, self.set_status, "cutting tracks…", ACCENT)

            # Resolve final output dir — avoid overwriting existing folder
            final_out_dir = unique_output_dir(out_dir)
            if final_out_dir != out_dir:
                self.after(0, self.log_write,
                           f"  [!] folder sudah ada → disimpan ke: {final_out_dir}\n",
                           "accent")
                self.after(0, lambda d=final_out_dir: self.out_dir.set(d))

            def progress_cb(idx, total, a, b):
                msg = f"  track {idx:02d}/{total:02d}  [{a:.1f}s → {b:.1f}s]  ({b-a:.1f}s)\n"
                self.after(0, self.log_write, msg, "info")
                self.after(0, self.set_status,
                           f"cutting track {idx}/{total}…", ACCENT)

            n, dur = split_segments(
                inp, final_out_dir, boundaries,
                min_track_len=float(self.min_track.get()),
                reencode=bool(self.reencode.get()),
                output_format=self.out_fmt.get().lower(),
                progress_callback=progress_cb,
            )

            self.after(0, self._on_success, n, dur, final_out_dir)

        except Exception as exc:
            self.after(0, self._on_error, str(exc))

    def _on_success(self, n, dur, out_dir):
        self.progress.stop()
        self.log_write(f"\n✓ done — {n} tracks  •  total {dur:.1f}s\n", "success")
        self.log_write(f"  saved to: {out_dir}\n", "muted")
        self.set_status(f"done — {n} tracks saved", SUCCESS)

        msg = (
            f"{n} track berhasil dibuat.\n"
            f"Durasi total: {dur:.1f} detik\n"
            f"Output: {out_dir}"
        )
        ans = messagebox.askquestion(
            "Selesai",
            msg + "\n\nBuka folder output sekarang?",
            icon="info",
        )
        if ans == "yes":
            import platform, subprocess as sp
            if platform.system() == "Windows":
                os.startfile(out_dir)
            elif platform.system() == "Darwin":
                sp.Popen(["open", out_dir])
            else:
                sp.Popen(["xdg-open", out_dir])

    def _on_no_boundaries(self):
        self.progress.stop()
        self.log_write(
            "✗ no silence detected.\n"
            "  try: lower noise threshold (e.g. -35)\n"
            "       or shorter min silence (e.g. 0.5)\n",
            "danger",
        )
        self.set_status("no silence found", DANGER)
        messagebox.showwarning(
            "Tidak ada cut point",
            "Tidak ditemukan silence.\n\n"
            "Saran:\n"
            "• Turunkan noise threshold (mis. -35 dB)\n"
            "• Kurangi min silence (mis. 0.5 detik)\n"
            "• Kalau transisi nyambung, auto-detect memang susah.",
        )

    def _on_error(self, msg):
        self.progress.stop()
        self.log_write(f"\n✗ error: {msg}\n", "danger")
        self.set_status("error — see log", DANGER)
        messagebox.showerror("Error", msg)


if __name__ == "__main__":
    App().mainloop()
