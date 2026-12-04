import argparse
import json
import sqlite3
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
# Column and row determine the layout. Dependencies determine the arrows.
NODES = [
    ("brief", "Идея и бриф", "Аналитик · A1–A8", 0, 1, []),
    ("plan", "Технический план", "Разработчик и аналитик · B1–B7", 1, 1, ["brief"]),
    ("mechanic", "Кор-механика", "Разработчик · проверка на iPhone · C2–C4", 2, 0, ["plan"]),
    ("visual", "Стиль и анимации", "Визуальный агент · приёмка графики · C5–C8", 2, 1, ["plan"]),
    ("music", "Музыка", "Производство аудио по брифу", 2, 2, ["plan"]),
    ("level", "Первый уровень", "Агент уровней · D1–D7", 3, 0, ["mechanic"]),
    ("game", "Меню и все уровни", "Интеграция игры · C, D, E1", 4, 1, ["level","visual","music"]),
    ("qa", "Проверка игры", "Агент качества · E2–E8, G1–G7", 5, 1, ["game"]),
    ("ios", "Сборка iOS", "Unity и Xcode · F1–F5", 6, 0, ["qa"]),
    ("android", "Сборка Android", "Unity и Android · F1–F5", 6, 2, ["qa"]),
    ("accept", "Приёмка игры", "Владелец продукта · H1–H8", 7, 1, ["ios","android"]),
]
def connect():
    db = sqlite3.connect(ROOT / "progress.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, run TEXT, stage TEXT, status TEXT, note TEXT,
        artifact TEXT, at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')))""")
    return db

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    event = sub.add_parser("event")
    event.add_argument("--run", required=True)
    event.add_argument("--stage", choices=[n[0] for n in NODES], required=True)
    event.add_argument("--status", choices=["active","review","blocked","done","rework"], required=True)
    event.add_argument("--note", required=True)
    event.add_argument("--artifact", default="")
    args = parser.parse_args()
    if args.cmd == "serve":
        from server import serve
        serve(NODES)
    else:
        if not args.run.strip() or not args.note.strip():
            parser.error("Нужны название запуска и описание события.")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='runs'").fetchone() and db.execute("SELECT 1 FROM runs WHERE id=? OR title=?", (args.run,args.run)).fetchone():
                parser.error("Этот запуск управляется ядром. Открой карточку запуска.")
            db.execute("INSERT INTO events(run,stage,status,note,artifact) VALUES(?,?,?,?,?)",
                       (args.run,args.stage,args.status,args.note,args.artifact))
