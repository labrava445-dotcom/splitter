# 🎵 SPLITTER — Auto Track Cutter

A desktop GUI app to automatically split audio/video files into separate tracks based on silence detection. Built with Python + Tkinter, powered by FFmpeg.

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python)
![FFmpeg](https://img.shields.io/badge/FFmpeg-required-green?logo=ffmpeg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

---

## ✨ Features

- 🔍 **Auto silence detection** — uses FFmpeg's `silencedetect` filter to find cut points
- ✂️ **Smart splitting** — cuts at midpoint of silence for cleaner transitions
- 🎛️ **Adjustable parameters** — noise threshold, min silence duration, min track length, etc.
- 📁 **Auto output folder** — named after the input file, no overwriting
- 🔄 **Re-encode or stream copy** — choose between accurate cuts or fast copy
- 🎧 **Output formats** — MP3, M4A, WAV
- 📋 **Live detection log** — shows FFmpeg output and cut boundaries in real time
- 🖤 **Dark UI** — clean dark theme with Consolas font

---

## 📋 Requirements

- Python **3.8+**
- [FFmpeg](https://ffmpeg.org/download.html) installed and available in your system `PATH`
  - Both `ffmpeg` and `ffprobe` must be accessible

### Python dependencies

Only the standard library is used — **no pip install needed!**

| Module | Source |
|--------|--------|
| `tkinter` | Python stdlib |
| `os`, `re`, `subprocess`, `threading` | Python stdlib |

---

## 🚀 Installation & Usage

### 1. Clone the repository

```bash
git clone https://github.com/labrava445-dotcom/splitter.git
cd splitter
```

### 2. Install FFmpeg

**Windows:**
```
winget install ffmpeg
```
Or download from https://ffmpeg.org/download.html and add to PATH.

**macOS:**
```bash
brew install ffmpeg
```

**Linux:**
```bash
sudo apt install ffmpeg
```

### 3. Run the app

```bash
python splitter_gui.py
```

---

## 🎛️ Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| Noise threshold | `-30 dB` | Audio level considered as "silence" |
| Min silence duration | `0.8s` | Minimum silence length to be a cut point |
| Min gap between cuts | `1.0s` | Merges boundaries that are too close |
| Min track length | `30s` | Segments shorter than this are skipped |
| Output format | `mp3` | Output file format: `mp3`, `m4a`, or `wav` |
| Re-encode | `on` | Re-encode for accurate cuts (slower but precise) |

---

## 📂 Output

Tracks are saved in a folder named after the input file:
```
output_auto/
└── my_audio/
    ├── 01 - my_audio.mp3
    ├── 02 - my_audio.mp3
    └── 03 - my_audio.mp3
```

If the folder already exists, it auto-increments: `my_audio (2)`, `my_audio (3)`, etc.

---

## 🐛 Troubleshooting

**"FFmpeg/FFprobe tidak ditemukan"**  
→ FFmpeg is not in your PATH. Install it and restart your terminal.

**"Tidak ada segmen valid"**  
→ No segments met the minimum track length. Lower the `Min track length` value.

**"Tidak ditemukan silence"**  
→ Try lowering the noise threshold (e.g. `-35 dB`) or reducing min silence duration (e.g. `0.5s`).

---

## 📄 License

MIT License — feel free to use, modify, and distribute.
