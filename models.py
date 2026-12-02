# -*- coding: utf-8 -*-
"""
Объектная модель «Платформы для создания и управления корпоративными блогами».

Классы, атрибуты и методы соответствуют базовой диаграмме классов:
    ArticleStatus (enum), User (abstract) -> Author / Editor / Admin / Reader,
    Article, Category, Tag, Comment, Notification, ViewStatistic, Department.

Имена атрибутов и методов (firstName, createDraft, isAccessibleBy ...) сохранены
как на диаграмме. Модификатор «-» на диаграмме передан одним подчёркиванием
(_viewsCount, _updateContent).

Сохранение данных выполняет хранилище (database.Database), которое
подключается к моделям через Storage.repository.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import List, Optional


# --------------------------------------------------------------------------
# Перечисления и служебные вещи
# --------------------------------------------------------------------------
class ArticleStatus(Enum):
    """Жизненный цикл статьи: Черновик → На проверке → Опубликовано / Возвращено."""
    DRAFT = "Черновик"
    UNDER_REVIEW = "На проверке"
    PUBLISHED = "Опубликовано"
    RETURNED = "Возвращено на доработку"


ROLE_TITLES = {
    "author": "Автор",
    "editor": "Редактор",
    "admin": "Администратор",
    "reader": "Читатель",
}


def normalizeRole(role: str) -> str:
    """Принимает код роли ('author') или её название ('Автор'), возвращает код."""
    value = (role or "").strip().lower()
    if value in ROLE_TITLES:
        return value
    for code, title in ROLE_TITLES.items():
        if title.lower() == value:
            return code
    raise ValueError(f"Неизвестная роль: {role}")


class Storage:
    """Точка подключения хранилища (устанавливается при создании Database)."""
    repository = None


def _repo():
    if Storage.repository is None:
        raise RuntimeError("Хранилище данных не подключено")
    return Storage.repository


def _notify(recipient: "User", message: str, article: Optional["Article"] = None,
            source: str = "") -> "Notification":
    notification = Notification(None, message, recipient, article, False, datetime.now(), source)
    _repo().addNotification(notification)
    return notification


# --------------------------------------------------------------------------
# Простые справочные классы
# --------------------------------------------------------------------------
class Department:
    """Отдел компании."""

    def __init__(self, id: Optional[int], name: str):
        self.id = id
        self.name = name

    def __str__(self) -> str:
        return self.name


class Tag:
    """Тег статьи."""

    def __init__(self, id: Optional[int], name: str):
        self.id = id
        self.name = name

    def __str__(self) -> str:
        return self.name


class ViewStatistic:
    """Статистика просмотров статьи."""

    def __init__(self, viewsCount: int = 0):
        self._viewsCount = viewsCount

    def addView(self) -> None:
        self._viewsCount += 1

    def getViewsCount(self) -> int:
        return self._viewsCount


class Category:
    """Рубрика блога. Закрытая рубрика доступна только указанным отделам."""

    def __init__(self, id: Optional[int], name: str, description: str = "",
                 isPrivate: bool = False, departments: Optional[List[Department]] = None,
                 editor: Optional["Editor"] = None):
        self.id = id
        self.name = name
        self.description = description
        self.isPrivate = isPrivate
        self.departments: List[Department] = departments or []   # «доступна для»
        self.editor = editor                                      # «проверяет»

    def isAccessibleBy(self, department: Optional[Department]) -> bool:
        if not self.isPrivate:
            return True
        if department is None:
            return False
        return any(d.id == department.id for d in self.departments)

    @property
    def accessTitle(self) -> str:
        if not self.isPrivate:
            return "Вся компания"
        names = ", ".join(d.name for d in self.departments) or "никто"
        return f"Только отдел {names}"

    def __str__(self) -> str:
        return self.name


class Comment:
    """Комментарий к статье."""

    def __init__(self, id: Optional[int], text: str, author: "User",
                 article: Optional["Article"] = None, date: Optional[datetime] = None):
        self.id = id
        self.text = text
        self.author = author
        self.article = article
        self.date = date or datetime.now()


class Notification:
    """Уведомление пользователю (о новой статье, правках, комментарии ...)."""

    def __init__(self, id: Optional[int], message: str, recipient: "User",
                 article: Optional["Article"] = None, isRead: bool = False,
                 createdAt: Optional[datetime] = None, source: str = ""):
        self.id = id
        self.message = message
        self.isRead = isRead
        self.createdAt = createdAt or datetime.now()
        self.source = source
        self.recipient = recipient
        self.article = article

    def markAsRead(self) -> None:
        self.isRead = True
        _repo().markNotificationRead(self)


# --------------------------------------------------------------------------
# Статья
# --------------------------------------------------------------------------
class Article:
    """Статья блога."""

    def __init__(self, id: Optional[int], title: str, content: str,
                 status: ArticleStatus = ArticleStatus.DRAFT,
                 publishDate: Optional[datetime] = None,
                 author: Optional["User"] = None,
                 category: Optional[Category] = None,
                 tags: Optional[List[Tag]] = None,
                 statistic: Optional[ViewStatistic] = None,
                 createdAt: Optional[datetime] = None,
                 images: Optional[List[str]] = None):
        self.id = id
        self.title = title
        self.content = content
        self.status = status
        self.publishDate = publishDate
        self.statistic = statistic or ViewStatistic()
        self.author = author
        self.category = category
        self.tags: List[Tag] = tags or []
        self.comments: List[Comment] = []
        self.createdAt = createdAt or datetime.now()
        self.images: List[str] = images or []

    def canBeEdited(self) -> bool:
        return self.status in (ArticleStatus.DRAFT, ArticleStatus.RETURNED)

    def _updateContent(self, newText: str) -> None:
        if not self.canBeEdited():
            raise ValueError("Статью в текущем статусе редактировать нельзя")
        self.content = newText
        _repo().saveArticle(self)

    def updateDetails(self, title: str, category: Optional[Category],
                      tags: List[Tag], images: Optional[List[str]] = None) -> None:
        """Изменение заголовка, рубрики, тегов и картинок черновика."""
        if not self.canBeEdited():
            raise ValueError("Статью в текущем статусе редактировать нельзя")
        if not title or not title.strip():
            raise ValueError("Заголовок не может быть пустым")
        self.title = title.strip()
        self.category = category
        self.tags = tags
        if images is not None:
            self.images = images
        _repo().saveArticle(self)

    def getViewStats(self) -> ViewStatistic:
        return self.statistic

    def incrementViews(self) -> None:
        self.statistic.addView()
        _repo().saveViews(self)


# --------------------------------------------------------------------------
# Пользователи
# --------------------------------------------------------------------------
class User(ABC):
    """Абстрактный пользователь системы."""

    def __init__(self, id: int, firstName: str, lastName: str, email: str,
                 department: Optional[Department] = None):
        self.id = id
        self.firstName = firstName
        self.lastName = lastName
        self.email = email
        self.department = department
        self._loggedIn = False

    @property
    @abstractmethod
    def roleCode(self) -> str:
        """Код роли (задаётся в подклассах)."""

    @property
    def role(self) -> str:
        return ROLE_TITLES[self.roleCode]

    @property
    def shortName(self) -> str:
        return f"{self.lastName} {self.firstName[:1]}."

    @property
    def fullName(self) -> str:
        return f"{self.lastName} {self.firstName}"

    @property
    def isLoggedIn(self) -> bool:
        return self._loggedIn

    def login(self) -> None:
        self._loggedIn = True

    def logout(self) -> None:
        self._loggedIn = False

    def canAccess(self, category: Optional[Category]) -> bool:
        """Проверка прав доступа к рубрике (администратор и её редактор видят всё)."""
        if category is None or isinstance(self, Admin):
            return True
        if category.editor is not None and category.editor.id == self.id:
            return True
        return category.isAccessibleBy(self.department)

    def __str__(self) -> str:
        return f"{self.shortName} ({self.role})"


class Author(User):
    roleCode = "author"

    def _checkOwner(self, article: Article) -> None:
        if article.author is None or article.author.id != self.id:
            raise PermissionError("Это не ваша статья")

    def createDraft(self, title: str, content: str, category: Optional[Category] = None,
                    tags: Optional[List[Tag]] = None,
                    images: Optional[List[str]] = None) -> Article:
        if not title or not title.strip():
            raise ValueError("Заголовок не может быть пустым")
        if category is not None and not self.canAccess(category):
            raise PermissionError("У вас нет доступа к выбранной рубрике")
        article = Article(None, title.strip(), content, ArticleStatus.DRAFT, None, self,
                          category, tags or [], ViewStatistic(0), datetime.now(), images or [])
        _repo().saveArticle(article)
        return article

    def submitForReview(self, article: Article) -> None:
        self._checkOwner(article)
        if article.status == ArticleStatus.UNDER_REVIEW:
            raise ValueError("Статья уже находится на проверке")
        if article.status == ArticleStatus.PUBLISHED:
            raise ValueError("Опубликованную статью нельзя отправить на проверку")
        if not article.title.strip():
            raise ValueError("Заголовок не может быть пустым")
        if not article.content.strip():
            raise ValueError("Нельзя отправить на проверку пустую статью")
        if article.category is None:
            raise ValueError("Выберите рубрику статьи")
        if not self.canAccess(article.category):
            raise PermissionError("У вас нет доступа к выбранной рубрике")
        editor = article.category.editor
        if editor is None:
            raise ValueError("В выбранной рубрике не назначен редактор. Обратитесь к администратору")
        article.status = ArticleStatus.UNDER_REVIEW
        _repo().saveArticle(article)
        _notify(editor, f"Статья «{article.title}» отправлена на проверку", article, self.shortName)

    def reviseDraft(self, article: Article, newText: str) -> None:
        self._checkOwner(article)
        article._updateContent(newText)


class Editor(User):
    roleCode = "editor"

    @property
    def categories(self) -> List[Category]:
        """Рубрики, которые проверяет редактор."""
        return _repo().getCategoriesOfEditor(self)

    def _isResponsibleFor(self, article: Article) -> bool:
        return (article.category is not None and article.category.editor is not None
                and article.category.editor.id == self.id)

    def reviewArticle(self, article: Article) -> None:
        if article.status != ArticleStatus.UNDER_REVIEW:
            raise ValueError("Статья не находится на проверке")
        if not self._isResponsibleFor(article):
            raise PermissionError("Вы не являетесь редактором этой рубрики")

    def approve(self, article: Article) -> None:
        self.reviewArticle(article)
        article.status = ArticleStatus.PUBLISHED
        article.publishDate = datetime.now()
        _repo().saveArticle(article)
        _notify(article.author, f"Ваша статья «{article.title}» опубликована", article, self.shortName)
        # уведомления подписчикам автора и рубрики
        notified = {article.author.id}
        for kind, targetId in (("author", article.author.id), ("category", article.category.id)):
            for user in _repo().getSubscribers(kind, targetId):
                if user.id not in notified and user.canAccess(article.category):
                    notified.add(user.id)
                    _notify(user, f"Новая статья: «{article.title}»", article, self.shortName)

    def returnForRevision(self, article: Article, comment: str) -> None:
        self.reviewArticle(article)
        if not comment or not comment.strip():
            raise ValueError("Укажите комментарий для автора")
        article.status = ArticleStatus.RETURNED
        _repo().saveArticle(article)
        _notify(article.author,
                f"Статья «{article.title}» возвращена на доработку. Комментарий редактора: {comment.strip()}",
                article, self.shortName)


class Admin(User):
    roleCode = "admin"

    def createCategory(self, name: str, description: str = "", isPrivate: bool = False,
                       departments: Optional[List[Department]] = None,
                       editor: Optional[Editor] = None) -> Category:
        if not name or not name.strip():
            raise ValueError("Название рубрики не может быть пустым")
        if editor is not None and not isinstance(editor, Editor):
            raise ValueError("Проверяющим может быть назначен только редактор")
        if isPrivate and not departments:
            raise ValueError("Для закрытой рубрики укажите отдел")
        category = Category(None, name.strip(), description, isPrivate, departments or [], editor)
        _repo().saveCategory(category)
        return category

    def updateCategory(self, category: Category, name: str, isPrivate: bool,
                       departments: List[Department], editor: Optional[Editor]) -> None:
        if not name or not name.strip():
            raise ValueError("Название рубрики не может быть пустым")
        if editor is not None and not isinstance(editor, Editor):
            raise ValueError("Проверяющим может быть назначен только редактор")
        if isPrivate and not departments:
            raise ValueError("Для закрытой рубрики укажите отдел")
        category.name = name.strip()
        category.isPrivate = isPrivate
        category.departments = departments if isPrivate else []
        category.editor = editor
        _repo().saveCategory(category)

    def assignRole(self, user: User, role: str) -> None:
        code = normalizeRole(role)
        if user.id == self.id and code != "admin":
            raise ValueError("Нельзя снять роль администратора с самого себя")
        _repo().setUserRole(user.id, code)

    def assignEditorToCategory(self, editor: Editor, category: Category) -> None:
        if not isinstance(editor, Editor):
            raise ValueError("Проверяющим может быть назначен только редактор")
        category.editor = editor
        _repo().saveCategory(category)


class Reader(User):
    roleCode = "reader"

    def readArticle(self, article: Article) -> None:
        readArticleAs(self, article)

    def leaveComment(self, article: Article, text: str) -> Comment:
        return leaveCommentAs(self, article, text)

    def subscribeTo(self, target) -> None:
        """Подписка на автора (User) или на рубрику (Category)."""
        if isinstance(target, Category):
            kind = "category"
        elif isinstance(target, User):
            kind = "author"
            if target.id == self.id:
                raise ValueError("Нельзя подписаться на самого себя")
        else:
            raise TypeError("Подписаться можно на автора или на рубрику")
        _repo().addSubscription(self, kind, target.id)


ROLE_CLASSES = {"author": Author, "editor": Editor, "admin": Admin, "reader": Reader}


# --------------------------------------------------------------------------
# Чтение и комментирование доступны всем ролям (в UI автор, редактор и админ
# тоже листают ленту и комментируют) — общая логика вынесена в функции.
# --------------------------------------------------------------------------
def readArticleAs(user: User, article: Article) -> None:
    if article.category is not None and not user.canAccess(article.category):
        raise PermissionError("У вас нет доступа к этой рубрике")
    if article.status != ArticleStatus.PUBLISHED:
        isOwner = article.author is not None and article.author.id == user.id
        if not (isOwner or isinstance(user, (Editor, Admin))):
            raise PermissionError("Статья ещё не опубликована")
        return
    article.incrementViews()


def leaveCommentAs(user: User, article: Article, text: str) -> Comment:
    if article.status != ArticleStatus.PUBLISHED:
        raise ValueError("Комментировать можно только опубликованные статьи")
    if not text or not text.strip():
        raise ValueError("Комментарий не может быть пустым")
    if len(text) > 2000:
        raise ValueError("Комментарий слишком длинный (максимум 2000 символов)")
    comment = Comment(None, text.strip(), user, article, datetime.now())
    _repo().addComment(comment)
    article.comments.append(comment)
    if article.author is not None and article.author.id != user.id:
        _notify(article.author, f"Новый комментарий к статье «{article.title}»", article, user.shortName)
    return comment
