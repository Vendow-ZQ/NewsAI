"""LangGraph 节点函数 -- 包装 Agent 为图节点。"""

from core.agents.task import resolve_task, update_required

from core.graph.state import NewsAIState
from core.agents.trend_scout import TrendScoutAgent
from core.agents.topic_curator import TopicCuratorAgent
from core.agents.content_writer import ContentWriterAgent
from core.agents.visual_designer import VisualDesignerAgent
from core.agents.script_writer import ScriptWriterAgent
from core.agents.reviewer import ReviewerAgent
from core.agents.editor import EditorAgent
from core.agents.distributor import DistributorAgent
from core.agents.analyst import AnalystAgent


def _make_log(agent: str, status: str, **kwargs) -> list:
    """创建单条执行日志（用于Annotated合并）"""
    return [{"agent": agent, "status": status, **kwargs}]


def _agent_context(state: NewsAIState) -> dict:
    """构建Agent执行上下文，统一传递topic_id和asset_id。"""
    ctx = {}
    if state.current_topic_id:
        ctx["topic_id"] = state.current_topic_id
    if state.current_asset_id:
        ctx["asset_id"] = state.current_asset_id
    if state.koc_id:
        ctx["koc_id"] = state.koc_id
    return ctx


def _simple_node(agent_type, storage, llm):
    def node(state):
        result = agent_type(storage, llm).execute(_agent_context(state))
        return {"execution_log": _make_log(agent_type.name, "完成", result=result)}
    return node


def create_trend_scout_node(storage, llm):
    return _simple_node(TrendScoutAgent, storage, llm)


def create_topic_curator_node(storage, llm):
    def node(state):
        result = TopicCuratorAgent(storage, llm).execute(_agent_context(state))
        if not result.get("selected_topic_id") or not result.get("asset_id"):
            raise RuntimeError("选题未返回完整的任务标识")
        return {
            "current_topic_id": result["selected_topic_id"],
            "current_asset_id": result["asset_id"],
            "execution_log": _make_log("小编", "完成", result=result),
        }
    return node


def create_content_writer_node(storage, llm):
    def node(state):
        if not state.current_topic_id:
            raise RuntimeError("缺少选题 ID")
        ctx = _agent_context(state)
        _, asset = resolve_task(storage, ctx, {"已选中"})
        ctx["asset_id"] = asset["id"]
        result = ContentWriterAgent(storage, llm).execute(ctx)
        return {
            "current_asset_id": asset["id"],
            "execution_log": _make_log("小文", "完成", result=result),
        }
    return node


def create_visual_designer_node(storage, llm):
    return _simple_node(VisualDesignerAgent, storage, llm)


def create_script_writer_node(storage, llm):
    return _simple_node(ScriptWriterAgent, storage, llm)


def create_production_sync_node(storage, llm):
    def node(state):
        from core.agents.base import current_timestamp_ms
        if state.errors or not state.current_topic_id or not state.current_asset_id:
            raise RuntimeError("生产异常或任务标识缺失")
        topic, asset = resolve_task(storage, _agent_context(state), {"生产中", "已选中"})
        if any(asset.get(k) != "已完成" for k in ("文案状态", "配图状态", "视频状态")):
            raise RuntimeError(f"生产组未完成: {asset['id']}")
        update_required(storage, "内容资产库", asset["id"], {"生产完成时间": current_timestamp_ms()})
        update_required(storage, "选题库", topic["id"], {"选题状态": "审改中"})
        return {"execution_log": _make_log("production_sync", "完成")}
    return node


def create_reviewer_node(storage, llm):
    def node(state):
        ctx = _agent_context(state)
        ctx["max_revisions"] = state.max_revisions
        result = ReviewerAgent(storage, llm).execute(ctx)
        review = result["review_result"]
        verdict = {"pass": "通过", "needs_revision": "需修改",
                   "human_review": "待人工审核"}[review["verdict"]]
        if review.get("forced_pass"):
            raise RuntimeError("拒绝强制通过")
        return {
            "execution_log": _make_log("小审", "完成", verdict=verdict),
            "review_verdict": verdict,
            "revision_count": result["revision_count"] + 1,
        }
    return node


def create_editor_node(storage, llm):
    return _simple_node(EditorAgent, storage, llm)


def create_distributor_node(storage, llm):
    return _simple_node(DistributorAgent, storage, llm)


def create_analyst_node(storage, llm):
    return _simple_node(AnalystAgent, storage, llm)
