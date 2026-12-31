"""Модели SQLAlchemy с ключами UUIDv7. Переносит данные прежней версии

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from advanced_alchemy.mixins.uuid import uuid7
from advanced_alchemy.types import GUID, DateTimeUTC
from alembic import op

from ping2offer.migrations.legacy import DDL, TABLES

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Порядок строк сохраняется: по UUIDv7 сортируются каталог медалей и разбор ошибок.
UPGRADE_DATA = (
    "INSERT INTO setting(id,key,value) SELECT uuid7(), k, v FROM settings",
    """
    INSERT INTO person(id,telegram_id,alias,step,revision,created_at,updated_at)
    SELECT uuid7(), id, alias, step, revision, t, t
    FROM (SELECT *, datetime(coalesce(joined,unixepoch()),'unixepoch') AS t FROM people ORDER BY id)
    """,
    "INSERT INTO medal(id,topic,title,task) SELECT uuid7(), topic, title, task FROM medals ORDER BY id",
    """
    INSERT INTO job(id,person_id,title,visible,token)
    SELECT uuid7(), p.id, j.title, j.visible, j.token FROM jobs j JOIN person p ON p.telegram_id=j.person
    """,
    """
    INSERT INTO earned_medal(id,person_id,medal_id,shared,created_at,updated_at)
    SELECT uuid7(), p.id, m.id,
      EXISTS(SELECT 1 FROM shares s WHERE s.person=e.person AND s.medal=e.medal),
      datetime(coalesce(e.at,unixepoch()),'unixepoch'), datetime(coalesce(e.at,unixepoch()),'unixepoch')
    FROM earned e JOIN person p ON p.telegram_id=e.person
    JOIN medals old ON old.id=e.medal JOIN medal m ON m.topic=old.topic
    """,
    """
    INSERT INTO event(id,person_id,kind,detail,created_at,updated_at)
    SELECT uuid7(), p.id, e.kind,
      CASE WHEN e.kind='medal' THEN coalesce((SELECT lower(substr(h,1,8)||'-'||substr(h,9,4)||'-'||substr(h,13,4)
        ||'-'||substr(h,17,4)||'-'||substr(h,21)) FROM (SELECT hex(m.id) AS h FROM medals old
        JOIN medal m ON m.topic=old.topic WHERE old.id=CAST(e.detail AS INTEGER))), e.detail) ELSE e.detail END,
      datetime(coalesce(e.at,unixepoch()),'unixepoch'), datetime(coalesce(e.at,unixepoch()),'unixepoch')
    FROM events e JOIN person p ON p.telegram_id=e.person ORDER BY e.rowid
    """,
    """
    INSERT INTO badge(id,person_id,title)
    SELECT uuid7(), p.id, b.title FROM badges b JOIN person p ON p.telegram_id=b.person
    """,
    """
    INSERT INTO preferences(id,person_id,zone,pending,until_day,joined_day,muted,last_send,attempt,tries)
    SELECT uuid7(), p.id, zone, pending, until_day, joined_day, muted, last_send, coalesce(attempt,0),
      coalesce(tries,0)
    FROM prefs JOIN person p ON p.telegram_id=prefs.person
    """,
    """
    INSERT INTO question(id,person_id,kind,period,slot,section,number,token,body,choice,correct,xp,streak,answered)
    SELECT uuid7(), p.id, kind, period, slot, section, question, token, body, choice, correct, xp, streak, answered
    FROM (SELECT * FROM quiz ORDER BY rowid) q JOIN person p ON p.telegram_id=q.person
    """,
    "INSERT INTO blitz_set(id,week,items) SELECT uuid7(), week, items FROM blitz_sets ORDER BY week",
    """
    INSERT INTO thanks(id,actor_id,helper_id,month)
    SELECT uuid7(), a.id, h.id, g.month FROM gratitude g
    JOIN person a ON a.telegram_id=g.actor JOIN person h ON h.telegram_id=g.helper
    """,
    """
    INSERT INTO milestone(id,person_id,event,day)
    SELECT uuid7(), p.id, m.event, m.day FROM milestones m JOIN person p ON p.telegram_id=m.person
    """,
    """
    INSERT INTO interview(id,person_id,month,n)
    SELECT uuid7(), p.id, i.month, i.n FROM interviews i JOIN person p ON p.telegram_id=i.person
    """,
    """
    INSERT INTO nomination(id,person_id,month,kind,xp)
    SELECT uuid7(), p.id, n.month, n.kind, n.xp FROM nominations n JOIN person p ON p.telegram_id=n.person
    """,
)

DOWNGRADE_DATA = (
    "INSERT INTO settings(k,v) SELECT key, value FROM setting",
    """
    INSERT INTO people(id,alias,step,revision,joined)
    SELECT telegram_id, alias, step, revision, unixepoch(created_at) FROM person
    """,
    "INSERT INTO medals(topic,title,task) SELECT topic, title, task FROM medal ORDER BY id",
    """
    INSERT INTO jobs(person,title,visible,token)
    SELECT p.telegram_id, j.title, j.visible, j.token FROM job j JOIN person p ON p.id=j.person_id
    """,
    """
    INSERT INTO earned(person,medal,at)
    SELECT p.telegram_id, old.id, unixepoch(e.created_at) FROM earned_medal e JOIN person p ON p.id=e.person_id
    JOIN medal m ON m.id=e.medal_id JOIN medals old ON old.topic=m.topic
    """,
    """
    INSERT INTO shares(person,medal)
    SELECT p.telegram_id, old.id FROM earned_medal e JOIN person p ON p.id=e.person_id
    JOIN medal m ON m.id=e.medal_id JOIN medals old ON old.topic=m.topic WHERE e.shared
    """,
    """
    INSERT INTO events(person,kind,detail,at)
    SELECT p.telegram_id, e.kind,
      CASE WHEN e.kind='medal' THEN coalesce((SELECT CAST(old.id AS TEXT) FROM medal m
        JOIN medals old ON old.topic=m.topic WHERE hex(m.id)=upper(replace(e.detail,'-',''))), e.detail)
        ELSE e.detail END,
      unixepoch(e.created_at)
    FROM event e JOIN person p ON p.id=e.person_id ORDER BY e.id
    """,
    "INSERT INTO badges(person,title) SELECT p.telegram_id, b.title FROM badge b JOIN person p ON p.id=b.person_id",
    """
    INSERT INTO prefs(person,zone,pending,until_day,joined_day,muted,last_send,attempt,tries)
    SELECT p.telegram_id, zone, pending, until_day, joined_day, muted, last_send, attempt, tries
    FROM preferences JOIN person p ON p.id=preferences.person_id
    """,
    """
    INSERT INTO quiz(person,kind,period,slot,section,question,token,body,choice,correct,xp,streak,answered)
    SELECT p.telegram_id, kind, period, slot, section, number, token, body, choice, correct, xp, streak, answered
    FROM question q JOIN person p ON p.id=q.person_id ORDER BY q.id
    """,
    "INSERT INTO blitz_sets(week,items) SELECT week, items FROM blitz_set",
    """
    INSERT INTO gratitude(actor,helper,month)
    SELECT a.telegram_id, h.telegram_id, t.month FROM thanks t
    JOIN person a ON a.id=t.actor_id JOIN person h ON h.id=t.helper_id
    """,
    """
    INSERT INTO milestones(person,event,day)
    SELECT p.telegram_id, m.event, m.day FROM milestone m JOIN person p ON p.id=m.person_id
    """,
    """
    INSERT INTO interviews(person,month,n)
    SELECT p.telegram_id, i.month, i.n FROM interview i JOIN person p ON p.id=i.person_id
    """,
    """
    INSERT INTO nominations(person,month,kind,xp)
    SELECT p.telegram_id, n.month, n.kind, n.xp FROM nomination n JOIN person p ON p.id=n.person_id
    """,
)

# Дочерние таблицы идут раньше тех, на которые ссылаются.
NEW_TABLES = (
    "thanks",
    "question",
    "preferences",
    "nomination",
    "milestone",
    "job",
    "interview",
    "event",
    "earned_medal",
    "badge",
    "setting",
    "medal",
    "person",
    "blitz_set",
)


def upgrade() -> None:
    op.create_table(
        "blitz_set",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("week", sa.String(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_blitz_set")),
        sa.UniqueConstraint("week", name=op.f("uq_blitz_set_week")),
    )
    op.create_table(
        "medal",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("topic", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("task", sa.String(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medal")),
        sa.UniqueConstraint("topic", name=op.f("uq_medal_topic")),
    )
    op.create_table(
        "person",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("alias", sa.String(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.Column("created_at", DateTimeUTC(timezone=True), nullable=False),
        sa.Column("updated_at", DateTimeUTC(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_person")),
        sa.UniqueConstraint("telegram_id", name=op.f("uq_person_telegram_id")),
    )
    with op.batch_alter_table("person", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_person_step"), ["step"], unique=False)
    op.create_table(
        "setting",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_setting")),
        sa.UniqueConstraint("key", name=op.f("uq_setting_key")),
    )
    op.create_table(
        "badge",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_badge_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_badge")),
        sa.UniqueConstraint("person_id", "title", name=op.f("uq_badge_person_id")),
    )
    op.create_table(
        "earned_medal",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("medal_id", GUID(length=16), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.Column("created_at", DateTimeUTC(timezone=True), nullable=False),
        sa.Column("updated_at", DateTimeUTC(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["medal_id"], ["medal.id"], name=op.f("fk_earned_medal_medal_id_medal")),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_earned_medal_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_earned_medal")),
        sa.UniqueConstraint("person_id", "medal_id", name=op.f("uq_earned_medal_person_id")),
    )
    op.create_table(
        "event",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("detail", sa.String(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.Column("created_at", DateTimeUTC(timezone=True), nullable=False),
        sa.Column("updated_at", DateTimeUTC(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_event_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event")),
    )
    with op.batch_alter_table("event", schema=None) as batch_op:
        batch_op.create_index("ix_event_person_id", ["person_id"], unique=False)
    op.create_table(
        "interview",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("month", sa.String(), nullable=False),
        sa.Column("n", sa.Integer(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.CheckConstraint("n >= 0", name=op.f("ck_interview_n_not_negative")),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_interview_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview")),
        sa.UniqueConstraint("person_id", "month", name=op.f("uq_interview_person_id")),
    )
    op.create_table(
        "job",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("visible", sa.Boolean(), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_job_person_id_person"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
        sa.UniqueConstraint("person_id", name=op.f("uq_job_person_id")),
    )
    op.create_table(
        "milestone",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("event", sa.String(), nullable=False),
        sa.Column("day", sa.String(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_milestone_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_milestone")),
        sa.UniqueConstraint("person_id", "event", name=op.f("uq_milestone_person_id")),
    )
    op.create_table(
        "nomination",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("month", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("xp", sa.Integer(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_nomination_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nomination")),
        sa.UniqueConstraint("person_id", "month", "kind", name=op.f("uq_nomination_person_id")),
    )
    with op.batch_alter_table("nomination", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_nomination_month"), ["month"], unique=False)
    op.create_table(
        "preferences",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("zone", sa.String(), nullable=False),
        sa.Column("pending", sa.String(), nullable=True),
        sa.Column("until_day", sa.String(), nullable=True),
        sa.Column("joined_day", sa.String(), nullable=True),
        sa.Column("muted", sa.Integer(), nullable=False),
        sa.Column("last_send", sa.String(), nullable=True),
        sa.Column("attempt", sa.BigInteger(), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_preferences_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preferences")),
        sa.UniqueConstraint("person_id", name=op.f("uq_preferences_person_id")),
    )
    op.create_table(
        "question",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("period", sa.String(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("choice", sa.Integer(), nullable=True),
        sa.Column("correct", sa.Integer(), nullable=True),
        sa.Column("xp", sa.Integer(), nullable=True),
        sa.Column("streak", sa.Integer(), nullable=True),
        sa.Column("answered", sa.String(), nullable=True),
        sa.Column("person_id", GUID(length=16), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name=op.f("fk_question_person_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question")),
        sa.UniqueConstraint("person_id", "kind", "period", "slot", name=op.f("uq_question_person_id")),
        sa.UniqueConstraint("token", name=op.f("uq_question_token")),
    )
    with op.batch_alter_table("question", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_question_answered"), ["answered"], unique=False)
    op.create_table(
        "thanks",
        sa.Column("id", GUID(length=16), nullable=False),
        sa.Column("actor_id", GUID(length=16), nullable=False),
        sa.Column("helper_id", GUID(length=16), nullable=False),
        sa.Column("month", sa.String(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["person.id"], name=op.f("fk_thanks_actor_id_person"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["helper_id"], ["person.id"], name=op.f("fk_thanks_helper_id_person"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_thanks")),
        sa.UniqueConstraint("actor_id", "helper_id", "month", name=op.f("uq_thanks_actor_id")),
    )
    with op.batch_alter_table("thanks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_thanks_helper_id"), ["helper_id"], unique=False)

    op.get_bind().connection.driver_connection.create_function("uuid7", 0, lambda: uuid7().bytes)
    for statement in UPGRADE_DATA:
        op.execute(sa.text(statement))
    for table in reversed(TABLES):
        op.drop_table(table)


def downgrade() -> None:
    for statement in DDL:
        op.execute(statement)
    for statement in DOWNGRADE_DATA:
        op.execute(sa.text(statement))
    for table in NEW_TABLES:
        op.drop_table(table)
