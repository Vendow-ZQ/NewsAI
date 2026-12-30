"""任务绑定与审核、分发共用的源文档读取。"""


from core.storage.interface import QueryFilter, StorageError


def update_required(storage, table, key, fields):
    if storage.update(table, key, fields) is False:
        raise StorageError(f"写入失败: {table} {key}")


def resolve_task(storage, context, allowed_states):
    topic_id = context.get("topic_id")
    asset_id = context.get("asset_id")
    if topic_id:
        record = storage.get_by_id("选题库", topic_id)
        if not record or record.data.get("id") != topic_id:
            raise RuntimeError(f"选题不存在或 ID 不匹配: {topic_id}")
        topic = record.data
    else:
        if asset_id:
            raise RuntimeError("指定资产时必须指定选题")
        # 仅独立调试允许自动选择，多个候选时拒绝猜测。
        filters = [QueryFilter("选题状态", "in", list(allowed_states))]
        candidates = [r.data for r in storage.query("选题库", filters=filters, limit=2)]
        if len(candidates) != 1:
            raise RuntimeError("无法唯一确定任务，请指定 --topic")
        topic = candidates[0]
        topic_id = topic["id"]

    if topic.get("选题状态") not in allowed_states:
        raise RuntimeError(f"选题 {topic_id} 状态不允许此操作")
    linked = topic.get("关联资产ID")
    if not linked or (asset_id and asset_id != linked):
        raise RuntimeError(f"选题 {topic_id} 关联资产不匹配")
    record = storage.get_by_id("内容资产库", linked)
    if not record or record.data.get("id") != linked or record.data.get("选题ID") != topic_id:
        raise RuntimeError(f"资产 {linked} 不存在或反向关联错误")
    return topic, record.data


def read_documents(asset):
    from feishu_adapter.docs.feishu_doc_storage import FeishuDocStorage
    docs = FeishuDocStorage()
    contents = {}
    for field, key in [("文案文档链接", "long_form_doc"),
                       ("图片提示词文档链接", "image_pool_doc"),
                       ("视频脚本文档链接", "script_doc")]:
        url = asset.get(field)
        link = url.get("link") if isinstance(url, dict) else url
        doc_id = docs.extract_doc_id_from_url(link) if link else None
        text = docs.read_doc_content(doc_id) if doc_id else ""
        if not text or not text.strip() or text.startswith(("[读取文档失败", "[读取文档异常")):
            raise RuntimeError(f"无法读取 {field}")
        contents[key] = text
    return contents
