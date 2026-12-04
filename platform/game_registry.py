import argparse
import json
import re
import unicodedata


def reserve(db, title):
    slug = re.sub(r'[^\w]+', '_', unicodedata.normalize('NFKC', title).casefold()).strip('_') or 'игра'
    base = slug[:60].strip('_')
    alias = base
    number = 1
    while alias in ('new_game', 'games') or db.execute('SELECT 1 FROM games WHERE alias=?', (alias,)).fetchone():
        number += 1
        alias = f'{base}_{number}'
    db.execute('INSERT INTO games(alias,title) VALUES(?,?)', (alias,title))
    return alias


def setup(db):
    db.execute('CREATE TABLE IF NOT EXISTS games(alias TEXT PRIMARY KEY,title TEXT NOT NULL,chat TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS game_runs(run TEXT PRIMARY KEY,alias TEXT NOT NULL)')
    for row in db.execute('SELECT * FROM runs WHERE id NOT IN (SELECT run FROM game_runs) ORDER BY rowid').fetchall():
        prior=db.execute('SELECT alias FROM games WHERE title=? ORDER BY rowid LIMIT 1',(row['title'],)).fetchone()
        alias=prior[0] if prior else reserve(db,row['title'])
        db.execute('INSERT INTO game_runs VALUES(?,?)',(row['id'],alias))


def main():
    import engine
    parser=argparse.ArgumentParser()
    parser.add_argument('command', choices=['reserve','list','show','bind'])
    parser.add_argument('value',nargs='?')
    parser.add_argument('chat',nargs='?')
    args=parser.parse_args()
    with engine.connection(True) as db:
        setup(db)
        if args.command=='reserve':
            if not args.value or not args.value.strip():parser.error('Название обязательно')
            print(reserve(db,args.value.strip()));return
        alias=(args.value or '').lstrip('/').casefold()
        if args.command=='bind':
            if not args.chat:parser.error('Нужен ID чата')
            if not db.execute('UPDATE games SET chat=? WHERE alias=? AND (chat IS NULL OR chat=?)',(args.chat,alias,args.chat)).rowcount:parser.error('Имя неизвестно или уже связано с другим чатом.')
        rows=db.execute("""SELECT g.*, (SELECT gr.run FROM game_runs gr JOIN runs r ON r.id=gr.run
             WHERE gr.alias=g.alias ORDER BY r.rowid DESC LIMIT 1) AS run FROM games g
             WHERE ?='list' OR g.alias=? ORDER BY g.rowid""",(args.command,alias)).fetchall()
        if not rows:parser.error('Игра не найдена')
        print(json.dumps([dict(row) for row in rows],ensure_ascii=False))


if __name__=='__main__':main()
