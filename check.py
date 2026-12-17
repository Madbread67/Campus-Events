from main import *
from tempfile import TemporaryDirectory
import shutil
from datetime import timedelta
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFontDatabase
import os
from pathlib import Path


def denied(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Операция должна быть запрещена")


def run(folder):
    path = folder / "test.db"
    shutil.copy(ROOT / "events.db", path)
    store = Store(path)
    restored = sqlite3.connect(":memory:")
    restored.executescript((ROOT / "events.sql").read_text(encoding="utf8"))
    for (table,) in restored.execute(
        "select name from sqlite_master where type='table'"
    ):
        sql = f"select * from {table} order by rowid"
        assert restored.execute(sql).fetchall() == list(map(tuple, store.query(sql)))
    assert not restored.execute("pragma foreign_key_check").fetchall()
    restored.close()
    print("SQL OK")
    app = application()
    if os.name == "nt" and app.platformName() == "offscreen":
        for font in (Path(os.environ["WINDIR"]) / "Fonts").glob("times*.ttf"):
            QFontDatabase.addApplicationFont(str(font))
    win = Window(store)
    win.show()

    def snap(n, w=win):
        app.processEvents()
        if "--shots" in sys.argv:
            assert w.grab().save(str(ROOT / "screenshots" / f"{n:02}.png"))

    def login(name):
        win.logout()
        win.login.setText(name)
        win.password.setText("demo")
        win.enter()
        app.processEvents()

    def message(n, yes=False):
        def close():
            box = app.activeModalWidget()
            assert isinstance(box, QMessageBox)
            if n:
                snap(n, box)
            if yes:
                box.button(QMessageBox.StandardButton.Yes).click()
            else:
                box.accept()

        QTimer.singleShot(60, close)

    snap(1)
    message(2)
    win.enter()
    denied(lambda: store.login("admin", "bad"))
    win.guest.click()
    snap(3)
    assert all(r["status"] in (PUBLIC, ARCHIVE) for r in win.rows)
    denied(store.applications)
    denied(lambda: store.delete(1))
    login("student")
    snap(4)
    win.sort.setCurrentIndex(1)
    win.kind.setCurrentIndex(1)
    win.search.setText("олимпиада ИСП")
    assert len(win.rows) >= 2 and win.rows[0]["starts"] >= win.rows[-1]["starts"]
    snap(5)
    win.reset()
    future = date.today() + timedelta(days=40)
    form = Form(win)
    form.title.setText("Клуб настольных игр")
    form.place.setText("Аудитория 305")
    form.groups.item(0).setSelected(True)
    form.start.setDate(QDate.currentDate().addDays(40))
    form.end.setDate(form.start.date())
    form.show()
    snap(6, form)
    form.save()
    win.show_list()
    key = max(r["id"] for r in win.rows)
    assert next(r for r in win.rows if r["id"] == key)["status"] == PENDING
    denied(lambda: store.moderate(key, PUBLIC))
    login("curator2")
    denied(lambda: store.moderate(key, PUBLIC))
    assert all(r["id"] != key for r in win.rows)
    login("curator")
    snap(7)

    def decide():
        dialog = app.activeModalWidget()
        snap(8, dialog)
        next(
            b for b in dialog.findChildren(QPushButton) if b.text() == "Опубликовать"
        ).click()
        message(None)

    QTimer.singleShot(60, decide)
    win.open_row(next(i for i, r in enumerate(win.rows) if r["id"] == key), 0)
    assert any(r["id"] == key and r["status"] == PUBLIC for r in win.rows)
    win.show_list(True)
    assert all(r["cohort"] == "ИСП-23" for r in win.rows)
    snap(9)
    denied(lambda: store.delete(1, True))
    args = [
        "Кружок",
        1,
        "Локальный",
        future.isoformat(),
        future.isoformat(),
        "Холл",
        "",
        "",
        PENDING,
        [1, 2],
    ]
    own = store.save_event(None, *args)
    assert next(r for r in store.events() if r["id"] == own)["status"] == PUBLIC
    login("student2")
    denied(lambda: store.signup(key))
    login("student")

    def join_event():
        dialog = app.activeModalWidget()
        snap(19, dialog)
        next(
            b for b in dialog.findChildren(QPushButton) if b.text() == "Записаться"
        ).click()
        message(20)

    QTimer.singleShot(60, join_event)
    win.open_row(next(i for i, r in enumerate(win.rows) if r["id"] == key), 0)
    assert store.query("select 1 from applications where event_id=?", (key,))
    denied(lambda: store.signup(key))
    login("moderator")
    snap(10)
    store.moderate(key, HIDDEN)
    win.show_list()
    snap(11)
    store.moderate(key, PUBLIC)
    store.moderate(3, REFUSED)
    denied(lambda: store.delete(2))
    print("Roles and moderation OK")
    login("admin")
    snap(12)
    form = Form(win, next(r for r in win.rows if r["id"] == key))
    form.show()
    snap(13, form)
    form.end.setDate(form.start.date().addDays(-1))
    message(14)
    form.save()
    assert form.isVisible()
    form.end.setDate(form.start.date())
    form.title.setText("Клуб игр")
    form.save()
    assert next(r for r in store.events() if r["id"] == key)["title"] == "Клуб игр"
    denied(lambda: store.save_event(None, "x" * 201, *args[1:]))
    denied(lambda: store.delete(key))
    store.delete(own)
    win.show_list(True)
    snap(15)
    form = Form(win, application=True)
    form.show()
    form.event_box.setCurrentIndex(form.event_box.findData(1))
    form.student.setCurrentIndex(form.student.findData(1))
    snap(16, form)
    form.save()
    win.show_list(True)
    assert len(win.rows) == 6
    form = Form(win, win.rows[0], True)
    form.cert.setChecked(True)
    form.status.setCurrentIndex(2)
    form.comment.setPlainText("Диплом первой степени")
    form.show()
    snap(17, form)
    form.save()
    win.show_list(True)
    assert win.rows[0]["certificate"] == 1
    form = Form(win, win.rows[0], True)
    form.show()
    message(18, True)
    form.delete()
    assert len(store.applications()) == 5
    win.logout()
    assert store.role == GUEST and not win.password.text()
    assert store.query("pragma integrity_check")[0][0] == "ok" and not store.query(
        "pragma foreign_key_check"
    )
    win.close()
    store.db.close()
    print("Events, applications, integrity OK")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        run(Path(folder))
