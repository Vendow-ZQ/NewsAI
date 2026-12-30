"""离线回归。真实图、审核与分发逻辑，不请求飞书或模型。"""
import subprocess
import sys
from types import SimpleNamespace

import pytest

from core.agents import reviewer, EditorAgent, DistributorAgent
from core.agents.task import resolve_task
from core.storage.interface import StorageError
from core.graph import nodes, NewsAIState, build_newsai_graph
from core.graph.edges import should_continue_review
from feishu_adapter.docs import feishu_doc_storage


class Store:
    def __init__(self):
        self.rows = {"KOC-001": {"账号名": "测试编辑部"}}
        for key in ("A", "B"):
            self.rows[key] = {"id": key, "选题状态": "审改中", "关联资产ID": key+"1"}
            self.rows[key+"1"] = {
                "id": key+"1", "选题ID": key, "审改轮次": 0,
                "文案状态": "已完成", "配图状态": "已完成", "视频状态": "已完成",
                "文案文档链接": "text", "图片提示词文档链接": "pics", "视频脚本文档链接": "video",
            }

    def get_by_id(self, table, key):
        if key in self.rows:
            return SimpleNamespace(data=self.rows[key])

    def query(self, table, filters, limit):
        return [self.get_by_id(table, key) for key in ("A", "B")]

    def update(self, table, key, fields):
        self.rows[key].update(fields)

    def create(self, table, fields):
        assert table == "Agent协作日志"


class Docs:
    def extract_doc_id_from_url(self, link):
        return link

    def read_doc_content(self, key):
        return "稿件"

    def create_doc(self, title):
        return title

    def append_section(self, key, content):
        assert content

    def set_permissions(self, key, share_type):
        pass

    def get_share_url(self, key):
        return "https://test.invalid/docx/" + key


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(feishu_doc_storage, "FeishuDocStorage", Docs)
    return Store()


def versions():
    return {k: {v: "内容"} for k, v in zip(
        ["公众号", "小红书", "视频号", "抖音", "B站竖屏"],
        ["正文", "正文", "描述", "口播文案", "简介"])}


def test_two_processes():
    cmd = [sys.executable, "-c", "from core.storage.id_generator import IDGenerator;"
           "print(IDGenerator.generate('TOPIC'))"]
    assert subprocess.check_output(cmd) != subprocess.check_output(cmd)


@pytest.mark.parametrize("ctx", [{}, {"topic_id": "X"}, {"topic_id": "B", "asset_id": "A1"}])
def test_no_fallback(store, ctx):
    with pytest.raises(RuntimeError):
        resolve_task(store, ctx, {"审改中"})


def test_isolation(store):
    ctx = {"topic_id": "B", "asset_id": "B1"}
    for cls in (reviewer.ReviewerAgent, EditorAgent):
        assert cls(store, None)._read_upstream(ctx)["asset"]["id"] == "B1"
    store.rows["B1"]["选题ID"] = "A"
    with pytest.raises(RuntimeError):
        resolve_task(store, ctx, {"审改中"})


@pytest.mark.parametrize("verdict,errors", [(None, []), ("未知", []), ("通过", ["超时"])])
def test_fail_closed(verdict, errors):
    assert should_continue_review(NewsAIState(review_verdict=verdict, errors=errors)) == "停止"


def test_no_direct_distribution(store):
    store.rows["B"]["选题状态"] = "分发中"
    with pytest.raises(RuntimeError):
        DistributorAgent(store, None)._read_upstream({"topic_id": "B"})


@pytest.mark.parametrize("kind", ["empty", "partial", "ok"])
def test_documents(store, kind, monkeypatch):
    def append(self, key, content):
        if "抖音" in key:
            raise IOError("写入失败")
    if kind == "partial":
        monkeypatch.setattr(Docs, "append_section", append)
    store.rows["B"]["选题状态"] = "分发中"
    result = dict(asset_id="B1", topic_id="B", platform_versions={} if kind == "empty" else versions())
    agent = DistributorAgent(store, None)
    if kind == "ok":
        agent._write_storage({}, result)
        assert store.rows["B"]["选题状态"] == "待发布"
        assert store.rows["B1"]["分发状态"] == "已生成"
    else:
        with pytest.raises(RuntimeError):
            agent._write_storage({}, result)
        assert store.rows["B"]["选题状态"] == "分发中"
        assert store.rows["B1"]["分发状态"] == ("部分失败" if kind == "partial" else "生成失败")
        assert "分发完成时间" not in store.rows["B1"]
    assert "发布完成时间" not in store.rows["B"]


@pytest.mark.parametrize("mode", ["pass", "limit", "timeout", "forced", "missing", "auto"])
def test_graph(store, monkeypatch, mode):
    store.rows["B"]["选题状态"] = "已选中"
    calls = []

    def fake(self, ctx):
        calls.append(self.name)
        if self.name == "小编":
            return {"selected_topic_id": "B", "asset_id": "B1"}
        if self.name != "小哨":
            assert ctx["topic_id"] == "B" and ctx["asset_id"] == "B1"
        return {}

    def review(*args, **kwargs):
        if mode == "timeout":
            raise TimeoutError()
        return "", {"verdict": "needs_revision" if mode == "limit" else "pass",
                    "forced_pass": mode == "forced", "issues": []}, ""

    for cls in (nodes.TrendScoutAgent, nodes.TopicCuratorAgent, nodes.ContentWriterAgent,
                nodes.VisualDesignerAgent, nodes.ScriptWriterAgent, nodes.EditorAgent):
        monkeypatch.setattr(cls, "execute", fake)
    monkeypatch.setattr(reviewer, "invoke_with_retry", review)
    monkeypatch.setattr(DistributorAgent, "_invoke_llm", lambda self, ctx, data, tools:
                        dict(topic_id=ctx["topic_id"], asset_id=ctx["asset_id"], platform_versions=versions()))
    graph = build_newsai_graph(store, None)
    state = NewsAIState(current_topic_id=None if mode == "auto" else "B")
    if mode == "missing":
        store.rows["B1"]["视频脚本文档链接"] = ""
    if mode in ("timeout", "forced", "missing"):
        with pytest.raises({"timeout": TimeoutError, "forced": ValueError, "missing": RuntimeError}[mode]):
            graph.invoke(state)
        assert "分发状态" not in store.rows["B1"]
        return
    result = graph.invoke(state)
    assert ("小编" in calls) == (mode == "auto")
    assert store.rows["A"]["选题状态"] == "审改中"
    if mode == "limit":
        assert calls.count("小改") == 2
        assert result["revision_count"] == 3
        assert store.rows["B"]["选题状态"] == "待人工审核"
        assert "分发状态" not in store.rows["B1"]
    else:
        assert store.rows["B"]["选题状态"] == "待发布"
        assert result["execution_log"][-1]["agent"] == "小发"


def test_storage_failure_blocks_handoff(store, monkeypatch):
    store.rows["B"]["选题状态"] = "分发中"
    monkeypatch.setattr(store, "update", lambda *args: False)
    with pytest.raises(StorageError):
        DistributorAgent(store, None)._write_storage(
            {}, dict(asset_id="B1", topic_id="B", platform_versions=versions()))
    assert store.rows["B"]["选题状态"] == "分发中"
