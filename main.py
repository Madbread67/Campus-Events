import sys
import sqlite3
from datetime import date
from functools import wraps
from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt, QDate, QTranslator, QLibraryInfo
from PyQt6.QtGui import QIcon, QPixmap, QFont, QColor
from storage import (
    Store,
    ROOT,
    STATES,
    RESULTS,
    ADMIN,
    TUTOR,
    STUDENT,
    GUEST,
    MOD,
    ARCHIVE,
    PENDING,
    PUBLIC,
    REFUSED,
    HIDDEN,
)

STYLE = """
QWidget {font-family:"Times New Roman";font-size:17px;color:#152e32;background:#fff}
QLabel {background:transparent}
QFrame#top {border-bottom:4px solid #7FFF00}
QFrame#box {border:1px solid #c5d8d2;border-radius:14px}
QLabel#title {font-size:26px;font-weight:bold}
QLabel#note {color:#48635e}
QPushButton,QLineEdit,QComboBox,QDateEdit,QPlainTextEdit,QListWidget {border:1px solid #aec5bf;border-radius:6px;padding:6px 10px;min-height:22px}
QPushButton {font-weight:bold}
QPushButton#primary {background:#00FA9A;color:#0b3226}
QPushButton#remove {color:#ab3029}
QPushButton:hover,QPushButton#primary:hover {background:#7fff00}
QLineEdit:focus,QPlainTextEdit:focus {border:1px solid #2e8b57}
QTableWidget {border:none;gridline-color:white}
QHeaderView::section {background:#edf4f1;padding:9px;border:none;font-weight:bold}
QListWidget::item:selected {color:#142d28;background:#e8f4eb}
"""


def checked(method):
    @wraps(method)
    def safe(self, *args):
        try:
            return method(self, *args)
        except ValueError as exc:
            QMessageBox.warning(self, "Проверьте данные", str(exc))
        except sqlite3.Error as exc:
            QMessageBox.critical(
                self,
                "Ошибка базы данных",
                f"Проверьте доступ к events.db и обновите список.\n{exc}",
            )

    return safe


def label(text, kind=""):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(kind)
    return w


def button(text, action, style=""):
    w = QPushButton(text)
    w.setObjectName(style)
    w.setAutoDefault(False)
    w.clicked.connect(lambda: action())
    return w


def combo(items, current=None):
    w = QComboBox()
    for item in items:
        if isinstance(item, str):
            w.addItem(item, item)
        else:
            w.addItem(item[1], item[0])
    if current is not None:
        w.setCurrentIndex(w.findData(current))
    return w


def calendar(day):
    w = QDateEdit(QDate.fromString(day, "yyyy-MM-dd") if day else QDate.currentDate())
    w.setCalendarPopup(True)
    w.setDisplayFormat("dd.MM.yyyy")
    return w


def show_day(day):
    return date.fromisoformat(day).strftime("%d.%m.%Y")


def iso(w):
    return w.date().toString("yyyy-MM-dd")


def remove_prompt(parent):
    return (
        QMessageBox.question(
            parent,
            "Подтверждение удаления",
            "Удалить запись без возможности восстановления?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        == QMessageBox.StandardButton.Yes
    )


class Form(QDialog):
    def __init__(self, parent, row=None, application=False):
        super().__init__(parent)
        self.store = parent.store
        self.application = application
        data = dict(row or {})
        self.key = data.get("id")
        title = ("Редактирование " if row else "Добавление ") + (
            "заявки" if application else "события"
        )
        self.setWindowTitle(title)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.addWidget(
            label(title + (f"   ·   ID {self.key}" if row else ""), "title")
        )
        area = QScrollArea()
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        panel = QWidget()
        area.setWidget(panel)
        outer.addWidget(area)
        form = QFormLayout(panel)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setSpacing(9)
        role = self.store.role
        if application:
            self.event_box = combo(
                self.store.query(
                    "select id,title || ' · ' || starts from events order by starts"
                ),
                data.get("event_id"),
            )
            self.student = combo(
                self.store.query(
                    "select u.id,u.name || ' · ' || g.name from users u join groups_list g on u.group_id=g.id where role='Студент'"
                ),
                data.get("student_id"),
            )
            self.registered = calendar(data.get("registered"))
            self.status = combo(RESULTS, data.get("status"))
            self.cert = QCheckBox("Есть сертификат")
            self.cert.setChecked(bool(data.get("certificate")))
            self.comment = QPlainTextEdit(data.get("comment", ""))
            fields = [
                ("Событие", self.event_box),
                ("Студент", self.student),
                ("Регистрация", self.registered),
                ("Статус участия", self.status),
                ("", self.cert),
                ("Комментарий", self.comment),
            ]
        else:
            self.title = QLineEdit(data.get("title", ""))
            self.title.setPlaceholderText("Обязательное поле, до 200 символов")
            self.kind = combo(
                self.store.query("select * from types"), data.get("type_id")
            )
            self.level = combo(
                ["Локальный", "Региональный", "Всероссийский", "Международный"],
                data.get("level"),
            )
            self.start = calendar(data.get("starts"))
            self.end = calendar(data.get("ends"))
            self.place = QLineEdit(data.get("place", ""))
            self.url = QLineEdit(data.get("url", ""))
            self.url.setPlaceholderText("https://…  (необязательно)")
            self.description = QPlainTextEdit(data.get("description", ""))
            self.description.setFixedHeight(72)
            self.groups = QListWidget()
            self.groups.setFixedHeight(94)
            self.groups.setToolTip(
                "Нажмите на каждую нужную группу. Повторный клик снимает выбор."
            )
            self.groups.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
            for key, name in self.store.query("select * from groups_list"):
                item = QListWidgetItem(name, self.groups)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setSelected(str(key) in data.get("ids", "").split(","))
            self.status = combo(
                STATES, data.get("status", PENDING if role == STUDENT else PUBLIC)
            )
            self.status.setEnabled(role == ADMIN)
            fields = [
                ("Название", self.title),
                ("Тип", self.kind),
                ("Уровень", self.level),
                ("Начало", self.start),
                ("Окончание", self.end),
                ("Место", self.place),
                ("Регистрация", self.url),
                ("Описание", self.description),
                ("Группы\n(одна или более)", self.groups),
                ("Статус", self.status),
            ]
        for name, w in fields:
            if isinstance(w, QComboBox):
                w.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                )
            form.addRow(name, w)
        actions = QHBoxLayout()
        outer.addLayout(actions)
        actions.addWidget(button("Назад", self.reject))
        actions.addStretch()
        if row:
            actions.addWidget(button("Удалить", self.delete, "remove"))
        self.submit = button(
            "На модерацию" if role == STUDENT else "Сохранить", self.save, "primary"
        )
        actions.addWidget(self.submit)
        self.resize(
            690,
            min(
                self.screen().availableGeometry().height() - 60,
                510 if application else 710,
            ),
        )

    @checked
    def save(self):
        if self.application:
            self.store.save_application(
                self.key,
                self.event_box.currentData(),
                self.student.currentData(),
                iso(self.registered),
                self.status.currentText(),
                self.cert.isChecked(),
                self.comment.toPlainText(),
            )
        else:
            self.store.save_event(
                self.key,
                self.title.text(),
                self.kind.currentData(),
                self.level.currentText(),
                iso(self.start),
                iso(self.end),
                self.place.text(),
                self.url.text().strip(),
                self.description.toPlainText(),
                self.status.currentText(),
                [
                    item.data(Qt.ItemDataRole.UserRole)
                    for item in self.groups.selectedItems()
                ],
            )
        self.accept()

    @checked
    def delete(self):
        if remove_prompt(self):
            self.store.delete(self.key, self.application)
            self.accept()


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        screen = self.screen().availableGeometry()
        self.resize(min(1160, screen.width()), min(750, screen.height() - 50))
        self.editing = False
        self.logout()

    def layout_page(self, title):
        self.setWindowTitle(title + " — Люберецкий техникум имени Ю. А. Гагарина")
        base = QWidget()
        self.setCentralWidget(base)
        layout = QVBoxLayout(base)
        layout.setContentsMargins(22, 10, 22, 18)
        layout.setSpacing(12)
        header = QFrame()
        header.setObjectName("top")
        top = QHBoxLayout(header)
        logo = label("")
        logo.setPixmap(
            QPixmap(str(ROOT / "icon.png")).scaled(
                90,
                68,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        top.addWidget(logo)
        brand = QVBoxLayout()
        brand.addWidget(label("Люберецкий техникум", "title"))
        brand.addWidget(
            label(
                "имени Героя Советского Союза, лётчика-космонавта Ю. А. Гагарина",
                "note",
            )
        )
        top.addLayout(brand)
        top.addStretch()
        if title != "Вход":
            user = self.store.user
            top.addWidget(
                label(user["name"] + ("\n" + user["role"] if user["id"] else ""))
            )
            top.addWidget(button("Выйти", self.logout))
        layout.addWidget(header)
        return layout

    def logout(self):
        self.store.logout()
        self.filters = ("", 0, 0)
        layout = self.layout_page("Вход")
        panel = QFrame()
        panel.setObjectName("box")
        panel.setFixedWidth(440)
        form = QVBoxLayout(panel)
        form.setContentsMargins(32, 32, 32, 32)
        form.setSpacing(14)
        self.login = QLineEdit()
        self.login.setPlaceholderText("Логин")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.enter)
        self.login.returnPressed.connect(lambda: self.password.setFocus())
        self.guest = button("Войти как гость", lambda: self.show_list())
        for w in [
            label("Внеучебные события", "title"),
            label("Войдите для работы с мероприятиями", "note"),
            self.login,
            self.password,
            button("Войти", self.enter, "primary"),
            self.guest,
        ]:
            form.addWidget(w)
        layout.addWidget(panel, 1, Qt.AlignmentFlag.AlignCenter)

    @checked
    def enter(self):
        self.store.login(self.login.text(), self.password.text())
        self.show_list()

    @checked
    def show_list(self, applications=False):
        role = self.store.role
        records = self.store.applications() if applications else self.store.events()
        self.apps = applications
        title = "Заявки на участие" if applications else "Внеучебные события"
        layout = self.layout_page(title)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.count = label(title, "title")
        bar.addWidget(self.count)
        bar.addStretch()
        if applications:
            bar.addWidget(button("Назад", self.show_list))
        elif role in (TUTOR, ADMIN):
            bar.addWidget(button("Заявки на участие", lambda: self.show_list(True)))
        if role == ADMIN or (not applications and role in (TUTOR, STUDENT)):
            bar.addWidget(
                button(
                    "Добавить заявку" if applications else "Добавить событие",
                    self.edit,
                    "primary",
                )
            )
        self.table = QTableWidget(0, 4)
        if not applications and role != GUEST:
            line = QHBoxLayout()
            layout.addLayout(line)
            self.search = QLineEdit(self.filters[0])
            self.search.setPlaceholderText("Поиск по названию, месту, группе, автору…")
            self.kind = combo(
                [(0, "Все типы"), *self.store.query("select * from types")],
                self.filters[1],
            )
            self.sort = combo(["Дата по возрастанию", "Дата по убыванию"])
            self.sort.setCurrentIndex(self.filters[2])
            line.addWidget(self.search, 1)
            for w in [self.kind, self.sort, button("Сбросить", self.reset)]:
                line.addWidget(w)
            self.search.textChanged.connect(self.render)
            self.kind.currentIndexChanged.connect(self.render)
            self.sort.currentIndexChanged.connect(self.render)
        layout.addWidget(self.table)
        self.table.setHorizontalHeaderLabels(
            ["Событие", "Студент и группа", "Регистрация", "Результат"]
            if applications
            else ["Событие и уровень", "Даты и место", "Группы и автор", "Статус"]
        )
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.table.cellClicked.connect(self.open_row)
        self.table.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(
            label(
                (
                    "Нажмите на строку для редактирования."
                    if role == ADMIN
                    else "Нажмите на строку, чтобы открыть подробности."
                ),
                "note",
            )
        )
        self.records = records
        self.render()

    def reset(self):
        self.search.clear()
        self.kind.setCurrentIndex(0)
        self.sort.setCurrentIndex(0)

    def render(self):
        self.rows = self.records.copy()
        if not self.apps and self.store.role != GUEST:
            self.filters = (
                self.search.text(),
                self.kind.currentData(),
                self.sort.currentIndex(),
            )
            text, kind, direction = self.filters

            def match(row):
                fields = (
                    " ".join(x for x in row if isinstance(x, str)).casefold()
                    + " "
                    + show_day(row["starts"])
                    + " "
                    + show_day(row["ends"])
                )
                return (not kind or row["type_id"] == kind) and all(
                    t in fields for t in text.casefold().split()
                )

            self.rows = sorted(
                filter(match, self.rows),
                key=lambda r: r["starts"],
                reverse=bool(direction),
            )
        self.count.setText(
            ("Заявки на участие" if self.apps else "Внеучебные события")
            + f"   ·   {len(self.rows)}"
        )
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            status = r["status"]
            color = "#f3f7f5"
            if self.apps:
                values = [
                    r["title"],
                    r["student"] + "\n" + r["cohort"],
                    show_day(r["registered"]),
                    status
                    + (
                        "\nЕсть сертификат" if r["certificate"] else "\nБез сертификата"
                    ),
                ]
            else:
                color = {
                    PENDING: "#FFD700",
                    REFUSED: "#FF6347",
                    HIDDEN: "#FF6347",
                    ARCHIVE: "#cccccc",
                }.get(
                    status,
                    "#2E8B57" if r["starts"] > date.today().isoformat() else "#e6f5eb",
                )
                dates = show_day(r["starts"]) + " – " + show_day(r["ends"])
                values = [
                    r["title"] + "\n" + r["kind"] + " · " + r["level"],
                    dates + "\n" + r["place"],
                    r["targets"] + "\n" + r["author"],
                    status,
                ]
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                item.setBackground(QColor(color))
                item.setForeground(QColor("white" if color == "#2E8B57" else "#111111"))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
            self.table.setRowHeight(i, 94)

    @checked
    def edit(self, row=None):
        if self.editing:
            return
        self.editing = True
        try:
            form = Form(self, row, self.apps)
            changed = form.exec()
            form.deleteLater()
        finally:
            self.editing = False
        if changed:
            self.show_list(self.apps)

    @checked
    def open_row(self, index, column):
        row = self.rows[index]
        if self.store.role == ADMIN:
            return self.edit(row)
        dialog = QDialog(self)
        dialog.setWindowTitle(
            "Заявка на участие" if self.apps else "Сведения о событии"
        )
        dialog.resize(640, 420)
        layout = QVBoxLayout(dialog)
        detail = QTextBrowser()
        layout.addWidget(detail)
        fields = (
            ["title", "student", "cohort", "registered", "status", "comment"]
            if self.apps
            else [
                "title",
                "kind",
                "level",
                "starts",
                "ends",
                "place",
                "targets",
                "author",
                "status",
                "description",
                "url",
            ]
        )
        names = (
            ["Событие", "Студент", "Группа", "Регистрация", "Статус", "Комментарий"]
            if self.apps
            else [
                "Событие",
                "Тип",
                "Уровень",
                "Начало",
                "Окончание",
                "Место",
                "Группы",
                "Автор",
                "Статус",
                "Описание",
                "Ссылка",
            ]
        )
        detail.setPlainText(
            "\n\n".join(
                f'{name}   {row[key] or "—"}' for name, key in zip(names, fields)
            )
        )
        if self.apps:
            detail.append(
                "Сертификат выдан" if row["certificate"] else "Без сертификата"
            )
        actions = QHBoxLayout()
        layout.addLayout(actions)
        actions.addWidget(button("Назад", dialog.reject))
        actions.addStretch()
        if not self.apps:
            for state in self.store.decisions(row):
                text = {
                    PUBLIC: (
                        "Опубликовать" if row["status"] == PENDING else "Восстановить"
                    ),
                    REFUSED: "Отклонить",
                    HIDDEN: "Снять с публикации",
                }[state]
                actions.addWidget(
                    button(
                        text,
                        lambda value=state: dialog.done(STATES.index(value) + 10),
                        "primary" if state == PUBLIC else "",
                    )
                )
            if self.store.role == STUDENT:
                registered = self.store.query(
                    "select status from applications where event_id=? and student_id=?",
                    (row["id"], self.store.user["id"]),
                )
                if registered:
                    actions.addWidget(label("Ваша заявка · " + registered[0][0]))
                elif (
                    row["status"] == PUBLIC and row["ends"] >= date.today().isoformat()
                ):
                    if str(self.store.user["group_id"]) in row["ids"].split(","):
                        actions.addWidget(
                            button("Записаться", dialog.accept, "primary")
                        )
                    else:
                        actions.addWidget(label("Запись для других групп"))
        result = dialog.exec()
        dialog.deleteLater()
        if result and not self.apps:
            status = STATES[result - 10] if result >= 10 else None
            if (
                status == HIDDEN
                and QMessageBox.question(
                    self,
                    "Снять с публикации?",
                    "Событие исчезнет из общей афиши. Продолжить?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            if status:
                self.store.moderate(row["id"], status)
            else:
                self.store.signup(row["id"])
            self.show_list()
            QMessageBox.information(
                self,
                "Готово",
                "Статус обновлён." if status else "Вы записаны на событие.",
            )


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(ROOT / "icon.png")))
    app.translator = QTranslator()
    if app.translator.load(
        "qtbase_ru", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    ):
        app.installTranslator(app.translator)
    return app


if __name__ == "__main__":
    app = application()
    try:
        window = Window(Store())
    except sqlite3.Error as exc:
        QMessageBox.critical(
            None,
            "Ошибка запуска",
            f"Проверьте файл events.db рядом с приложением.\n{exc}",
        )
        sys.exit(1)
    window.show()
    sys.exit(app.exec())
