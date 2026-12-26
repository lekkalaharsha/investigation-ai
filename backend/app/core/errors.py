"""An error the UI knows how to explain. The code is a fixed name and never holds case values."""


class AppError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
