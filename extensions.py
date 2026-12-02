# -*- coding: utf-8 -*-
"""
Три направления развития системы (диаграммы классов «Базовая диаграмма + Направление N»).

Классы реализованы как заготовки с упрощённой логикой и в основной UI не подключены.
Чтобы добавить «изменённые» (Modified) члены базовых классов, вызовите
enableExtensions(): она дополняет Author, Article, Admin и User.

    1. ИИ-помощник:      AIAssistant, TextAnalyzer, TagPredictor, SummaryGenerator, AIAnalysisResult
    2. Экспорт/рассылка: ExportContext, ExportStrategy (Pdf/Email/Telegram), ExportLog
    3. Геймификация:     GamificationEngine, PointsAccount, Badge, UserAchievement
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections import Counter
from datetime import datetime
from typing import Dict, List, Optional

from models import Admin, Article, ArticleStatus, Author, Tag, User


# ============================ Направление 1. ИИ-помощник =====================
class TextAnalyzer:
    def checkGrammar(self, text: str) -> List[str]:
        errors = []
        if "  " in text:
            errors.append("Найдены двойные пробелы")
        if re.search(r"\s[,.;:!?]", text):
            errors.append("Пробел перед знаком препинания")
        for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
            if sentence and sentence[0].islower():
                errors.append(f"Предложение начинается со строчной буквы: «{sentence[:25]}...»")
        return errors


class TagPredictor:
    STOP = {"который", "которые", "также", "может", "можно", "этого", "этой", "статье", "статья", "между"}

    def predictTags(self, text: str) -> List[str]:
        words = [w.lower() for w in re.findall(r"[A-Za-zА-Яа-яЁё]{5,}", text)]
        counts = Counter(w for w in words if w not in self.STOP)
        return [w for w, _ in counts.most_common(3)]


class SummaryGenerator:
    def createAnnotation(self, text: str) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        summary = " ".join(sentences[:2])
        return summary if len(summary) <= 200 else summary[:197].rstrip() + "..."


class AIAnalysisResult:
    def __init__(self, errors: List[str], suggestedTags: List[str], generatedSummary: str):
        self.errors = errors
        self.suggestedTags = suggestedTags
        self.generatedSummary = generatedSummary

    def applyToArticle(self, article: Article) -> None:
        known = {t.name.casefold() for t in article.tags}
        for name in self.suggestedTags:
            if name.casefold() not in known:
                article.tags.append(Tag(None, name))


class AIAssistant:
    def __init__(self):
        self._analyzer, self._predictor, self._summarizer = TextAnalyzer(), TagPredictor(), SummaryGenerator()

    def analyzeText(self, text: str) -> AIAnalysisResult:
        return AIAnalysisResult(self._analyzer.checkGrammar(text), self._predictor.predictTags(text),
                                self._summarizer.createAnnotation(text))

    def suggestTags(self, text: str) -> List[Tag]:
        return [Tag(None, name) for name in self._predictor.predictTags(text)]

    def generateSummary(self, text: str) -> str:
        return self._summarizer.createAnnotation(text)


# ====================== Направление 2. Экспорт и рассылка =====================
class ExportLog:
    def __init__(self, articleId: int, channel: str, sentDate: Optional[datetime] = None):
        self.articleId = articleId
        self.channel = channel
        self.sentDate = sentDate or datetime.now()

    def logExport(self) -> None:
        print(f"[ExportLog] {self.sentDate:%d.%m.%Y %H:%M} статья #{self.articleId} → {self.channel}")


class ExportStrategy(ABC):
    @abstractmethod
    def export(self, article: Article) -> None: ...

    def _logToExportLog(self, article: Article, channel: str) -> None:
        ExportLog(article.id, channel).logExport()


class PdfExportStrategy(ExportStrategy):
    def export(self, article: Article) -> None:
        self._logToExportLog(article, "PDF")          # здесь: генерация PDF-файла


class EmailExportStrategy(ExportStrategy):
    def export(self, article: Article) -> None:
        self._logToExportLog(article, "Email")        # здесь: короткое письмо для рассылки


class TelegramExportStrategy(ExportStrategy):
    def export(self, article: Article) -> None:
        self._logToExportLog(article, "Telegram")     # здесь: пост для корпоративного бота


class ExportContext:
    def __init__(self, strategy: Optional[ExportStrategy] = None):
        self._strategy = strategy

    def setStrategy(self, strategy: ExportStrategy) -> None:
        self._strategy = strategy

    def executeExport(self, article: Article) -> None:
        if self._strategy is None:
            raise ValueError("Не выбран канал экспорта")
        if article.status != ArticleStatus.PUBLISHED:
            raise ValueError("Экспортировать можно только опубликованные статьи")
        self._strategy.export(article)


_STRATEGIES = {"pdf": PdfExportStrategy, "email": EmailExportStrategy, "telegram": TelegramExportStrategy}


# ========================= Направление 3. Геймификация ========================
class PointsAccount:
    def __init__(self, userId: int, balance: int = 0, totalEarned: int = 0):
        self.userId = userId
        self.balance = balance
        self.totalEarned = totalEarned

    def addPoints(self, amount: int) -> None:
        self.balance += amount
        self.totalEarned += amount

    def spendPoints(self, amount: int) -> None:
        if amount > self.balance:
            raise ValueError("Недостаточно баллов")
        self.balance -= amount


class Badge:
    def __init__(self, id: int, name: str, description: str, condition: str, requiredPoints: int):
        self.id, self.name, self.description = id, name, description
        self.condition, self.requiredPoints = condition, requiredPoints


class UserAchievement:
    def __init__(self, userId: int, badgeId: int, earnedDate: Optional[datetime] = None):
        self.userId, self.badgeId = userId, badgeId
        self.earnedDate = earnedDate or datetime.now()


class GamificationEngine:
    _instance: Optional["GamificationEngine"] = None

    def __init__(self):
        self.badges = [Badge(1, "Новичок", "Первые баллы", "points", 10),
                       Badge(2, "Автор", "Набрано 100 баллов", "points", 100),
                       Badge(3, "Эксперт", "Набрано 500 баллов", "points", 500)]
        self.accounts: Dict[int, PointsAccount] = {}
        self.achievements: List[UserAchievement] = []

    @classmethod
    def instance(cls) -> "GamificationEngine":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def getAccount(self, user: User) -> PointsAccount:
        return self.accounts.setdefault(user.id, PointsAccount(user.id))

    def awardPoints(self, user: User, amount: int, reason: str) -> None:
        self.getAccount(user).addPoints(amount)
        self.checkAndAwardBadges(user)

    def checkAndAwardBadges(self, user: User) -> None:
        total = self.getAccount(user).totalEarned
        have = {a.badgeId for a in self.achievements if a.userId == user.id}
        for badge in self.badges:
            if badge.id not in have and total >= badge.requiredPoints:
                self.achievements.append(UserAchievement(user.id, badge.id))


# =================== «Изменённые» члены базовых классов ======================
def enableExtensions() -> None:
    """Добавляет к базовым классам методы, помеченные <<Modified>> на диаграммах направлений."""
    def requestAIAnalysis(self: Author, article: Article) -> AIAnalysisResult:
        article.aiResult = AIAssistant().analyzeText(article.content)
        return article.aiResult

    def applyAISuggestions(self: Article) -> None:
        if getattr(self, "aiResult", None) is not None:
            self.aiResult.applyToArticle(self)

    def export(self: Article, format: str) -> None:
        strategy = _STRATEGIES.get(format.lower())
        if strategy is None:
            raise ValueError(f"Неизвестный формат экспорта: {format}")
        ExportContext(strategy()).executeExport(self)

    def configureExportChannels(self: Admin) -> None:
        print("Каналы экспорта:", ", ".join(_STRATEGIES))

    def publishArticle(self: Author, article: Article) -> None:
        article.onPublished()

    def onPublished(self: Article) -> None:
        if self.author is not None:
            GamificationEngine.instance().awardPoints(self.author, 50, "Публикация статьи")

    Author.requestAIAnalysis = requestAIAnalysis
    Author.publishArticle = publishArticle
    Article.aiResult = None
    Article.applyAISuggestions = applyAISuggestions
    Article.export = export
    Article.onPublished = onPublished
    Admin.configureExportChannels = configureExportChannels
    User.pointsAccount = property(lambda self: GamificationEngine.instance().getAccount(self))
