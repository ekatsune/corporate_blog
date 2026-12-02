"""
Платформа для создания и управления корпоративными блогами.

Запуск:   python main.py
Требуется Python 3.9+ с Tkinter (в Linux: sudo apt install python3-tk).
При первом запуске создаётся файл corpblog.db с тестовыми данными.

Тестовые учётные записи (пароль у всех: 1234):
    ivanov@company.ru     — Автор
    sidorova@company.ru   — Автор (HR)
    petrov@company.ru     — Редактор (рубрики IT и HR)
    smirnov@company.ru    — Администратор
    sidorov@company.ru    — Читатель (Маркетинг)
    kuznetsov@company.ru  — Читатель (IT)
"""
import os

from database import Database
from ui import App


def main() -> None:
    dbPath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpblog.db")
    db = Database(dbPath)
    App(db).mainloop()


if __name__ == "__main__":
    main()
