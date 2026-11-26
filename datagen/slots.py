"""Generic slot values for template expansion (no personal data)."""
from __future__ import annotations

import random

APPS = [
    "Notepad", "Calculator", "Paint", "File Explorer", "Settings", "Task Manager", "Command Prompt",
    "Google Chrome", "Microsoft Edge", "Firefox", "Brave", "Opera", "Spotify", "VLC media player", "Discord",
    "Slack", "Microsoft Teams", "Zoom", "WhatsApp", "Telegram", "Skype", "Signal", "Microsoft Word",
    "Microsoft Excel", "Microsoft PowerPoint", "Microsoft Outlook", "OneNote", "OneDrive", "Visual Studio Code",
    "Visual Studio", "PyCharm", "IntelliJ IDEA", "Android Studio", "Git Bash", "Windows Terminal", "PowerShell",
    "Postman", "Docker Desktop", "Steam", "Epic Games Launcher", "OBS Studio", "Audacity", "GIMP", "Blender",
    "Adobe Photoshop", "Adobe Acrobat", "Adobe Premiere Pro", "Figma", "Notion", "Obsidian", "Evernote",
    "Snipping Tool", "Photos", "Camera", "Clock", "Calendar", "Mail", "Microsoft Store", "Xbox", "Weather",
    "Maps", "Sticky Notes", "Media Player", "Voice Recorder", "Remote Desktop Connection", "WinRAR", "7-Zip",
    "Anki", "Zotero", "MATLAB", "RStudio", "Jupyter Notebook", "Anaconda Navigator", "Arduino IDE", "Unity Hub",
    "Canva", "Netflix", "Prime Video", "YouTube Music", "Amazon Music", "iTunes", "Thunderbird", "Dropbox",
    "Google Drive", "Bitwarden", "1Password", "TeamViewer", "AnyDesk", "FileZilla", "PuTTY", "WinSCP", "Cursor",
    "Sublime Text", "Notepad++", "LibreOffice Writer", "Microsoft To Do", "Copilot", "Paint 3D", "Clipchamp",
]
FOLDERS = [
    "Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "projects", "college", "assignments",
    "semester 7", "lab reports", "notes", "screenshots", "wallpapers", "resume", "invoices", "receipts",
    "photos 2025", "trip photos", "music production", "code", "github", "experiments", "datasets", "thesis",
    "research papers", "lecture slides", "exam prep", "internship", "work", "taxes", "bills", "recordings",
    "podcasts", "games", "mods", "backups", "old stuff", "archive", "drafts", "templates", "design assets",
    "fonts", "videos to edit", "cloud computing", "machine learning", "operating systems", "networks",
    "database project", "final year project", "hackathon", "certificates", "scans", "ebooks", "movies",
]
FILES = [
    "resume.pdf", "cover letter.docx", "budget.xlsx", "notes.txt", "todo.txt", "report final.pdf",
    "lab report 3.docx", "assignment 2.pdf", "presentation.pptx", "project proposal.docx", "invoice march.pdf",
    "meeting notes.docx", "grocery list.txt", "timetable.png", "holiday photo.jpg", "screenshot 12.png",
    "song draft.mp3", "lecture 5 slides.pdf", "thesis draft v2.docx", "data analysis.ipynb", "main.py",
    "index.html", "readme.md", "expenses 2025.xlsx", "passport scan.pdf", "marksheet.pdf", "offer letter.pdf",
    "rent agreement.pdf", "birthday video.mp4", "podcast episode 4.mp3", "design mockup.fig", "logo.png",
    "contract.pdf", "syllabus.pdf", "question paper.pdf", "answers.docx", "recipe.txt", "workout plan.xlsx",
    "travel itinerary.pdf", "flight ticket.pdf", "bank statement.pdf", "salary slip.pdf", "certificate.pdf",
    "research paper.pdf", "dataset.csv", "results.csv", "model weights.pt", "config.yaml", "script.ps1",
]
URLS = [
    "youtube.com", "gmail.com", "github.com", "wikipedia.org", "stackoverflow.com", "reddit.com", "amazon.in",
    "netflix.com", "linkedin.com", "twitter.com", "chat.openai.com", "claude.ai", "drive.google.com",
    "docs.google.com", "news.ycombinator.com", "bbc.com", "weather.com", "maps.google.com", "spotify.com",
    "leetcode.com", "kaggle.com", "arxiv.org", "coursera.org", "udemy.com", "medium.com", "notion.so",
]
QUERIES = [
    "best pizza near me", "how to center a div", "python list comprehension", "weather tomorrow",
    "cricket score", "nearest pharmacy", "convert pdf to word", "dijkstra algorithm", "news today",
    "cheap flights to goa", "how to make pasta", "linear regression explained", "kubernetes tutorial",
    "movie showtimes", "translate hello to french", "exchange rate dollar to rupee", "laptop deals",
    "how to tie a tie", "symptoms of flu", "football results", "latest iphone price", "learn guitar chords",
]
TEXTS = [
    "hello world", "thank you so much", "see you tomorrow", "on my way", "meeting at 5 pm",
    "please find the attached file", "happy birthday", "let me check and get back to you",
    "the quick brown fox", "my name is alex", "sounds good to me", "can we reschedule",
    "buy milk and eggs", "call mom tonight", "submit the assignment by friday", "good morning everyone",
]
KEYS = ["ctrl+c", "ctrl+v", "ctrl+z", "ctrl+s", "ctrl+a", "ctrl+t", "ctrl+shift+t", "alt+tab", "win+d",
        "ctrl+f", "ctrl+p", "f5", "esc", "enter", "ctrl+n", "win+e", "ctrl+shift+esc", "volume up",
        "volume down", "ctrl+plus", "ctrl+minus", "alt+f4", "ctrl+w", "delete"]
LABELS = ["tea", "pasta", "focus", "break", "laundry", "workout", "study", "meeting", "nap", "eggs", "pomodoro"]
REMINDERS = ["call mom", "drink water", "check the oven", "join the meeting", "take a break", "stand up",
             "submit the form", "take medicine", "reply to the email", "move the car", "start the download"]

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _TENS[t] + ("" if o == 0 else f" {_ONES[o]}")
    if n == 100:
        return "a hundred"
    h, r = divmod(n, 100)
    return f"{_ONES[h]} hundred" + (f" and {num_words(r)}" if r else "")


def _level(rng: random.Random) -> int:
    return rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100,
                       rng.randint(1, 99)])


def _minutes(rng: random.Random) -> int:
    return rng.choice([1, 2, 3, 5, 7, 10, 12, 15, 20, 25, 30, 40, 45, 50, 60, 90, 120, rng.randint(1, 180)])


def _strip_ext(name: str) -> str:
    return name.rsplit(".", 1)[0]


SLOT_FUNCS = {
    "app": lambda r: r.choice(APPS),
    "app2": lambda r: r.choice(APPS),
    "folder": lambda r: r.choice(FOLDERS),
    "file": lambda r: _strip_ext(r.choice(FILES)),
    "url": lambda r: r.choice(URLS),
    "query": lambda r: r.choice(QUERIES),
    "text": lambda r: r.choice(TEXTS),
    "keys": lambda r: r.choice(KEYS),
    "label": lambda r: r.choice(LABELS),
    "reminder": lambda r: r.choice(REMINDERS),
    "level": _level,
    "level2": _level,
    "minutes": _minutes,
}
INT_SLOTS = {"level", "level2", "minutes"}
