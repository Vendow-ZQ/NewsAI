"""只有明确通过的任务可以进入分发。"""

from core.graph.state import NewsAIState


def should_continue_review(state: NewsAIState) -> str:
    if state.errors:
        return "停止"
    if state.review_verdict == "通过":
        return "审改完成"
    if state.review_verdict == "需修改" and state.revision_count < state.max_revisions:
        return "继续审改"
    return "停止"
