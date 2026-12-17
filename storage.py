from pathlib import Path
import sys, sqlite3, hashlib, hmac
from datetime import date
from urllib.parse import urlsplit

ROOT = (
    Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
)
PENDING, PUBLIC, REFUSED, HIDDEN, ARCHIVE = (
    "На модерации",
    "Опубликовано",
    "Отклонено",
    "Снято с публикации",
    "Архивное",
)
STATES = [PENDING, PUBLIC, REFUSED, HIDDEN, ARCHIVE]
RESULTS = ["Записался", "Участвовал", "Победитель", "Отменено"]
GUEST, STUDENT, TUTOR, MOD, ADMIN = (
    "Гость",
    "Студент",
    "Куратор",
    "Модератор",
    "Администратор",
)


def digest(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 200000
    ).hex()


def require(
    condition, message="Действие недоступно для вашей роли. Вернитесь к списку."
):
    if not condition:
        raise ValueError(message)


class Store:
    def __init__(self, path=ROOT / "events.db"):
        self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys=on")
        self.db.execute("select id from events limit 1")
        self.logout()

    def logout(self):
        self.user = {"id": None, "role": GUEST, "name": GUEST, "group_id": None}

    @property
    def role(self):
        return self.user["role"]

    def query(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()

    def login(self, login, password):
        self.logout()
        require(login.strip() and password, "Введите логин и пароль.")
        row = self.db.execute(
            "SELECT * FROM users WHERE login=?", (login.strip(),)
        ).fetchone()
        require(
            row and hmac.compare_digest(row["hash"], digest(password, row["salt"])),
            "Неверный логин или пароль. Повторите ввод.",
        )
        self.user = dict(row)

    def events(self):
        where = "1"
        params = ()
        if self.role == GUEST:
            where = "e.status IN ('Опубликовано','Архивное')"
        if self.role == STUDENT:
            where = "(e.status IN ('Опубликовано','Архивное') OR e.author_id=?)"
            params = (self.user["id"],)
        if self.role == TUTOR:
            where = "(e.status IN ('Опубликовано','Архивное') OR e.author_id=? OR (u.role='Студент' AND u.group_id=?))"
            params = (self.user["id"], self.user["group_id"])
        return self.query(
            f"""SELECT e.*,t.name kind,u.name author,u.role author_role,u.group_id author_group,
  group_concat(g.name, ', ') targets,group_concat(g.id) ids
  FROM events e JOIN types t ON t.id=e.type_id JOIN users u ON u.id=e.author_id
  JOIN audiences a ON a.event_id=e.id JOIN groups_list g ON g.id=a.group_id
  WHERE {where} GROUP BY e.id ORDER BY e.starts,e.id""",
            params,
        )

    def decisions(self, row):
        if row["status"] == PENDING and (
            self.role == MOD
            or (
                self.role == TUTOR
                and row["author_role"] == STUDENT
                and row["author_group"] == self.user["group_id"]
            )
        ):
            return [PUBLIC, REFUSED]
        if self.role == MOD:
            return {PUBLIC: [HIDDEN], HIDDEN: [PUBLIC], REFUSED: [PUBLIC]}.get(
                row["status"], []
            )
        return []

    def moderate(self, key, status):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = next((r for r in self.events() if r["id"] == key), None)
            require(row and status in self.decisions(row))
            self.db.execute("update events set status=? where id=?", (status, key))

    def save_event(
        self,
        key,
        title,
        kind,
        level,
        starts,
        ends,
        place,
        url,
        description,
        status,
        groups,
    ):
        require(self.role == ADMIN or (key is None and self.role in (TUTOR, STUDENT)))
        title = title.strip()
        require(0 < len(title) <= 200, "Введите название длиной от 1 до 200 символов.")
        require(
            place.strip() and groups, "Укажите место и выберите хотя бы одну группу."
        )
        require(
            date.fromisoformat(ends) >= date.fromisoformat(starts),
            "Дата окончания раньше начала. Исправьте даты.",
        )
        if url:
            try:
                valid = (
                    urlsplit(url).scheme in ("http", "https")
                    and urlsplit(url).hostname
                    and not any(c.isspace() for c in url)
                )
            except ValueError:
                valid = False
            require(
                valid, "Введите адрес с http:// или https:// либо оставьте поле пустым."
            )
        status = {STUDENT: PENDING, TUTOR: PUBLIC}.get(self.role, status)
        data = (
            title,
            kind,
            level,
            starts,
            ends,
            place.strip(),
            url,
            description,
            status,
        )
        with self.db:
            if key is None:
                key = self.db.execute(
                    """INSERT INTO events(title,type_id,level,starts,ends,place,url,description,status,author_id)
    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (*data, self.user["id"]),
                ).lastrowid
            else:
                self.db.execute(
                    "UPDATE events SET title=?,type_id=?,level=?,starts=?,ends=?,place=?,url=?,description=?,status=? WHERE id=?",
                    (*data, key),
                )
                self.db.execute("DELETE FROM audiences WHERE event_id=?", (key,))
            self.db.executemany(
                "INSERT INTO audiences VALUES(?,?)", [(key, g) for g in groups]
            )
        return key

    def signup(self, key):
        require(self.role == STUDENT)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            require(
                self.query(
                    "SELECT 1 FROM events JOIN audiences ON event_id=id WHERE id=? AND status=? AND ends>=? AND group_id=?",
                    (key, PUBLIC, date.today().isoformat(), self.user["group_id"]),
                ),
                "Запись доступна только для вашей группы до окончания опубликованного события.",
            )
            self._write(
                None,
                key,
                self.user["id"],
                date.today().isoformat(),
                RESULTS[0],
                False,
                "",
            )

    def applications(self):
        require(self.role in (ADMIN, TUTOR))
        sql = """SELECT p.*,e.title,u.name student,g.name cohort FROM applications p JOIN events e ON p.event_id=e.id JOIN users u ON p.student_id=u.id JOIN groups_list g ON g.id=u.group_id"""
        if self.role == TUTOR:
            return self.query(
                sql + " WHERE u.group_id=? ORDER BY p.id DESC", (self.user["group_id"],)
            )
        return self.query(sql + " ORDER BY p.id DESC")

    def save_application(self, key, event, student, day, status, certificate, comment):
        require(self.role == ADMIN)
        with self.db:
            self._write(key, event, student, day, status, certificate, comment)

    def _write(self, key, event, student, day, status, certificate, comment):
        require(
            self.query("select 1 from users where id=? and role='Студент'", (student,)),
            "Выберите студента.",
        )
        require(
            not self.query(
                "SELECT 1 FROM applications WHERE event_id=? AND student_id=? AND id<>?",
                (event, student, key or -1),
            ),
            "Заявка уже существует. Обратитесь к администратору для изменения.",
        )
        values = (event, student, day, status, int(certificate), comment)
        if key is None:
            self.db.execute("INSERT INTO applications VALUES(NULL,?,?,?,?,?,?)", values)
        else:
            self.db.execute(
                "UPDATE applications SET event_id=?,student_id=?,registered=?,status=?,certificate=?,comment=? WHERE id=?",
                (*values, key),
            )

    def delete(self, key, application=False):
        require(self.role == ADMIN)
        with self.db:
            if application:
                self.db.execute("delete from applications where id=?", (key,))
            else:
                require(
                    not self.query(
                        "select 1 from applications where event_id=?", (key,)
                    ),
                    "У события есть заявки. Удаление запрещено. Можно перевести событие в архив.",
                )
                self.db.execute("delete from events where id=?", (key,))
