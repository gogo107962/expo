"""서비스 계층 오류. 서버(app.py)는 이 예외를 HTTP 상태 코드 + {"error": ..., "detail": ...} JSON으로 바꾼다.

프런트는 지금까지 응답 본문의 `error` 키만 보고 메시지를 표시해 왔으므로 그 형식을 유지한다.
"""


class ApiError(Exception):
    def __init__(self, status: int, message: str, detail=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.detail = detail

    def body(self):
        out = {"error": self.message}
        if self.detail is not None:
            out["detail"] = self.detail
        return out


class NotFound(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(404, message, detail)


class BadRequest(ApiError):
    def __init__(self, message, detail=None):
        super().__init__(400, message, detail)
