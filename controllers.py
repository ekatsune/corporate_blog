# -*- coding: utf-8 -*-
"""
Контроллеры: проверка прав и валидация выполняются здесь, а не в UI.
"""
from __future__ import annotations

import re
from typing import List, Optional

from database import Database
from models import (Article, ArticleStatus, Category, Comment, Department, Editor, User,
                    leaveCommentAs, readArticleAs)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    """Неверный email или пароль."""


class AuthController:
    def __init__(self, db: Database):
        self.db = db

    def login(self, email: str, password: str) -> User:
        if not email.strip() or not password:
            raise AuthError("Неверный email или пароль")
        user = self.db.authenticate(email, password)
        if user is None:
            raise AuthError("Неверный email или пароль")
        user.login()
        return user

    def logout(self, user: User) -> None:
        user.logout()


class FeedController:
    """Лента блога и чтение статей."""

    def __init__(self, db: Database):
        self.db = db

    def availableCategories(self, user: User) -> List[Category]:
        return [c for c in self.db.getCategories() if user.canAccess(c)]

    def getFeed(self, user: User, category: Optional[Category] = None, query: str = "") -> List[Article]:
        q = query.strip().casefold()
        result = []
        for article in self.db.getArticles(status=ArticleStatus.PUBLISHED):
            if article.category is not None and not user.canAccess(article.category):
                continue
            if category is not None and (article.category is None or article.category.id != category.id):
                continue
            if q and q not in article.title.casefold() and q not in article.content.casefold() \
                    and not any(q in t.name.casefold() for t in article.tags):
                continue
            result.append(article)
        return result

    def openArticle(self, user: User, article: Article) -> Article:
        """Открытие статьи: проверка доступа, +1 просмотр, свежая копия из БД."""
        readArticleAs(user, article)
        return self.db.getArticle(article.id)

    def reload(self, article: Article) -> Article:
        return self.db.getArticle(article.id)

    def addComment(self, user: User, article: Article, text: str) -> Comment:
        return leaveCommentAs(user, article, text)


class ModerationController:
    def __init__(self, db: Database):
        self.db = db

    def getReviewQueue(self, editor: Editor) -> List[Article]:
        ids = {c.id for c in editor.categories}
        return [a for a in self.db.getArticles(status=ArticleStatus.UNDER_REVIEW)
                if a.category is not None and a.category.id in ids]

    def getMyArticles(self, author: User) -> List[Article]:
        return self.db.getArticles(authorId=author.id)

    def findReturnComment(self, user: User, article: Article) -> Optional[str]:
        """Последний комментарий редактора к возвращённой статье."""
        for n in self.db.getNotifications(user):
            if n.article is not None and n.article.id == article.id and "возвращена на доработку" in n.message:
                return n.message.split("Комментарий редактора:", 1)[-1].strip()
        return None


class ProfileController:
    def __init__(self, db: Database):
        self.db = db

    def updateProfile(self, user: User, lastName: str, firstName: str, email: str,
                      department: Optional[Department]) -> None:
        if not lastName.strip() or not firstName.strip():
            raise ValueError("Фамилия и имя не могут быть пустыми")
        if not EMAIL_RE.match(email.strip()):
            raise ValueError("Введите корректный email")
        old = (user.lastName, user.firstName, user.email, user.department)
        user.lastName, user.firstName = lastName.strip(), firstName.strip()
        user.email, user.department = email.strip(), department
        try:
            self.db.saveUserProfile(user)
        except ValueError:
            user.lastName, user.firstName, user.email, user.department = old
            raise
