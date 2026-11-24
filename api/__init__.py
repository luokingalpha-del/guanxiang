"""API 层：FastAPI 装配 + 路由 + SQLite 持久化。

业务逻辑不在这里——编排在 `engine/orchestrator/`，排盘在 `engine/*/`。
这一层只负责 HTTP/SSE、落库与错误码映射。
"""
