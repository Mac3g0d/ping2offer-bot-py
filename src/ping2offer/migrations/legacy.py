"""Схема версии на Node.js. Заморожена: на ней основаны миграции 0001 и 0002."""

TABLES = (
    "settings",
    "people",
    "medals",
    "jobs",
    "earned",
    "events",
    "badges",
    "shares",
    "prefs",
    "quiz",
    "blitz_sets",
    "gratitude",
    "milestones",
    "interviews",
    "nominations",
)

DDL = (
    """
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL)
    """,
    """
    CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, alias TEXT NOT NULL, step INTEGER NOT NULL DEFAULT -1,
      revision INTEGER NOT NULL DEFAULT 0, joined INTEGER DEFAULT(unixepoch()))
    """,
    """
    CREATE TABLE IF NOT EXISTS medals(id INTEGER PRIMARY KEY, topic TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
      task TEXT NOT NULL)
    """,
    """
    CREATE TABLE IF NOT EXISTS jobs(person INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
      title TEXT NOT NULL, visible INTEGER NOT NULL DEFAULT 0, token TEXT NOT NULL)
    """,
    """
    CREATE TABLE IF NOT EXISTS earned(person INTEGER REFERENCES people ON DELETE CASCADE,
      medal INTEGER REFERENCES medals, at INTEGER DEFAULT(unixepoch()), PRIMARY KEY(person,medal))
    """,
    """
    CREATE TABLE IF NOT EXISTS events(person INTEGER REFERENCES people ON DELETE CASCADE,
      kind TEXT, detail TEXT, at INTEGER DEFAULT(unixepoch()))
    """,
    """
    CREATE TABLE IF NOT EXISTS badges(person INTEGER REFERENCES people ON DELETE CASCADE,
      title TEXT, PRIMARY KEY(person,title))
    """,
    """
    CREATE TABLE IF NOT EXISTS shares(person INTEGER, medal INTEGER, PRIMARY KEY(person,medal),
      FOREIGN KEY(person,medal) REFERENCES earned(person,medal) ON DELETE CASCADE)
    """,
    """
    CREATE TABLE IF NOT EXISTS prefs(person INTEGER PRIMARY KEY REFERENCES people ON DELETE CASCADE,
      zone TEXT NOT NULL DEFAULT 'Europe/Moscow', pending TEXT, until_day TEXT, joined_day TEXT,
      muted INTEGER NOT NULL DEFAULT 0, last_send TEXT, attempt INTEGER DEFAULT 0, tries INTEGER DEFAULT 0)
    """,
    """
    CREATE TABLE IF NOT EXISTS quiz(person INTEGER REFERENCES people ON DELETE CASCADE,
      kind TEXT, period TEXT, slot INTEGER, section TEXT, question INTEGER, token TEXT UNIQUE, body TEXT,
      choice INTEGER, correct INTEGER, xp INTEGER, streak INTEGER, answered TEXT,
      PRIMARY KEY(person,kind,period,slot))
    """,
    """
    CREATE INDEX IF NOT EXISTS quiz_days ON quiz(answered,person)
    """,
    """
    CREATE TABLE IF NOT EXISTS blitz_sets(week TEXT PRIMARY KEY, items TEXT NOT NULL)
    """,
    """
    CREATE TABLE IF NOT EXISTS gratitude(actor INTEGER REFERENCES people ON DELETE CASCADE,
      helper INTEGER REFERENCES people ON DELETE CASCADE, month TEXT, PRIMARY KEY(actor,helper,month))
    """,
    """
    CREATE TABLE IF NOT EXISTS milestones(person INTEGER REFERENCES people ON DELETE CASCADE,
      event TEXT, day TEXT, PRIMARY KEY(person,event))
    """,
    """
    CREATE TABLE IF NOT EXISTS interviews(person INTEGER REFERENCES people ON DELETE CASCADE,
      month TEXT NOT NULL, n INTEGER NOT NULL CHECK(n>=0), PRIMARY KEY(person,month))
    """,
    """
    CREATE TABLE IF NOT EXISTS nominations(person INTEGER REFERENCES people ON DELETE CASCADE,
      month TEXT NOT NULL, kind TEXT NOT NULL, xp INTEGER NOT NULL, PRIMARY KEY(person,month,kind))
    """,
    """
    CREATE INDEX IF NOT EXISTS nomination_month ON nominations(month)
    """,
)
