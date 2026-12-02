# -*- coding: utf-8 -*-
"""
Пользовательский интерфейс (Tkinter) по макетам и диаграмме состояний UI.

Окна:
    LoginScreen — «Вход в систему»
    Workspace   — рабочая область с шапкой «Вы вошли как ...» и вкладками роли:
        Читатель:       Лента блога · Профиль
        Автор:          Лента блога · Мои статьи · Профиль
        Редактор:       Лента блога · Очередь на проверку · Профиль
        Администратор:  Лента блога · Рубрики · Пользователи · Профиль
    Внутри вкладок: просмотр статьи, форма статьи, форма модерации, форма рубрики.
"""
from __future__ import annotations

import os
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List, Optional

from controllers import (AuthController, AuthError, FeedController, ModerationController,
                         ProfileController)
from database import Database
from models import ROLE_TITLES, Article, ArticleStatus, Author, Category, Reader, Tag, User

APP_TITLE = "Платформа корпоративных блогов"
ERROR_COLOR = "#b00020"
MUTED_COLOR = "#666666"


def fmtDate(dt: Optional[datetime]) -> str:
    return dt.strftime("%d.%m.%Y") if dt else "—"


def fmtDateTime(dt: Optional[datetime]) -> str:
    return dt.strftime("%d.%m.%Y %H:%M") if dt else "—"


# --------------------------------------------------------------------------
# Вспомогательные виджеты
# --------------------------------------------------------------------------
class WrapLabel(ttk.Label):
    """Метка с автопереносом текста по ширине контейнера."""

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("justify", "left")
        super().__init__(parent, **kwargs)
        self.bind("<Configure>", lambda e: self.configure(wraplength=max(e.width - 4, 80)))


class ScrollFrame(ttk.Frame):
    """Прокручиваемая область (вертикальная прокрутка колёсиком мыши)."""
    active: Optional["ScrollFrame"] = None

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._window, width=e.width))
        ScrollFrame.active = self


# --------------------------------------------------------------------------
# Приложение
# --------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.title(APP_TITLE)
        self.geometry("1000x720")
        self.minsize(820, 560)
        try:
            ttk.Style(self).theme_use("clam")
        except tk.TclError:
            pass
        base = tkfont.nametofont("TkDefaultFont")
        self.fontBold = base.copy()
        self.fontBold.configure(weight="bold")
        self.fontTitle = base.copy()
        self.fontTitle.configure(weight="bold", size=base.cget("size") + 4)
        self.container = ttk.Frame(self)
        self.container.pack(fill="both", expand=True)
        self.current: Optional[ttk.Frame] = None
        self.bind_all("<MouseWheel>", self._onWheel)
        self.bind_all("<Button-4>", self._onWheel)
        self.bind_all("<Button-5>", self._onWheel)
        self.showLogin()

    def _onWheel(self, event) -> None:
        sf = ScrollFrame.active
        if sf is None or not sf.winfo_exists() or isinstance(event.widget, tk.Text):
            return
        if sf.inner.winfo_height() <= sf.canvas.winfo_height():
            return
        if getattr(event, "num", 0) == 4:
            step = -1
        elif getattr(event, "num", 0) == 5:
            step = 1
        else:
            step = -1 if event.delta > 0 else 1
        sf.canvas.yview_scroll(step, "units")

    def _swap(self, frame: ttk.Frame) -> None:
        if self.current is not None:
            self.current.destroy()
        ScrollFrame.active = None
        self.current = frame
        frame.pack(fill="both", expand=True)

    def showLogin(self) -> None:
        self._swap(LoginScreen(self))

    def showWorkspace(self, user: User) -> None:
        self._swap(Workspace(self, user))

    def exitApp(self) -> None:
        self.destroy()


# --------------------------------------------------------------------------
# Вход в систему
# --------------------------------------------------------------------------
class LoginScreen(ttk.Frame):
    def __init__(self, app: App):
        super().__init__(app.container)
        self.app = app
        self.auth = AuthController(app.db)

        box = ttk.Frame(self, padding=30)
        box.place(relx=0.5, rely=0.42, anchor="center")
        ttk.Label(box, text="Вход в систему", font=app.fontTitle).grid(row=0, column=0, columnspan=2,
                                                                       sticky="w", pady=(0, 12))
        ttk.Label(box, text="Email:").grid(row=1, column=0, sticky="w", pady=4)
        self.email = tk.StringVar()
        self.emailEntry = ttk.Entry(box, textvariable=self.email, width=32)
        self.emailEntry.grid(row=1, column=1, pady=4, padx=(8, 0))
        ttk.Label(box, text="Пароль:").grid(row=2, column=0, sticky="w", pady=4)
        self.password = tk.StringVar()
        self.passwordEntry = ttk.Entry(box, textvariable=self.password, show="•", width=32)
        self.passwordEntry.grid(row=2, column=1, pady=4, padx=(8, 0))

        ttk.Button(box, text="Войти", command=self.login).grid(row=3, column=0, columnspan=2,
                                                               sticky="w", pady=(10, 4))
        self.error = tk.StringVar()
        ttk.Label(box, textvariable=self.error, foreground=ERROR_COLOR).grid(row=4, column=0, columnspan=2,
                                                                             sticky="w")
        ttk.Separator(box).grid(row=5, column=0, columnspan=2, sticky="ew", pady=10)
        ttk.Button(box, text="Выйти из приложения", command=app.exitApp).grid(row=6, column=0, columnspan=2,
                                                                              sticky="w")
        hint = ("Тестовые учётные записи (пароль для всех: 1234):\n"
                "ivanov@company.ru — Автор\n"
                "petrov@company.ru — Редактор\n"
                "smirnov@company.ru — Администратор\n"
                "sidorov@company.ru — Читатель")
        ttk.Label(box, text=hint, foreground=MUTED_COLOR, justify="left").grid(row=7, column=0, columnspan=2,
                                                                               sticky="w", pady=(16, 0))
        self.emailEntry.bind("<Return>", lambda e: self.login())
        self.passwordEntry.bind("<Return>", lambda e: self.login())
        self.emailEntry.focus_set()

    def login(self) -> None:
        try:
            user = self.auth.login(self.email.get(), self.password.get())
        except AuthError as exc:
            self.error.set(f"Ошибка: {exc}")           # состояние «ОшибкаВхода»
            self.password.set("")                       # повторить / очистить
            return
        self.app.showWorkspace(user)                    # переход на панель роли


# --------------------------------------------------------------------------
# Рабочая область пользователя
# --------------------------------------------------------------------------
class Workspace(ttk.Frame):
    NAV = {
        "reader": [("Лента блога", "viewFeed"), ("Профиль", "viewProfile")],
        "author": [("Лента блога", "viewFeed"), ("Мои статьи", "viewMyArticles"), ("Профиль", "viewProfile")],
        "editor": [("Лента блога", "viewFeed"), ("Очередь на проверку", "viewQueue"),
                   ("Профиль", "viewProfile")],
        "admin": [("Лента блога", "viewFeed"), ("Рубрики", "viewCategories"),
                  ("Пользователи", "viewUsers"), ("Профиль", "viewProfile")],
    }

    def __init__(self, app: App, user: User):
        super().__init__(app.container)
        self.app = app
        self.db = app.db
        self.user = user
        self.auth = AuthController(self.db)
        self.feedCtl = FeedController(self.db)
        self.modCtl = ModerationController(self.db)
        self.profileCtl = ProfileController(self.db)

        header = ttk.Frame(self)
        header.pack(fill="x", padx=12, pady=(10, 2))
        self.headerText = tk.StringVar()
        self.refreshHeader()
        ttk.Label(header, textvariable=self.headerText, font=app.fontBold).pack(side="left")
        ttk.Button(header, text="Выйти из учётной записи", command=self.logout).pack(side="right")

        nav = ttk.Frame(self)
        nav.pack(fill="x", padx=12, pady=4)
        for title, method in self.NAV[user.roleCode]:
            ttk.Button(nav, text=title, command=getattr(self, method)).pack(side="left", padx=(0, 6))
        ttk.Separator(self).pack(fill="x", padx=12)

        self.content = ttk.Frame(self)
        self.content.pack(fill="both", expand=True)
        self.viewFeed()

    # ------------------------------------------------------------ общее
    def refreshHeader(self) -> None:
        self.headerText.set(f"Вы вошли как: {self.user.shortName} ({self.user.role})")

    def logout(self) -> None:
        self.auth.logout(self.user)
        self.app.showLogin()

    def page(self) -> ttk.Frame:
        """Очищает область вкладки и возвращает новый прокручиваемый контейнер."""
        for child in self.content.winfo_children():
            child.destroy()
        scroll = ScrollFrame(self.content)
        scroll.pack(fill="both", expand=True)
        inner = ttk.Frame(scroll.inner, padding=14)
        inner.pack(fill="both", expand=True)
        return inner

    def heading(self, parent, text: str) -> None:
        ttk.Label(parent, text=text, font=self.app.fontBold).pack(anchor="w", pady=(0, 4))

    @staticmethod
    def showError(exc: Exception) -> None:
        messagebox.showerror("Ошибка", str(exc))

    @staticmethod
    def showInfo(text: str) -> None:
        messagebox.showinfo(APP_TITLE, text)

    @staticmethod
    def excerpt(article: Article, limit: int = 110) -> str:
        text = " ".join(article.content.split())
        return (text[:limit].rstrip() + "...") if len(text) > limit else text

    # ----------------------------------------------------- Лента блога
    def viewFeed(self, categoryId: Optional[int] = None, query: str = "") -> None:
        p = self.page()
        categories = self.feedCtl.availableCategories(self.user)

        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Рубрика:").pack(side="left")
        current = next((c.name for c in categories if c.id == categoryId), "Все")
        catVar = tk.StringVar(value=current)
        ttk.Combobox(bar, textvariable=catVar, values=["Все"] + [c.name for c in categories],
                     state="readonly", width=18).pack(side="left", padx=(4, 16))
        ttk.Label(bar, text="Поиск:").pack(side="left")
        queryVar = tk.StringVar(value=query)
        entry = ttk.Entry(bar, textvariable=queryVar, width=28)
        entry.pack(side="left", padx=4)

        def find() -> None:
            cat = next((c for c in categories if c.name == catVar.get()), None)
            self.viewFeed(cat.id if cat else None, queryVar.get())

        entry.bind("<Return>", lambda e: find())
        ttk.Button(bar, text="Найти", command=find).pack(side="left")

        if isinstance(self.user, Author):
            ttk.Button(p, text="Написать статью",
                       command=lambda: self.viewArticleForm(None, self.viewMyArticles)).pack(anchor="w", pady=4)

        category = next((c for c in categories if c.id == categoryId), None)
        articles = self.feedCtl.getFeed(self.user, category, query)
        if not articles:
            ttk.Separator(p).pack(fill="x", pady=6)
            ttk.Label(p, text="Статьи не найдены", foreground=MUTED_COLOR).pack(anchor="w")
        for article in articles:
            card = ttk.Frame(p)
            card.pack(fill="x", pady=(4, 0))
            ttk.Separator(card).pack(fill="x", pady=(0, 6))
            ttk.Label(card, text=article.title, font=self.app.fontBold).pack(anchor="w")
            ttk.Label(card, text=f"{article.author.shortName} • {fmtDate(article.publishDate)} • "
                                 f"Рубрика: {article.category.name if article.category else '—'}").pack(anchor="w")
            WrapLabel(card, text=self.excerpt(article)).pack(fill="x", anchor="w")
            ttk.Button(card, text="Читать далее",
                       command=lambda a=article: self.viewArticle(
                           a, lambda: self.viewFeed(categoryId, query), "<- Назад к ленте")
                       ).pack(anchor="w", pady=4)

    # ---------------------------------------------- Просмотр статьи
    def viewArticle(self, article: Article, back: Callable[[], None], backText: str,
                    countView: bool = True) -> None:
        try:
            article = (self.feedCtl.openArticle(self.user, article) if countView
                       else self.feedCtl.reload(article))
        except (PermissionError, ValueError) as exc:
            self.showError(exc)
            return
        p = self.page()
        ttk.Button(p, text=backText, command=back).pack(anchor="w", pady=(0, 6))
        ttk.Separator(p).pack(fill="x")
        ttk.Label(p, text=article.title, font=self.app.fontTitle).pack(anchor="w", pady=(6, 0))
        ttk.Label(p, text=f"{article.author.shortName} • {fmtDate(article.publishDate or article.createdAt)} • "
                          f"Рубрика: {article.category.name if article.category else '—'}").pack(anchor="w")
        if article.tags:
            ttk.Label(p, text="Теги: " + ", ".join(t.name for t in article.tags),
                      foreground=MUTED_COLOR).pack(anchor="w")
        ttk.Separator(p).pack(fill="x", pady=6)
        WrapLabel(p, text=article.content).pack(fill="x", anchor="w")
        if article.images:
            ttk.Label(p, text="Картинки: " + ", ".join(os.path.basename(i) for i in article.images),
                      foreground=MUTED_COLOR).pack(anchor="w", pady=(6, 0))
        ttk.Separator(p).pack(fill="x", pady=6)
        ttk.Label(p, text=f"Просмотров: {article.getViewStats().getViewsCount()}").pack(anchor="w")

        if isinstance(self.user, Reader):
            self._subscriptionBar(p, article, back, backText)

        ttk.Label(p, text=f"Комментарии ({len(article.comments)}):", font=self.app.fontBold).pack(
            anchor="w", pady=(8, 2))
        for comment in article.comments:
            WrapLabel(p, text=f"• {comment.author.shortName} ({fmtDateTime(comment.date)}): "
                              f"{comment.text}").pack(fill="x", anchor="w")
        ttk.Separator(p).pack(fill="x", pady=6)

        if article.status == ArticleStatus.PUBLISHED:
            ttk.Label(p, text="Написать комментарий").pack(anchor="w")
            commentVar = tk.StringVar()
            entry = ttk.Entry(p, textvariable=commentVar)
            entry.pack(fill="x", pady=4)

            def send() -> None:
                try:
                    self.feedCtl.addComment(self.user, article, commentVar.get())
                except (ValueError, PermissionError) as exc:
                    self.showError(exc)
                    return
                self.viewArticle(article, back, backText, countView=False)

            entry.bind("<Return>", lambda e: send())
            ttk.Button(p, text="Отправить", command=send).pack(anchor="w")
        else:
            ttk.Label(p, text=f"Статус: {article.status.value}. Комментарии доступны после публикации.",
                      foreground=MUTED_COLOR).pack(anchor="w")

    def _subscriptionBar(self, p, article: Article, back, backText) -> None:
        row = ttk.Frame(p)
        row.pack(anchor="w", pady=4)
        targets = [("автора", "author", article.author)]
        if article.category is not None:
            targets.append(("рубрику", "category", article.category))
        for label, kind, target in targets:
            done = self.db.isSubscribed(self.user, kind, target.id)
            ttk.Button(row, text=("Вы подписаны на " if done else "Подписаться на ") + label,
                       state="disabled" if done else "normal",
                       command=lambda t=target: self._subscribe(t, article, back, backText)
                       ).pack(side="left", padx=(0, 6))

    def _subscribe(self, target, article, back, backText) -> None:
        try:
            self.user.subscribeTo(target)
        except (ValueError, TypeError) as exc:
            self.showError(exc)
            return
        self.viewArticle(article, back, backText, countView=False)

    # --------------------------------------------------- Мои статьи
    def viewMyArticles(self) -> None:
        p = self.page()
        self.heading(p, "Мои статьи")
        articles = self.modCtl.getMyArticles(self.user)
        if not articles:
            ttk.Label(p, text="У вас пока нет статей", foreground=MUTED_COLOR).pack(anchor="w")
        for i, article in enumerate(articles, 1):
            ttk.Separator(p).pack(fill="x", pady=(6, 4))
            ttk.Label(p, text=f"{i}. {article.title}").pack(anchor="w")
            ttk.Label(p, text=f"Статус: {article.status.value} • "
                              f"Дата: {fmtDate(article.publishDate or article.createdAt)}").pack(anchor="w")
            if article.canBeEdited():
                ttk.Button(p, text="Редактировать",
                           command=lambda a=article: self.viewArticleForm(a, self.viewMyArticles)
                           ).pack(anchor="w", pady=4)
            else:
                ttk.Button(p, text="Просмотр",
                           command=lambda a=article: self.viewArticle(
                               a, self.viewMyArticles, "<- Назад к моим статьям")
                           ).pack(anchor="w", pady=4)
        ttk.Separator(p).pack(fill="x", pady=6)
        ttk.Button(p, text="Написать новую статью",
                   command=lambda: self.viewArticleForm(None, self.viewMyArticles)).pack(anchor="w")

    # --------------------------------------------------- Форма статьи
    def viewArticleForm(self, article: Optional[Article], back: Callable[[], None]) -> None:
        p = self.page()
        self.heading(p, "Новая статья" if article is None else "Редактирование статьи")
        if article is not None and article.status == ArticleStatus.RETURNED:
            remark = self.modCtl.findReturnComment(self.user, article)
            WrapLabel(p, text="Статья возвращена на доработку." +
                              (f" Комментарий редактора: {remark}" if remark else ""),
                      foreground=ERROR_COLOR).pack(fill="x", pady=(0, 6))

        categories = self.feedCtl.availableCategories(self.user)
        state = {"article": article}
        images: List[str] = list(article.images) if article else []

        form = ttk.Frame(p)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="Заголовок:").grid(row=0, column=0, sticky="w", pady=4)
        titleVar = tk.StringVar(value=article.title if article else "")
        ttk.Entry(form, textvariable=titleVar).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(form, text="Рубрика:").grid(row=1, column=0, sticky="w", pady=4)
        catVar = tk.StringVar(value=article.category.name if article and article.category else "")
        ttk.Combobox(form, textvariable=catVar, values=[c.name for c in categories],
                     state="readonly", width=24).grid(row=1, column=1, sticky="w", padx=(8, 0))
        ttk.Label(form, text="Теги (через запятую):").grid(row=2, column=0, sticky="w", pady=4)
        tagsVar = tk.StringVar(value=", ".join(t.name for t in article.tags) if article else "")
        ttk.Entry(form, textvariable=tagsVar).grid(row=2, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(form, text="Картинки:").grid(row=3, column=0, sticky="w", pady=4)
        imagesRow = ttk.Frame(form)
        imagesRow.grid(row=3, column=1, sticky="w", padx=(8, 0))
        imagesVar = tk.StringVar()

        def refreshImages() -> None:
            imagesVar.set(", ".join(os.path.basename(i) for i in images) or "не добавлены")

        def addImage() -> None:
            path = filedialog.askopenfilename(
                title="Выберите картинку",
                filetypes=[("Изображения", "*.png *.jpg *.jpeg *.gif *.bmp"), ("Все файлы", "*.*")])
            if path:
                images.append(path)
                refreshImages()

        refreshImages()
        ttk.Button(imagesRow, text="Добавить картинку", command=addImage).pack(side="left")
        ttk.Label(imagesRow, textvariable=imagesVar, foreground=MUTED_COLOR).pack(side="left", padx=8)

        ttk.Label(p, text="Текст статьи:").pack(anchor="w", pady=(8, 2))
        textBox = tk.Text(p, height=14, wrap="word", undo=True)
        textBox.pack(fill="x")
        if article:
            textBox.insert("1.0", article.content)

        def save(submit: bool) -> None:
            tags, seen = [], set()
            for raw in tagsVar.get().split(","):
                name = raw.strip()
                if name and name.casefold() not in seen:
                    seen.add(name.casefold())
                    tags.append(Tag(None, name))
            category = next((c for c in categories if c.name == catVar.get()), None)
            text = textBox.get("1.0", "end").strip()
            try:
                current = state["article"]
                if current is None:
                    current = self.user.createDraft(titleVar.get(), text, category, tags, list(images))
                    state["article"] = current
                else:
                    current.updateDetails(titleVar.get(), category, tags, list(images))
                    self.user.reviseDraft(current, text)
                if submit:
                    self.user.submitForReview(current)
            except (ValueError, PermissionError) as exc:
                self.showError(exc)
                return
            self.showInfo("Статья отправлена на проверку редактору." if submit else "Черновик сохранён.")
            back()

        buttons = ttk.Frame(p)
        buttons.pack(anchor="w", pady=10)
        ttk.Button(buttons, text="Сохранить черновик", command=lambda: save(False)).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Отправить на проверку", command=lambda: save(True)).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Отмена", command=back).pack(side="left")

    # --------------------------------------------- Очередь на проверку
    def viewQueue(self) -> None:
        p = self.page()
        self.heading(p, "Очередь на проверку")
        articles = self.modCtl.getReviewQueue(self.user)
        if not articles:
            ttk.Label(p, text="Нет статей, ожидающих проверки", foreground=MUTED_COLOR).pack(anchor="w")
        for i, article in enumerate(articles, 1):
            ttk.Separator(p).pack(fill="x", pady=(6, 4))
            ttk.Label(p, text=f"{i}. {article.title}").pack(anchor="w")
            ttk.Label(p, text=f"Автор: {article.author.shortName} • Дата: {fmtDate(article.createdAt)} • "
                              f"Рубрика: {article.category.name}").pack(anchor="w")
            ttk.Button(p, text="Проверить текст",
                       command=lambda a=article: self.viewReview(a)).pack(anchor="w", pady=4)

    def viewReview(self, article: Article) -> None:
        try:
            self.user.reviewArticle(article)
        except (ValueError, PermissionError) as exc:
            self.showError(exc)
            self.viewQueue()
            return
        p = self.page()
        ttk.Button(p, text="<- Назад к очереди", command=self.viewQueue).pack(anchor="w", pady=(0, 6))
        ttk.Separator(p).pack(fill="x")
        self.heading(p, article.title)
        ttk.Label(p, text=f"Автор: {article.author.shortName} • {fmtDate(article.createdAt)} • "
                          f"Рубрика: {article.category.name}").pack(anchor="w")
        ttk.Separator(p).pack(fill="x", pady=6)
        WrapLabel(p, text=article.content).pack(fill="x", anchor="w")
        ttk.Separator(p).pack(fill="x", pady=6)
        ttk.Label(p, text="Комментарий к статье:").pack(anchor="w")
        commentBox = tk.Text(p, height=4, wrap="word")
        commentBox.pack(fill="x", pady=4)

        def approve() -> None:
            try:
                self.user.approve(article)
            except (ValueError, PermissionError) as exc:
                self.showError(exc)
                return
            self.showInfo("Статья опубликована. Автор получил уведомление.")
            self.viewQueue()

        def reject() -> None:
            try:
                self.user.returnForRevision(article, commentBox.get("1.0", "end"))
            except (ValueError, PermissionError) as exc:
                self.showError(exc)
                return
            self.showInfo("Статья возвращена автору на доработку.")
            self.viewQueue()

        buttons = ttk.Frame(p)
        buttons.pack(anchor="w", pady=6)
        ttk.Button(buttons, text="Одобрить и опубликовать", command=approve).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Вернуть на доработку", command=reject).pack(side="left")

    # ------------------------------------------ Управление рубриками
    def viewCategories(self, editing: Optional[Category] = None) -> None:
        p = self.page()
        self.heading(p, "Управление рубриками")
        for category in self.db.getCategories():
            row = ttk.Frame(p)
            row.pack(fill="x", pady=1)
            editor = category.editor.shortName if category.editor else "не назначен"
            ttk.Label(row, text=f"• {category.name} — Редактор: {editor} — Доступ: {category.accessTitle}"
                      ).pack(side="left")
            ttk.Button(row, text="Изменить",
                       command=lambda c=category: self.viewCategories(c)).pack(side="left", padx=8)
        ttk.Separator(p).pack(fill="x", pady=8)
        self.heading(p, "Создать / Изменить рубрику" if editing is None
                   else f"Изменить рубрику «{editing.name}»")

        departments = self.db.getDepartments()
        editors = self.db.getUsers("editor")
        accessValues = ["Вся компания"] + [f"Только отдел {d.name}" for d in departments]
        editorValues = ["не назначен"] + [e.shortName for e in editors]

        form = ttk.Frame(p)
        form.pack(anchor="w")
        ttk.Label(form, text="Название:").grid(row=0, column=0, sticky="w", pady=4)
        nameVar = tk.StringVar(value=editing.name if editing else "")
        ttk.Entry(form, textvariable=nameVar, width=34).grid(row=0, column=1, padx=(8, 0), sticky="w")
        ttk.Label(form, text="Уровень доступа:").grid(row=1, column=0, sticky="w", pady=4)
        accessCb = ttk.Combobox(form, values=accessValues, state="readonly", width=32)
        accessCb.grid(row=1, column=1, padx=(8, 0), sticky="w")
        accessIndex = 0
        if editing and editing.isPrivate and editing.departments:
            accessIndex = 1 + next((i for i, d in enumerate(departments)
                                    if d.id == editing.departments[0].id), -1)
        accessCb.current(max(accessIndex, 0))
        ttk.Label(form, text="Редактор:").grid(row=2, column=0, sticky="w", pady=4)
        editorCb = ttk.Combobox(form, values=editorValues, state="readonly", width=32)
        editorCb.grid(row=2, column=1, padx=(8, 0), sticky="w")
        editorIndex = 0
        if editing and editing.editor:
            editorIndex = 1 + next((i for i, e in enumerate(editors) if e.id == editing.editor.id), -1)
        editorCb.current(max(editorIndex, 0))

        def save() -> None:
            idx = accessCb.current()
            isPrivate = idx > 0
            deps = [departments[idx - 1]] if isPrivate else []
            editor = editors[editorCb.current() - 1] if editorCb.current() > 0 else None
            try:
                if editing is None:
                    self.user.createCategory(nameVar.get(), "", isPrivate, deps, editor)
                else:
                    self.user.updateCategory(editing, nameVar.get(), isPrivate, deps, editor)
            except (ValueError, PermissionError) as exc:
                self.showError(exc)
                return
            self.showInfo("Рубрика сохранена.")
            self.viewCategories()

        buttons = ttk.Frame(p)
        buttons.pack(anchor="w", pady=10)
        ttk.Button(buttons, text="Сохранить", command=save).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Отмена", command=self.viewCategories).pack(side="left")

    # ------------------------------------ Управление пользователями
    def viewUsers(self, selectedId: str = "") -> None:
        p = self.page()
        self.heading(p, "Управление пользователями")
        idVar = tk.StringVar(value=selectedId)
        for u in self.db.getUsers():
            label = ttk.Label(p, cursor="hand2", text=f"• ID {u.id} — {u.fullName} — {u.email} — "
                                                      f"{u.department.name if u.department else '—'} — {u.role}")
            label.pack(anchor="w", pady=1)
            label.bind("<Button-1>", lambda e, uid=u.id: idVar.set(str(uid)))
        ttk.Label(p, text="Нажмите на пользователя, чтобы выбрать его ID", foreground=MUTED_COLOR
                  ).pack(anchor="w", pady=(4, 0))
        ttk.Separator(p).pack(fill="x", pady=8)
        self.heading(p, "Назначить роль")
        form = ttk.Frame(p)
        form.pack(anchor="w")
        ttk.Label(form, text="ID пользователя:").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=idVar, width=10).grid(row=0, column=1, padx=(8, 0), sticky="w")
        ttk.Label(form, text="Роль:").grid(row=1, column=0, sticky="w", pady=4)
        roleCb = ttk.Combobox(form, values=list(ROLE_TITLES.values()), state="readonly", width=20)
        roleCb.grid(row=1, column=1, padx=(8, 0), sticky="w")
        roleCb.current(0)

        def save() -> None:
            try:
                target = self.db.getUser(int(idVar.get().strip()))
            except ValueError:
                self.showError(ValueError("Введите числовой ID пользователя"))
                return
            if target is None:
                self.showError(ValueError("Пользователь с таким ID не найден"))
                return
            try:
                self.user.assignRole(target, roleCb.get())
            except (ValueError, PermissionError) as exc:
                self.showError(exc)
                return
            self.showInfo(f"Роль пользователя {target.fullName} изменена на «{roleCb.get()}».")
            self.viewUsers()

        ttk.Button(p, text="Сохранить изменения роли", command=save).pack(anchor="w", pady=10)

    # ------------------------------------------------------- Профиль
    def viewProfile(self) -> None:
        p = self.page()
        self.heading(p, "Личные данные")
        departments = self.db.getDepartments()
        form = ttk.Frame(p)
        form.pack(anchor="w")
        ttk.Label(form, text="ID пользователя:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Label(form, text=str(self.user.id)).grid(row=0, column=1, sticky="w", padx=(8, 0))
        lastVar = tk.StringVar(value=self.user.lastName)
        firstVar = tk.StringVar(value=self.user.firstName)
        emailVar = tk.StringVar(value=self.user.email)
        for row, (label, var) in enumerate((("Фамилия:", lastVar), ("Имя:", firstVar), ("Email:", emailVar)), 1):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Entry(form, textvariable=var, width=32).grid(row=row, column=1, sticky="w", padx=(8, 0))
        ttk.Label(form, text="Отдел:").grid(row=4, column=0, sticky="w", pady=3)
        depCb = ttk.Combobox(form, values=[d.name for d in departments], state="readonly", width=30)
        depCb.grid(row=4, column=1, sticky="w", padx=(8, 0))
        if self.user.department:
            depCb.set(self.user.department.name)
        ttk.Label(form, text="Роль:").grid(row=5, column=0, sticky="w", pady=3)
        ttk.Label(form, text=self.user.role).grid(row=5, column=1, sticky="w", padx=(8, 0))

        def save() -> None:
            dep = next((d for d in departments if d.name == depCb.get()), None)
            try:
                self.profileCtl.updateProfile(self.user, lastVar.get(), firstVar.get(), emailVar.get(), dep)
            except ValueError as exc:
                self.showError(exc)
                return
            self.refreshHeader()
            self.showInfo("Изменения сохранены.")

        ttk.Button(p, text="Сохранить изменения", command=save).pack(anchor="w", pady=8)

        ttk.Separator(p).pack(fill="x", pady=6)
        notifications = self.db.getNotifications(self.user)
        unread = [n for n in notifications if not n.isRead]
        self.heading(p, f"Уведомления ({len(notifications)}, непрочитанных: {len(unread)})")
        if not notifications:
            ttk.Label(p, text="Уведомлений нет", foreground=MUTED_COLOR).pack(anchor="w")
        for n in notifications[:30]:
            extra = {} if n.isRead else {"font": self.app.fontBold}     # непрочитанные — жирным
            WrapLabel(p, text=f"• {fmtDateTime(n.createdAt)} — {n.source + ': ' if n.source else ''}{n.message}",
                      **extra).pack(fill="x", anchor="w", pady=1)
        if unread:
            def readAll() -> None:
                for n in unread:
                    n.markAsRead()
                self.viewProfile()
            ttk.Button(p, text="Отметить все как прочитанные", command=readAll).pack(anchor="w", pady=8)
