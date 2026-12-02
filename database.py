# -*- coding: utf-8 -*-
"""
Хранилище данных на SQLite (один файл БД).

Таблицы: departments, users, categories, category_departments, articles, tags,
article_tags, article_images, comments, notifications, subscriptions.
Связи реализованы внешними ключами согласно ER-диаграмме.
Пароли хранятся в виде простого хеша (hashlib.sha256) — учебное допущение.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime
from typing import List, Optional

from models import (Article, ArticleStatus, Category, Comment, Department, Notification,
                    ROLE_CLASSES, Storage, Tag, User, ViewStatistic, Editor)

DATE_FMT = "%Y-%m-%d %H:%M:%S"


def hashPassword(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _fmt(dt: Optional[datetime]) -> Optional[str]:
    return dt.strftime(DATE_FMT) if dt else None


def _parse(value: Optional[str]) -> Optional[datetime]:
    return datetime.strptime(value, DATE_FMT) if value else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('author', 'editor', 'admin', 'reader')),
    department_id INTEGER REFERENCES departments(id)
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    is_private INTEGER NOT NULL DEFAULT 0,
    editor_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS category_departments (
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
    PRIMARY KEY (category_id, department_id)
);
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    publish_date TEXT,
    views_count INTEGER NOT NULL DEFAULT 0,
    author_id INTEGER NOT NULL REFERENCES users(id),
    category_id INTEGER REFERENCES categories(id)
);
CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS article_tags (
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (article_id, tag_id)
);
CREATE TABLE IF NOT EXISTS article_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    path TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    recipient_id INTEGER NOT NULL REFERENCES users(id),
    article_id INTEGER REFERENCES articles(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER NOT NULL REFERENCES users(id),
    target_type TEXT NOT NULL CHECK (target_type IN ('author', 'category')),
    target_id INTEGER NOT NULL,
    PRIMARY KEY (user_id, target_type, target_id)
);
"""


class Database:
    """Репозиторий: превращает строки БД в объекты модели и обратно."""

    def __init__(self, path: str = "corpblog.db"):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        if self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            self._seed()
        Storage.repository = self

    # ------------------------------------------------------------ отделы
    def getDepartments(self) -> List[Department]:
        rows = self.conn.execute("SELECT * FROM departments ORDER BY name").fetchall()
        return [Department(r["id"], r["name"]) for r in rows]

    def getDepartment(self, departmentId: int) -> Optional[Department]:
        r = self.conn.execute("SELECT * FROM departments WHERE id = ?", (departmentId,)).fetchone()
        return Department(r["id"], r["name"]) if r else None

    # ------------------------------------------------------- пользователи
    def _userFromRow(self, r) -> Optional[User]:
        if r is None:
            return None
        department = self.getDepartment(r["department_id"]) if r["department_id"] else None
        return ROLE_CLASSES[r["role"]](r["id"], r["first_name"], r["last_name"], r["email"], department)

    def authenticate(self, email: str, password: str) -> Optional[User]:
        r = self.conn.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE AND password_hash = ?",
                              (email.strip(), hashPassword(password))).fetchone()
        return self._userFromRow(r)

    def getUser(self, userId: int) -> Optional[User]:
        r = self.conn.execute("SELECT * FROM users WHERE id = ?", (userId,)).fetchone()
        return self._userFromRow(r)

    def getUsers(self, roleCode: Optional[str] = None) -> List[User]:
        if roleCode:
            rows = self.conn.execute("SELECT * FROM users WHERE role = ? ORDER BY id", (roleCode,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return [self._userFromRow(r) for r in rows]

    def saveUserProfile(self, user: User) -> None:
        try:
            self.conn.execute(
                "UPDATE users SET first_name=?, last_name=?, email=?, department_id=? WHERE id=?",
                (user.firstName, user.lastName, user.email,
                 user.department.id if user.department else None, user.id))
            self.conn.commit()
        except sqlite3.IntegrityError:
            self.conn.rollback()
            raise ValueError("Пользователь с таким email уже существует")

    def setUserRole(self, userId: int, roleCode: str) -> None:
        self.conn.execute("UPDATE users SET role = ? WHERE id = ?", (roleCode, userId))
        if roleCode != "editor":   # бывший редактор перестаёт проверять рубрики
            self.conn.execute("UPDATE categories SET editor_id = NULL WHERE editor_id = ?", (userId,))
        self.conn.commit()

    # ------------------------------------------------------------ рубрики
    def _categoryFromRow(self, r) -> Category:
        rows = self.conn.execute(
            "SELECT d.* FROM departments d JOIN category_departments cd ON cd.department_id = d.id "
            "WHERE cd.category_id = ? ORDER BY d.name", (r["id"],)).fetchall()
        departments = [Department(x["id"], x["name"]) for x in rows]
        editor = self.getUser(r["editor_id"]) if r["editor_id"] else None
        if editor is not None and not isinstance(editor, Editor):
            editor = None
        return Category(r["id"], r["name"], r["description"], bool(r["is_private"]), departments, editor)

    def getCategories(self) -> List[Category]:
        rows = self.conn.execute("SELECT * FROM categories ORDER BY id").fetchall()
        return [self._categoryFromRow(r) for r in rows]

    def getCategory(self, categoryId: int) -> Optional[Category]:
        r = self.conn.execute("SELECT * FROM categories WHERE id = ?", (categoryId,)).fetchone()
        return self._categoryFromRow(r) if r else None

    def getCategoriesOfEditor(self, editor: User) -> List[Category]:
        rows = self.conn.execute("SELECT * FROM categories WHERE editor_id = ? ORDER BY id",
                                 (editor.id,)).fetchall()
        return [self._categoryFromRow(r) for r in rows]

    def saveCategory(self, c: Category) -> None:
        editorId = c.editor.id if c.editor else None
        try:
            if c.id is None:
                cur = self.conn.execute(
                    "INSERT INTO categories(name, description, is_private, editor_id) VALUES (?,?,?,?)",
                    (c.name, c.description, int(c.isPrivate), editorId))
                c.id = cur.lastrowid
            else:
                self.conn.execute(
                    "UPDATE categories SET name=?, description=?, is_private=?, editor_id=? WHERE id=?",
                    (c.name, c.description, int(c.isPrivate), editorId, c.id))
            self.conn.execute("DELETE FROM category_departments WHERE category_id = ?", (c.id,))
            for d in c.departments:
                self.conn.execute("INSERT INTO category_departments VALUES (?,?)", (c.id, d.id))
            self.conn.commit()
        except sqlite3.IntegrityError:
            self.conn.rollback()
            raise ValueError("Рубрика с таким названием уже существует")

    # --------------------------------------------------------------- теги
    def getOrCreateTag(self, name: str) -> Tag:
        name = name.strip()
        for r in self.conn.execute("SELECT * FROM tags").fetchall():
            if r["name"].casefold() == name.casefold():     # регистронезависимо (в т.ч. кириллица)
                return Tag(r["id"], r["name"])
        cur = self.conn.execute("INSERT INTO tags(name) VALUES (?)", (name,))
        self.conn.commit()
        return Tag(cur.lastrowid, name)

    # ------------------------------------------------------------ статьи
    def _articleFromRow(self, r) -> Article:
        tags = [Tag(t["id"], t["name"]) for t in self.conn.execute(
            "SELECT t.* FROM tags t JOIN article_tags at ON at.tag_id = t.id "
            "WHERE at.article_id = ? ORDER BY t.name", (r["id"],)).fetchall()]
        images = [i["path"] for i in self.conn.execute(
            "SELECT path FROM article_images WHERE article_id = ? ORDER BY id", (r["id"],)).fetchall()]
        article = Article(
            r["id"], r["title"], r["content"], ArticleStatus[r["status"]], _parse(r["publish_date"]),
            self.getUser(r["author_id"]), self.getCategory(r["category_id"]) if r["category_id"] else None,
            tags, ViewStatistic(r["views_count"]), _parse(r["created_at"]), images)
        article.comments = self.getComments(article)
        return article

    def getArticle(self, articleId: int) -> Optional[Article]:
        r = self.conn.execute("SELECT * FROM articles WHERE id = ?", (articleId,)).fetchone()
        return self._articleFromRow(r) if r else None

    def getArticles(self, status: Optional[ArticleStatus] = None,
                    authorId: Optional[int] = None) -> List[Article]:
        query, params = "SELECT * FROM articles WHERE 1=1", []
        if status is not None:
            query += " AND status = ?"
            params.append(status.name)
        if authorId is not None:
            query += " AND author_id = ?"
            params.append(authorId)
        query += " ORDER BY COALESCE(publish_date, created_at) DESC, id DESC"
        return [self._articleFromRow(r) for r in self.conn.execute(query, params).fetchall()]

    def saveArticle(self, a: Article) -> None:
        values = (a.title, a.content, a.status.name, _fmt(a.createdAt), _fmt(a.publishDate),
                  a.statistic.getViewsCount(), a.author.id, a.category.id if a.category else None)
        if a.id is None:
            cur = self.conn.execute(
                "INSERT INTO articles(title, content, status, created_at, publish_date, views_count, "
                "author_id, category_id) VALUES (?,?,?,?,?,?,?,?)", values)
            a.id = cur.lastrowid
        else:
            self.conn.execute(
                "UPDATE articles SET title=?, content=?, status=?, created_at=?, publish_date=?, "
                "views_count=?, author_id=?, category_id=? WHERE id=?", values + (a.id,))
        self.conn.execute("DELETE FROM article_tags WHERE article_id = ?", (a.id,))
        for tag in a.tags:
            if tag.id is None:
                tag.id = self.getOrCreateTag(tag.name).id
            self.conn.execute("INSERT OR IGNORE INTO article_tags VALUES (?,?)", (a.id, tag.id))
        self.conn.execute("DELETE FROM article_images WHERE article_id = ?", (a.id,))
        for path in a.images:
            self.conn.execute("INSERT INTO article_images(article_id, path) VALUES (?,?)", (a.id, path))
        self.conn.commit()

    def saveViews(self, a: Article) -> None:
        self.conn.execute("UPDATE articles SET views_count = ? WHERE id = ?",
                          (a.statistic.getViewsCount(), a.id))
        self.conn.commit()

    # ------------------------------------------------------- комментарии
    def getComments(self, article: Article) -> List[Comment]:
        rows = self.conn.execute("SELECT * FROM comments WHERE article_id = ? ORDER BY created_at, id",
                                 (article.id,)).fetchall()
        return [Comment(r["id"], r["text"], self.getUser(r["author_id"]), article, _parse(r["created_at"]))
                for r in rows]

    def addComment(self, c: Comment) -> None:
        cur = self.conn.execute(
            "INSERT INTO comments(text, created_at, article_id, author_id) VALUES (?,?,?,?)",
            (c.text, _fmt(c.date), c.article.id, c.author.id))
        self.conn.commit()
        c.id = cur.lastrowid

    # ------------------------------------------------------- уведомления
    def addNotification(self, n: Notification) -> None:
        cur = self.conn.execute(
            "INSERT INTO notifications(message, is_read, created_at, source, recipient_id, article_id) "
            "VALUES (?,?,?,?,?,?)",
            (n.message, int(n.isRead), _fmt(n.createdAt), n.source, n.recipient.id,
             n.article.id if n.article else None))
        self.conn.commit()
        n.id = cur.lastrowid

    def getNotifications(self, user: User) -> List[Notification]:
        rows = self.conn.execute("SELECT * FROM notifications WHERE recipient_id = ? "
                                 "ORDER BY created_at DESC, id DESC", (user.id,)).fetchall()
        return [Notification(r["id"], r["message"], user,
                             self.getArticle(r["article_id"]) if r["article_id"] else None,
                             bool(r["is_read"]), _parse(r["created_at"]), r["source"]) for r in rows]

    def markNotificationRead(self, n: Notification) -> None:
        self.conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (n.id,))
        self.conn.commit()

    # ----------------------------------------------------------- подписки
    def addSubscription(self, user: User, targetType: str, targetId: int) -> None:
        self.conn.execute("INSERT OR IGNORE INTO subscriptions VALUES (?,?,?)", (user.id, targetType, targetId))
        self.conn.commit()

    def isSubscribed(self, user: User, targetType: str, targetId: int) -> bool:
        return self.conn.execute("SELECT 1 FROM subscriptions WHERE user_id=? AND target_type=? AND target_id=?",
                                 (user.id, targetType, targetId)).fetchone() is not None

    def getSubscribers(self, targetType: str, targetId: int) -> List[User]:
        rows = self.conn.execute("SELECT u.* FROM users u JOIN subscriptions s ON s.user_id = u.id "
                                 "WHERE s.target_type = ? AND s.target_id = ?", (targetType, targetId)).fetchall()
        return [self._userFromRow(r) for r in rows]

    # ------------------------------------------------- тестовые данные
    def _seed(self) -> None:
        c = self.conn
        for name in ("IT", "HR", "Маркетинг"):
            c.execute("INSERT INTO departments(name) VALUES (?)", (name,))
        pw = hashPassword("1234")
        users = [
            (101, "Иван", "Иванов", "ivanov@company.ru", "author", 1),
            (102, "Петр", "Петров", "petrov@company.ru", "editor", 1),
            (103, "Анна", "Сидорова", "sidorova@company.ru", "author", 2),
            (104, "Сергей", "Сидоров", "sidorov@company.ru", "reader", 3),
            (105, "Алексей", "Смирнов", "smirnov@company.ru", "admin", 1),
            (106, "Константин", "Кузнецов", "kuznetsov@company.ru", "reader", 1),
        ]
        for u in users:
            c.execute("INSERT INTO users(id, first_name, last_name, email, password_hash, role, department_id) "
                      "VALUES (?,?,?,?,?,?,?)", (u[0], u[1], u[2], u[3], pw, u[4], u[5]))
        c.execute("INSERT INTO categories(id, name, description, is_private, editor_id) VALUES "
                  "(1, 'IT', 'Технологии и разработка', 0, 102)")
        c.execute("INSERT INTO categories(id, name, description, is_private, editor_id) VALUES "
                  "(2, 'HR', 'Кадровая политика', 0, 102)")
        c.execute("INSERT INTO categories(id, name, description, is_private, editor_id) VALUES "
                  "(3, 'Маркетинг', 'Материалы отдела маркетинга', 1, NULL)")
        c.execute("INSERT INTO category_departments VALUES (3, 3)")
        articles = [
            ("Новые технологии в IT-отделе",
             "Обзор современных подходов к разработке программного обеспечения в нашем отделе. "
             "В статье рассматриваются современные методологии и инструменты: code review, CI/CD, "
             "автоматизированное тестирование и практики командной работы.",
             "PUBLISHED", "2026-10-13 12:00:00", "2026-10-14 09:00:00", 120, 101, 1),
            ("HR-политика компании в 2026 году",
             "Изменения в правилах внутреннего распорядка: гибридный график, новая система "
             "адаптации сотрудников и обновлённый порядок согласования отпусков.",
             "PUBLISHED", "2026-10-12 12:00:00", "2026-10-13 10:30:00", 45, 103, 2),
            ("Обзор инструментов",
             "Черновик: сравнение инструментов для совместной работы над кодом.",
             "DRAFT", "2026-10-14 15:00:00", None, 0, 101, 1),
            ("История отдела",
             "Как создавался IT-отдел: первые проекты, команда и уроки, которые мы извлекли.",
             "PUBLISHED", "2026-10-09 12:00:00", "2026-10-10 11:00:00", 87, 101, 1),
            ("Новые технологии в IT",
             "Текст статьи о внедрении новых технологий. Отправлено на проверку редактору.",
             "UNDER_REVIEW", "2026-10-15 10:00:00", None, 0, 101, 1),
            ("HR-политика 2026",
             "Краткое изложение новой кадровой политики для сотрудников всех отделов.",
             "UNDER_REVIEW", "2026-10-14 10:00:00", None, 0, 103, 2),
        ]
        for a in articles:
            c.execute("INSERT INTO articles(title, content, status, created_at, publish_date, views_count, "
                      "author_id, category_id) VALUES (?,?,?,?,?,?,?,?)", a)
        for name in ("технологии", "разработка", "hr", "политика"):
            c.execute("INSERT INTO tags(name) VALUES (?)", (name,))
        for articleId, tagId in ((1, 1), (1, 2), (2, 3), (2, 4), (4, 2)):
            c.execute("INSERT INTO article_tags VALUES (?,?)", (articleId, tagId))
        c.execute("INSERT INTO comments(text, created_at, article_id, author_id) VALUES "
                  "('Отличная статья, спасибо!', '2026-10-14 10:30:00', 1, 106)")
        c.execute("INSERT INTO comments(text, created_at, article_id, author_id) VALUES "
                  "('А как насчёт использования AI?', '2026-10-14 11:15:00', 1, 104)")
        c.execute("INSERT INTO notifications(message, is_read, created_at, source, recipient_id, article_id) "
                  "VALUES ('Статья «Новые технологии в IT» отправлена на проверку', 0, '2026-10-15 10:00:00', "
                  "'Иванов И.', 102, 5)")
        c.execute("INSERT INTO notifications(message, is_read, created_at, source, recipient_id, article_id) "
                  "VALUES ('Статья «HR-политика 2026» отправлена на проверку', 0, '2026-10-14 10:00:00', "
                  "'Сидорова А.', 102, 6)")
        c.commit()
